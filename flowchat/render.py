"""Closed-node layout and Cairo drawing, in document units."""
import math
from types import SimpleNamespace

import cairo
import gi
gi.require_version('Pango', '1.0')
gi.require_version('PangoCairo', '1.0')
from gi.repository import Pango, PangoCairo

WIDTH, HEAD, PAD, ROW = 260, 30, 10, 25
MAX_LINES = 4
GROUP_PAD, GROUP_HEAD = 20, 52
GROUP_EDGE, SWATCH = 46, 22        # room kept each side of a group's title; colour button size
GROUP_TITLE = 32


def rgb(s, a=1.0):
    return tuple(int(s[i:i + 2], 16) / 255 for i in (0, 2, 4)) + (a,)


BACK, DOT = rgb('1d1d1d'), rgb('363636')
BODY, EDGE = rgb('303030'), rgb('161616')
BLUE, GREEN = rgb('3a5f8f'), rgb('3d7a45')
TEXT, DIM = rgb('e6e6e6'), rgb('ffffff', .45)
RED, YELLOW, BROWN = rgb('e06060'), rgb('d9c25a'), rgb('b07a45')
SOCKET, ORANGE = rgb('63c763'), rgb('ffa033')

_context = PangoCairo.FontMap.get_default().create_context()
_options = cairo.FontOptions()
_options.set_hint_metrics(cairo.HINT_METRICS_OFF)       # same wrapping at every zoom
PangoCairo.context_set_font_options(_context, _options)


def ink(colour):
    """Black or white, whichever reads better on this colour."""
    r, g, b = (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in colour[:3])
    return (0, 0, 0, 1) if .2126 * r + .7152 * g + .0722 * b > .179 else (1, 1, 1, 1)


def layout(text, size=14, width=None, bold=False, max_height=None, cut=Pango.EllipsizeMode.END):
    lay = Pango.Layout.new(_context)
    font = Pango.FontDescription('Sans Bold' if bold else 'Sans')
    font.set_absolute_size(size * Pango.SCALE)
    lay.set_font_description(font)
    if width is not None:
        lay.set_width(int(max(width, 1) * Pango.SCALE))
        lay.set_wrap(Pango.WrapMode.WORD_CHAR)
        lay.set_ellipsize(cut)
        lay.set_height(int((max_height or 1) * Pango.SCALE))
    lay.set_text(text, -1)
    return lay


def size_of(lay):
    w, h = lay.get_size()
    return w / Pango.SCALE, h / Pango.SCALE


LINE = size_of(layout('Ag'))[1]
_cache = {}


def closed(n):
    """Size, socket offsets and text layouts of a closed node. outs holds None for END."""
    key = (n['npc'], tuple((c['text'], c['condition'], c['dumb'], c['end']) for c in n['choices']))
    hit = _cache.get(n['id'])
    if hit and hit[0] == key:
        return hit[1]
    said = n['npc'].strip()
    npc = layout(said or '(empty)', width=WIDTH - 2 * PAD, max_height=MAX_LINES * LINE + 1)
    npc_y = HEAD + 24
    rule_y = npc_y + size_of(npc)[1] + 8
    y = rule_y + 26
    rows, outs = [], []
    for c in n['choices']:
        x, parts = PAD, []
        for tag, colour in (('dumb', BROWN), ('end', RED)):
            if c[tag]:
                parts.append((x, layout(tag.upper(), 12), colour))
                x += size_of(parts[-1][1])[0] + 6
        if c['condition'].strip():
            tag = layout('[%s]' % c['condition'].strip(), 12, width=110)
            parts.append((x, tag, YELLOW))
            x += size_of(tag)[0] + 6
        text = ' '.join(c['text'].split())
        parts.append((x, layout(text or '(empty)', width=WIDTH - PAD - x), TEXT if text else DIM))
        rows.append((y, parts))
        outs.append(None if c['end'] else (WIDTH, y + ROW / 2))
        y += ROW
    g = SimpleNamespace(w=WIDTH, h=y + 8, into=(0, HEAD + 13), outs=outs, npc=npc, npc_y=npc_y,
                        empty=not said, rule_y=rule_y, rows=rows)
    _cache[n['id']] = key, g
    return g


def forget():
    _cache.clear()


def _shape(cr, x, y, w, h, r=6):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()


def _put(cr, x, y, lay, colour):
    cr.set_source_rgba(*colour)
    cr.move_to(x, y)
    PangoCairo.show_layout(cr, lay)
    cr.new_path()


def draw_node(cr, n, start, selected, colour):
    g = closed(n)
    cr.save()
    cr.translate(*n['pos'])
    _shape(cr, 0, 0, g.w, g.h)
    cr.set_source_rgba(*BODY)
    cr.fill_preserve()
    cr.save()
    cr.clip()
    cr.rectangle(0, 0, g.w, HEAD)
    cr.set_source_rgba(*colour)
    cr.fill()
    cr.restore()
    _shape(cr, 0, 0, g.w, g.h)
    cr.set_source_rgba(*(ORANGE if selected else EDGE))
    cr.set_line_width(2 if selected else 1)
    cr.stroke()
    title = layout(('START  ·  ' if start else '') + n['id'], width=g.w - 2 * PAD,
                   cut=Pango.EllipsizeMode.MIDDLE)       # fork letters are at the end
    _put(cr, PAD, (HEAD - LINE) / 2, title, ink(colour))
    _put(cr, PAD, HEAD + 5, layout('NPC says', 12), DIM)
    _put(cr, PAD, g.npc_y, g.npc, DIM if g.empty else TEXT)
    cr.rectangle(PAD, g.rule_y, g.w - 2 * PAD, 1)
    cr.set_source_rgba(1, 1, 1, .25)
    cr.fill()
    if g.rows:
        _put(cr, PAD, g.rule_y + 6, layout('Player responses', 12), DIM)
    for y, parts in g.rows:
        for x, lay, colour in parts:
            _put(cr, x, y + (ROW - size_of(lay)[1]) / 2, lay, colour)
    cr.restore()


def title_width(title):
    """How wide a group must be to show its title, within reason."""
    return min(size_of(layout(title or '(untitled)', GROUP_TITLE))[0] + 2 * GROUP_EDGE + 2, 600)


def swatch(rect):
    """The colour button at the right of a group's title."""
    x, y, w, _ = rect
    return x + w - 12 - SWATCH, y + (GROUP_HEAD - SWATCH) / 2, SWATCH, SWATCH


def draw_group(cr, rect, title, collapsed, count, selected, target, colour):
    x, y, w, h = rect
    _shape(cr, x, y, w, h)
    cr.set_source_rgba(*(rgb('4a4a4a') if collapsed else rgb('808080', .22)))
    cr.fill_preserve()
    cr.set_source_rgba(*(ORANGE if selected else SOCKET if target else EDGE))
    cr.set_line_width(2 if selected or target else 1)
    cr.stroke()
    mx, my = x + 22, y + GROUP_HEAD / 2                 # the collapse triangle
    points = [(-4, -8), (8, 0), (-4, 8)] if collapsed else [(-8, -4), (8, -4), (0, 8)]
    for px, py in points:
        cr.line_to(mx + px, my + py)
    cr.close_path()
    cr.set_source_rgba(*TEXT)
    cr.fill()
    _shape(cr, *swatch(rect), r=4)
    cr.set_source_rgba(*colour)
    cr.fill_preserve()
    cr.set_source_rgba(*TEXT)
    cr.set_line_width(1)
    cr.stroke()
    lay = layout(title or '(untitled)', GROUP_TITLE, width=w - 2 * GROUP_EDGE)
    tw, th = size_of(lay)
    _put(cr, x + (w - tw) / 2, y + (GROUP_HEAD - th) / 2, lay, TEXT if title else DIM)
    if collapsed:
        lay = layout('%d node%s' % (count, '' if count == 1 else 's'), 12)
        _put(cr, x + (w - size_of(lay)[0]) / 2, y + GROUP_HEAD, lay, DIM)


def draw_socket(cr, x, y, hot=False, colour=SOCKET):
    cr.new_path()
    cr.arc(x, y, 7 if hot else 5.5, 0, 2 * math.pi)
    cr.set_source_rgba(*colour)
    cr.fill_preserve()
    cr.set_source_rgba(*(TEXT if hot else EDGE))
    cr.set_line_width(1.5)
    cr.stroke()


def bezier(a, b):
    reach = max(40, min(abs(b[0] - a[0]) * .5, 220))
    return a, (a[0] + reach, a[1]), (b[0] - reach, b[1]), b


def draw_wire(cr, a, b, colour=SOCKET):
    a, p, q, b = bezier(a, b)
    cr.new_path()
    cr.move_to(*a)
    cr.curve_to(*p, *q, *b)
    cr.set_source_rgba(*EDGE)
    cr.set_line_width(5)
    cr.stroke_preserve()
    cr.set_source_rgba(*colour)
    cr.set_line_width(2.5)
    cr.stroke()


def wire_distance(a, b, x, y):
    """Roughly how far (x, y) is from the wire a-b."""
    a, p, q, b = bezier(a, b)
    best, last = 1e9, a
    for i in range(1, 33):
        t = i / 32
        u = 1 - t
        pt = tuple(u**3 * a[k] + 3 * u * u * t * p[k] + 3 * u * t * t * q[k] + t**3 * b[k] for k in (0, 1))
        dx, dy = pt[0] - last[0], pt[1] - last[1]
        s = ((x - last[0]) * dx + (y - last[1]) * dy) / (dx * dx + dy * dy or 1)
        s = min(max(s, 0), 1)
        best = min(best, math.hypot(last[0] + s * dx - x, last[1] + s * dy - y))
        last = pt
    return best
