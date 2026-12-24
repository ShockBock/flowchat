"""Drives the real window's mouse and keyboard handlers. Needs a display; opens a window briefly:
    python3 tests/ui_check.py [folder for screenshots]
"""
import os
import shutil
import sys
import tempfile
import time
from types import SimpleNamespace as NS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import cairo                                    # noqa: E402
from flowchat.app import App             # noqa: E402
from flowchat import render as R         # noqa: E402
from gi.repository import Gdk, Gtk              # noqa: E402

SHOTS = sys.argv[1] if len(sys.argv) > 1 else None
tmp = tempfile.mkdtemp()
path = shutil.copy(os.path.join(ROOT, 'dialogues', 'harold.txt'), tmp)
bad = 0


def settle():
    until = time.monotonic() + .12              # long enough for GTK to lay out and draw
    while time.monotonic() < until:
        while Gtk.events_pending():
            Gtk.main_iteration()
        time.sleep(.005)


def check(what, ok):
    global bad
    bad += not ok
    print('ok   ' if ok else 'FAIL ', what)


app = App(path)
errors = []
app.error = lambda text, detail: errors.append(text)
c = app.canvas
menus = []
c._menu = lambda ev, items: menus.append(dict(items))
settle()
c.fit()


def ev(p, button=1, state=0):
    _, ox, oy = c.get_window().get_origin()
    return NS(x_root=p[0] + ox, y_root=p[1] + oy, button=button, state=Gdk.ModifierType(state),
              type=Gdk.EventType.BUTTON_PRESS)


def drag(a, b, state=0, release=True):
    c.on_press(c, ev(a, state=state))
    for t in (.3, .7, 1):
        c.on_motion(c, ev((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)))
    if release:
        c.on_release(c, ev(b))
    settle()


def click(p, state=0):
    c.on_press(c, ev(p, state=state))
    c.on_release(c, ev(p, state=state))
    settle()


def double(p):
    click(p)
    c.on_press(c, ev(p))
    e = ev(p)
    e.type = Gdk.EventType.DOUBLE_BUTTON_PRESS
    c.on_press(c, e)
    c.on_release(c, ev(p))
    settle()


def key(name, state=0):
    app.win.event(_key(name, state))
    settle()


def _key(name, state):
    e = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
    e.window = app.win.get_window()
    e.keyval, e.state = Gdk.keyval_from_name(name), Gdk.ModifierType(state)
    return e


def shot(name):
    if SHOTS:
        settle()
        a = app.win.get_allocation()
        s = cairo.ImageSurface(cairo.FORMAT_ARGB32, a.width, a.height)
        app.win.draw(cairo.Context(s))
        s.write_to_png(os.path.join(SHOTS, name + '.png'))


node = lambda i: app.doc.node('node_%d' % i)
target = lambda i, k: node(i)['choices'][k]['target']
head = lambda i: c.to_screen(node(i)['pos'][0] + 120, node(i)['pos'][1] + 12)
body = lambda i: c.to_screen(node(i)['pos'][0] + 120, node(i)['pos'][1] + 70)
into = lambda i: c.to_screen(*c.input_at('node_%d' % i))
out = lambda i, k: c.to_screen(*c.output_at(('node_%d' % i, k)))
empty = lambda: c.to_screen(node(2)['pos'][0], node(3)['pos'][1] + 100)

check('opens clean with 4 nodes, 6 wires', len(list(app.doc.links())) == 6 and not app.doc.dirty)
shot('closed')

before = list(node(2)['pos'])
drag(head(2), (head(2)[0] + 60, head(2)[1] + 30))
check('drag moves, without opening', node(2)['pos'] != before and c.panel is None)
app.undo()
check('undo restores the place', node(2)['pos'] == before and not app.doc.dirty)
drag(head(2), (head(2)[0] + 60, head(2)[1] + 30), release=False)
key('Escape')
check('Esc cancels a drag', node(2)['pos'] == before and c.drag is None and not app.doc.future)

drag(out(2, 0), into(3))
check('drag to an input relinks', target(2, 0) == 'node_3')
drag(into(3), empty())
check('drag off an input unlinks one wire', sum(t == 'node_3' for _, t in app.doc.links()) == 2 and not menus)
app.undo()
app.undo()
check('two undos bring it back', target(2, 0) == 'node_4' and not app.doc.dirty)
drag(out(2, 0), head(3))
check('dropping on a node body links too', target(2, 0) == 'node_3')
app.undo()
drag(out(2, 0), (out(2, 0)[0] - 60, out(2, 0)[1]))
check('dropping on its own body changes nothing', target(2, 0) == 'node_4' and not menus)

drag(out(1, 0), empty())
check('dropping on empty space just makes a node', not menus)
settle()
check('new node is linked and open', target(1, 0) == 'node_5' and c.panel.nid == 'node_5')
c.panel.npc.get_buffer().set_text('Typed "line"\nand another')
c.panel.rows[0].set_text('First')
c.panel.rows[0].activate()
settle()
check('Enter in the last response adds one', len(node(5)['choices']) == 2 and app.win.get_focus() is c.panel.rows[1])
q = c.panel.get_allocation()
check('and stays on screen', q.y + q.height <= c.get_allocated_height())
c.panel.rows[1].set_text('Second')
c.panel.ends[0].set_active(True)
settle()
check('END ticks, socket goes', node(5)['choices'][0]['end'] and c.output_at(('node_5', 0)) is None)
shot('open')
drag(out(5, 1), into(1))
check('can link from an open node', target(5, 1) == 'node_1')
p = c.panel.get_allocation()
drag((p.x + 100, p.y + 15), (p.x + 160, p.y + 55))
q = c.panel.get_allocation()
check('open node drags by its header', c.panel is not None and (q.x, q.y) != (p.x, p.y))
w = q.width
c.zoom_at(300, 300, .6)
settle()
check('open node stays readable when zoomed out', c.panel.get_allocated_width() == w)
shot('open_zoomed')
app.undo()
settle()
check('undo keeps the node open', c.panel and c.panel.nid == 'node_5')
app.redo()
c.panel.removes[0].clicked()
check('✕ removes the right response', [x['text'] for x in node(5)['choices']] == ['Second'])
key('Escape')
check('Esc closes', c.panel is None)

click(body(3))
check('click opens', c.panel and c.panel.nid == 'node_3')
settle()
a, q = c.get_allocation(), c.panel.get_allocation()
check('and pans it into view', q.y + q.height <= a.height and q.x + q.width <= a.width and q.y >= 0)
key('Delete')
check('Delete while typing keeps the node', node(3) is not None)
c.on_press(c, ev((5, 5)))
c.on_release(c, ev((5, 5)))
check('click on empty space closes', c.panel is None)

c.fit()
c.on_press(c, ev(head(3), button=3))
menus[-1]['Set as start']()
check('set start', app.doc.d['start'] == 'node_3')
c.on_press(c, ev(head(3), button=3))
check('start cannot be set twice', menus[-1]['Set as start'] is None)
menus[-1]['Delete']()
check('delete clears links and picks a new start',
      node(3) is None and app.doc.d['start'] == 'node_1' and target(1, 1) == '')
key('a', Gdk.ModifierType.CONTROL_MASK)
key('Delete')
check('can delete everything', app.doc.d['nodes'] == [])
app.canvas.fit()
settle()
app.undo()
app.arrange()
settle()
shot('arranged')
drag((2, 2), (c.get_allocated_width() - 2, c.get_allocated_height() - 220))
check('box select', len(c.selection) >= 2)

# Names, groups, test-run and bug-fixing, on a fresh copy.
app.save()
app.open(shutil.copy(os.path.join(ROOT, 'dialogues', 'harold.txt'), path))
settle()
click(head(2))
check('name bar selects without opening', c.selection == {'node_2'} and c.panel is None)
key('Delete')
check('Delete removes it', node(2) is None and target(1, 0) == '')
key('z', Gdk.ModifierType.CONTROL_MASK)
check('Ctrl+Z brings it and its links back', node(2) and target(1, 0) == 'node_2' and not app.doc.dirty)
click(body(2))
click(head(2))
key('Delete')
check('Delete works on an open node by its name bar', node(2) is None and c.panel is None)
key('z', Gdk.ModifierType.CONTROL_MASK)

double(head(4))
check('double-click on the name bar edits it', c.namer and c.namer.key == 'node_4')
shot('rename')
c.namer.entry.set_text('node_1')
c.namer.entry.activate()
check('a used name is refused', c.namer and app.doc.node('node_4'))
c.namer.entry.set_text("Bob's tree")
c.namer.entry.activate()
settle()
check('renames and keeps links', app.doc.node('Bobs_tree') and target(2, 0) == 'Bobs_tree' and not c.namer)
app.undo()
double(head(4))
key('Escape')
check('Esc cancels a rename', node(4) and not c.namer and not app.doc.dirty)

c.select(['node_2', 'node_4'])
c.grab_focus()
key('j', Gdk.ModifierType.CONTROL_MASK)
g = app.doc.d['groups'][0]
check('Ctrl+J groups and asks for a title', g['nodes'] == ['node_2', 'node_4'] and c.namer)
c.namer.entry.set_text('Greeting')
c.namer.entry.activate()
settle()
check('title is set', app.doc.group(g['id'])['title'] == 'Greeting')
G = lambda: app.doc.d['groups'][0]
rect = lambda: c.group_rect(G())
title = lambda: c.to_screen(rect()[0] + 60, rect()[1] + 15)
pane = lambda: c.to_screen(rect()[0] + rect()[2] - 8, rect()[1] + rect()[3] - 8)
triangle = lambda: c.to_screen(rect()[0] + 14, rect()[1] + 15)
c.fit()
settle()
shot('group')
double(title())
check('double-click edits the group title', c.namer and c.namer.kind == 'group')
key('Escape')

before = [list(node(i)['pos']) for i in (2, 4, 1)]
drag(pane(), (pane()[0] + 80, pane()[1] + 40))
after = [list(node(i)['pos']) for i in (2, 4, 1)]
check('dragging the pane moves its nodes only', before[0] != after[0] and before[2] == after[2]
      and [a - b for a, b in zip(after[0], before[0])] == [a - b for a, b in zip(after[1], before[1])]
      and len(G()['nodes']) == 2)
app.undo()

r = rect()
drag(head(3), c.to_screen(r[0] + r[2] / 2, r[1] + r[3] / 2 - 60))
check('dragging a node in adds it', 'node_3' in G()['nodes'])
drag(head(3), (head(3)[0] + 30, head(3)[1]))
check('moving it inside keeps it', 'node_3' in G()['nodes'])
drag(head(3), c.to_screen(rect()[0] + 200, rect()[1] + rect()[3] + 250))
check('dragging it out removes it', 'node_3' not in G()['nodes'] and len(G()['nodes']) == 2)
app.undo()
check('one undo puts it back in', 'node_3' in G()['nodes'])
while app.doc.dirty and 'node_3' in G()['nodes']:
    app.undo()

click(triangle())
check('triangle collapses', G()['collapsed'] and len(c.visible()) == 2 and not c.namer)
check('wires inside are hidden, others kept', len(list(c.wires())) == 5)
shot('collapsed')
box = rect()
drag(head(3), c.to_screen(box[0] + 130, box[1] + 27 - c.geo(node(3)).h / 2 + 12))
check('dropping on a collapsed group adds, box stays put', 'node_3' in G()['nodes'] and rect() == box)
app.undo()
click(triangle())
check('triangle expands', not G()['collapsed'] and len(c.visible()) == 4)

before = list(node(1)['pos'])
r = rect()
drag(head(1), c.to_screen(r[0] + r[2] / 2, r[1] + r[3] / 2 - 60))
check('START is refused and put back', len(errors) == 1 and node(1)['pos'] == before and not c.drag
      and 'node_1' not in G()['nodes'])
c.select(['node_1', 'node_3'])
c.group_selected()
settle()
check('Ctrl+J refuses START too', len(errors) == 2 and len(app.doc.d['groups']) == 1)
c._set_start('node_2')
settle()
check('a grouped node cannot become START', len(errors) == 3 and app.doc.d['start'] == 'node_1')
errors.clear()

sx, sy, sw, sh = R.swatch(rect())
click(c.to_screen(sx + sw / 2, sy + sh / 2))
check('colour menu has 24 swatches', c.popover.get_visible() and len(c.popover.swatches) == 24)
shot('colours')
c.popover.swatches[2].clicked()
settle()
check('nodes take the colour, with black names', G()['color'] == '#f0e68c' and
      c.title_colour('node_2') == R.rgb('f0e68c') and R.ink(c.title_colour('node_2'))[0] == 0
      and R.ink(R.BLUE)[0] == 1)
c.open_node('node_2')
settle()
c.panel.dumbs[0].set_active(True)
settle()
check('DUMB wire is brown', c._wire_colour(('node_2', 0)) == R.BROWN and c._wire_colour(('node_2', 1)) == R.SOCKET)
shot('dumb')
c.panel.dumbs[0].set_active(False)
c.close_node()

app.canvas.select(groups=[G()['id']])
app.tools.get_popup().emit('show')
check('rename is offered for a selected group', app.tools.get_popup().get_children()[2].get_sensitive())
c.rename_from_groups()
check('group node rename', sorted(G()['nodes']) == ['Greeting_1', 'Greeting_2a'] and target(1, 0) == 'Greeting_1')
c.select()
app.tools.get_popup().emit('show')
check('and not otherwise', not app.tools.get_popup().get_children()[2].get_sensitive())
app.arrange()
settle()
shot('arranged_groups')
app.save()
app.open(path)
check('groups survive saving', G()['title'] == 'Greeting' and not app.doc.dirty)
c.select(groups=[G()['id']])
c.grab_focus()
key('Delete')
check('deleting a group keeps its nodes', app.doc.d['groups'] == [] and len(app.doc.d['nodes']) == 4)
app.undo()

play = app.test_run()
settle()
check('test-run starts', 'gawk' in play.said.get_text() and len(play.options) == 3)
if SHOTS:
    a = play.get_allocation()
    img = cairo.ImageSurface(cairo.FORMAT_ARGB32, a.width, a.height)
    play.draw(cairo.Context(img))
    img.write_to_png(os.path.join(SHOTS, 'play.png'))
play.checks[0].set_active(False)
check('unmet conditions hide responses', len(play.options) == 2)
play.checks[0].set_active(True)
play.options[0].clicked()
check('choosing moves on', 'caravan master' in play.said.get_text())
play.options[2].clicked()
check('END ends', 'End' in play.said.get_text())
play.back()
play.edit()
check('edit opens the node', c.panel and c.panel.nid == 'Greeting_1')
check('no Dumb button without a dumb option', not play.dumb_button.get_visible())
play.destroy()
c.close_node()
app.doc.set_dumb(('node_1', 1), True)
play = app.test_run()
settle()
check('Dumb button appears; dumb option hidden', play.dumb_button.get_visible() and len(play.options) == 2)
play.options[0].clicked()
play.dumb_button.set_active(True)
check('Dumb goes back to START with dumb options only', play.path == ['node_1'] and len(play.options) == 1)
settle()
if SHOTS:
    a = play.get_allocation()
    img = cairo.ImageSurface(cairo.FORMAT_ARGB32, a.width, a.height)
    play.draw(cairo.Context(img))
    img.write_to_png(os.path.join(SHOTS, 'play.png'))
play.dumb_button.set_active(False)
check('and off again', len(play.options) == 2)
play.destroy()
app.undo()

app.find_bugs()
settle()
check('no problems in the sample', app.bugs.found == [])
app.doc.link(('node_1', 0), '')
app.changed()
check('list updates as you edit', [t for _, _, t in app.bugs.found][0] == 'Response 1 is not linked')
settle()
if SHOTS:
    a = app.bugs.get_allocation()
    img = cairo.ImageSurface(cairo.FORMAT_ARGB32, a.width, a.height)
    app.bugs.draw(cairo.Context(img))
    img.write_to_png(os.path.join(SHOTS, 'bugs.png'))
app.bugs.list.get_row_at_index(0).activate()
settle()
check('a problem opens its node', c.panel.nid == 'node_1')
app.bugs.destroy()
check('scanner can be reopened', app.bugs is None)
c.close_node()

app.fields['npc_name'].set_text('Bob')
app.save()
check('saves to the same file', 'npc_name: "Bob"' in open(path, encoding='utf-8').read() and not app.doc.dirty)
c.zoom_at(0, 0, 4)
shot('map')
check('no unexpected errors', errors == [])
shutil.rmtree(tmp)
print('FAILED: %d' % bad if bad else 'all passed')
sys.exit(bool(bad))
