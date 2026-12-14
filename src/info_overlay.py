"""The Info Overlay (View > Show Info Overlay, ?), as Whorld's: what the Perform
Bar says, on a translucent plate over the picture's bottom-left corner, sized to
the picture so it reads from a distance on a projector. On the window's picture
and the output window (validate.PictureOverlay), never in Syphon, Spout or NDI,
which send the frame itself. Off at launch, and turned off on entering full
screen, so it never shows full screen by accident (turned on there, it stays).

Here: the plate, drawn with Pillow. EditorPanel._info_lines writes the lines.
"""

import sys

from PIL import Image, ImageChops, ImageDraw, ImageFont

import theme as T

# Monospaced, so the numbers don't jiggle as they change. The first found.
_FONTS = {"darwin": ("/System/Library/Fonts/SFNSMono.ttf", "/System/Library/Fonts/Menlo.ttc"),
          "win32": ("C:\\Windows\\Fonts\\CascadiaMono.ttf", "C:\\Windows\\Fonts\\consola.ttf")}
_LINUX_FONTS = ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",)
_cache = {}

PLATE_ALPHA = 140           # the plate: black at 55%, as Whorld's
TEXT = (255, 255, 255)      # the first line (the readout), larger
DIM_TEXT = (209, 209, 209)  # the others: white at 82%


def text_size(picture_height):
    """The text's size for a picture this many points high: 1/55 of it, 11 to 30."""
    return min(max(picture_height / 55, 11), 30)


def _font(px, bold):
    key = (px, bold)
    if key in _cache:
        return _cache[key]
    font = None
    for path in _FONTS.get(sys.platform, _LINUX_FONTS):
        try:
            font = ImageFont.truetype(path, px)
        except OSError:
            continue
        try:
            font.set_variation_by_axes([700 if bold else 500])     # a variable font's weight
        except Exception:
            pass
        break
    if font is None:
        font = ImageFont.load_default(px)
    _cache[key] = font
    return font


def _fit(draw, text, font, width):
    """text, shortened with … to fit width pixels."""
    if draw.textlength(text, font=font) <= width:
        return text
    while text and draw.textlength(text + "…", font=font) > width:
        text = text[:-1]
    return text + "…"


def plate(lines, size, max_width, scale=1.0):
    """The plate for lines [(text, warn)], text `size` points, `scale` pixels a
    point, at most max_width pixels wide. Returns (rgb, alpha, pad): premultiplied
    (the colour is already on black), top row first, and the gap to leave from the
    picture's edges, in pixels. None for no lines."""
    if not lines:
        return None
    px = size * scale
    fonts = [_font(round(px * 1.25), True)] + [_font(round(px), False)] * (len(lines) - 1)
    pad, gap = round(px * 0.7), round(px * 0.25)
    measure = ImageDraw.Draw(Image.new("L", (1, 1)))
    room = max(int(max_width - pad * 4), 1)
    texts = [_fit(measure, t, f, room) for (t, _w), f in zip(lines, fonts)]
    heights = [f.getbbox("Ag")[3] for f in fonts]
    w = int(max(measure.textlength(t, font=f) for t, f in zip(texts, fonts))) + pad * 2
    h = sum(heights) + gap * (len(lines) - 1) + pad * 2
    rgb = Image.new("RGB", (w, h), (0, 0, 0))
    alpha = Image.new("L", (w, h), 0)
    ImageDraw.Draw(alpha).rounded_rectangle((0, 0, w - 1, h - 1), radius=round(px * 0.5), fill=PLATE_ALPHA)
    dr, da = ImageDraw.Draw(rgb), ImageDraw.Draw(alpha)
    y = pad
    for i, ((_t, warn), text, f, lh) in enumerate(zip(lines, texts, fonts, heights)):
        colour = T.AMBER if warn else (TEXT if i == 0 else DIM_TEXT)
        dr.text((pad, y), text, font=f, fill=colour)
        da.text((pad, y), text, font=f, fill=255)
        y += lh + gap
    return rgb, alpha, pad


def over(image, made, x, y):
    """Draw a plate (rgb, alpha, pad) onto an RGB image at (x, y), top left."""
    rgb, alpha, _pad = made
    box = (x, y, x + rgb.width, y + rgb.height)
    below = image.crop(box)
    keep = ImageChops.invert(alpha).convert("RGB")
    image.paste(ImageChops.add(ImageChops.multiply(below, keep), rgb), box)


def rgba_bottom_up(made):
    """A plate as premultiplied RGBA bytes, bottom row first (an OpenGL texture)."""
    rgb, alpha, _pad = made
    return Image.merge("RGBA", (*rgb.split(), alpha)).transpose(Image.FLIP_TOP_BOTTOM).tobytes()
