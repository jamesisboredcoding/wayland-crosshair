# wayland-crosshair

A configurable always-on-top crosshair overlay for Wayland.

It draws a crosshair (shape or image) in the center of a chosen monitor on a
fully transparent, click-through overlay. Because the overlay is a real
per-pixel-transparent **GTK4 + wlr-layer-shell** surface, the background is
always invisible and the crosshair has its own independent opacity — unlike
Tkinter, which on Linux can only set whole-window alpha.

## Requirements

A Wayland compositor that supports `wlr-layer-shell` (sway, Hyprland, KDE/KWin,
wlroots-based compositors, ...) and these **system** packages:

### Fedora
```bash
sudo dnf install python3-gobject gtk4 gtk4-layer-shell
```

### Arch
```bash
sudo pacman -S python-gobject gtk4 gtk4-layer-shell
```

### Debian / Ubuntu
```bash
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-gtk4-layer-shell-1.0
```

These provide PyGObject, GTK4 and the `Gtk4LayerShell` GObject-introspection
typelib that this app imports. They are intentionally **not** pip/uv
dependencies because GObject bindings must match the system GTK.

## Run

```bash
python3 main.py
```

A small control window opens:

- **Mode** — Shape or Image.
- **Monitor** — which monitor the overlay is centered on.
- **Choose image** — pick a PNG/JPG/WEBP/SVG/... to use as the crosshair
  (transparency in the image is preserved).
- **Color** — crosshair color (shape mode).
- **Toggle overlay** — show / hide the overlay.
- **Size / Thickness / Gap** — shape geometry.
- **Opacity** — crosshair/image opacity (independent of the background, which is
  always fully transparent).
