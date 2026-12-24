"""Test-run: plays the dialogue the way the Fallout games show it."""
import copy

from gi.repository import Gdk, Gtk

CSS = b'''
.play { background: #0c0f0a; padding: 12px; }
.play label, .play textview, .play textview text { color: #3cf800; background: transparent; }
.play .screen { background: #10180d; border: 3px solid #55503a; border-radius: 6px; padding: 14px; }
.play .who { color: #c8b46a; font-weight: bold; font-size: 15px; }
.play .said { font-size: 17px; }
.play button { background: transparent; border: none; box-shadow: none; text-shadow: none; padding: 5px 8px;
    color: #3cf800; font-size: 16px; }
.play button:hover, .play button:focus { background: #1e3a14; color: #fcfc7c; }
.play button label { color: inherit; }
.play .foot button { background: #55503a; color: #f0e6c0; font-size: 13px; border-radius: 4px; }
.play .foot button:hover { background: #6d6748; }
.play .foot button:disabled { color: #8a836a; }
.play .condition { color: #d9c25a; font-size: 13px; }
.play .broken { color: #ff6a50; }
.play .foot button:checked { background: #b07a45; color: #ffffff; }
.play check { min-width: 14px; min-height: 14px; }
'''


class Play(Gtk.Window):
    def __init__(self, app, start):
        super().__init__(transient_for=app.win, title='Test-run', default_width=760, default_height=600)
        self.app = app
        self.connect('key-press-event', self._key)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.get_style_context().add_class('play')
        self.add(box)
        self.who = self._label('', 'who')
        self.said = self._label('', 'said')
        self.said.set_valign(Gtk.Align.START)
        upper = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        upper.pack_start(self.who, False, False, 0)
        upper.pack_start(self._scroll(self.said), True, True, 0)
        self.list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        lower = Gtk.Box()
        lower.pack_start(self._scroll(self.list), True, True, 0)
        for part in (upper, lower):
            part.get_style_context().add_class('screen')
            box.pack_start(part, True, True, 0)
        box.set_homogeneous(False)

        self.conditions = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=6)
        box.pack_start(self.conditions, False, False, 0)
        foot = Gtk.Box(spacing=6)
        foot.get_style_context().add_class('foot')
        self.back_button = self._foot(foot, 'Back', self.back)
        self._foot(foot, 'Restart', self.restart)
        self._foot(foot, 'Edit this node', self.edit)
        self.dumb_button = Gtk.ToggleButton(label='Dumb', can_focus=False, no_show_all=True,
                                            tooltip_text='Play from START with low intelligence')
        self.dumb_button.connect('toggled', self._dumb_toggled)
        foot.pack_start(self.dumb_button, False, False, 0)
        self.where = self._label('', 'condition')
        foot.pack_end(self.where, False, False, 0)
        box.pack_start(foot, False, False, 0)
        self.start = start
        choices = app.doc.node(start)['choices']
        self.dumb = bool(choices) and all(c['dumb'] for c in choices)     # started on a dumb branch
        self.restart()
        self.show_all()

    # ---------------------------------------------------------------- widgets
    def _label(self, text, style):
        w = Gtk.Label(label=text, xalign=0, wrap=True, wrap_mode=2)
        w.get_style_context().add_class(style)
        return w

    def _scroll(self, child):
        w = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        w.add(child)
        return w

    def _foot(self, bar, text, action):
        b = Gtk.Button(label=text, can_focus=False)
        b.connect('clicked', lambda *_: action())
        bar.pack_start(b, False, False, 0)
        return b

    # ---------------------------------------------------------------- running
    def restart(self):
        """Picks up any edits made since the last run."""
        self.d = copy.deepcopy(self.app.doc.d)
        self.nodes = {n['id']: n for n in self.d['nodes']}
        first = self.start if self.start in self.nodes else self.d['start']
        self.path = [first]
        opening = self.nodes[self.d['start']]['choices'] if self.nodes else []
        offered = any(c['dumb'] for c in opening)
        self.dumb = self.dumb and (offered or first != self.d['start'])
        self.dumb_button.set_visible(offered)
        self._filling = True
        self.dumb_button.set_active(self.dumb)
        self._filling = False
        found = {c['condition'].strip(): None for n in self.d['nodes'] for c in n['choices'] if c['condition'].strip()}
        kept = {c.condition: c.get_active() for c in getattr(self, 'checks', [])}
        self.checks = []
        for w in self.conditions.get_children():
            w.destroy()
        for text in found:
            check = Gtk.CheckButton(label=text, active=kept.get(text, True), can_focus=False,
                                    tooltip_text='Condition is met')
            check.condition = text
            check.connect('toggled', lambda *_: self.show_step())
            self.conditions.add(check)
            self.checks.append(check)
        self.conditions.show_all()
        self.show_step()

    def _dumb_toggled(self, button):
        if not self._filling:
            self.dumb = button.get_active()
            self.start = self.app.doc.d['start']
            self.restart()

    def show_step(self):
        """path holds node ids; a last entry of None means the dialogue has ended."""
        for w in self.list.get_children():
            w.destroy()
        self.options = []
        self.back_button.set_sensitive(len(self.path) > 1)
        node = self.nodes.get(self.path[-1])
        self.who.set_text(self.d['npc_name'])
        self.where.set_text(node['id'] if node else '')
        if not node:
            self.said.set_text('— End of dialogue —')
            return self._option('[Restart]', self.restart)
        self.said.set_text(node['npc'].strip() or '(empty)')
        met = {c.condition for c in self.checks if c.get_active()}
        for c in node['choices']:
            condition = c['condition'].strip()
            if c['dumb'] != self.dumb or condition and condition not in met:
                continue
            if c['end']:
                self._option(c['text'], lambda: self.go(None))
            elif c['target']:
                self._option(c['text'], lambda t=c['target']: self.go(t))
            else:
                self._option(c['text'], None)
        if not self.options:
            self._option('[Done]', lambda: self.go(None))       # as the games do

    def _option(self, text, action):
        number = len(self.options) + 1
        lab = self._label('%d.  %s' % (number, text.strip() or '(empty)'), 'option')
        if action is None:
            lab.set_text(lab.get_text() + '   [not linked]')
            lab.get_style_context().add_class('broken')
        b = Gtk.Button()
        b.add(lab)
        if action:
            b.connect('clicked', lambda *_: action())
        self.list.pack_start(b, False, False, 0)
        b.show_all()
        self.options.append(b)

    def go(self, nid):
        self.path.append(nid)
        self.show_step()

    def back(self):
        if len(self.path) > 1:
            self.path.pop()
            self.show_step()

    def edit(self):
        nid = next((i for i in reversed(self.path) if i), None)
        if self.app.doc.node(nid):
            self.app.canvas.go_to(nid)
            self.app.win.present()

    def _key(self, _, ev):
        name = Gdk.keyval_name(ev.keyval).replace('KP_', '')
        if name == 'Escape':
            self.destroy()
        elif name == 'BackSpace':
            self.back()
        elif name in '123456789' and int(name) <= len(self.options):
            self.options[int(name) - 1].clicked()
        else:
            return False
        return True
