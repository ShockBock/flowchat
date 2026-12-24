"""The node canvas: view, mouse and keyboard."""
import math
import sys
from types import SimpleNamespace

from gi.repository import Gdk, GLib, Gtk

from . import colours, naming
from . import render as R
from .panel import Panel

ZOOM = (.1, 2.5)
SNAP = 10
MAP = (200, 130)
COLLAPSED_H = R.GROUP_HEAD + 24
CTRL, SHIFT = Gdk.ModifierType.CONTROL_MASK, Gdk.ModifierType.SHIFT_MASK
DELETE = ('Delete', 'KP_Delete')
if sys.platform == 'darwin':
    CTRL |= Gdk.ModifierType.MOD2_MASK                  # Command (elsewhere this is Num Lock)
    DELETE += ('BackSpace',)                            # what a Mac's Delete key sends


class Canvas(Gtk.Layout):
    def __init__(self, app):
        super().__init__(can_focus=True, hexpand=True, vexpand=True)
        self.app = app
        self.zoom, self.off = 1.0, [40.0, 40.0]         # screen = doc * zoom + off
        self.selection = set()                          # node ids
        self.groups = set()                             # selected group ids
        self.namer = None                               # the title being edited, if any
        self.panel = None                               # the open node, if any
        self.drag = None
        self.mouse = (0, 0)
        self.space = False
        E = Gdk.EventMask
        self.add_events(E.BUTTON_PRESS_MASK | E.BUTTON_RELEASE_MASK | E.POINTER_MOTION_MASK
                        | E.SCROLL_MASK | E.SMOOTH_SCROLL_MASK | E.KEY_PRESS_MASK | E.KEY_RELEASE_MASK)
        self.connect('draw', self.on_draw)
        self.connect_after('draw', self.on_draw_over)
        self.connect('button-press-event', self.on_press)
        self.connect('button-release-event', self.on_release)
        self.connect('motion-notify-event', self.on_motion)
        self.connect('scroll-event', self.on_scroll)
        self.connect('key-press-event', self.on_key)
        self.connect('key-release-event', self.on_key_up)

    @property
    def doc(self):
        return self.app.doc

    # ---------------------------------------------------------------- view
    def to_doc(self, x, y):
        return (x - self.off[0]) / self.zoom, (y - self.off[1]) / self.zoom

    def to_screen(self, x, y):
        return x * self.zoom + self.off[0], y * self.zoom + self.off[1]

    def view_changed(self):
        if self.panel:
            x, y = self.to_screen(*self.panel.node['pos'])
            self.move(self.panel, round(x), round(y))
        if self.namer:
            self._place_namer()
        self.queue_draw()

    def zoom_at(self, x, y, factor):
        z = min(max(self.zoom * factor, ZOOM[0]), ZOOM[1])
        self.off = [x - (x - self.off[0]) * z / self.zoom, y - (y - self.off[1]) * z / self.zoom]
        self.zoom = z
        self.view_changed()

    def bounds(self):
        rects = [(*n['pos'], self.geo(n).w, self.geo(n).h) for n in self.visible()]
        rects += [self.group_rect(g) for g in self.doc.d['groups']]
        rects = rects or [(0, 0, 1, 1)]
        x, y = min(r[0] for r in rects), min(r[1] for r in rects)
        return x, y, max(r[0] + r[2] for r in rects) - x, max(r[1] + r[3] for r in rects) - y

    def fit(self):
        x, y, w, h = self.bounds()
        a = self.get_allocation()
        self.zoom = max(ZOOM[0], min(1, (a.width - 100) / w, (a.height - 100) / h))
        self.off = [a.width / 2 - (x + w / 2) * self.zoom, a.height / 2 - (y + h / 2) * self.zoom]
        self.view_changed()

    # ---------------------------------------------------------------- geometry
    def geo(self, n):
        """Size and socket offsets in document units. The open node keeps its size on screen."""
        if not self.panel or self.panel.nid != n['id'] or self.panel.get_allocated_height() < 20:
            return R.closed(n)
        z, a = self.zoom, self.panel.get_allocation()
        into, rows = self.panel.socket_heights()
        return SimpleNamespace(
            w=a.width / z, h=a.height / z, into=(0, into / z),
            outs=[None if c['end'] else (a.width / z, y / z) for c, y in zip(n['choices'], rows)])

    def visible(self):
        hidden = self.doc.hidden()
        return [n for n in self.doc.d['nodes'] if n['id'] not in hidden]

    def group_rect(self, g):
        if self.drag and self.drag.kind == 'move' and g['id'] in self.drag.rects:
            return self.drag.rects[g['id']]             # stays put while nodes are dragged in or out
        nodes = [n for n in self.doc.d['nodes'] if n['id'] in g['nodes']]
        x, y = min(n['pos'][0] for n in nodes), min(n['pos'][1] for n in nodes)
        w = max(n['pos'][0] for n in nodes) - x + R.WIDTH
        h = max(n['pos'][1] + R.closed(n).h for n in nodes) - y
        x, y = x - R.GROUP_PAD, y - R.GROUP_PAD - R.GROUP_HEAD
        title = R.title_width(g['title'])
        if g['collapsed']:
            return x, y, max(R.WIDTH, title), COLLAPSED_H
        return x, y, max(w + 2 * R.GROUP_PAD, title), h + 2 * R.GROUP_PAD + R.GROUP_HEAD

    def group_at(self, x, y):
        for g in sorted(reversed(self.doc.d['groups']), key=lambda g: g['id'] not in self.groups):
            gx, gy, w, h = self.group_rect(g)
            if gx <= x <= gx + w and gy <= y <= gy + h:
                return g
        return None

    def title_colour(self, nid):
        if nid == self.doc.d['start']:
            return R.GREEN
        g = self.doc.group_of(nid)
        return self._group_colour(g) if g else R.BLUE

    def _group_colour(self, g):
        return R.rgb(g['color'][1:]) if g['color'] else R.BLUE

    def _wire_colour(self, ref):
        return R.BROWN if self.doc.is_dumb(ref) else R.SOCKET

    def _boxed(self, nid):
        """The rectangle of the collapsed group a node is hidden in, if any."""
        g = self.doc.group_of(nid)
        return self.group_rect(g) if g and g['collapsed'] else None

    def _in_title(self, nid, y):
        height = self.panel.head.get_allocated_height() / self.zoom if self._is_open(nid) else R.HEAD
        return y - self.doc.node(nid)['pos'][1] <= height

    def _is_open(self, nid):
        return bool(self.panel) and self.panel.nid == nid

    def input_at(self, nid):
        box = self._boxed(nid)
        if box:
            return box[0], box[1] + box[3] / 2
        n = self.doc.node(nid)
        x, y = self.geo(n).into
        return n['pos'][0] + x, n['pos'][1] + y

    def output_at(self, ref):
        box = self._boxed(ref[0])
        if box:
            return box[0] + box[2], box[1] + box[3] / 2
        n = self.doc.node(ref[0])
        outs = self.geo(n).outs
        if ref[1] >= len(outs) or outs[ref[1]] is None:
            return None
        return n['pos'][0] + outs[ref[1]][0], n['pos'][1] + outs[ref[1]][1]

    def in_front(self):
        """Nodes front to back."""
        opened = self.panel and self.panel.nid
        return sorted(reversed(self.visible()),
                      key=lambda n: (n['id'] != opened, n['id'] not in self.selection))

    def hit(self, x, y):
        """('in', id), ('out', ref), ('node', id), ('group', id) or None, front first."""
        reach = max(9, 11 / self.zoom)
        for n in self.in_front():
            g, (nx, ny) = self.geo(n), n['pos']
            for i, p in enumerate(g.outs):
                if p and math.hypot(nx + p[0] - x, ny + p[1] - y) < reach:
                    return 'out', (n['id'], i)
            if math.hypot(nx + g.into[0] - x, ny + g.into[1] - y) < reach:
                return 'in', n['id']
            if nx <= x <= nx + g.w and ny <= y <= ny + g.h:
                return 'node', n['id']
        g = self.group_at(x, y)
        return ('group', g['id']) if g else None

    def wire_hit(self, x, y):
        best, found = 7 / self.zoom, None
        for ref, target in self.wires():
            a = self.output_at(ref)
            if a:
                d = R.wire_distance(a, self.input_at(target), x, y)
                if d < best:
                    best, found = d, ref
        return found

    def wires(self):
        """Links, leaving out those hidden inside one collapsed group."""
        inside = {nid: g['id'] for g in self.doc.d['groups'] if g['collapsed'] for nid in g['nodes']}
        for ref, target in self.doc.links():
            if ref[0] not in inside or inside[ref[0]] != inside.get(target):
                yield ref, target

    def select(self, nodes=(), groups=()):
        self.selection, self.groups = set(nodes), set(groups)
        self.queue_draw()

    # ---------------------------------------------------------------- opening nodes
    def open_node(self, nid, focus=True):
        self.close_node(refocus=False)
        self.select([nid])
        self.panel = Panel(self.app, nid)
        self.put(self.panel, 0, 0)
        self.panel.show_all()
        self.view_changed()
        if focus:
            self.panel.npc.grab_focus()
            self.reveal()

    def reveal(self, bottom=False):
        GLib.idle_add(self._reveal, self.panel, bottom)

    def _reveal(self, panel, bottom):
        """Pan just enough to get the open node on screen; if it's too tall, favour one end."""
        if panel is self.panel and not self.drag:
            a, size = self.get_allocation(), panel.get_preferred_size()[0]
            x, y = self.to_screen(*panel.node['pos'])
            self.off[0] += max(15, min(x, a.width - size.width - 15)) - x
            lowest = a.height - size.height - 15
            self.off[1] += (min(max(15, y), lowest) if bottom else max(15, min(y, lowest))) - y
            self.view_changed()
        return False

    def close_node(self, refocus=True):
        if self.panel:
            panel, self.panel = self.panel, None
            panel.destroy()
            self.queue_draw()
        if refocus:
            self.grab_focus()

    def rebuild(self):
        """After undo or loading: drop anything that no longer exists."""
        R.forget()
        self.finish_rename(commit=False)
        self.drag = None
        self.selection &= {n['id'] for n in self.visible()}
        self.groups &= {g['id'] for g in self.doc.d['groups']}
        if self.panel:
            nid = self.panel.nid
            self.close_node(refocus=False)
            if self.doc.node(nid) and nid not in self.doc.hidden():
                kept = self.selection, self.groups
                self.open_node(nid, focus=False)
                self.select(*kept)
        self.grab_focus()
        self.queue_draw()

    # ---------------------------------------------------------------- drawing
    def on_draw(self, _, cr):
        a = self.get_allocation()
        cr.set_source_rgba(*R.BACK)
        cr.paint()
        step = 20 * self.zoom
        while step < 16:
            step *= 5
        cr.set_source_rgba(*R.DOT)
        for i in range(int(a.width / step) + 2):
            for j in range(int(a.height / step) + 2):
                cr.rectangle(self.off[0] % step + (i - 1) * step, self.off[1] % step + (j - 1) * step, 1.5, 1.5)
        cr.fill()

        cr.save()
        cr.translate(*self.off)
        cr.scale(self.zoom, self.zoom)
        joining = self._joining() if self.drag and self.drag.kind == 'move' else ()
        for g in self.doc.d['groups']:
            if not g['collapsed']:
                self._draw_group(cr, g, joining)
        lifted = self.drag and self.drag.kind == 'wire' and self.drag.ref
        for ref, target in self.wires():
            start = self.output_at(ref)
            if start and ref != lifted:
                R.draw_wire(cr, start, self.input_at(target), self._wire_colour(ref))
        for g in self.doc.d['groups']:
            if g['collapsed']:
                self._draw_group(cr, g, joining)
        for n in reversed(self.in_front()):
            if not (self.panel and self.panel.nid == n['id']):
                R.draw_node(cr, n, n['id'] == self.doc.d['start'], n['id'] in self.selection,
                            self.title_colour(n['id']))
                self._draw_sockets(cr, n)
        cr.restore()
        self._draw_map(cr)

    def _draw_group(self, cr, g, joining):
        R.draw_group(cr, self.group_rect(g), g['title'], g['collapsed'], len(g['nodes']),
                     g['id'] in self.groups, g['id'] in joining, self._group_colour(g))

    def _draw_sockets(self, cr, n):
        g, (x, y) = self.geo(n), n['pos']
        aim = self.drag.aim if self.drag and self.drag.kind == 'wire' else None
        R.draw_socket(cr, x + g.into[0], y + g.into[1], hot=aim == n['id'])
        for i, p in enumerate(g.outs):
            if p:
                R.draw_socket(cr, x + p[0], y + p[1], colour=self._wire_colour((n['id'], i)))

    def on_draw_over(self, _, cr):
        cr.save()
        cr.translate(*self.off)
        cr.scale(self.zoom, self.zoom)
        if self.panel:
            self._draw_sockets(cr, self.panel.node)
        d = self.drag
        if d and d.kind == 'wire' and self.output_at(d.ref):
            R.draw_wire(cr, self.output_at(d.ref), self.input_at(d.aim) if d.aim else self.to_doc(*self.mouse),
                        self._wire_colour(d.ref))
        if d and d.kind == 'box' and d.moved:
            (x, y), (x2, y2) = d.at, self.to_doc(*self.mouse)
            cr.rectangle(x, y, x2 - x, y2 - y)
            cr.set_source_rgba(*R.rgb('4772b3', .2))
            cr.fill_preserve()
            cr.set_source_rgba(*R.rgb('4772b3'))
            cr.set_line_width(1 / self.zoom)
            cr.stroke()
        cr.restore()

    # ---------------------------------------------------------------- overview map
    def _map(self):
        """(x, y, scale, document bounds), or None when everything is already in view."""
        a, (bx, by, bw, bh) = self.get_allocation(), self.bounds()
        x0, y0 = self.to_screen(bx, by)
        x1, y1 = self.to_screen(bx + bw, by + bh)
        if x0 >= 0 and y0 >= 0 and x1 <= a.width and y1 <= a.height:
            return None
        return a.width - MAP[0] - 12, a.height - MAP[1] - 12, min(MAP[0] / bw, MAP[1] / bh, .2), (bx, by, bw, bh)

    def _draw_map(self, cr):
        m = self._map()
        if not m:
            return
        x, y, s, (bx, by, _, _) = m
        cr.save()
        cr.rectangle(x, y, *MAP)
        cr.clip_preserve()
        cr.set_source_rgba(0, 0, 0, .55)
        cr.fill()
        for g in self.doc.d['groups']:
            gx, gy, w, h = self.group_rect(g)
            cr.rectangle(x + (gx - bx) * s, y + (gy - by) * s, w * s, h * s)
            cr.set_source_rgba(1, 1, 1, .5 if g['collapsed'] else .15)
            cr.fill()
        for n in self.visible():
            g = self.geo(n)
            cr.rectangle(x + (n['pos'][0] - bx) * s, y + (n['pos'][1] - by) * s, max(2, g.w * s), max(2, g.h * s))
            cr.set_source_rgba(*self.title_colour(n['id']))
            cr.fill()
        a, (vx, vy) = self.get_allocation(), self.to_doc(0, 0)
        cr.rectangle(x + (vx - bx) * s, y + (vy - by) * s, a.width / self.zoom * s, a.height / self.zoom * s)
        cr.set_source_rgba(1, 1, 1, .6)
        cr.set_line_width(1)
        cr.stroke()
        cr.restore()

    def _map_jump(self, x, y):
        mx, my, s, (bx, by, _, _) = self.drag.map
        a = self.get_allocation()
        self.off = [a.width / 2 - (bx + (x - mx) / s) * self.zoom, a.height / 2 - (by + (y - my) / s) * self.zoom]
        self.view_changed()

    # ---------------------------------------------------------------- mouse
    def _pos(self, ev):
        """Canvas position from root coordinates: events can bubble up from the open node."""
        _, ox, oy = self.get_window().get_origin()
        return ev.x_root - ox, ev.y_root - oy

    def on_press(self, _, ev):
        if ev.type == Gdk.EventType.DOUBLE_BUTTON_PRESS and ev.button == 1:
            self._on_double(*self.to_doc(*self._pos(ev)))
        if ev.type != Gdk.EventType.BUTTON_PRESS:
            return True
        self.finish_rename()
        x, y = self.mouse = self._pos(ev)
        at, hit = self.to_doc(x, y), self.hit(*self.to_doc(x, y))
        in_open = hit and hit[0] == 'node' and self._is_open(hit[1])
        on_title = hit and hit[0] == 'node' and self._in_title(hit[1], at[1])
        if self.drag:
            return True
        start = dict(at=at, press=(x, y), moved=False, button=ev.button)
        if ev.button == 2 or (ev.button == 1 and self.space):
            self.drag = SimpleNamespace(kind='pan', off=list(self.off), **start)
        elif ev.button == 3:
            self._context_menu(ev, hit, at)
        elif ev.button == 1:
            m = self._map()
            on_socket = hit and (hit[0] == 'in' and self._is_open(hit[1])
                                 or hit[0] == 'out' and self._is_open(hit[1][0]))
            # The open node and its sockets are in front of the map.
            if m and not in_open and not on_socket and x >= m[0] and y >= m[1] and x <= m[0] + MAP[0] and y <= m[1] + MAP[1]:
                self.drag = SimpleNamespace(kind='map', map=m, **start)
                self._map_jump(x, y)
            elif hit and hit[0] == 'out':
                self.drag = SimpleNamespace(kind='wire', ref=hit[1], aim=None, lifted=False, **start)
            elif hit and hit[0] == 'in' and self._last_wire_into(hit[1]):
                self.drag = SimpleNamespace(kind='wire', ref=self._last_wire_into(hit[1]), aim=hit[1],
                                            lifted=True, **start)
            elif hit and hit[0] == 'group' and self._on_triangle(hit[1], *at):
                self.toggle_group(hit[1])
            elif hit and hit[0] == 'group' and self._on_swatch(hit[1], *at):
                GLib.idle_add(lambda: self.colour_menu(hit[1]) and False)      # after focus settles
            elif hit and hit[0] in ('node', 'group'):
                chosen = self.selection if hit[0] == 'node' else self.groups
                if ev.state & (SHIFT | CTRL):
                    chosen ^= {hit[1]}
                else:
                    if hit[1] not in chosen:
                        self.select(**{hit[0] + 's': [hit[1]]})
                    self.drag = self._start_move(hit, on_title, start)
            else:
                self.close_node()
                if not ev.state & SHIFT:
                    self.select()
                kept = set(self.selection), set(self.groups)
                self.drag = SimpleNamespace(kind='box', kept=kept, **start)
            if not in_open or on_title:
                self.grab_focus()                       # so that Delete means the node
        self.queue_draw()
        return True

    def _start_move(self, hit, on_title, start):
        """Groups being moved whole keep their nodes; other nodes join and leave groups by position."""
        whole = {g['id'] for g in self.doc.d['groups'] if g['id'] in self.groups
                 or (len(g['nodes']) > 1 and self.selection.issuperset(g['nodes']))}
        rects = {g['id']: self.group_rect(g) for g in self.doc.d['groups'] if g['id'] not in whole}
        inside = {nid for gid in whole for nid in self.doc.group(gid)['nodes']}
        return SimpleNamespace(kind='move', hit=hit, on_title=on_title, rects=rects, loose=self.selection - inside,
                               start={i: list(self.doc.node(i)['pos']) for i in self.selection | inside}, **start)

    def _landing(self):
        """{node: the group its middle is over, or None} for the nodes being dragged."""
        out = {}
        for nid in self.drag.loose:
            n = self.doc.node(nid)
            x, y = n['pos'][0] + R.WIDTH / 2, n['pos'][1] + R.closed(n).h / 2
            own = self.doc.group_of(nid)
            over = [gid for gid, (gx, gy, w, h) in self.drag.rects.items()
                    if gx <= x <= gx + w and gy <= y <= gy + h]
            out[nid] = own['id'] if own and own['id'] in over else over[-1] if over else None
        return out

    def _joining(self):
        return {gid for nid, gid in self._landing().items() if nid != self.doc.d['start']} if self.drag.moved else ()

    def _regroup(self):
        for nid, gid in self._landing().items():
            g = self.doc.group(gid)
            if not g:
                gid = None                              # its last node was just dragged out
            elif g['collapsed'] and nid not in g['nodes']:
                inside = [self.doc.node(i) for i in g['nodes']]     # keep the box where it is
                self.doc.node(nid)['pos'] = [min(n['pos'][0] for n in inside),
                                             max(n['pos'][1] + round(R.closed(n).h) for n in inside) + 20]
                if self._is_open(nid):
                    self.close_node()
            self.doc.put_in_group(nid, gid)
        self.select(self.selection - self.doc.hidden(), self.groups & {g['id'] for g in self.doc.d['groups']})

    def _on_triangle(self, gid, x, y):
        gx, gy, _, _ = self.group_rect(self.doc.group(gid))
        return x <= gx + R.GROUP_EDGE - 6 and y <= gy + R.GROUP_HEAD

    def _on_swatch(self, gid, x, y):
        sx, sy, w, h = R.swatch(self.group_rect(self.doc.group(gid)))
        return sx - 4 <= x <= sx + w + 4 and sy - 4 <= y <= sy + h + 4

    def _on_double(self, x, y):
        self.drag = None
        hit = self.hit(x, y)
        if hit and hit[0] == 'node' and self._in_title(hit[1], y):
            self.start_rename(*hit)
        elif hit and hit[0] == 'group' and not (
                self._on_triangle(hit[1], x, y) or self._on_swatch(hit[1], x, y)):
            if y <= self.group_rect(self.doc.group(hit[1]))[1] + R.GROUP_HEAD:
                self.start_rename(*hit)

    def _last_wire_into(self, nid):
        return next((ref for ref, target in reversed(list(self.doc.links())) if target == nid), None)

    def on_motion(self, _, ev):
        x, y = self.mouse = self._pos(ev)
        d = self.drag
        if not d:
            return False
        if not d.moved and math.hypot(x - d.press[0], y - d.press[1]) < 5:
            return True
        first, d.moved = not d.moved, True
        at = self.to_doc(x, y)
        if d.kind == 'pan':
            self.off = [d.off[0] + x - d.press[0], d.off[1] + y - d.press[1]]
        elif d.kind == 'map':
            self._map_jump(x, y)
        elif d.kind == 'move':
            if first:
                self.doc.checkpoint()
            dx, dy = (round((at[k] - d.at[k]) / SNAP) * SNAP for k in (0, 1))
            for nid, (px, py) in d.start.items():
                self.doc.node(nid)['pos'] = [px + dx, py + dy]
        elif d.kind == 'wire':
            hit = self.hit(*at)
            hit = None if hit and hit[0] == 'group' else hit
            d.aim = hit[1] if hit and hit[0] in ('in', 'node') else hit[1][0] if hit else None
            if d.aim == d.ref[0] and hit[0] != 'in':
                d.aim = None                            # a node links to itself only by its own input
        elif d.kind == 'box':
            x0, x1 = sorted((d.at[0], at[0]))
            y0, y1 = sorted((d.at[1], at[1]))
            over = [self.group_rect(g) + (g,) for g in self.doc.d['groups']]
            self.groups = d.kept[1] | {
                g['id'] for x, y, w, h, g in over
                if (x < x1 and x + w > x0 and y < y1 and y + h > y0 if g['collapsed']
                    else x0 < x and x + w < x1 and y0 < y and y + h < y1)}
            self.selection = d.kept[0] | {
                n['id'] for n in self.visible()
                if n['pos'][0] < x1 and n['pos'][0] + self.geo(n).w > x0
                and n['pos'][1] < y1 and n['pos'][1] + self.geo(n).h > y0}
        self.view_changed()
        return True

    def on_release(self, _, ev):
        d = self.drag
        if not d or ev.button != d.button:
            return False
        self.on_motion(None, ev)
        if d.kind == 'move' and d.moved:
            if self._landing().get(self.doc.d['start']) is not None:
                self.cancel()                           # puts everything back where it was
                self._refuse_start()
                return True
            self._regroup()
        self.drag = None
        x, y = self.mouse
        if d.kind == 'move':
            kind, key = d.hit
            if d.moved:
                self.app.changed()
            elif kind == 'group':
                self.select(groups=[key])
            elif d.on_title:
                if not self._is_open(key):
                    self.close_node()
                self.select([key])
            elif not self._is_open(key):
                self.open_node(key)
        elif d.kind == 'wire' and d.moved:
            if d.aim:
                self.doc.link(d.ref, d.aim)
                self.app.changed()
            elif d.lifted:
                self.doc.link(d.ref, '')
                self.app.changed()
            elif (self.hit(*self.to_doc(x, y)) or ['group'])[0] == 'group':
                self.add_node(self.to_doc(x, y), d.ref)
        self.queue_draw()
        return True

    def on_scroll(self, _, ev):
        ok, dx, dy = ev.get_scroll_deltas()
        if not ok:
            dy = {Gdk.ScrollDirection.UP: -1, Gdk.ScrollDirection.DOWN: 1}.get(ev.direction, 0)
        if dy:
            self.zoom_at(*self._pos(ev), 1.12 ** -dy)
        return True

    # ---------------------------------------------------------------- commands
    def add_node(self, at=None, link_from=None):
        if at is None:
            a, (x, y) = self.get_allocation(), self.mouse
            inside = 0 < x < a.width and 0 < y < a.height
            at = self.to_doc(x, y) if inside else self.to_doc(a.width / 2 - 200, a.height / 3)
        # The new node's input socket lands on the pointer.
        g = self.group_at(*at)
        n = self.doc.add_node((at[0], at[1] - R.HEAD - 13), link_from,
                              g['id'] if g and not g['collapsed'] else None)
        self.open_node(n['id'])
        self.app.changed()

    def delete_selected(self):
        if self.selection or self.groups:
            self.doc.delete(set(self.selection), set(self.groups))
            self.rebuild()
            self.app.changed()

    def group_selected(self):
        """Puts the selected nodes in a new group, or in the one group selected with them."""
        if not self.selection:
            return self.app.say('Select nodes first')
        if self.doc.d['start'] in self.selection:
            return self._refuse_start('Select other nodes only.')
        if len(self.groups) == 1:
            self.doc.checkpoint()
            gid = next(iter(self.groups))
            for nid in self.selection:
                self.doc.put_in_group(nid, gid)
        else:
            gid = self.doc.make_group(self.selection)['id']
        self.close_node()
        self.select(groups=[gid])
        self.rebuild()
        self.app.changed()
        if self.doc.group(gid)['title'] == 'Group':
            self.start_rename('group', gid)

    def toggle_group(self, gid):
        self.doc.set_group(gid, collapsed=not self.doc.group(gid)['collapsed'])
        self.select(groups=[gid])
        self.rebuild()
        self.app.changed()

    def colour_menu(self, gid):
        def choose(colour):
            if self.doc.group(gid) and colour != self.doc.group(gid)['color']:
                self.doc.set_group(gid, color=colour)
                self.app.changed()

        self.select(groups=[gid])
        g = self.doc.group(gid)
        x, y, w, h = R.swatch(self.group_rect(g))
        self.popover = colours.menu(self, (*self.to_screen(x, y), w * self.zoom, h * self.zoom), g['color'], choose)

    def _delete_group(self, gid, nodes=False):
        self.doc.delete(set(self.doc.group(gid)['nodes']) if nodes else (), {gid})
        self.rebuild()
        self.app.changed()

    def go_to(self, nid, response=None):
        g = self.doc.group_of(nid)
        if g and g['collapsed']:
            self.toggle_group(g['id'])
        self.open_node(nid)
        if response is not None and response < len(self.panel.rows):
            self.panel.rows[response].grab_focus()

    # ---------------------------------------------------------------- renaming in place
    def start_rename(self, kind, key):
        self.finish_rename()
        entry = Gtk.Entry(text=key if kind == 'node' else self.doc.group(key)['title'])
        entry.get_style_context().add_class('namer')
        self.namer = SimpleNamespace(entry=entry, kind=kind, key=key)
        entry.connect('activate', lambda *_: self.finish_rename(keep_if_bad=True))
        entry.connect('focus-out-event', lambda *_: GLib.idle_add(self._left_namer, entry) and False)
        self.put(entry, 0, 0)
        self._place_namer()
        entry.show()
        entry.grab_focus()

    def _place_namer(self):
        n = self.namer
        if n.kind == 'node':
            node = self.doc.node(n.key)
            x, y = node['pos']
            w = self.geo(node).w
        else:
            x, y, w, _ = self.group_rect(self.doc.group(n.key))
            x, w = x + R.GROUP_EDGE, w - 2 * R.GROUP_EDGE
            y += (R.GROUP_HEAD - 30 / self.zoom) / 2
            n.entry.set_alignment(.5)
        n.entry.set_size_request(max(180, round(w * self.zoom)), -1)
        x, y = self.to_screen(x, y)
        self.move(n.entry, round(x), round(y))

    def _left_namer(self, entry):
        # The entry also "loses focus" when the whole window does; keep editing then.
        if self.namer and self.namer.entry is entry and self.get_toplevel().get_focus() is not entry:
            self.finish_rename()
        return False

    def finish_rename(self, commit=True, keep_if_bad=False):
        n = self.namer
        if not n:
            return
        text = n.entry.get_text().strip()
        if commit and n.kind == 'node':
            text = naming.clean(text)
            problem = self.doc.rename_problem({n.key: text})
            if problem:
                self.app.say(problem)
                if keep_if_bad:
                    n.entry.get_style_context().add_class('bad')
                    return
                commit = False
        self.namer = None
        GLib.idle_add(n.entry.destroy)
        if self.get_toplevel().get_focus() in (n.entry, None):
            self.grab_focus()
        if commit and n.kind == 'node' and text != n.key:
            self.rename_nodes({n.key: text})
        elif commit and n.kind == 'group' and text != self.doc.group(n.key)['title']:
            self.doc.set_group(n.key, title=text)
            self.app.changed()

    def rename_nodes(self, names):
        self.doc.rename(names)
        self.selection = {names.get(nid, nid) for nid in self.selection}
        if self.panel:
            self.panel.show_name(names.get(self.panel.nid, self.panel.nid))
        R.forget()
        self.app.changed()

    def rename_from_groups(self):
        if not self.groups:
            return self.app.say('Select a group first')
        names = self.doc.names_from_groups(sorted(self.groups))
        problem = 'Give the group a title first' if '' in names.values() else self.doc.rename_problem(names)
        if problem:
            return self.app.say(problem)
        if any(old != new for old, new in names.items()):
            self.rename_nodes(names)
        self.app.say('Renamed %d node%s' % (len(names), '' if len(names) == 1 else 's'))

    def _refuse_start(self, detail=''):
        # Once the mouse button has been dealt with: the message waits for an answer.
        GLib.idle_add(lambda: self.app.error('The START node cannot be in a group.', detail) and False)

    def _set_start(self, nid):
        if self.doc.group_of(nid):
            return self._refuse_start('Drag %s out of its group first.' % nid)
        self.doc.set_start(nid)
        self.rebuild()
        self.app.changed()

    def _unlink(self, ref):
        self.doc.link(ref, '')
        self.app.changed()

    def _add_response(self, nid):
        if not (self.panel and self.panel.nid == nid):
            self.open_node(nid)
        self.panel.add_response()

    def _menu(self, ev, items):
        menu = Gtk.Menu()
        for text, action in items:
            item = Gtk.MenuItem(label=text, sensitive=action is not None)
            if action:
                item.connect('activate', lambda _, action=action: action())
            menu.append(item)
        menu.attach_to_widget(self)
        menu.connect('selection-done', lambda m: GLib.idle_add(m.destroy))
        menu.show_all()
        menu.popup_at_pointer(ev)
        self.menu = menu

    def _context_menu(self, ev, hit, at):
        wire = self.wire_hit(*at) if not hit or hit[0] == 'group' else None
        if hit and hit[0] == 'group' and not wire:
            gid = hit[1]
            if gid not in self.groups:
                self.select(groups=[gid])
            shut = self.doc.group(gid)['collapsed']
            self._menu(ev, [('Edit title', lambda: self.start_rename('group', gid)),
                            ('Colour', lambda: self.colour_menu(gid)),
                            ('Expand' if shut else 'Collapse', lambda: self.toggle_group(gid))]
                       + ([] if shut else [('Add NPC node', lambda: self.add_node(at))])
                       + [('Group node rename', self.rename_from_groups),
                          ('Ungroup', lambda: self._delete_group(gid)),
                          ('Delete with nodes', lambda: self._delete_group(gid, nodes=True))])
            return
        if hit and not wire:
            nid = hit[1][0] if hit[0] == 'out' else hit[1]
            if nid not in self.selection:
                self.select([nid])
            count = len(self.selection)
            self._menu(ev, [('Open', lambda: self.open_node(nid)),
                            ('Rename', lambda: self.start_rename('node', nid)),
                            ('Group', self.group_selected),
                            ('Test-run from here', lambda: self.app.test_run(nid)),
                            ('Set as start', None if nid == self.doc.d['start'] else lambda: self._set_start(nid)),
                            ('Add response', lambda: self._add_response(nid)),
                            ('Delete' if count == 1 else 'Delete %d nodes' % count, self.delete_selected)])
            return
        if wire:
            self._menu(ev, [('Unlink', lambda: self._unlink(wire))])
        else:
            self._menu(ev, [('Add NPC node', lambda: self.add_node(at))])

    # ---------------------------------------------------------------- keyboard
    def cancel(self):
        """Esc: abandon a drag, otherwise close the open node."""
        if self.namer:
            return self.finish_rename(commit=False)
        d, self.drag = self.drag, None
        if d and d.kind == 'move' and d.moved:
            self.doc.undo()
            self.doc.future.pop()
            self.view_changed()
        elif d and d.kind == 'pan':
            self.off = d.off
            self.view_changed()
        elif not d:
            self.close_node()
        self.queue_draw()

    def on_key(self, _, ev):
        if self.get_toplevel().get_focus() is not self:
            return False                                # typing in the open node
        key = Gdk.keyval_name(Gdk.keyval_to_lower(ev.keyval))
        if key == 'space':
            self.space = True
        elif self.drag:
            return False
        elif key in DELETE:
            self.delete_selected()
        elif key == 'a' and ev.state & CTRL:
            self.select([n['id'] for n in self.visible()], [g['id'] for g in self.doc.d['groups']])
        elif key == 'j' and ev.state & CTRL:
            self.group_selected()
        elif key == 'a' and ev.state & SHIFT:
            self.add_node()
        elif key == 'Home':
            self.fit()
        elif key in ('Return', 'KP_Enter') and len(self.selection) == 1:
            self.open_node(next(iter(self.selection)))
        else:
            return False
        self.queue_draw()
        return True

    def on_key_up(self, _, ev):
        if ev.keyval == Gdk.KEY_space:
            self.space = False
        return False
