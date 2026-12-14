"""Draws Setup's bitmaps: the tall Welcome/Finish picture and the small header picture.

Both are drawn at twice the size NSIS expects (164x314 and 150x57), because Windows scales
Setup's pages with the display, and a larger picture stays sharp at 150% and 200%.
"""
import io
import math
import sys
from pathlib import Path

import cairocffi as cairo
from PIL import Image

REPO = Path(__file__).resolve().parents[1]
ICON = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "app" / "pct" / "resources" / "app.png"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else REPO / "installer" / "setup"     # welcome.bmp and header.bmp
LOGO = Path(sys.argv[3]) if len(sys.argv) > 3 else OUT / "citium-logo-white.svg"   # the Citium logo in white
OUT.mkdir(parents=True, exist_ok=True)

ACCENT = (0x22 / 255, 0x64 / 255, 0x5F / 255)
DEEP = (0x14 / 255, 0x41 / 255, 0x3D / 255)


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


def welcome() -> None:
    w, h = 328, 628
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    c = cairo.Context(s)
    g = cairo.LinearGradient(0, 0, 0, h)
    g.add_color_stop_rgb(0, *ACCENT)
    g.add_color_stop_rgb(1, *DEEP)
    c.set_source(g)
    c.paint()

    # A quiet sound wave across the lower part: what the app listens to.
    import math
    base = 418
    n = 23
    gap = (w - 48) / n
    for i in range(n):
        x = 24 + i * gap + gap / 2
        amp = 6 + 26 * abs(math.sin(i * 0.55)) * (0.45 + 0.55 * abs(math.cos(i * 0.21)))
        c.set_source_rgba(1, 1, 1, 0.13)
        c.set_line_width(gap * 0.42)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.move_to(x, base - amp)
        c.line_to(x, base + amp)
        c.stroke()

    # The app's icon on a soft white disc.
    cx, cy, r = w / 2, 150, 82
    c.set_source_rgba(1, 1, 1, 0.12)
    c.arc(cx, cy, r, 0, 2 * math.pi)
    c.fill()
    ic = icon_surface(120)
    c.set_source_surface(ic, cx - 60, cy - 60)
    c.paint()

    c.select_font_face("Liberation Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(30)
    c.set_source_rgb(1, 1, 1)
    y = 284
    for line in ("Secure", "Coaching Session", "AI Transcription"):
        ext = c.text_extents(line)[4]
        c.move_to((w - ext) / 2, y)
        c.show_text(line)
        y += 38

    # The credit: the author's name, then the Citium Solutions logo in white, straight on the green.
    c.select_font_face("Liberation Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    c.set_font_size(17)
    c.set_source_rgba(1, 1, 1, 0.86)
    by = "Created by Panos Malakoudis"
    ext = c.text_extents(by)[4]
    c.move_to((w - ext) / 2, 486)
    c.show_text(by)
    logo_h = 92
    logo = logo_surface(logo_h)
    lw = logo.get_width()
    c.set_source_surface(logo, (w - lw) / 2, 504)
    c.paint()
    to_bmp(s, OUT / "welcome.bmp")


def header() -> None:
    w, h = 300, 114
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    c = cairo.Context(s)
    c.set_source_rgb(1, 1, 1)
    c.paint()
    ic = icon_surface(84)
    c.set_source_surface(ic, w - 84 - 18, (h - 84) / 2)
    c.paint()
    to_bmp(s, OUT / "header.bmp")


welcome()
header()
print("wrote", OUT / "welcome.bmp", OUT / "header.bmp")
