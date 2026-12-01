"""khw_screen_test 회귀 비교 — 두 회차 폴더의 같은 이름 PNG 를 픽셀 단위로 비교한다.

사용: python pixdiff.py <이전 폴더> <이번 폴더> [--glob "*.png"] [--diff-out <폴더>] [--json <파일>]
- 크기가 다르면 "크기 다름" · 같으면 다른 픽셀 수와 다른 영역(bbox)을 낸다.
- --diff-out 을 주면 다른 픽셀을 빨갛게 칠한 그림을 남긴다(보고서에 넣을 수 있다).
"""
import argparse
import fnmatch
import json
import os

from PIL import Image, ImageChops

ap = argparse.ArgumentParser()
ap.add_argument("prev")
ap.add_argument("cur")
ap.add_argument("--glob", default="*.png")
ap.add_argument("--diff-out")
ap.add_argument("--json")
a = ap.parse_args()

names = sorted(set(fnmatch.filter(os.listdir(a.prev), a.glob)) | set(fnmatch.filter(os.listdir(a.cur), a.glob)))
rows = []
for n in names:
    p, c = os.path.join(a.prev, n), os.path.join(a.cur, n)
    if not os.path.exists(p) or not os.path.exists(c):
        rows.append({"name": n, "status": "이전 없음" if not os.path.exists(p) else "이번 없음"})
        continue
    A, B = Image.open(p).convert("RGB"), Image.open(c).convert("RGB")
    if A.size != B.size:
        rows.append({"name": n, "status": "크기 다름", "prev": f"{A.width}x{A.height}", "cur": f"{B.width}x{B.height}"})
        continue
    diff = ImageChops.difference(A, B).convert("L").point(lambda v: 255 if v else 0)
    count = diff.histogram()[255]
    row = {"name": n, "status": "동일" if count == 0 else "다름", "size": f"{A.width}x{A.height}", "diff_pixels": count}
    if count:
        row["bbox"] = list(diff.getbbox())
        if a.diff_out:
            os.makedirs(a.diff_out, exist_ok=True)
            red = Image.new("RGB", B.size, (255, 0, 0))
            Image.composite(red, B, diff).save(os.path.join(a.diff_out, "diff_" + n))
    rows.append(row)

for r in rows:
    extra = f" {r.get('size', '')} 다른 픽셀 {r['diff_pixels']}" if "diff_pixels" in r else f" {r.get('prev', '')} / {r.get('cur', '')}".rstrip(" /")
    print(f"{r['name']}\t{r['status']}{extra}{' bbox=' + str(r['bbox']) if 'bbox' in r else ''}")
if a.json:
    json.dump(rows, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
