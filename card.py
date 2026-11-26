"""Share cards (the picture shown when a Lookout link is pasted into Teams, Slack or Messages). 1200 x 630 PNG.

    python card.py site out.png                 the site card: a page of headlines, one marked
    python card.py post out.png "Title" [meta]  a write-up card: the title beside a spyglass

The web app serves them at /card.png and /post/<slug>/card.png. Drawn with Pillow in the site's own colours. Fonts: Liberation Serif (same shapes as Times), in fonts/.
"""
import io
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.environ.get("LOOKOUT_FONTS", os.path.join(HERE, "fonts"))
W, H, S = 1200, 630, 2  # drawn at twice the size, then shrunk, for smooth edges

PAPER, PANEL, LINE, INK, MUTED = "#fbf6ea", "#f3ebd8", "#e2d7bd", "#23202b", "#655e6b"
BLUE, BLUE_DEEP, MARKER, BERRY, WHITE = "#2b3fd6", "#1d2ba3", "#f7c948", "#c2255c", "#fffdf7"


def font(size, bold=False):
    name = "LiberationSerif-Bold.ttf" if bold else "LiberationSerif-Regular.ttf"
    return ImageFont.truetype(os.path.join(FONT_DIR, name), size * S)


def canvas():
    im = Image.new("RGB", (W * S, H * S), PAPER)
    return im, ImageDraw.Draw(im)


def finish(im):
    out = io.BytesIO()
    im.resize((W, H), Image.LANCZOS).save(out, "PNG", optimize=True)
    return out.getvalue()


def box(d, x0, y0, x1, y1, fill, r=0, outline=None, width=0):
    d.rounded_rectangle([x0 * S, y0 * S, x1 * S, y1 * S], radius=r * S, fill=fill, outline=outline, width=width * S)


def wordmark(d, x, y, size):
    """'Lookout' with the yellow marker stripe behind the lower part of the letters, as on the site."""
    f = font(size, bold=True)
    l, t, r, b = d.textbbox((x * S, y * S), "Lookout", font=f)
    h = b - t
    d.rectangle([l - 6 * S, t + h * 0.56, r + 6 * S, b + h * 0.10], fill=MARKER)
    d.text((x * S, y * S), "Lookout", font=f, fill=INK)
    return r / S


def wrap(d, text, f, width):
    lines, cur = [], ""
    for word in text.split():
        trial = (cur + " " + word).strip()
        if d.textlength(trial, font=f) <= width * S or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def site_card():
    im, d = canvas()
    # Left: the name and what it is.
    wordmark(d, 70, 150, 132)
    f = font(36)
    for i, line in enumerate(["Security news, read and ranked.", "The threats worth a closer look,", "in plain language."]):
        d.text((74 * S, (330 + i * 48) * S), line, font=f, fill=INK if i == 0 else MUTED)

    # Right: a page of headlines. One is marked.
    px0, py0, px1, py1 = 690, 70, 1130, 560
    box(d, px0 + 10, py0 + 12, px1 + 10, py1 + 12, LINE, r=14)  # soft shadow
    box(d, px0, py0, px1, py1, WHITE, r=14, outline=INK, width=2)
    widths = [300, 250, 320, 210, 290, 330, 240, 280]
    scores = ["3", "5", "2", "9", "4", "6", "3", "5"]
    marked = 3
    fs = font(22, bold=True)
    for i, wdt in enumerate(widths):
        y = py0 + 50 + i * 54
        cx, cy = px0 + 44, y + 9
        hot = i == marked
        d.ellipse([(cx - 17) * S, (cy - 17) * S, (cx + 17) * S, (cy + 17) * S],
                  fill=BLUE if hot else WHITE, outline=BLUE if hot else LINE, width=2 * S)
        tw = d.textlength(scores[i], font=fs)
        d.text((cx * S - tw / 2, (cy - 13) * S), scores[i], font=fs, fill=WHITE if hot else "#b9ad92")
        x = px0 + 80
        if hot:
            d.polygon([((x - 12) * S, (y - 12) * S), ((x + wdt + 16) * S, (y - 16) * S),
                       ((x + wdt + 10) * S, (y + 30) * S), ((x - 16) * S, (y + 32) * S)], fill=MARKER)
            box(d, x, y, x + wdt, y + 18, INK, r=9)
        else:
            box(d, x, y, x + wdt, y + 18, LINE, r=9)

    d.line([70 * S, 520 * S, 610 * S, 520 * S], fill=INK, width=2 * S)
    d.text((74 * S, 536 * S), "lookout.instockornot.club", font=font(26), fill=MUTED)
    return finish(im)


def post_card(title, meta=""):
    im, d = canvas()
    # Right: the spyglass, running off the edge. Inside it, a horizon with one dot on it.
    cx, cy, r = 1010, 330, 290
    lens = Image.new("RGB", im.size, WHITE)
    ld = ImageDraw.Draw(lens)
    hy = cy + 40
    ld.rectangle([0, hy * S, W * S, H * S], fill=PANEL)                       # the sea
    for k in range(1, 5):                                                     # a few quiet wave lines
        ld.line([(cx - r) * S, (hy + k * 46) * S, W * S, (hy + k * 46) * S], fill=LINE, width=2 * S)
    ld.line([(cx - r) * S, hy * S, W * S, hy * S], fill=INK, width=3 * S)     # the horizon
    dx, dr = cx + 70, 15
    ld.ellipse([(dx - dr) * S, (hy - dr) * S, (dx + dr) * S, (hy + dr) * S], fill=BERRY)
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).ellipse([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], fill=255)
    im.paste(lens, (0, 0), mask)
    d.ellipse([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], outline=BLUE, width=22 * S)
    d.ellipse([(cx - r - 9) * S, (cy - r - 9) * S, (cx + r + 9) * S, (cy + r + 9) * S], outline=BLUE_DEEP, width=5 * S)

    # Left: the name, the title, a line of small print.
    wordmark(d, 70, 62, 54)
    width = 600
    for size in (72, 64, 56, 50, 44, 38):
        f = font(size, bold=True)
        lines = wrap(d, title, f, width)
        if len(lines) <= 5 and len(lines) * size * 1.14 <= 330:
            break
    if len(lines) > 6:
        lines = lines[:6]
        lines[-1] = lines[-1].rstrip(",.:;") + "…"
    step = size * 1.14
    y = 180 + (330 - len(lines) * step) / 2
    for i, line in enumerate(lines):
        d.text((70 * S, (y + i * step) * S), line, font=f, fill=INK)
    d.line([70 * S, 540 * S, 640 * S, 540 * S], fill=INK, width=2 * S)
    if meta:
        d.text((74 * S, 554 * S), meta, font=font(26), fill=MUTED)
    return finish(im)


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == "site":
        png = site_card()
    elif len(a) >= 3 and a[0] == "post":
        png = post_card(a[2], a[3] if len(a) > 3 else "")
    else:
        sys.exit(__doc__)
    with open(a[1], "wb") as fh:
        fh.write(png)
