"""khw_screen_test 보고서 — report.json 을 이미지가 들어간 단독 HTML 한 장으로 만든다.

사용: python report.py <report.json> <out.html>
이미지 경로는 report.json 기준 상대 경로 또는 절대 경로. 모두 base64 로 넣으므로 HTML 한 파일만 넘기면 된다.
형식은 references/report-format.md
"""
import base64
import html
import json
import mimetypes
import os
import sys

if len(sys.argv) != 3:
    sys.exit("usage: python report.py <report.json> <out.html>")
src, out = sys.argv[1], sys.argv[2]
R = json.load(open(src, encoding="utf-8-sig"))
root = os.path.dirname(os.path.abspath(src))
missing = []

STATUS = {"ok": ("ok", "통과"), "warn": ("warn", "확인 필요"), "fail": ("fail", "실패"), "skip": ("skip", "미검사"), "info": ("info", "")}


def esc(s):
    return html.escape(str(s if s is not None else ""))


def img(path, alt=""):
    p = path if os.path.isabs(path) else os.path.join(root, path)
    if not os.path.exists(p):
        missing.append(path)
        return f'<div class="missing">그림 없음: {esc(path)}</div>'
    mt = mimetypes.guess_type(p)[0] or "image/png"
    b = base64.b64encode(open(p, "rb").read()).decode()
    return f'<img src="data:{mt};base64,{b}" alt="{esc(alt)}">'


def cell(c, tag="td"):
    if isinstance(c, dict):
        st = c.get("status")
        cls = f' class="st-{STATUS[st][0]}"' if st in STATUS else ""
        text = c.get("text", STATUS.get(st, ("", ""))[1])
        span = f' colspan="{c["colspan"]}"' if c.get("colspan") else ""
        return f"<{tag}{cls}{span}>{esc(text)}</{tag}>"
    return f"<{tag}>{esc(c)}</{tag}>"


def tag(t):
    return f'<span class="tag">{esc(t)}</span>' if t else ""


def figure(i):
    return f'<figure>{img(i["src"], i.get("caption", ""))}<figcaption>{esc(i.get("caption", ""))}</figcaption></figure>'


parts = []
for s in R.get("sections", []):
    t = s.get("type")
    title = f'<h2>{esc(s["title"])}</h2>' if s.get("title") else ""
    intro = f'<p>{esc(s["intro"])}</p>' if s.get("intro") else ""
    if t == "text":
        body = "".join(f"<li>{esc(x)}</li>" for x in s.get("items", []))
        parts.append(f"{title}{intro}<ul>{body}</ul>" if body else f"{title}{intro}")
    elif t == "table":
        head = "".join(cell(c, "th") for c in s["columns"])
        rows = "".join("<tr>" + "".join(cell(c) for c in r) + "</tr>" for r in s["rows"])
        parts.append(f'{title}{intro}<div class="tw"><table><tr>{head}</tr>{rows}</table></div>')
    elif t == "cases":
        cards = []
        for c in s["cases"]:
            figs = "".join(figure(i) for i in c.get("images", []))
            dl = ""
            for k, v in c.get("fields", []):
                cls = ' class="quote"' if "\n" in str(v) else ""
                dl += f"<dt>{esc(k)}</dt><dd{cls}>{esc(v)}</dd>"
            st = c.get("status")
            if st in STATUS:
                dl += f'<dt>판정</dt><dd class="st-{STATUS[st][0]}">{esc(c.get("status_text") or STATUS[st][1])}</dd>'
            cards.append(f'<div class="card"><h3>{esc(c["title"])}{tag(c.get("tag"))}</h3><div class="row">{figs}<div class="cmp"><dl>{dl}</dl></div></div></div>')
        parts.append(title + intro + "".join(cards))
    elif t == "gallery":
        parts.append(f'{title}{intro}<div class="row">{"".join(figure(i) for i in s["images"])}</div>')
    elif t == "note":
        body = "".join(f"<li>{esc(x)}</li>" for x in s.get("items", []))
        parts.append(f'{title}<div class="note"><ul>{body}</ul></div>')
    elif t == "code":
        parts.append(f'{title}{intro}<pre>{esc(s.get("body", ""))}</pre>')
    else:
        sys.exit(f"알 수 없는 섹션 type: {t}")

v = R.get("verdict") or {}


def statuses():
    for s in R.get("sections", []):
        for r in s.get("rows", []) if s.get("type") == "table" else []:
            yield from (c.get("status") for c in r if isinstance(c, dict))
        for c in s.get("cases", []) if s.get("type") == "cases" else []:
            yield c.get("status")


# report-format.md: 하나라도 fail 이면 결론도 fail — 결론이 사실과 반대로 나가지 않게 그림을 만들지 않고 멈춘다.
found = set(statuses())
if "fail" in found and v.get("level") != "fail":
    sys.exit(f"결론 불일치: 실패(fail) 항목이 있는데 verdict.level 이 '{v.get('level')}' 이다 — verdict 를 fail 로 고친 뒤 다시 실행")
if "skip" in found and "미검사" not in str(v.get("text", "")):
    print("경고: 미검사(skip) 항목이 있는데 결론 문장에 '미검사'가 없다")

vcls = STATUS.get(v.get("level"), ("ok", ""))[0]
verdict = f'<div class="verdict v-{vcls}">{esc(v.get("text", ""))}</div>' if v else ""

doc = f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(R.get("title", "화면 테스트"))}</title>
<style>
:root {{ --bg:#f6f7f9; --card:#fff; --ink:#1f2328; --sub:#57606a; --line:#d8dee4; --ok:#1a7f37; --okbg:#dafbe1; --warn:#9a6700; --warnbg:#fff8c5; --fail:#cf222e; --failbg:#ffebe9; --new:#0969da; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--bg); color:var(--ink); font:14px/1.6 "Malgun Gothic","맑은 고딕",sans-serif; }}
main {{ max-width:1180px; margin:0 auto; padding:24px 16px 64px; }}
h1 {{ font-size:22px; margin:0 0 4px; }}
h2 {{ font-size:17px; margin:36px 0 12px; padding-bottom:6px; border-bottom:2px solid var(--line); }}
.meta {{ color:var(--sub); font-size:13px; }}
.verdict {{ margin:18px 0; padding:14px 16px; border-radius:8px; font-weight:bold; font-size:16px; }}
.v-ok {{ background:var(--okbg); color:var(--ok); }} .v-warn {{ background:var(--warnbg); color:var(--warn); }} .v-fail {{ background:var(--failbg); color:var(--fail); }}
.tw {{ overflow-x:auto; }}
table {{ width:100%; border-collapse:collapse; background:var(--card); font-size:13px; }}
th, td {{ border:1px solid var(--line); padding:7px 9px; vertical-align:top; text-align:left; }}
th {{ background:#eef1f4; }}
.st-ok {{ color:var(--ok); font-weight:bold; }} .st-warn {{ color:var(--warn); font-weight:bold; }} .st-fail {{ color:var(--fail); font-weight:bold; }} .st-skip {{ color:var(--sub); font-weight:bold; }}
.tag {{ display:inline-block; padding:0 6px; border-radius:4px; font-size:11px; background:#ddf4ff; color:var(--new); margin-left:6px; vertical-align:middle; }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:8px; padding:14px 16px; margin:14px 0; }}
.card h3 {{ margin:0 0 8px; font-size:15px; }}
.row {{ display:flex; gap:16px; flex-wrap:wrap; align-items:flex-start; }}
figure {{ margin:0; max-width:100%; }}
figure img {{ display:block; max-width:100%; border:1px solid var(--line); border-radius:4px; }}
figcaption {{ font-size:12px; color:var(--sub); margin-top:4px; }}
.cmp {{ flex:1 1 320px; min-width:260px; }}
.cmp dl {{ margin:0; display:grid; grid-template-columns:72px 1fr; gap:4px 8px; font-size:13px; }}
.cmp dt {{ color:var(--sub); }} .cmp dd {{ margin:0; }}
.quote {{ white-space:pre-line; background:#f6f8fa; border-left:3px solid var(--line); padding:4px 8px; }}
.note {{ background:var(--warnbg); color:#4d3800; border-radius:8px; padding:10px 14px; font-size:13px; }}
.note li {{ margin:2px 0; }}
pre {{ background:#f6f8fa; border:1px solid var(--line); border-radius:6px; padding:10px; overflow-x:auto; font-size:12px; }}
.missing {{ padding:20px; border:1px dashed var(--fail); color:var(--fail); }}
@media print {{ body {{ background:#fff; }} .card {{ break-inside:avoid; }} }}
</style></head><body><main>
<h1>{esc(R.get("title", "화면 테스트"))}</h1>
<div class="meta">{esc(R.get("meta", ""))}</div>
{verdict}
{"".join(parts)}
</main></body></html>
"""
open(out, "w", encoding="utf-8").write(doc)
print(f"saved {out} ({os.path.getsize(out) // 1024}KB)")
if missing:
    print("그림 없음: " + ", ".join(missing))
    sys.exit(1)
