"""khw_screen_test 회귀 비교 — 두 회차 폴더의 같은 상대 경로 PNG 를 픽셀 단위로 비교한다(하위 폴더 포함).

사용: python pixdiff.py <이전 폴더> <이번 폴더> [--glob "*.png"] [--diff-out <폴더>] [--json <파일>]
- 회차 폴더(run0 run1)를 주면 케이스 폴더까지 내려가 비교한다. 비교할 그림이 0개거나 이번 회차에 없는 그림이 있으면 종료코드 1.
- 크기가 다르면 "크기 다름" · 같으면 다른 픽셀 수와 다른 영역(bbox)을 낸다.
- --diff-out 을 주면 다른 픽셀을 빨갛게 칠한 그림을 남긴다(보고서에 넣을 수 있다).
- 픽셀 비교는 R·G·B·알파 채널별로 한다(한 채널이라도 다르면 다른 픽셀).
- --diff-out 폴더(회차 폴더 안이면 다른 회차의 같은 자리 폴더 포함)와 diff_* 그림은 비교 대상에서 뺀다.
"""
import argparse
import fnmatch
import json
import os
import sys

from PIL import Image, ImageChops

ap = argparse.ArgumentParser()
ap.add_argument("prev")
ap.add_argument("cur")
ap.add_argument("--glob", default="*.png")
ap.add_argument("--diff-out")
ap.add_argument("--json")
a = ap.parse_args()

def diff_rel():
    """--diff-out 이 어느 회차 폴더 안에 있으면 그 회차 기준 상대 경로. 다른 회차의 같은 자리 폴더도 빼기 위해 쓴다."""
    if not a.diff_out:
        return None
    t = os.path.normcase(os.path.abspath(a.diff_out))
    for root in (a.prev, a.cur):
        r = os.path.normcase(os.path.abspath(root))
        if t.startswith(r + os.sep):
            return os.path.relpath(t, r)
    return None


SKIP_ABS = os.path.normcase(os.path.abspath(a.diff_out)) if a.diff_out else None
SKIP_REL = diff_rel()


def pngs(root):
    r0 = os.path.normcase(os.path.abspath(root))
    out = set()
    for d, subs, files in os.walk(root):
        def keep(s):
            p = os.path.normcase(os.path.abspath(os.path.join(d, s)))
            return p != SKIP_ABS and (SKIP_REL is None or os.path.relpath(p, r0) != SKIP_REL)
        subs[:] = [s for s in subs if keep(s)]
        out |= {os.path.relpath(os.path.join(d, f), root) for f in fnmatch.filter(files, a.glob) if not f.lower().startswith("diff_")}
    return out


names = sorted(pngs(a.prev) | pngs(a.cur))
if not names:
    sys.exit(f"비교할 그림 없음: {a.prev} · {a.cur} ({a.glob})")
rows = []
for n in names:
    p, c = os.path.join(a.prev, n), os.path.join(a.cur, n)
    if not os.path.exists(p) or not os.path.exists(c):
        rows.append({"name": n, "status": "이전 없음" if not os.path.exists(p) else "이번 없음"})
        continue
    A, B = Image.open(p).convert("RGBA"), Image.open(c).convert("RGBA")
    if A.size != B.size:
        rows.append({"name": n, "status": "크기 다름", "prev": f"{A.width}x{A.height}", "cur": f"{B.width}x{B.height}"})
        continue
    # 채널마다 차이를 보고 하나라도 다르면 다른 픽셀(그레이스케일 변환은 작은 색 차이를 0 으로 뭉갠다)
    ch = ImageChops.difference(A, B).split()
    mx = ch[0]
    for c2 in ch[1:]:
        mx = ImageChops.lighter(mx, c2)
    diff = mx.point(lambda v: 255 if v else 0)
    count = diff.histogram()[255]
    row = {"name": n, "status": "동일" if count == 0 else "다름", "size": f"{A.width}x{A.height}", "diff_pixels": count}
    if count:
        row["bbox"] = list(diff.getbbox())
        if a.diff_out:
            os.makedirs(a.diff_out, exist_ok=True)
            red = Image.new("RGB", B.size, (255, 0, 0))
            Image.composite(red, B.convert("RGB"), diff).save(os.path.join(a.diff_out, "diff_" + n.replace(os.sep, "_")))
    rows.append(row)

for r in rows:
    extra = f" {r.get('size', '')} 다른 픽셀 {r['diff_pixels']}" if "diff_pixels" in r else f" {r.get('prev', '')} / {r.get('cur', '')}".rstrip(" /")
    print(f"{r['name']}\t{r['status']}{extra}{' bbox=' + str(r['bbox']) if 'bbox' in r else ''}")
if a.json:
    json.dump(rows, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

tally = {k: sum(r["status"] == k for r in rows) for k in ("동일", "다름", "크기 다름", "이번 없음", "이전 없음")}
print(" · ".join(f"{k} {v}" for k, v in tally.items()))
# 이번 회차에서 빠진 캡처는 회귀 확인 누락이다(이전 없음은 새 케이스라 정상).
if tally["이번 없음"]:
    sys.exit(f"이번 회차에 없는 캡처 {tally['이번 없음']}건 — 회귀 확인 대상이 빠졌다")
