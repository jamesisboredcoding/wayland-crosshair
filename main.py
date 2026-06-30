import ctypes

# gtk4-layer-shell must be loaded before libwayland-client, otherwise the layer
# surface fails to initialize ("may have been linked after libwayland"). In a
# Python process we can't control link order, so preload the library into the
# global symbol scope before GTK pulls in libwayland. This replaces the need for
# an external LD_PRELOAD. See https://github.com/wmww/gtk4-layer-shell/blob/main/linking.md
for _soname in ('libgtk4-layer-shell.so.0', 'libgtk4-layer-shell.so'):
    try:
        ctypes.CDLL(_soname, mode=ctypes.RTLD_GLOBAL)
        break
    except OSError:
        continue

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
gi.require_version('GdkPixbuf', '2.0')
gi.require_version('Gtk4LayerShell', '1.0')
from gi.repository import Gtk, Gdk, GdkPixbuf, Gio, GLib, Gtk4LayerShell as LayerShell  # noqa: E402

try:
    import cairo
except ImportError:  # pragma: no cover - pycairo ships with PyGObject normally
    cairo = None


OVERLAY_CSS = b"""
window.crosshair-overlay,
window.crosshair-overlay > * {
    background-color: transparent;
    background-image: none;
    box-shadow: none;
}
"""


class CrosshairApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id='dev.local.WaylandCrosshair',
                         flags=Gio.ApplicationFlags.FLAGS_NONE)

        # State
        self.mode = 'shape'                 # 'shape' or 'image'
        self.image_path = None
        self.pixbuf = None                  # original loaded image
        self.color = Gdk.RGBA()
        self.color.parse('#ff2d55')
        self.size = 36
        self.thickness = 2
        self.gap = 8
        self.opacity = 1.0                  # crosshair / image opacity (per-pixel)

        self.overlay = None
        self.area = None
        self.monitors = []

        self._css = Gtk.CssProvider()
        self._css.load_from_data(OVERLAY_CSS)

    # ------------------------------------------------------------------ setup
    def do_activate(self):
        self._load_monitors()
        self._build_controls()
        self.control_window.present()

    def _load_monitors(self):
        self.monitors = []
        display = Gdk.Display.get_default()
        model = display.get_monitors()
        for i in range(model.get_n_items()):
            self.monitors.append(model.get_item(i))

    def _monitor_label(self, mon):
        conn = mon.get_connector() or ''
        desc = mon.get_description() or mon.get_model() or 'Monitor'
        geo = mon.get_geometry()
        return f'{conn} {desc} ({geo.width}x{geo.height})'.strip()

    # --------------------------------------------------------------- controls
    def _build_controls(self):
        self.control_window = Gtk.ApplicationWindow(application=self)
        self.control_window.set_title('Crosshair Toggle')
        self.control_window.set_resizable(False)

        grid = Gtk.Grid(row_spacing=8, column_spacing=10,
                        margin_top=14, margin_bottom=14,
                        margin_start=14, margin_end=14)
        self.control_window.set_child(grid)
        row = 0

        # Mode
        grid.attach(Gtk.Label(label='Mode', xalign=0), 0, row, 1, 1)
        self.mode_dd = Gtk.DropDown.new_from_strings(['Shape', 'Image'])
        self.mode_dd.set_selected(0)
        self.mode_dd.connect('notify::selected', self._on_mode)
        self.mode_dd.set_hexpand(True)
        grid.attach(self.mode_dd, 1, row, 2, 1)
        row += 1

        # Monitor
        grid.attach(Gtk.Label(label='Monitor', xalign=0), 0, row, 1, 1)
        labels = [self._monitor_label(m) for m in self.monitors] or ['Default']
        self.mon_dd = Gtk.DropDown.new_from_strings(labels)
        self.mon_dd.set_selected(0)
        self.mon_dd.connect('notify::selected', lambda *_: self._reposition())
        self.mon_dd.set_hexpand(True)
        grid.attach(self.mon_dd, 1, row, 2, 1)
        row += 1

        # Buttons
        choose = Gtk.Button(label='Choose image')
        choose.connect('clicked', self._choose_image)
        grid.attach(choose, 0, row, 1, 1)

        color_btn = Gtk.ColorDialogButton.new(Gtk.ColorDialog.new())
        color_btn.set_rgba(self.color)
        color_btn.connect('notify::rgba', self._on_color)
        grid.attach(color_btn, 1, row, 1, 1)

        self.toggle_btn = Gtk.Button(label='Toggle overlay')
        self.toggle_btn.connect('clicked', lambda *_: self.toggle_overlay())
        grid.attach(self.toggle_btn, 2, row, 1, 1)
        row += 1

        # Sliders
        self.size_scale = self._add_scale(grid, row, 'Size', 8, 120, 1, self.size,
                                          self._on_size); row += 1
        self.thick_scale = self._add_scale(grid, row, 'Thickness', 1, 12, 1, self.thickness,
                                           self._on_thick); row += 1
        self.gap_scale = self._add_scale(grid, row, 'Gap', 0, 40, 1, self.gap,
                                         self._on_gap); row += 1
        self.opacity_scale = self._add_scale(grid, row, 'Opacity', 0.05, 1.0, 0.05,
                                             self.opacity, self._on_opacity); row += 1

        self.status = Gtk.Label(label='Overlay off', xalign=0, wrap=True)
        grid.attach(self.status, 0, row, 3, 1)

    def _add_scale(self, grid, row, label, lo, hi, step, value, cb):
        grid.attach(Gtk.Label(label=label, xalign=0), 0, row, 1, 1)
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, step)
        scale.set_value(value)
        scale.set_hexpand(True)
        scale.set_draw_value(True)
        scale.set_size_request(220, -1)
        scale.connect('value-changed', cb)
        grid.attach(scale, 1, row, 2, 1)
        return scale

    # --------------------------------------------------------------- handlers
    def _on_mode(self, dd, _):
        self.mode = 'image' if dd.get_selected() == 1 else 'shape'
        self._refresh()

    def _on_color(self, btn, _):
        self.color = btn.get_rgba()
        self._refresh()

    def _on_size(self, s):
        self.size = int(s.get_value())
        self._resize_and_refresh()

    def _on_thick(self, s):
        self.thickness = int(s.get_value())
        self._refresh()

    def _on_gap(self, s):
        self.gap = int(s.get_value())
        self._resize_and_refresh()

    def _on_opacity(self, s):
        self.opacity = float(s.get_value())
        self._refresh()

    def _choose_image(self, _btn):
        dialog = Gtk.FileDialog.new()
        dialog.set_title('Choose crosshair image')
        filt = Gtk.FileFilter()
        filt.set_name('Images')
        for pat in ('*.png', '*.jpg', '*.jpeg', '*.gif', '*.webp', '*.bmp', '*.svg'):
            filt.add_pattern(pat)
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(filt)
        dialog.set_filters(filters)
        dialog.open(self.control_window, None, self._on_image_chosen)

    def _on_image_chosen(self, dialog, result):
        try:
            gfile = dialog.open_finish(result)
        except GLib.Error:
            return
        if gfile:
            self.image_path = gfile.get_path()
            self.pixbuf = None  # force reload at draw time
            self.mode = 'image'
            self.mode_dd.set_selected(1)
            self._resize_and_refresh()

    # ---------------------------------------------------------------- overlay
    def toggle_overlay(self):
        if self.overlay is not None:
            self.overlay.destroy()
            self.overlay = None
            self.area = None
            self.status.set_text('Overlay off')
        else:
            self._create_overlay()

    def _create_overlay(self):
        win = Gtk.Window(application=self)
        win.set_decorated(False)
        win.add_css_class('crosshair-overlay')
        Gtk.StyleContext.add_provider_for_display(
            win.get_display(), self._css,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        # Layer-shell: a transparent surface covering the whole monitor, floating
        # above everything, with no input. Anchoring to all four edges makes the
        # surface fill the monitor and gives it a fixed geometry, so the crosshair
        # (drawn at the center) stays centered regardless of its size.
        LayerShell.init_for_window(win)
        LayerShell.set_layer(win, LayerShell.Layer.OVERLAY)
        LayerShell.set_namespace(win, 'wayland-crosshair')
        LayerShell.set_keyboard_mode(win, LayerShell.KeyboardMode.NONE)
        for edge in (LayerShell.Edge.TOP, LayerShell.Edge.BOTTOM,
                     LayerShell.Edge.LEFT, LayerShell.Edge.RIGHT):
            LayerShell.set_anchor(win, edge, True)
        LayerShell.set_exclusive_zone(win, -1)  # ignore panels' exclusive zones
        self._apply_monitor(win)

        area = Gtk.DrawingArea()
        area.set_hexpand(True)
        area.set_vexpand(True)
        area.set_draw_func(self._draw, None)
        win.set_child(area)

        win.connect('map', self._make_click_through)

        self.overlay = win
        self.area = area
        win.present()
        self.status.set_text('Overlay on — background is fully transparent.')

    def _apply_monitor(self, win):
        idx = self.mon_dd.get_selected() if hasattr(self, 'mon_dd') else 0
        if 0 <= idx < len(self.monitors):
            LayerShell.set_monitor(win, self.monitors[idx])

    def _make_click_through(self, win):
        """Empty input region => pointer clicks pass through the overlay."""
        if cairo is None:
            return
        surface = win.get_surface()
        if surface is not None:
            surface.set_input_region(cairo.Region())

    def _get_pixbuf(self):
        if self.pixbuf is None and self.image_path:
            try:
                self.pixbuf = GdkPixbuf.Pixbuf.new_from_file(self.image_path)
            except GLib.Error:
                self.pixbuf = None
                self.status.set_text(f'Could not load image: {self.image_path}')
        return self.pixbuf

    def _resize_and_refresh(self):
        # The overlay is full-monitor and fixed; only the drawing changes.
        self._refresh()

    def _reposition(self):
        if self.overlay is not None:
            self._apply_monitor(self.overlay)
        self._refresh()

    def _refresh(self):
        if self.area is not None:
            self.area.queue_draw()

    # ---------------------------------------------------------------- drawing
    def _draw(self, area, cr, width, height, _data):
        # Fully transparent background (per-pixel); never paint a box.
        cr.set_operator(cairo.OPERATOR_CLEAR)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)

        cx, cy = width / 2.0, height / 2.0

        if self.mode == 'image' and self.image_path:
            pb = self._get_pixbuf()
            if pb is not None:
                x = cx - pb.get_width() / 2.0
                y = cy - pb.get_height() / 2.0
                Gdk.cairo_set_source_pixbuf(cr, pb, x, y)
                cr.paint_with_alpha(self.opacity)
                return
            # fall through to shape if the image failed to load

        self._draw_shape(cr, cx, cy)

    def _draw_shape(self, cr, cx, cy):
        c = self.color
        cr.set_source_rgba(c.red, c.green, c.blue, self.opacity)
        cr.set_line_width(self.thickness)
        cr.set_line_cap(cairo.LINE_CAP_BUTT)

        size, gap = self.size, self.gap

        def line(x1, y1, x2, y2):
            cr.move_to(x1, y1)
            cr.line_to(x2, y2)
            cr.stroke()

        line(cx - gap - size, cy, cx - gap, cy)        # left
        line(cx + gap, cy, cx + gap + size, cy)        # right
        line(cx, cy - gap - size, cx, cy - gap)        # up
        line(cx, cy + gap, cx, cy + gap + size)        # down

        # center dot
        cr.arc(cx, cy, max(1.0, self.thickness / 2.0), 0, 2 * 3.141592653589793)
        cr.fill()


def main():
    app = CrosshairApp()
    return app.run(None)


if __name__ == '__main__':
    raise SystemExit(main())
