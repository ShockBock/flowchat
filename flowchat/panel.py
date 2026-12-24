"""The open node: real text widgets sitting on the canvas."""
from gi.repository import Gdk, Gtk, Pango

from .render import ink

WIDTH = 460


def _label(text, *classes):
    w = Gtk.Label(label=text, xalign=0)
    for c in classes:
        w.get_style_context().add_class(c)
    return w


class Panel(Gtk.EventBox):
    """Presses on its background bubble up to the canvas, so its header drags like any node."""

    def __init__(self, app, nid):
        super().__init__()
        self.app, self.nid = app, nid
        E = Gdk.EventMask
        self.add_events(E.BUTTON_PRESS_MASK | E.BUTTON_RELEASE_MASK | E.POINTER_MOTION_MASK
                        | E.SCROLL_MASK | E.SMOOTH_SCROLL_MASK)
        n = app.doc.node(nid)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.get_style_context().add_class('node')
        box.set_size_request(WIDTH, -1)
        self.add(box)

        head = self.head = Gtk.Box()
        head.get_style_context().add_class('head')
        name = self.name = _label('')
        name.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        head.pack_start(name, True, True, 0)
        close = Gtk.Button(label='▾', relief=Gtk.ReliefStyle.NONE, tooltip_text='Close (Esc)')
        close.connect('clicked', lambda *_: app.canvas.close_node())
        head.pack_end(close, False, False, 0)
        self.head_css = Gtk.CssProvider()
        self.name_css = Gtk.CssProvider()
        for w, css in ((head, self.head_css), (name, self.name_css), (close, self.name_css)):
            w.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        box.pack_start(head, False, False, 0)

        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5, border_width=10)
        box.pack_start(inner, True, True, 0)
        self.into = _label('NPC says', 'dim')
        inner.pack_start(self.into, False, False, 0)
        self.npc = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, accepts_tab=False,
                                left_margin=7, right_margin=7, top_margin=6, bottom_margin=6)
        self.npc.set_size_request(-1, 90)
        self.npc.get_buffer().set_text(n['npc'])
        self.npc.get_buffer().connect('changed', self._npc_changed)
        inner.pack_start(self.npc, False, False, 0)
        inner.pack_start(_label('Player responses', 'dim'), False, False, 0)
        self.list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        inner.pack_start(self.list, False, False, 0)
        add = Gtk.Button(label='+ Add player response')
        add.connect('clicked', lambda *_: self.add_response())
        inner.pack_start(add, False, False, 0)
        self.rows = []
        self.show_name(nid)
        self.fill_rows()

    def show_name(self, nid):
        self.nid = nid
        colour = self.app.canvas.title_colour(nid)
        css = lambda c: 'rgb(%d,%d,%d)' % tuple(round(v * 255) for v in c[:3])
        self.head_css.load_from_data(('* { background: %s; }' % css(colour)).encode())
        self.name_css.load_from_data(('* { color: %s; }' % css(ink(colour))).encode())
        self.name.set_text(('START  ·  ' if self.app.doc.d['start'] == nid else '') + nid)

    @property
    def node(self):
        return self.app.doc.node(self.nid)

    def fill_rows(self, focus=None):
        for w in self.list.get_children():
            w.destroy()
        self.rows, self.dumbs, self.ends, self.removes = [], [], [], []
        for i, c in enumerate(self.node['choices']):
            grid = Gtk.Grid(column_spacing=6, row_spacing=3)
            number = _label('%d.' % (i + 1), 'dim')
            number.set_size_request(20, -1)
            text = Gtk.Entry(text=c['text'], placeholder_text='Player says…', hexpand=True)
            text.connect('changed', self._entry_changed, i, 'text')
            text.connect('activate', lambda _, i=i: self._next_response(i))
            end = Gtk.CheckButton(label='END', active=c['end'], tooltip_text='Ends the dialogue')
            end.get_style_context().add_class('end')
            end.connect('toggled', self._end_toggled, i)
            dumb = Gtk.CheckButton(label='DUMB', active=c['dumb'], tooltip_text='Low intelligence only')
            dumb.get_style_context().add_class('dumb')
            dumb.connect('toggled', self._dumb_toggled, i)
            remove = Gtk.Button(label='✕', relief=Gtk.ReliefStyle.NONE, tooltip_text='Remove')
            remove.connect('clicked', lambda _, i=i: self._remove(i))
            cond = Gtk.Entry(text=c['condition'], placeholder_text='Condition, e.g. speech >= 50')
            cond.get_style_context().add_class('condition')
            cond.connect('changed', self._entry_changed, i, 'condition')
            grid.attach(number, 0, 0, 1, 1)
            grid.attach(text, 1, 0, 1, 1)
            grid.attach(remove, 2, 0, 1, 1)
            under = Gtk.Box(spacing=12)
            under.pack_start(dumb, False, False, 0)
            under.pack_start(end, False, False, 0)
            under.pack_start(cond, True, True, 0)
            grid.attach(under, 1, 1, 2, 1)
            self.list.pack_start(grid, False, False, 0)
            self.rows.append(text)
            self.dumbs.append(dumb)
            self.ends.append(end)
            self.removes.append(remove)
        self.list.show_all()
        if focus is not None and focus < len(self.rows):
            self.rows[focus].grab_focus()

    def socket_heights(self):
        """Pixel heights of the input and response sockets, once GTK has laid the panel out."""
        def middle(w):
            at = w.translate_coordinates(self, 0, w.get_allocated_height() / 2)
            return at[1] if at else 0
        return middle(self.into), [middle(w) for w in self.rows]

    # ---------------------------------------------------------------- edits
    def _npc_changed(self, buf):
        self.app.doc.checkpoint(typing=(self.nid, 'npc'))
        self.node['npc'] = buf.get_text(*buf.get_bounds(), True)
        self.app.changed()

    def _entry_changed(self, entry, i, field):
        self.app.doc.checkpoint(typing=(self.nid, i, field))
        self.node['choices'][i][field] = entry.get_text()
        self.app.changed()

    def _end_toggled(self, button, i):
        self.app.doc.set_end((self.nid, i), button.get_active())
        self.app.changed()

    def _dumb_toggled(self, button, i):
        self.app.doc.set_dumb((self.nid, i), button.get_active())
        self.app.changed()

    def _remove(self, i):
        self.app.doc.remove_choice((self.nid, i))
        self.fill_rows()
        self.app.changed()

    def _next_response(self, i):
        if i + 1 < len(self.rows):
            self.rows[i + 1].grab_focus()
        else:
            self.add_response()

    def add_response(self):
        self.app.doc.add_choice(self.nid)
        self.fill_rows(focus=len(self.rows))
        self.app.canvas.reveal(bottom=True)
        self.app.changed()
