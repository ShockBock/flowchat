"""The colour menu for groups."""
from gi.repository import Gdk, Gtk

from . import render as R

# Six across: three rows of hues from pale to dark, then greys and a few extras.
PALETTE = ('f2a0a0 f5c78e f0e68c a8d8a0 9cc9f0 cfaee8 '
           'e05252 e8893a e0c23a 5cb85c 4a90d9 a066d0 '
           'a83232 b0602a 8f7d1e 3d7a45 3a5f8f 6b4596 '
           'e6e6e6 a8a8a8 6e6e6e 5a3a24 1f7a7a c2407f').split()
COLUMNS = 6


def _swatch(code, current):
    area = Gtk.DrawingArea()
    area.set_size_request(26, 22)

    def draw(w, cr):
        cr.rectangle(0, 0, w.get_allocated_width(), w.get_allocated_height())
        colour = R.rgb(code)
        cr.set_source_rgba(*colour)
        cr.fill()
        if current:
            cr.arc(w.get_allocated_width() / 2, w.get_allocated_height() / 2, 4, 0, 7)
            cr.set_source_rgba(*R.ink(colour))
            cr.fill()

    area.connect('draw', draw)
    button = Gtk.Button(tooltip_text='#' + code)
    button.add(area)
    button.get_style_context().add_class('swatch')
    return button


def menu(canvas, rect, current, choose):
    """Opens the menu at a screen rectangle. choose() gets '#rrggbb', or '' for the default."""
    pop = Gtk.Popover(relative_to=canvas)
    r = Gdk.Rectangle()
    r.x, r.y, r.width, r.height = (round(v) for v in rect)
    pop.set_pointing_to(r)
    grid = Gtk.Grid(row_spacing=4, column_spacing=4, border_width=8)
    pop.swatches = []

    def pick(colour):
        pop.popdown()
        choose(colour)

    for i, code in enumerate(PALETTE):
        b = _swatch(code, current == '#' + code)
        b.connect('clicked', lambda _, code=code: pick('#' + code))
        grid.attach(b, i % COLUMNS, i // COLUMNS, 1, 1)
        pop.swatches.append(b)

    def custom(*_):
        pop.popdown()
        dialog = Gtk.ColorChooserDialog(title='Group colour', transient_for=canvas.get_toplevel(), modal=True,
                                        use_alpha=False, show_editor=True)
        start = Gdk.RGBA()
        start.parse(current or '#3a5f8f')
        dialog.set_rgba(start)
        ok, c = dialog.run() == Gtk.ResponseType.OK, dialog.get_rgba()
        dialog.destroy()
        if ok:
            choose('#%02x%02x%02x' % tuple(round(v * 255) for v in (c.red, c.green, c.blue)))

    for x, (text, action) in enumerate((('Default', lambda *_: pick('')), ('RGB…', custom))):
        b = Gtk.Button(label=text)
        b.connect('clicked', action)
        grid.attach(b, x * COLUMNS // 2, len(PALETTE) // COLUMNS, COLUMNS // 2, 1)
    pop.add(grid)
    grid.show_all()
    pop.popup()
    return pop
