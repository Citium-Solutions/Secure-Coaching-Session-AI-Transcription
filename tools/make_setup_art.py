"""Draws Setup's bitmaps: the tall Welcome/Finish picture and the small header picture.

NSIS resizes a picture that doesn't fit its space by dropping or doubling pixels, with no
smoothing, which makes small text and the logo ragged. So each picture is drawn five times, at
the exact size of its space on a 100%, 125%, 150%, 175% and 200% display, and Setup picks the one
that matches the screen (PickArt in setup.nsi).

The sizes in SIZES are not the 164x314 and 150x57 of the NSIS manual. Those are for its standard
font. NSIS measures its pages in units of the font, and Setup uses Segoe UI 9 (SetFont in
setup.nsi), so the spaces are larger and their shape changes a little with the display scale.
The Welcome picture's space is 109 x 193 units and the header's 100 x 35; a unit is the font's
average letter width / 4 by its height / 8. Work the sizes out again if SetFont changes.

Needs cairo. On Linux, install python3-cairocffi and python3-cairosvg. On Windows, MSYS2 supplies
the library (pacman -S mingw-w64-x86_64-cairo mingw-w64-x86_64-librsvg) and pip the Python parts
(cairocffi, cairosvg).
"""
import io
import math
import os
import sys
from pathlib import Path

if sys.platform == "win32" and Path(r"C:\msys64\mingw64\bin\libcairo-2.dll").exists():
    os.environ["PATH"] = r"C:\msys64\mingw64\bin;" + os.environ.get("PATH", "")   # cairocffi finds the DLL by name

import cairocffi as cairo  # noqa: E402
from PIL import Image  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
ICON = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "app" / "pct" / "resources" / "app.png"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else REPO / "installer" / "setup"     # welcome-*.bmp and header-*.bmp
LOGO = Path(sys.argv[3]) if len(sys.argv) > 3 else OUT / "citium-logo-white.svg"   # the Citium logo in white
OUT.mkdir(parents=True, exist_ok=True)

# Display scale in percent: the Welcome picture's size and the header picture's size, in pixels.
SIZES = {
    100: ((191, 362), (175, 66)),
    125: ((218, 483), (200, 88)),
    150: ((273, 603), (250, 109)),
    175: ((327, 724), (300, 131)),
    200: ((354, 772), (325, 140)),
}
ACCENT = (0x22 / 255, 0x64 / 255, 0x5F / 255)
DEEP = (0x14 / 255, 0x41 / 255, 0x3D / 255)
# Liberation Sans is the free twin of Arial: the same shapes and widths.
FONT = "Arial" if sys.platform == "win32" else "Liberation Sans"


def icon_surface(size: int) -> cairo.ImageSurface:
    im = Image.open(ICON).convert("RGBA").resize((size, size), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    buf.seek(0)
    return cairo.ImageSurface.create_from_png(buf)


def logo_surface(height: int) -> cairo.ImageSurface:
    import cairosvg
    png = cairosvg.svg2png(url=str(LOGO), output_height=height)
    return cairo.ImageSurface.create_from_png(io.BytesIO(png))


def to_bmp(surface: cairo.ImageSurface, path: Path) -> None:
    buf = io.BytesIO()
    surface.write_to_png(buf)
    buf.seek(0)
    Image.open(buf).convert("RGB").save(path, "BMP")


def welcome(w: int, h: int, path: Path) -> None:
    """The design is 164 x 314. k scales everything drawn, evenly, so that nothing is stretched, and v
    spreads the parts down the height, which is taller than the design."""
    k = min(w / 164, h / 314)
    v = h / 314
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    c = cairo.Context(s)
    g = cairo.LinearGradient(0, 0, 0, h)
    g.add_color_stop_rgb(0, *ACCENT)
    g.add_color_stop_rgb(1, *DEEP)
    c.set_source(g)
    c.paint()

    # A quiet sound wave across the lower part: what the app listens to.
    base = 209 * v
    n = 23
    gap = (w - 24 * k) / n
    for i in range(n):
        x = 12 * k + i * gap + gap / 2
        amp = (3 + 13 * abs(math.sin(i * 0.55)) * (0.45 + 0.55 * abs(math.cos(i * 0.21)))) * k
        c.set_source_rgba(1, 1, 1, 0.13)
        c.set_line_width(gap * 0.42)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.move_to(x, base - amp)
        c.line_to(x, base + amp)
        c.stroke()

    # The app's icon on a soft white disc.
    cx, cy, r = w / 2, 75 * v, 41 * k
    c.set_source_rgba(1, 1, 1, 0.12)
    c.arc(cx, cy, r, 0, 2 * math.pi)
    c.fill()
    size = round(60 * k)
    ic = icon_surface(size)
    c.set_source_surface(ic, round(cx - size / 2), round(cy - size / 2))
    c.paint()

    c.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(15 * k)
    c.set_source_rgb(1, 1, 1)
    y = 142 * v
    for line in ("Secure", "Coaching Session", "AI Transcription"):
        ext = c.text_extents(line)[4]
        c.move_to((w - ext) / 2, y)
        c.show_text(line)
        y += 19 * k

    # The credit: the author's name, then the Citium Solutions logo in white, straight on the green.
    c.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    c.set_font_size(9.5 * k)
    c.set_source_rgba(1, 1, 1, 0.9)
    by = "Created by Panos Malakoudis"
    ext = c.text_extents(by)[4]
    c.move_to((w - ext) / 2, 243 * v)
    c.show_text(by)
    logo = logo_surface(round(46 * k))
    c.set_source_surface(logo, round((w - logo.get_width()) / 2), round(243 * v + 9 * k))
    c.paint()
    to_bmp(s, path)


def header(w: int, h: int, path: Path) -> None:
    k = min(w / 150, h / 57)
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    c = cairo.Context(s)
    c.set_source_rgb(1, 1, 1)
    c.paint()
    size = round(42 * k)
    ic = icon_surface(size)
    c.set_source_surface(ic, w - size - round(9 * k), round((h - size) / 2))
    c.paint()
    to_bmp(s, path)


for pct, (tall, small) in SIZES.items():
    welcome(*tall, OUT / f"welcome-{pct}.bmp")
    header(*small, OUT / f"header-{pct}.bmp")
print("wrote", ", ".join(f"welcome-{p}.bmp and header-{p}.bmp" for p in SIZES), "in", OUT)
