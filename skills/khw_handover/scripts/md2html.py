# -*- coding: utf-8 -*-
"""Markdown -> 단독 HTML. CSS·이미지를 파일 안에 넣어 한 파일만 전달해도 열린다. 라이트/다크 자동. A4 인쇄 스타일 포함.

사용:
  python md2html.py <파일.md 또는 폴더> <출력 폴더> [--footer "문구"] [--landscape]
  폴더면 *.md 전부 변환(이름이 _ 로 시작하는 파일은 제외).
종료코드: 0 통과 · 1 확인 필요(외부 참조·없는 이미지·죽은 앵커·미변환 의심) · 2 입력 없음
필요: markdown. 없으면 실패(종료코드 2). 설치는 사용자 확인 뒤. python -I 는 사용자 site-packages(pip install --user)를 보지 않으니 그쪽에 깔린 모듈은 없는 것으로 나온다
"""
import argparse, base64, html, mimetypes, pathlib, re, sys
from urllib.parse import unquote

try:
    import markdown
    from markdown.extensions.toc import slugify_unicode
except ImportError as e:
    print(f"필요한 모듈이 없다: {e.name} (설치는 사용자 확인 뒤에 한다)\n판정: 실패")
    sys.exit(2)

for s in (sys.stdout, sys.stderr):
    try:
        s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

CSS = """
:root{--bg:#f6f7f9;--panel:#fff;--text:#1f2933;--muted:#6b7280;--border:#e2e6ea;--accent:#2457c5;--head:#eef2f8;--code:#f1f3f5}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--bg:#14171c;--panel:#1c2027;--text:#e4e7eb;--muted:#9aa3ae;--border:#2e343d;--accent:#7aa2f7;--head:#232a35;--code:#232830}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font-family:"Pretendard","Malgun Gothic","Apple SD Gothic Neo",sans-serif;line-height:1.7;font-size:15px}
main{max-width:1240px;margin:32px auto;padding:36px 48px;background:var(--panel);border:1px solid var(--border);border-radius:12px}
h1{font-size:24px;margin:0 0 20px;padding-bottom:14px;border-bottom:2px solid var(--accent)}
h2{font-size:18px;margin:32px 0 12px;color:var(--accent)}
h3{font-size:16px;margin:24px 0 8px}
table{width:100%;border-collapse:collapse;margin:12px 0 16px;font-size:14px}
th,td{border:1px solid var(--border);padding:8px 10px;text-align:left;vertical-align:top}
th{background:var(--head);font-weight:600;white-space:nowrap}
td.short{white-space:nowrap}
code{background:var(--code);padding:1px 5px;border-radius:4px;font-family:Consolas,monospace;font-size:13px}
pre{background:var(--code);padding:12px 14px;border-radius:8px;overflow-x:auto}
pre code{padding:0;background:none}
img{max-width:100%}
ul,ol{padding-left:22px}li{margin:3px 0}
blockquote{margin:12px 0;padding:8px 14px;border-left:4px solid var(--accent);background:var(--head)}
.foot{margin-top:36px;padding-top:12px;border-top:1px solid var(--border);color:var(--muted);font-size:13px}
@media (max-width:640px){main{margin:0;padding:20px 16px;border-radius:0;border:0}table{display:block;overflow-x:auto}}
@page{size:A4 __ORIENT__;margin:12mm}
@media print{
body{background:#fff;font-size:12px}
main{border:0;margin:0;padding:0;max-width:none}
table{font-size:11px;table-layout:auto}
th,td,td.short{white-space:normal!important;overflow-wrap:anywhere;word-break:break-word;padding:4px 6px}
code{font-size:10.5px;overflow-wrap:anywhere}
pre{white-space:pre-wrap;overflow-wrap:anywhere}
tr,img,pre,blockquote{break-inside:avoid}
thead{display:table-header-group}
}
"""

SCRIPT = """<script>
document.querySelectorAll('td').forEach(function(td){
  if (td.textContent.trim().length <= 18) td.classList.add('short');
});
</script>"""

FENCE = re.compile(r"^(\s*)(`{3,}|~{3,})")
ITEM = re.compile(r"^(\s*)((?:[-*+]|\d+[.)])\s+.*)$")
HR = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")


def _indent(line):
    e = line.expandtabs(4)
    return len(e) - len(e.lstrip())


def normalize(text, warns=None):
    """python-markdown 이 못 읽는 흔한 모양을 고친다: 문단 직후 목록·표, 2칸 들여쓰기 하위 목록, 목록 안 코드블록·표, 1) 번호.
    항목 본문보다 4칸 이상 더 들여쓴 줄(들여쓴 코드)은 원래의 상대 들여쓰기를 지킨다."""
    warns = [] if warns is None else warns
    lines = text.splitlines()
    out, stack, i = [], [], 0  # stack 원소: (기호 위치, 본문 시작 칸, 원래부터 4칸 정렬인가)
    while i < len(lines):
        line = lines[i]
        m = FENCE.match(line)
        if m:
            ind, mark = _indent(line), m.group(2)
            close = re.compile(r"^\s*" + re.escape(mark[0]) + "{%d,}\\s*$" % len(mark))
            j = i + 1
            while j < len(lines) and not close.match(lines[j]):
                j += 1
            if j >= len(lines):
                warns.append(f"닫히지 않은 코드블록({i + 1}행부터) — 문서 끝까지 코드로 보인다")
            if stack and ind > 0:
                level = sum(1 for x, _, _ in stack if x < ind) or 1
                pad = " " * (4 * level + 4)
                out.append("")
                for b in lines[i + 1:j]:
                    b = b.expandtabs(4)
                    out.append((pad + (b[ind:] if _indent(b) >= ind else b.lstrip())) if b.strip() else "")
                out.append("")
            else:
                stack = []
                if out and out[-1].strip():
                    out.append("")
                out.extend(lines[i:j + 1])
            i = j + 1
            continue
        if not line.strip():
            out.append("")
            i += 1
            continue
        ind = _indent(line)
        m = ITEM.match(line)
        if m and not HR.match(line) and (stack or ind < 4):
            was_in_list = bool(stack)
            while stack and ind < stack[-1][0]:
                stack.pop()
            if stack and ind == stack[-1][0]:
                stack.pop()
            item = re.sub(r"^(\d+)\)", r"\1.", m.group(2))
            content = ind + len(re.match(r"\S+\s+", m.group(2)).group(0))
            stack.append((ind, content, ind == 4 * len(stack)))
            level = len(stack) - 1
            num = re.match(r"\d+", item)
            interrupts = num is None or num.group(0) == "1"
            if level == 0 and not was_in_list and out and out[-1].strip() and interrupts:
                out.append("")
            elif was_in_list and out and out[-1].lstrip().startswith("|"):
                out.append("")
            out.append(" " * (4 * level) + item)
            i += 1
            continue
        if stack and ind > 0:
            owners = [k for k, (x, _, _) in enumerate(stack) if x < ind]
            if not owners:
                out.append(line)
                i += 1
                continue
            k = owners[-1]
            content = stack[k][1]
            if ind >= content + 4 and not out[-1].strip():
                if all(a for _, _, a in stack[:k + 1]):
                    out.append(line)
                else:
                    out.append(" " * (4 * (k + 1) + 4) + line.expandtabs(4)[content + 4:])
                j = i + 1
                while j < len(lines) and (not lines[j].strip() or _indent(lines[j]) >= content + 4):
                    e = lines[j].expandtabs(4)
                    if not e.strip():
                        out.append("")
                    elif all(a for _, _, a in stack[:k + 1]):
                        out.append(lines[j])
                    else:
                        out.append(" " * (4 * (k + 1) + 4) + e[content + 4:])
                    j += 1
                if out[-1].strip():
                    out.append("")
                i = j
                continue
            body = line.strip()
            if (body.startswith("|") and i + 1 < len(lines) and TABLE_SEP.match(lines[i + 1])
                    and out[-1].strip() and not out[-1].lstrip().startswith("|")):
                out.append("")
            out.append(" " * (4 * (k + 1)) + body)
            i += 1
            continue
        if stack and out and not out[-1].strip():
            stack = []
        if (line.lstrip().startswith("|") and i + 1 < len(lines) and TABLE_SEP.match(lines[i + 1])
                and out and out[-1].strip() and not out[-1].lstrip().startswith("|")):
            out.append("")
        out.append(line)
        i += 1
    return "\n".join(out) + "\n"


def split_front_matter(text):
    m = re.match(r"\A---\s*\n(.*?)\n---\s*(\n|\Z)", text, re.S)
    if not m:
        return text, None
    t = re.search(r"^title:\s*(.+)$", m.group(1), re.M)
    return text[m.end():], (t.group(1).strip().strip("\"'") if t else None)


def pick_title(text, fm_title, stem):
    in_code, first = False, None
    for l in text.splitlines():
        if FENCE.match(l):
            in_code = not in_code
            continue
        if in_code or not l.strip():
            continue
        if first is None:
            first = l
        m = re.match(r"^#\s+(.*)$", l)
        if m:
            return re.sub(r"[*_`]", "", m.group(1)).strip()
    return fm_title or (re.sub(r"^#+\s*", "", first).strip() if first else stem)


def outside_code(body, fn):
    parts = re.split(r"(<pre\b.*?</pre>|<code\b.*?</code>|<[^>]+>)", body, flags=re.S)
    return "".join(p if p.startswith("<") else fn(p) for p in parts)


def inline_images(body, base, problems):
    def repl(m):
        src = m.group(3)
        if src.startswith("data:"):
            return m.group(0)
        if re.match(r"(?i)https?:|//", src):
            problems.append(f"원격 이미지(단독 파일 아님): {src}")
            return m.group(0)
        p = (base / unquote(src.split("?")[0].split("#")[0])).resolve()
        if not p.is_file():
            problems.append(f"이미지 파일 없음: {src}")
            return m.group(0)
        mime = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        if not mime.startswith("image/"):
            problems.append(f"이미지가 아니라 넣지 않았다({mime}): {src}")
            return m.group(0)
        if not p.is_relative_to(base.resolve()):
            problems.append(f"문서 폴더 밖 파일을 넣었다(의도한 그림인지 확인): {src}")
        data = base64.b64encode(p.read_bytes()).decode()
        return f"{m.group(1)}{m.group(2)}data:{mime};base64,{data}{m.group(2)}"
    return re.sub(r"""(<img\b[^>]*?\bsrc\s*=\s*)(["'])(.*?)\2""", repl, body, flags=re.S | re.I)


def check_refs(body, problems, infos):
    for tag, _, _, ref in re.findall(
            r"""<(script|iframe|video|audio|source|embed|object|link)\b[^>]*?\b(src|href|data)\s*=\s*(["'])(.*?)\3""", body, re.S | re.I):
        problems.append(f"외부 자원 참조 <{tag.lower()}>: {ref}")
    styles = " ".join(a or b for a, b in re.findall(r"""\bstyle\s*=\s*(?:"([^"]*)"|'([^']*)')""", body, re.I))
    styles += " " + " ".join(re.findall(r"<style\b[^>]*>(.*?)</style>", body, re.S | re.I))
    for ref in re.findall(r"""url\(\s*["']?(?!data:|#)([^"')]+)""", styles, re.I):
        problems.append(f"style 안 외부 참조 url(): {ref.strip()}")
    for ref in re.findall(r"""\bsrcset\s*=\s*["']([^"']+)""", body, re.I):
        if not ref.strip().startswith("data:"):
            problems.append(f"srcset 외부 참조: {ref.strip()[:60]}")
    ids = set(re.findall(r"""\bid\s*=\s*["']([^"']+)["']""", body))
    for _, href in re.findall(r"""<a\b[^>]*?\bhref\s*=\s*(["'])(.*?)\1""", body, re.S | re.I):
        if href.startswith("#"):
            if unquote(href[1:]) not in ids:
                problems.append(f"문서 안 링크 대상 없음: {href}")
        elif re.match(r"(?i)(https?|mailto|tel):", href):
            infos.append(href)
        else:
            problems.append(f"로컬 파일 링크(받는 쪽에서 안 열림): {href}")
    for n in re.findall(r'<ol start="(\d{3,})"', body):
        problems.append(f"번호 목록이 {n} 부터 시작한다 — 숫자로 시작한 문장(연도 등)이 목록이 됐을 수 있다. 의도가 아니면 `{n}\\.` 처럼 쓴다")
    plain = re.sub(r"<pre\b.*?</pre>|<code\b.*?</code>", "", body, flags=re.S)
    for frag in re.findall(r"<(?:p|li)>(.*?)(?=</p>|</li>|<ul>|<ol>|<p>|<table)", plain, re.S):
        if re.search(r"\n\s*(?:[-*+]|\d+[.)])\s+\S", frag) or re.search(r"\n\s*\|.*\|", frag):
            problems.append("목록·표 미변환 의심: " + re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", frag))[:50])


def max_columns(body):
    best = 0
    for t in re.findall(r"<table\b.*?</table>", body, re.S):
        row = re.search(r"<tr\b.*?</tr>", t, re.S)
        if row:
            best = max(best, len(re.findall(r"<t[hd]\b", row.group(0))))
    return best


def convert(md, outdir, footer="", landscape=False):
    """반환: (출력 경로, 문제 목록, 참고 목록)"""
    problems, infos = [], []
    text, fm_title = split_front_matter(md.read_text(encoding="utf-8-sig"))
    title = html.escape(pick_title(text, fm_title, md.stem))
    conv = markdown.Markdown(extensions=["tables", "fenced_code", "sane_lists", "toc", "footnotes"],
                             extension_configs={"toc": {"slugify": slugify_unicode}})
    body = conv.convert(normalize(text, problems))
    body = outside_code(body, lambda t: re.sub(r"~~(?=\S)(.+?)(?<=\S)~~", r"<del>\1</del>", t))
    body = re.sub(r"(<li>(?:\s*<p>)?)\s*\[ \]\s+", "\\1\u2610 ", body)
    body = re.sub(r"(<li>(?:\s*<p>)?)\s*\[[xX]\]\s+", "\\1\u2611 ", body)
    body = inline_images(body, md.parent, problems)
    check_refs(body, problems, infos)
    cols = max_columns(body)
    wide = landscape or cols >= 8
    foot = f'<div class="foot">{html.escape(footer)}</div>' if footer else ""
    css = CSS.replace("__ORIENT__", "landscape" if wide else "portrait")
    doc = (f'<!doctype html>\n<html lang="ko"><head><meta charset="utf-8">'
           f'<meta name="viewport" content="width=device-width, initial-scale=1">'
           f'<title>{title}</title><style>{css}</style></head>\n<body><main>{body}\n{foot}</main>\n{SCRIPT}</body></html>')
    out = outdir / (md.stem + ".html")
    out.write_text(doc, encoding="utf-8")
    if wide:
        infos.insert(0, f"가로 인쇄 적용(표 최대 {cols}열)")
    return out, problems, infos


def _mask(text):
    """확인 문구에는 원문 조각이 들어간다 — leak_check 의 비밀 값 기준으로 가린 뒤 낸다."""
    try:
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
        sys.dont_write_bytecode = True  # 스킬 폴더에 __pycache__ 를 남기지 않는다
        import leak_check
        return leak_check.mask_secrets(text)
    except ImportError:
        return text


def report(out, problems, infos):
    problems, infos = [_mask(p) for p in problems], [_mask(i) for i in infos]
    print(out)
    for p in problems:
        print("  확인 필요:", p)
    links = [x for x in infos if re.match(r"(?i)(https?|mailto|tel):", x)]
    for x in infos:
        if x not in links:
            print("  참고:", x)
    if links:
        print(f"  참고: 웹 링크 {len(links)}개(파일은 단독으로 열리고 링크만 온라인 필요)")


def main():
    ap = argparse.ArgumentParser(description="Markdown -> 단독 HTML")
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--footer", default="")
    ap.add_argument("--landscape", action="store_true", help="인쇄를 A4 가로로 고정(표가 8열 이상이면 자동)")
    a = ap.parse_args()
    src, out = pathlib.Path(a.src), pathlib.Path(a.out)
    if src.is_file():
        files = [src]
    elif src.is_dir():
        files = sorted(p for p in src.glob("*.md") if not p.name.startswith("_"))
    else:
        print(f"입력 경로가 없다: {src}\n판정: 실패")
        sys.exit(2)
    if not files:
        print(f"변환할 .md 가 없다: {src}\n판정: 실패")
        sys.exit(2)
    out.mkdir(parents=True, exist_ok=True)
    bad = failed = 0
    for md in files:
        try:
            o, problems, infos = convert(md, out, a.footer, a.landscape)
        except UnicodeDecodeError:
            print(f"{md}\n  실패: UTF-8 이 아니다(ANSI 코드페이지 등). UTF-8 로 저장한 사본으로 다시 변환한다")
            failed += 1
            continue
        report(o, problems, infos)
        bad += bool(problems)
    verdict = "실패" if failed else "확인 필요" if bad else "통과"
    print(f"판정: {verdict} (파일 {len(files)} · 확인 필요 {bad} · 실패 {failed})")
    sys.exit(2 if failed else 1 if bad else 0)


if __name__ == "__main__":
    main()
