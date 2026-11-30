# -*- coding: utf-8 -*-
"""Thumbnail = YouTube channel 지식인사이드 layout, measured on its 1280x720 thumbnails (2026-11-27).

Measured reference (1280x720):
- font: G마켓 산스 Bold (glyphs matched side by side)
- bottom line 1: glyph block y~427-543 (height ~105-117), colour green (1,251,99) or white
- bottom line 2: glyph block y~557-697 (height ~130-141), width up to ~1200, colour mint-white (237,254,244) / red (240,54,55) / gold (254,233,130)
- thin black outline (~5px) + soft dark glow behind
- top quote: glyph height ~60 (y 21-80), centred, white with keyword in green, curly quotes
- top-left label: white, glyph height ~80 (y 37-116, x 76-288)
- right: white "!!" (~90px) under the quote line
- layout: left subject | centre object (magnifier, arrows, burst lines) | right subject; dark background
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

_LOCAL_FONTS = Path(r"C:\Users\123123\AgentWork\logicnam_insta\fonts")
FONTS = _LOCAL_FONTS if _LOCAL_FONTS.exists() else (Path(__file__).resolve().parent.parent / "webapp" / "fonts")
F_GMK = str(FONTS / "GmarketSansBold.woff")

W, H = 1280, 720
GREEN = (1, 251, 99)
MINT = (237, 254, 244)
WHITE = (255, 255, 255)
RED = (240, 54, 55)
GOLD = (254, 233, 130)
BLACK = (0, 0, 0)
BG = (12, 22, 16)


def _font(size):
    return ImageFont.truetype(F_GMK, size)


def text_layer(parts, size, track=-0.03, sx=0.93, stroke=5):
    """Render [(text, colour)] with Gmarket Bold (manual space, tight tracking), squeezed horizontally by sx.
    Returns RGBA image tightly cropped (with stroke)."""
    f = _font(size)
    pad = stroke + 4
    tmp = Image.new("RGBA", (int(size * 1.05 * sum(len(t) for t, _ in parts)) + 2 * pad, int(size * 1.5)), (0, 0, 0, 0))
    d = ImageDraw.Draw(tmp)
    x = pad
    y = int(size * 0.75)
    for t, c in parts:
        for ch in t:
            if ch == " ":
                x += size * 0.26
                continue
            d.text((x, y), ch, font=f, fill=c, stroke_width=stroke, stroke_fill=BLACK, anchor="ls")
            x += d.textlength(ch, font=f) + track * size
    bb = tmp.getbbox()
    tmp = tmp.crop(bb)
    return tmp.resize((max(1, int(tmp.width * sx)), tmp.height), Image.LANCZOS)


def fit_line(parts, glyph_h, max_w, **kw):
    """Pick font size so the rendered block is ~glyph_h tall and no wider than max_w."""
    size = int(glyph_h / 0.92)
    lay = text_layer(parts, size, **kw)
    if lay.height:
        size = int(size * glyph_h / lay.height)
        lay = text_layer(parts, size, **kw)
    while lay.width > max_w and size > 30:
        size -= 3
        lay = text_layer(parts, size, **kw)
    return lay


def glow_paste(canvas, lay, center_x, top_y, glow=18, alpha=210):
    x = int(center_x - lay.width / 2)
    a = lay.split()[3]
    sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    blk = Image.new("RGBA", lay.size, (0, 0, 0, alpha))
    blk.putalpha(a.point(lambda v: min(255, v) * alpha // 255))
    sh.alpha_composite(blk, (x + 3, top_y + 6))
    sh = sh.filter(ImageFilter.GaussianBlur(glow))
    canvas.alpha_composite(sh)
    canvas.alpha_composite(sh)  # doubled = denser dark halo like reference
    canvas.alpha_composite(lay, (x, top_y))
    return x, top_y, x + lay.width, top_y + lay.height


def dark_bg(seed=3):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.sqrt(((xx - W / 2) / (W / 1.6)) ** 2 + ((yy - H * 0.35) / (H / 1.2)) ** 2)
    base = np.array(BG, np.float32) * (1.5 - 0.9 * np.clip(r, 0, 1))[..., None]
    base += rng.normal(0, 3, (H, W, 1))
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8)).convert("RGBA")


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


def grade(img, contrast=1.15, sat=1.08, bright=1.0):
    a = np.asarray(img.convert("RGB"), np.float32) / 255.0
    a = (a - 0.5) * contrast + 0.5
    g = a.mean(axis=2, keepdims=True)
    a = np.clip((g + (a - g) * sat) * bright, 0, 1)
    return Image.fromarray((a * 255).astype(np.uint8))


def side_subject(canvas, photo, box, fade_side, fade_px=170):
    """Real photo as a left/right 'subject' panel, edge faded into the dark background (like the people in the reference)."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    ph = grade(photo).resize((w, h), Image.LANCZOS).convert("RGBA")
    m = np.ones((h, w), np.float32)
    ramp = np.clip(np.arange(w, dtype=np.float32) / fade_px, 0, 1)
    if fade_side == "right":
        ramp = ramp[::-1]
    m *= ramp[None, :]
    m *= np.clip(np.arange(h, dtype=np.float32)[::-1] / 60.0 + 0.0, 0, 1)[:, None] * 0 + 1
    ph.putalpha(Image.fromarray((m * 255).astype(np.uint8)))
    canvas.alpha_composite(ph, (x0, y0))


def bottom_shade(canvas, start=0.52, strength=0.88):
    yy = np.arange(H, dtype=np.float32) / H
    a = np.clip((yy - start) / (1 - start), 0, 1) ** 1.1 * strength
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh.putalpha(Image.fromarray((np.repeat(a[:, None], W, 1) * 255).astype(np.uint8)))
    canvas.alpha_composite(sh)


def magnifier(canvas, photo, center, r, ring=(225, 230, 235), ring_w=14, handle=True):
    cx, cy = center
    d = ImageDraw.Draw(canvas)
    if handle:
        d.line([(cx + r * 0.68, cy + r * 0.68), (cx + r * 1.25, cy + r * 1.25)], fill=(40, 40, 40), width=34)
        d.line([(cx + r * 0.68, cy + r * 0.68), (cx + r * 1.25, cy + r * 1.25)], fill=(90, 90, 90), width=22)
    ph = grade(cover(photo, 2 * r, 2 * r), contrast=1.2, sat=1.1, bright=1.08)
    mask = Image.new("L", (2 * r, 2 * r), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, 2 * r - 1, 2 * r - 1), fill=255)
    sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse((cx - r + 10, cy - r + 14, cx + r + 10, cy + r + 14), fill=(0, 0, 0, 180))
    canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(12)))
    canvas.paste(ph, (cx - r, cy - r), mask)
    d = ImageDraw.Draw(canvas)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=ring, width=ring_w)
    d.ellipse((cx - r + ring_w, cy - r + ring_w, cx + r - ring_w, cy + r - ring_w), outline=(120, 125, 130), width=3)


def burst(canvas, center, r_in, r_out, color=GREEN, n=3, spread=(200, 250), width=9):
    """Short emphasis strokes around an object (reference: yellow-green lines around the magnifier)."""
    import math
    d = ImageDraw.Draw(canvas)
    a0, a1 = spread
    for i in range(n):
        a = math.radians(a0 + (a1 - a0) * i / max(1, n - 1))
        p0 = (center[0] + r_in * math.cos(a), center[1] + r_in * math.sin(a))
        p1 = (center[0] + r_out * math.cos(a), center[1] + r_out * math.sin(a))
        d.line([p0, p1], fill=BLACK, width=width + 6)
        d.line([p0, p1], fill=color, width=width)


def arrow(canvas, p0, p1, color=GOLD, width=20, head=54):
    import math
    d = ImageDraw.Draw(canvas)
    ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    base = (p1[0] - head * 0.8 * math.cos(ang), p1[1] - head * 0.8 * math.sin(ang))
    left = (p1[0] - head * math.cos(ang - 0.55), p1[1] - head * math.sin(ang - 0.55))
    right = (p1[0] - head * math.cos(ang + 0.55), p1[1] - head * math.sin(ang + 0.55))
    d.line([p0, base], fill=BLACK, width=width + 8)
    d.polygon([p1, left, right], fill=BLACK)
    d.line([p0, base], fill=color, width=width)
    d.polygon([(p1[0] - 6 * math.cos(ang), p1[1] - 6 * math.sin(ang)),
               (left[0] + 4 * math.cos(ang), left[1] + 4 * math.sin(ang)),
               (right[0] + 4 * math.cos(ang), right[1] + 4 * math.sin(ang))], fill=color)


def quote(canvas, parts, center_x=697, top=21, glyph_h=60):
    parts = [("\u201c", WHITE)] + parts + [("\u201d", WHITE)]
    lay = fit_line(parts, glyph_h, 670, stroke=5, sx=1.0, track=-0.02)
    return glow_paste(canvas, lay, center_x, top, glow=10, alpha=200)


def label(canvas, text, left=76, top=37, glyph_h=80):
    lay = fit_line([(text, WHITE)], glyph_h, 240, stroke=5, sx=0.95)
    canvas.alpha_composite(Image.new("RGBA", (1, 1)), (0, 0))
    return glow_paste(canvas, lay, left + lay.width / 2, top, glow=10, alpha=200)


def bangs(canvas, right=1232, top=62, glyph_h=92):
    lay = fit_line([("!!", WHITE)], glyph_h, 200, stroke=5, sx=1.0, track=-0.08)
    return glow_paste(canvas, lay, right - lay.width / 2, top, glow=10, alpha=200)


def bottom_two_lines(canvas, line1, line2, h1=108, h2=138, top1=432, top2=558, max_w=1210):
    l1 = fit_line(line1, h1, max_w)
    l2 = fit_line(line2, h2, max_w)
    glow_paste(canvas, l1, W / 2, top1)
    glow_paste(canvas, l2, W / 2, top2)
    return l1.size, l2.size


def inspect_variant_layout(variant):
    """3-3: 글자 잘림 및 상자 겹침(왼쪽 위 꼬리표 vs 위 따옴표 문구 vs 오른쪽 !!, 하단 1~2줄) 자동 좌표 검사."""
    lbl_txt = str(variant.get("label") or "제조사")[:5]
    qw = str(variant.get("quote_white") or "")
    qg = str(variant.get("quote_green") or "")
    l1_txt = str(variant.get("line1") or "")
    l2_txt = str(variant.get("line2") or "")

    lbl_lay = fit_line([(lbl_txt, WHITE)], 80, 240, stroke=5, sx=0.95)
    lbl_box = (76, 37, 76 + lbl_lay.width, 37 + lbl_lay.height)

    q_parts = [("\u201c", WHITE), (qw, WHITE), (qg, GREEN), ("\u201d", WHITE)]
    q_lay = fit_line(q_parts, 60, 670, stroke=5, sx=1.0, track=-0.02)
    q_x0 = int(697 - q_lay.width / 2)
    q_box = (q_x0, 21, q_x0 + q_lay.width, 21 + q_lay.height)

    b_lay = fit_line([("!!", WHITE)], 92, 200, stroke=5, sx=1.0, track=-0.08)
    b_box = (1232 - b_lay.width, 62, 1232, 62 + b_lay.height)

    l1_lay = fit_line([(l1_txt, GREEN)], 108, 1210)
    l1_x0 = int(W / 2 - l1_lay.width / 2)
    l1_box = (l1_x0, 432, l1_x0 + l1_lay.width, 432 + l1_lay.height)

    l2_lay = fit_line([(l2_txt, MINT)], 138, 1210)
    l2_x0 = int(W / 2 - l2_lay.width / 2)
    l2_box = (l2_x0, 558, l2_x0 + l2_lay.width, 558 + l2_lay.height)

    # 1) 왼쪽 위 꼬리표 vs 위 따옴표 문구 겹침 검사
    if lbl_box[2] > q_box[0] - 4:
        return {"ok": False, "reason": f"왼쪽 위 꼬리표({lbl_box[2]}px)와 위 따옴표 문구({q_box[0]}px)가 겹칩니다."}
    # 2) 위 따옴표 문구 vs 오른쪽 '!!' 겹침 검사
    if q_box[2] > b_box[0] + 10 and q_box[3] > b_box[1]:
        return {"ok": False, "reason": f"위 따옴표 문구({q_box[2]}px)와 오른쪽 '!!'({b_box[0]}px)가 겹칩니다."}
    # 3) 화면 밖 잘림 검사
    for name, bx in (("꼬리표", lbl_box), ("따옴표 문구", q_box), ("1줄", l1_box), ("2줄", l2_box)):
        if bx[0] < 10 or bx[2] > W - 10 or bx[1] < 4 or bx[3] > H - 4:
            return {"ok": False, "reason": f"{name} 글자가 화면 가장자리에서 잘립니다: {bx}"}
    # 4) 하단 1줄 vs 2줄 세로 겹침 검사
    if l1_box[3] > l2_box[1] + 6:
        return {"ok": False, "reason": f"하단 1줄({l1_box[3]}px)과 2줄({l2_box[1]}px)이 세로로 겹칩니다."}
    return {"ok": True, "reason": "레이아웃 좌표 정상"}
