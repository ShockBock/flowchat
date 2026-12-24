"""The window: toolbar, files and undo."""
import os

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, Gtk

from . import render
from .bugs import Bugs
from .canvas import CTRL, SHIFT, Canvas
from .model import Doc
from .play import CSS as PLAY_CSS
from .play import Play

FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'dialogues')

CSS = b'''
.bar { background: #2b2b2b; padding: 6px; }
.bar button, .node button { background: #545454; border: none; box-shadow: none; text-shadow: none;
    border-radius: 4px; padding: 4px 9px; color: #e6e6e6; }
.bar button:hover, .node button:hover { background: #656565; }
.bar button:active, .node button:active { background: #4772b3; }
.bar button:disabled { background: #3a3a3a; color: #777777; }
.node button.flat { background: transparent; padding: 0 6px; }
.node button.flat:hover { background: rgba(255,255,255,.15); }
.bar entry, .node entry, .node textview, .node textview text { background: #1d1d1d; color: #e6e6e6; }
.bar entry, .node entry { border: 1px solid #3d3d3d; border-radius: 4px; box-shadow: none; }
.node textview { border: 1px solid #3d3d3d; }
.bar entry:focus, .node entry:focus { border-color: #4772b3; }
.node { background: #303030; border: 2px solid #ffa033; border-radius: 6px; font-size: 14px; }
.node .head { border-radius: 4px 4px 0 0; padding: 3px 8px; }
.node .dumb { color: #c98f5a; }
.swatch { padding: 1px; min-width: 0; min-height: 0; background: #888888; border: none; box-shadow: none; }
.swatch:hover { background: #ffffff; }
.dim { color: rgba(255,255,255,.5); font-size: 12px; }
.node .end { color: #e06060; }
.node entry.condition { color: #d9c25a; font-size: 12px; min-height: 24px; }
.namer { background: #1d1d1d; color: #ffffff; border: 1px solid #4772b3; border-radius: 4px; box-shadow: none;
    min-height: 26px; }
.namer.bad { border-color: #e06060; color: #ff9090; }
.status { background: #2b2b2b; padding: 3px 8px; }
'''

HELP = '''Click node\tOpen
Click name bar\tSelect
Double-click name bar or group title\tRename
Esc, or click empty space\tClose
Enter, in a response\tNext response
Drag socket to a node\tLink
Drag socket to empty space\tNew node
Drag wire off its input\tUnlink
Right-click\tNode, wire and canvas menus
Shift+A\tAdd node
Drag, Shift+click\tSelect several
Ctrl+J\tGroup selected
Drag node in or out of a group\tAdd, remove
Triangle on group\tCollapse, expand
Square on group\tColour
Delete\tDelete selected
Ctrl+Z / Ctrl+Shift+Z\tUndo / redo
Wheel\tZoom
Middle-drag, Space+drag\tPan
Home\tShow all'''


class App:
    def __init__(self, path=None):
        self.doc = Doc()
        self.bugs = None
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS + PLAY_CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        Gtk.Settings.get_default().set_property('gtk-application-prefer-dark-theme', True)

        self.win = Gtk.Window(default_width=1400, default_height=850, icon_name='accessories-text-editor')
        self.win.connect('delete-event', self.on_close)
        self.win.connect('key-press-event', self.on_key)
        self.canvas = Canvas(self)
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        root.pack_start(self._toolbar(), False, False, 0)
        root.pack_start(self.canvas, True, True, 0)
        self.status = Gtk.Label(xalign=0, ellipsize=3)
        self.count = Gtk.Label(xalign=1)
        foot = Gtk.Box(spacing=12)
        foot.get_style_context().add_class('status')
        for w in (self.status, self.count):
            w.get_style_context().add_class('dim')
        foot.pack_start(self.status, True, True, 0)
        foot.pack_end(self.count, False, False, 0)
        root.pack_start(foot, False, False, 0)
        self.win.add(root)
        self.win.show_all()
        self._show_doc()
        if path:
            self.open(path)
        else:
            self.canvas.open_node(self.doc.d['start'])

    def _toolbar(self):
        bar = Gtk.Box(spacing=6)
        bar.get_style_context().add_class('bar')

        def button(text, tip, action):
            b = Gtk.Button(label=text, tooltip_text=tip, can_focus=False)
            b.connect('clicked', lambda *_: (self.canvas.finish_rename(), action()))
            bar.pack_start(b, False, False, 0)
            return b

        def field(label, key, width):
            lab = Gtk.Label(label=label, margin_start=8)
            lab.get_style_context().add_class('dim')
            e = Gtk.Entry(width_chars=width)
            e.connect('changed', self._field_changed, key)
            e.connect('activate', lambda *_: self.canvas.grab_focus())
            bar.pack_start(lab, False, False, 0)
            bar.pack_start(e, False, False, 0)
            return e

        self.file = self._menu_button('File', [('New\tCtrl+N', self.new), ('Open…\tCtrl+O', self.ask_open),
                                               ('Save\tCtrl+S', self.save),
                                               ('Save As…\tCtrl+Shift+S', self.save_as)])[0]
        bar.pack_start(self.file, False, False, 0)
        self.undo_button = button('Undo', 'Ctrl+Z', self.undo)
        self.redo_button = button('Redo', 'Ctrl+Shift+Z', self.redo)
        button('+ NPC node', 'Shift+A', lambda: self.canvas.add_node())
        bar.pack_start(self._tools(), False, False, 0)
        button('Test-run', 'Play the dialogue', self.test_run)
        button('Bug-fixing', 'Find problems', self.find_bugs)
        self._filling = False
        self.fields = {'title': field('Dialogue', 'title', 26), 'npc_name': field('NPC', 'npc_name', 16)}
        spacer = Gtk.Label()
        bar.pack_start(spacer, True, True, 0)
        button('Help', 'F1', self.help)
        return bar

    def _menu_button(self, label, items):
        """Returns the button and its menu items."""
        menu, made = Gtk.Menu(), []
        for text, action in items:
            m = Gtk.MenuItem(label=text)
            m.connect('activate', lambda _, action=action: action())
            menu.append(m)
            made.append(m)
        menu.connect('show', lambda *_: self.canvas.finish_rename())
        menu.show_all()
        return Gtk.MenuButton(label=label, popup=menu, can_focus=False), made

    def _tools(self):
        self.tools, (arrange, group, rename) = self._menu_button('Tools', [
            ('Arrange', self.arrange),
            ('Group selected\tCtrl+J', lambda: self.canvas.group_selected()),
            ('Group node rename', lambda: self.canvas.rename_from_groups())])

        def ready(*_):
            arrange.set_sensitive(bool(self.doc.d['nodes']))
            group.set_sensitive(bool(self.canvas.selection))
            rename.set_sensitive(bool(self.canvas.groups))

        self.tools.get_popup().connect_after('show', ready)
        return self.tools

    # ---------------------------------------------------------------- state
    def _field_changed(self, entry, key):
        if not self._filling:
            self.doc.checkpoint(typing=key)
            self.doc.d[key] = entry.get_text()
            self.changed()

    def _show_doc(self):
        self._filling = True
        for key, entry in self.fields.items():
            entry.set_text(self.doc.d[key])
        self._filling = False
        self.canvas.rebuild()
        self.changed()

    def changed(self):
        """Call after every change to the document."""
        name = os.path.basename(self.doc.path) if self.doc.path else 'untitled'
        self.win.set_title('%s%s – Flowchat' % ('*' if self.doc.dirty else '', name))
        self.undo_button.set_sensitive(bool(self.doc.past))
        self.redo_button.set_sensitive(bool(self.doc.future))
        self.count.set_text('%d nodes · %d unlinked' % (len(self.doc.d['nodes']), self.doc.loose_ends()))
        self.say('')
        self.canvas.view_changed()
        if self.canvas.panel:
            self.canvas.panel.show_name(self.canvas.panel.nid)      # its group or colour may have changed
        if self.bugs:
            self.bugs.refresh()

    def say(self, text):
        self.status.set_text(text)

    def test_run(self, start=None):
        if self.doc.d['nodes']:
            return Play(self, start or self.doc.d['start'])
        self.say('No nodes')

    def find_bugs(self):
        if not self.bugs:
            self.bugs = Bugs(self)
            self.bugs.connect('destroy', lambda *_: setattr(self, 'bugs', None))
        self.bugs.present()

    def undo(self):
        if not self.canvas.drag and self.doc.undo():
            self._show_doc()

    def redo(self):
        if not self.canvas.drag and self.doc.redo():
            self._show_doc()

    def arrange(self):
        self.canvas.close_node()
        self.doc.arrange(lambda n: render.closed(n).h, lambda g: render.title_width(g['title']),
                         pad=render.GROUP_PAD, head=render.GROUP_HEAD)
        self.changed()
        self.canvas.fit()

    # ---------------------------------------------------------------- files
    def error(self, text, detail):
        box = Gtk.MessageDialog(transient_for=self.win, modal=True, message_type=Gtk.MessageType.ERROR,
                                buttons=Gtk.ButtonsType.CLOSE, text=text, secondary_text=str(detail))
        box.run()
        box.destroy()

    def may_discard(self):
        """True once unsaved work is saved or knowingly dropped."""
        if not self.doc.dirty:
            return True
        box = Gtk.MessageDialog(transient_for=self.win, modal=True, message_type=Gtk.MessageType.QUESTION,
                                text='Save changes?')
        box.add_buttons("Don't save", 1, 'Cancel', 2, 'Save', 3)
        box.set_default_response(3)
        answer = box.run()
        box.destroy()
        return answer == 1 or (answer == 3 and self.save())

    def new(self):
        if self.may_discard():
            self._replace(Doc())
            self.canvas.zoom, self.canvas.off = 1.0, [40.0, 40.0]
            self.canvas.open_node(self.doc.d['start'])
            self.status.set_text('')

    def _replace(self, doc):
        self.canvas.close_node()
        self.doc = doc
        self._show_doc()

    def open(self, path):
        path = os.path.abspath(path)
        try:
            doc = Doc.load(path)
        except (OSError, ValueError) as e:              # ValueError includes bad UTF-8
            self.error('Could not open ' + os.path.basename(path), e)
            return False
        self._replace(doc)
        while Gtk.events_pending():                     # the canvas needs its size first
            Gtk.main_iteration()
        self.canvas.fit()
        self.status.set_text('Opened ' + path)
        if doc.warnings:
            self.error('Parts of this file could not be used as they are. Saving over it will lose or change them.',
                       '\n'.join(doc.warnings[:15]))
        return True

    def _chooser(self, action, title, ok):
        box = Gtk.FileChooserDialog(title=title, transient_for=self.win, action=action)
        box.add_buttons('Cancel', Gtk.ResponseType.CANCEL, ok, Gtk.ResponseType.OK)
        box.set_default_response(Gtk.ResponseType.OK)
        scripts = Gtk.FileFilter()
        scripts.set_name('Dialogue scripts (*.txt)')
        scripts.add_pattern('*.txt')
        box.add_filter(scripts)
        box.set_current_folder(os.path.dirname(self.doc.path) if self.doc.path else FOLDER)
        return box

    def ask_open(self):
        if self.may_discard():
            box = self._chooser(Gtk.FileChooserAction.OPEN, 'Open', 'Open')
            path = box.get_filename() if box.run() == Gtk.ResponseType.OK else None
            box.destroy()
            if path:
                self.open(path)

    def save(self):
        return self._write(self.doc.path) if self.doc.path else self.save_as()

    def save_as(self):
        box = self._chooser(Gtk.FileChooserAction.SAVE, 'Save As', 'Save')
        words = ''.join(ch if ch.isalnum() else ' ' for ch in self.doc.d['title'].lower()).split()
        box.set_current_name(os.path.basename(self.doc.path) if self.doc.path
                             else '_'.join(words or ['dialogue']) + '.txt')
        path = box.get_filename() if box.run() == Gtk.ResponseType.OK else None
        box.destroy()
        if not path:
            return False
        if not path.lower().endswith('.txt'):
            path += '.txt'
        return self.may_overwrite(path) and self._write(path)

    def may_overwrite(self, path):
        if not os.path.exists(path):
            return True
        box = Gtk.MessageDialog(transient_for=self.win, modal=True, message_type=Gtk.MessageType.QUESTION,
                                text='Replace %s?' % os.path.basename(path))
        box.add_buttons('Cancel', 2, 'Replace', 1)
        answer = box.run()
        box.destroy()
        return answer == 1

    def _write(self, path):
        try:
            self.doc.save(path)
        except OSError as e:
            self.error('Could not save', e)
            return False
        self.changed()
        self.say('Saved ' + path)
        return True

    # ---------------------------------------------------------------- window
    def help(self):
        box = Gtk.MessageDialog(transient_for=self.win, modal=True, buttons=Gtk.ButtonsType.CLOSE, text='Help')
        grid = Gtk.Grid(column_spacing=24, row_spacing=4)
        for y, line in enumerate(HELP.split('\n')):
            for x, text in enumerate(line.split('\t')):
                lab = Gtk.Label(label=text, xalign=0)
                lab.set_opacity(.65 if x else 1)         # this dialog follows the desktop theme
                grid.attach(lab, x, y, 1, 1)
        box.get_message_area().add(grid)
        box.show_all()
        box.run()
        box.destroy()

    def on_key(self, _, ev):
        """Window-wide shortcuts; everything else goes to whatever has focus."""
        key = Gdk.keyval_name(Gdk.keyval_to_lower(ev.keyval))
        shift = bool(ev.state & SHIFT)
        if ev.state & CTRL:
            action = {('n', False): self.new, ('o', False): self.ask_open, ('s', False): self.save,
                      ('s', True): self.save_as, ('z', False): self.undo, ('z', True): self.redo,
                      ('y', False): self.redo}.get((key, shift))
        else:
            action = {'Escape': self.canvas.cancel, 'F1': self.help}.get(key)
        if action:
            if key != 'Escape':
                self.canvas.finish_rename()
            action()
        return bool(action)

    def on_close(self, *_):
        self.canvas.finish_rename()
        if self.may_discard():
            Gtk.main_quit()
            return False
        return True
