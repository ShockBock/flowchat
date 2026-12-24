"""Bug-fixing: a live list of problems. Click one to go to it."""
from gi.repository import Gtk, Pango

from . import check


class Bugs(Gtk.Window):
    def __init__(self, app):
        super().__init__(transient_for=app.win, title='Bug-fixing', default_width=460, default_height=420)
        self.app = app
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, border_width=10)
        self.head = Gtk.Label(xalign=0)
        box.pack_start(self.head, False, False, 0)
        self.list = Gtk.ListBox(activate_on_single_click=True, selection_mode=Gtk.SelectionMode.BROWSE)
        self.list.connect('row-activated', self._go)
        scroll = Gtk.ScrolledWindow(shadow_type=Gtk.ShadowType.IN)
        scroll.add(self.list)
        box.pack_start(scroll, True, True, 0)
        self.add(box)
        self.found = None
        self.refresh()
        self.show_all()

    def refresh(self):
        found = check.problems(self.app.doc.d)
        if found == self.found:
            return
        self.found = found
        self.head.set_text('No problems found' if not found else
                           '%d problem%s' % (len(found), '' if len(found) == 1 else 's'))
        for w in self.list.get_children():
            w.destroy()
        for nid, _, text in found:
            row = Gtk.Box(spacing=12, border_width=5)
            name = Gtk.Label(label=nid or 'Dialogue', xalign=0, width_chars=16, max_width_chars=16,
                             ellipsize=Pango.EllipsizeMode.MIDDLE)
            name.set_opacity(.65)
            row.pack_start(name, False, False, 0)
            row.pack_start(Gtk.Label(label=text, xalign=0), True, True, 0)
            self.list.add(row)
        self.list.show_all()

    def _go(self, _, row):
        nid, response, _ = self.found[row.get_index()]
        if nid:
            self.app.canvas.go_to(nid, response)
