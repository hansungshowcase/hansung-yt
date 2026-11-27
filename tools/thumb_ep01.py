# -*- coding: utf-8 -*-
"""EP01 thumbnail v3 — 지식인사이드 layout copied (left subject | centre magnifier | right subject + !!, quote, 2 bottom lines).
Earlier drafts kept: thumbnail_v1_collage.jpg, thumbnail_v2_*.jpg"""
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from thumb_jisik import *  # noqa

ROOT = Path(__file__).resolve().parent.parent
ST = ROOT / "source" / "stills_sdr"
OUT = ROOT / "episodes" / "ep01"

cv = dark_bg()

# left subject: curved-glass type (real footage), right subject: angled type with HANSUNG side panel
left = Image.open(ST / "s_0384_3.jpg").crop((120, 520, 962, 1900))
right = Image.open(ST / "s_0374_1.jpg").crop((100, 300, 942, 1680))
side_subject(cv, left, (0, 0, 450, 720), fade_side="right")
side_subject(cv, right, (830, 0, 1280, 720), fade_side="left")

# centre object: magnifier on the in-case thermometer (real close-up)
magnifier(cv, Image.open(ST / "s_0369_3.8.jpg").crop((0, 1000, 1080, 1900)), (640, 272), 168)
burst(cv, (640, 272), 192, 245, n=3, spread=(205, 245))
burst(cv, (640, 272), 192, 245, n=3, spread=(-35, 5))

bottom_shade(cv)

# texts
quote(cv, [("가격만 보면 ", WHITE), ("후회합니다", GREEN)], center_x=697)
label(cv, "제조사")
bangs(cv)
bottom_two_lines(cv, [("정육 쇼케이스 사기 전", GREEN)], [("꼭 봐야 할 '7가지'", MINT)])

cv.convert("RGB").save(OUT / "thumbnail.jpg", quality=92)
print(OUT / "thumbnail.jpg")
