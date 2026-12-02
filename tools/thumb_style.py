# -*- coding: utf-8 -*-
"""Thumbnail style (reference: YouTube channel 지식인사이드).
- full-bleed real photo, dark vignette, bottom dark gradient
- bottom 2 lines of huge heavy text with thick black stroke: line1 white, line2 red/yellow
- small yellow quote at top, white tag top-left, red "!!" top-right
- red arrow + red circle callouts, round magnifier inset of a real close-up
"""
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

_LOCAL_FONTS = Path(r"C:\Users\123123\AgentWork\logicnam_insta\fonts")
FONTS = _LOCAL_FONTS if _LOCAL_FONTS.exists() else (Path(__file__).resolve().parent.parent / "webapp" / "fonts")
F_BLACK = str(FONTS / "Pretendard-Black.otf")
F_XB = str(FONTS / "Pretendard-ExtraBold.otf")

WHITE = (255, 255, 255)
RED = (255, 38, 38)
YELLOW = (255, 222, 40)
BLACK = (0, 0, 0)
W, H = 1280, 720


def font(path, size):
    return ImageFont.truetype(path, size)


def cover(img, w, h, fx=0.5, fy=0.5):
    iw, ih = img.size
    tr = w / h
    if iw / ih > tr:
        nw = int(ih * tr)
        x = int((iw - nw) * fx)
        img = img.crop((x, 0, x + nw, ih))
    else:
        nh = int(iw / tr)
        y = int((ih - nh) * fy)
        img = img.crop((0, y, iw, y + nh))
    return img.resize((w, h), Image.LANCZOS).convert("RGB")


def grade(img, contrast=1.12, sat=1.05, dark=0.92):
    a = np.asarray(img, np.float32) / 255.0
    a = (a - 0.5) * contrast + 0.5
    g = a.mean(axis=2, keepdims=True)
    a = g + (a - g) * sat
    a = np.clip(a * dark, 0, 1)
    return Image.fromarray((a * 255).astype(np.uint8))


def vignette_and_bottom(img, strength=0.55, bottom_from=0.45):
    w, h = img.size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
    v = 1 - strength * np.clip(r - 0.55, 0, 1) ** 1.3
    b = np.clip((yy / h - bottom_from) / (1 - bottom_from), 0, 1)
    v = v * (1 - 0.82 * b ** 1.2)
    a = np.asarray(img, np.float32) * v[..., None]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def big_line(canvas, center_xy, text, size, fill, stroke=12, max_w=1220):
    f = font(F_BLACK, size)
    d = ImageDraw.Draw(canvas)
    while d.textlength(text, font=f) + 2 * stroke > max_w and size > 40:
        size -= 4
        f = font(F_BLACK, size)
    # drop shadow
    sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((center_xy[0] + 5, center_xy[1] + 7), text, font=f, fill=(0, 0, 0, 200),
                            stroke_width=stroke, stroke_fill=(0, 0, 0, 200), anchor="mm")
    canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)))
    d = ImageDraw.Draw(canvas)
    d.text(center_xy, text, font=f, fill=fill, stroke_width=stroke, stroke_fill=BLACK, anchor="mm")
    return size


def mixed_line(canvas, center_xy, parts, size, stroke=12):
    """parts: [(text, color), ...] drawn on one line, centred."""
    f = font(F_BLACK, size)
    d = ImageDraw.Draw(canvas)
    total = sum(d.textlength(t, font=f) for t, _ in parts)
    x = center_xy[0] - total / 2
    for t, c in parts:
        sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).text((x + 5, center_xy[1] + 7), t, font=f, fill=(0, 0, 0, 200), stroke_width=stroke,
                                stroke_fill=(0, 0, 0, 200), anchor="lm")
        canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)))
        ImageDraw.Draw(canvas).text((x, center_xy[1]), t, font=f, fill=c, stroke_width=stroke, stroke_fill=BLACK, anchor="lm")
        x += ImageDraw.Draw(canvas).textlength(t, font=f)


def quote(canvas, xy, text, size=40):
    f = font(F_XB, size)
    d = ImageDraw.Draw(canvas)
    d.text(xy, "\u201c" + text + "\u201d", font=f, fill=YELLOW, stroke_width=5, stroke_fill=BLACK, anchor="la")


def tag(canvas, xy, text, size=30):
    f = font(F_XB, size)
    d = ImageDraw.Draw(canvas)
    d.text(xy, text, font=f, fill=WHITE, stroke_width=4, stroke_fill=BLACK, anchor="la")


def bang(canvas, xy, size=64):
    f = font(F_BLACK, size)
    ImageDraw.Draw(canvas).text(xy, "!!", font=f, fill=RED, stroke_width=5, stroke_fill=WHITE, anchor="ra")


def red_circle(canvas, box, width=8):
    ImageDraw.Draw(canvas).ellipse(box, outline=RED, width=width)


def arrow(canvas, p0, p1, width=16, head=46, color=RED):
    d = ImageDraw.Draw(canvas)
    ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    base = (p1[0] - head * 0.8 * math.cos(ang), p1[1] - head * 0.8 * math.sin(ang))
    # white outline then red
    for wd, col in ((width + 8, WHITE), (width, color)):
        d.line([p0, base], fill=col, width=wd)
    left = (p1[0] - head * math.cos(ang - 0.5), p1[1] - head * math.sin(ang - 0.5))
    right = (p1[0] - head * math.cos(ang + 0.5), p1[1] - head * math.sin(ang + 0.5))
    d.polygon([p1, left, right], fill=color, outline=WHITE)


def magnifier(canvas, photo, center, r, ring=WHITE, ring_w=10):
    ph = cover(photo, 2 * r, 2 * r)
    mask = Image.new("L", (2 * r, 2 * r), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, 2 * r - 1, 2 * r - 1), fill=255)
    sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse((center[0] - r + 8, center[1] - r + 12, center[0] + r + 8, center[1] + r + 12), fill=(0, 0, 0, 170))
    canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(10)))
    canvas.paste(ph, (center[0] - r, center[1] - r), mask)
    ImageDraw.Draw(canvas).ellipse((center[0] - r, center[1] - r, center[0] + r, center[1] + r), outline=ring, width=ring_w)
