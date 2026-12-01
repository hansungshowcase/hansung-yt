# -*- coding: utf-8 -*-
"""Collage helpers (reference: thedalbee Threads post - paper texture, real-photo stickers, torn paper, hand-drawn marks)."""
import math
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

_FONT_DIRS = (Path(__file__).resolve().parent.parent / "webapp" / "fonts",
              Path.home() / "AgentWork" / "logicnam_insta" / "fonts",
              Path(r"C:\Users\123123\AgentWork\logicnam_insta\fonts"))
FONTS = next((d for d in _FONT_DIRS if (d / "Pretendard-Black.otf").exists()), _FONT_DIRS[-1])
F_BLACK = str(FONTS / "Pretendard-Black.otf")
F_XB = str(FONTS / "Pretendard-ExtraBold.otf")
F_BOLD = str(FONTS / "Pretendard-Bold.otf")
F_PEN = str(FONTS / "NanumPenScript-Regular.ttf")

CREAM = (238, 230, 212)
INK = (24, 22, 20)
RED = (226, 72, 52)
BLUE = (64, 118, 170)
TEAL = (78, 128, 128)
YELLOW = (246, 214, 60)
GREEN_DARK = (62, 84, 52)


def font(path, size):
    return ImageFont.truetype(path, size)


def paper(w, h, base=CREAM, seed=1):
    """Paper texture: base color + fine grain + soft blotches + speckles."""
    rng = np.random.default_rng(seed)
    a = np.ones((h, w, 3), np.float32) * np.array(base, np.float32)
    grain = rng.normal(0, 6.0, (h, w, 1)).astype(np.float32)
    low = rng.normal(0, 1, (h // 40 + 2, w // 40 + 2)).astype(np.float32)
    low = np.array(Image.fromarray(((low - low.min()) / (np.ptp(low) + 1e-6) * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC), np.float32)
    a += grain + (low[..., None] - 128) * 0.06
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    rr = random.Random(seed)
    for _ in range(int(w * h / 9000)):
        x, y = rr.randrange(w), rr.randrange(h)
        c = rr.choice([(120, 110, 95), (90, 85, 80), (160, 150, 130)])
        d.point((x, y), fill=c)
    return im


def torn_shape(w, h, color, seed=2, rough=10):
    """Torn-paper rectangle (RGBA) with jagged edges and fibre texture."""
    rr = random.Random(seed)
    pts = []
    steps = 40
    for i in range(steps):
        pts.append((i * w / steps, rr.uniform(0, rough)))
    for i in range(steps):
        pts.append((w - rr.uniform(0, rough), i * h / steps))
    for i in range(steps):
        pts.append((w - i * w / steps, h - rr.uniform(0, rough)))
    for i in range(steps):
        pts.append((rr.uniform(0, rough), h - i * h / steps))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).polygon(pts, fill=255)
    tex = paper(w, h, base=color, seed=seed)
    out = tex.convert("RGBA")
    out.putalpha(mask)
    return out


def sticker(photo, border=14, outline=RED, outline_w=6, radius=6):
    """Real photo as a sticker: white paper border + coloured cut line + soft shadow. Returns RGBA."""
    p = photo.convert("RGB")
    w, h = p.size
    W, H = w + 2 * (border + outline_w), h + 2 * (border + outline_w)
    card = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle((0, 0, W - 1, H - 1), radius=radius + 6, fill=outline + (255,))
    d.rounded_rectangle((outline_w, outline_w, W - 1 - outline_w, H - 1 - outline_w), radius=radius + 3, fill=(250, 247, 240, 255))
    card.paste(p, (border + outline_w, border + outline_w))
    return card


def with_shadow(rgba, offset=(10, 14), blur=14, alpha=110):
    w, h = rgba.size
    pad = blur * 3
    out = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    sh = Image.new("RGBA", (w, h), (0, 0, 0, alpha))
    sh.putalpha(rgba.split()[3].point(lambda v: v * alpha // 255))
    out.alpha_composite(sh, (pad + offset[0], pad + offset[1]))
    out = out.filter(ImageFilter.GaussianBlur(blur))
    out.alpha_composite(rgba, (pad, pad))
    return out, pad


def place(canvas, rgba, center, angle=0, shadow=True):
    im = rgba.rotate(angle, resample=Image.BICUBIC, expand=True)
    pad = 0
    if shadow:
        im, pad = with_shadow(im)
    x = int(center[0] - im.size[0] / 2)
    y = int(center[1] - im.size[1] / 2)
    canvas.alpha_composite(im, (x, y))


def hand_circle(canvas, box, color=YELLOW, width=9, seed=3, loops=1.25):
    """Hand-drawn loose ellipse around box (x0,y0,x1,y1)."""
    rr = random.Random(seed)
    d = ImageDraw.Draw(canvas)
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    rx, ry = (x1 - x0) / 2, (y1 - y0) / 2
    pts = []
    n = 120
    start = rr.uniform(0, math.pi * 2)
    for i in range(int(n * loops)):
        t = start + i / n * math.pi * 2
        k = 1 + 0.06 * math.sin(t * 3 + rr.uniform(0, 0.3)) + i / n * 0.05
        pts.append((cx + rx * k * math.cos(t), cy + ry * k * math.sin(t)))
    d.line(pts, fill=color, width=width, joint="curve")


def outlined_text(canvas, xy, text, fnt, fill, stroke=0, stroke_fill=None, anchor="la"):
    d = ImageDraw.Draw(canvas)
    d.text(xy, text, font=fnt, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill or fill, anchor=anchor)


def cover_crop(img, w, h, fx=0.5, fy=0.5):
    """Crop img to aspect w:h around focus (fx,fy) then resize."""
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
    return img.resize((w, h), Image.LANCZOS)
