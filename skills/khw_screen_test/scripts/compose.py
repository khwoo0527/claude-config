"""khw_screen_test 합성 — 팝업·레이어 캡처를 메인 캡처 위 실제 화면 위치에 겹쳐 한 장으로 만든다.

위치는 result.json 에 기록된 화면 좌표(rect)로 계산하므로 좌표를 손으로 적지 않는다.

사용:
  python compose.py <result.json> --base main --overlay layer [--overlay layer2] --out combo.png
         [--crop auto|none|x,y,w,h] [--margin 40] [--include x,y,w,h] [--no-shadow]
  --crop auto     겹친 창 + --include 영역을 감싸고 --margin 만큼 넓혀 자른다(기본). 겹칠 창이 없으면 --include 만, 그것도 없으면 전체.
  --include       메인 캡처 기준 좌표로 같이 보여 줄 영역(예: 팝업을 연 버튼이 있는 상태바).
종료코드: 0 저장 · 1 base·overlay 이름이 result.json 에 없음(그림을 저장하지 않는다)
"""
import argparse
import json
import os
import sys

from PIL import Image, ImageDraw

ap = argparse.ArgumentParser()
ap.add_argument("result")
ap.add_argument("--base", required=True)
ap.add_argument("--overlay", action="append", default=[])
ap.add_argument("--out", required=True)
ap.add_argument("--crop", default="auto")
ap.add_argument("--margin", type=int, default=40)
ap.add_argument("--include", action="append", default=[])
ap.add_argument("--no-shadow", action="store_true")
a = ap.parse_args()

res = json.load(open(a.result, encoding="utf-8-sig"))
d = os.path.dirname(os.path.abspath(a.result))
shots = {s["name"]: s for s in res.get("shots", [])}
if a.base not in shots:
    sys.exit(f"base 캡처 없음: {a.base} (있는 것: {', '.join(shots)})")

missing = [n for n in a.overlay if n not in shots]
if missing:
    sys.exit(f"overlay 캡처 없음: {', '.join(missing)} (있는 것: {', '.join(shots)})")

base = shots[a.base]
bx, by = base["rect"][0], base["rect"][1]
img = Image.open(os.path.join(d, base["file"])).convert("RGBA")
boxes = []
off = [0, 0]
for name in a.overlay:
    s = shots[name]
    ov = Image.open(os.path.join(d, s["file"])).convert("RGBA")
    ox, oy = s["rect"][0] - bx + off[0], s["rect"][1] - by + off[1]
    if ox + ov.width > img.width or oy + ov.height > img.height or ox < 0 or oy < 0:
        canvas = Image.new("RGBA", (max(img.width, ox + ov.width) - min(0, ox), max(img.height, oy + ov.height) - min(0, oy)), (255, 255, 255, 255))
        shift = (-min(0, ox), -min(0, oy))
        canvas.paste(img, shift)
        img = canvas
        ox, oy = ox + shift[0], oy + shift[1]
        off = [off[0] + shift[0], off[1] + shift[1]]
        boxes = [(b[0] + shift[0], b[1] + shift[1], b[2] + shift[0], b[3] + shift[1]) for b in boxes]
    if not a.no_shadow:
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).rectangle([ox + 3, oy + 3, ox + ov.width + 2, oy + ov.height + 2], fill=(0, 0, 0, 60))
        img = Image.alpha_composite(img, sh)
    img.paste(ov, (ox, oy))
    boxes.append((ox, oy, ox + ov.width, oy + ov.height))

for inc in a.include:
    x, y, w, h = map(int, inc.split(","))
    boxes.append((x + off[0], y + off[1], x + w + off[0], y + h + off[1]))

if a.crop == "auto" and boxes:
    m = a.margin
    l = max(0, min(b[0] for b in boxes) - m)
    t = max(0, min(b[1] for b in boxes) - m)
    r = min(img.width, max(b[2] for b in boxes) + m)
    btm = min(img.height, max(b[3] for b in boxes) + m)
    img = img.crop((l, t, r, btm))
elif a.crop not in ("auto", "none"):
    x, y, w, h = map(int, a.crop.split(","))
    img = img.crop((x, y, x + w, y + h))

img.convert("RGB").save(a.out)
print(f"saved {a.out} {img.width}x{img.height} overlays={len([b for b in boxes])}")
