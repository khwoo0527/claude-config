# -*- coding: utf-8 -*-
"""문서의 `파일:라인` 근거를 기준 커밋(문서 작성 시점)과 현재 커밋으로 대조한다. 읽기 전용.

사용:
  python cite_check.py <문서.md 또는 폴더> --base <기준커밋> --head <현재커밋> [--repo 저장소(기본 현재 폴더)]
                       [--root src/] [--default-file 파일.cs] [--reset-on-heading]
                       [--strict] [--all] [--force-unrelated] [--out 결과.md] [--json 치환목록.json]

  폴더를 주면 하위 *.md 전부(_backups 제외)를 대조하고 문서별 합계표를 낸다.
  체크아웃을 바꾸지 않는다 — 두 커밋의 파일 내용을 git 에서 직접 읽는다.
  --head 기본값은 HEAD(지금 체크아웃)다. base 가 head 의 조상이 아니면 멈춘다(--force-unrelated 로만 강행).

인식하는 인용:
  `File.cs:123`  `File.cs:123-145`  `File.cs(123)`  `File.cs` ... L123 / L12-34 / L12~34 (앞에 마지막으로 나온 파일 기준)
  확장자는 대소문자 무시. 범위 인용은 앞 60줄만 비교한다(비고에 표시).
  목록 밖 확장자의 `이름.확장자:숫자` 는 "인식 못한 후보"로 따로 센다.
  파일명이 앞에 안 나오는 문서(문서 전체가 한 파일 분석)는 --default-file 로 지정.
  --reset-on-heading 을 주면 # 제목 줄에서 앞 파일 문맥을 끊는다(파일이 절마다 바뀌는 문서용).
  --strict 를 주면 L번호는 같은 줄에 파일명이 있거나 --default-file 문맥일 때만 인용으로 센다.
  파일명에 한글 허용(외부Util.cs). 확장자: cs sql pas dfm cpp h ps1 py config xml json ts tsx js jsx mjs cjs md yml yaml toml css scss html sh
판정:
  OK          기준 줄(범위면 범위 전체) 텍스트가 현재도 같은 자리. 기호뿐인 줄은 앞뒤 2줄까지 같아야 OK
  이동        같은 텍스트가 다른 자리 1곳에 있음 (→ 새 줄, 치환 목록에 새 표기)
  이동?       후보가 여러 곳 — 문맥·거리로 고른 가장 그럴듯한 줄. 기호뿐인 줄은 앞뒤 문맥이 일부만 맞아도 후보로 낸다
  변경        텍스트가 현재 파일에 없음 (내용이 바뀜 → 사람이 확인)
  범위 밖     기준 커밋 파일이 그 줄 수보다 짧음 (파일 문맥 오인이거나 문서가 다른 커밋 기준)
  기준에 없음 기준 커밋에 그 파일이 없음 (기준 이후 추가된 파일)
  파일 없음 / 파일 여러 개  현재 트리에서 파일명을 못 찾거나 같은 이름이 여러 곳
  판정 불가   줄 번호가 0 이거나 범위가 거꾸로(12-9) — 그 인용만 판정하지 않고 나머지는 계속한다
문서 인코딩: UTF-8(BOM 무관) · UTF-16(BOM 있음) · 그 외는 CP949 로 읽는다. BOM 없는 UTF-16 처럼 읽을 수 없는 문서는 건너뛰고 종료 2.
종료 코드: 0 정상 · 1 커밋·인자 오류·base 가 head 의 조상 아님·문서 경로 없음 · 2 --root 아래 파일 0개 또는 문서 0개 또는 읽을 수 없는 문서 있음
"""
import argparse, json, re, subprocess, sys
from collections import Counter
from pathlib import Path

for s in (sys.stdout, sys.stderr):
    try:
        s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

EXT = "cs|sql|pas|dfm|cpp|h|ps1|py|config|xml|json|ts|tsx|js|jsx|mjs|cjs|md|yml|yaml|toml|css|scss|html|sh"
TOK = re.compile(
    rf"(?P<file>[\w가-힣.\\/-]+\.(?i:{EXT})(?![\w]))"
    r"(?::(?P<l1>\d+)(?:\s*[-~]\s*(?P<l1e>\d+))?|\((?P<l3>\d+)(?:,\s*\d+)?\))?"
    r"|(?<![\w])L(?P<l2>\d+)(?:\s*[-~]\s*L?(?P<l2e>\d+))?"
)
MISS = re.compile(r"[\w가-힣.\\/-]+\.[A-Za-z]{1,8}(?::\d+|\(\d+)")
ORDER = ["OK", "이동", "이동?", "변경", "범위 밖", "기준에 없음", "파일 없음", "파일 여러 개", "판정 불가"]
MAX_RANGE = 60


def decode(raw):
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp949", "replace")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # 인자 오류는 docstring 대로 1 (argparse 기본 2 는 "파일·문서 0개" 와 겹친다)
        self.print_usage(sys.stderr)
        print(f"{self.prog}: 오류: {message}", file=sys.stderr)
        raise SystemExit(1)


def split_lines(text):
    # git 은 LF 로만 줄을 센다. str.splitlines 는 홀로 있는 CR 도 줄로 세서 줄 번호가 밀린다
    lines = [l[:-1] if l.endswith("\r") else l for l in text.split("\n")]
    if lines and lines[-1] == "" and text.endswith("\n"):
        lines.pop()
    return lines


def cell(text, n=90):
    t = " ".join(text.split())
    return (t[:n] + "…" if len(t) > n else t).replace("|", "\\|")


def main():
    ap = Parser()
    ap.add_argument("doc")
    ap.add_argument("--base", required=True)
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--root", default="")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--default-file")
    ap.add_argument("--reset-on-heading", action="store_true")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--force-unrelated", action="store_true", help="base 가 head 의 조상이 아니어도 대조한다")
    ap.add_argument("--out")
    ap.add_argument("--json")
    a = ap.parse_args()

    def run(*args):
        return subprocess.run(["git", "-C", a.repo, "-c", "core.quotepath=false", *args], capture_output=True)

    def commit(rev):
        r = run("rev-parse", "--verify", "--quiet", rev + "^{commit}")
        return r.stdout.decode().strip() if r.returncode == 0 else None

    target = Path(a.doc)
    if not target.exists():
        raise SystemExit(f"오류: 문서 경로 `{target}` 가 없다")

    shas = {}
    for label, rev in (("--base", a.base), ("--head", a.head)):
        shas[label] = commit(rev)
        if not shas[label]:
            raise SystemExit(f"오류: {label} `{rev}` 은 `{a.repo}` 의 커밋이 아니다 (해시 오타·저장소 확인)")
    branch = run("rev-parse", "--abbrev-ref", a.head).stdout.decode("utf-8", "replace").strip()
    head_desc = f"`{a.head}`" + ("" if shas["--head"].startswith(a.head.lower()) else f" = `{shas['--head'][:10]}`")
    head_desc += f" ({branch})" if branch and branch not in (a.head, "HEAD") else ""
    warnings = []
    if run("merge-base", "--is-ancestor", shas["--base"], shas["--head"]).returncode != 0:
        msg = (f"--base `{a.base}` 는 --head {head_desc} 의 조상이 아니다 — 다른 브랜치를 비교하고 있다. "
               "--head 에 문서가 따라갈 브랜치·커밋을 지정한다")
        if not a.force_unrelated:
            raise SystemExit("오류: " + msg + " (의도한 비교면 --force-unrelated)")
        warnings.append("주의: " + msg + " (--force-unrelated 로 강행)")

    tree = run("ls-tree", "-r", "--name-only", a.head, *([a.root] if a.root else []))
    paths = {}
    for line in tree.stdout.decode("utf-8", "replace").splitlines():
        paths.setdefault(line.rsplit("/", 1)[-1].lower(), []).append(line)
    if not paths:
        print(f"오류: `{a.head}` 의 `{a.root or '(저장소 전체)'}` 아래에 파일이 없다 — --root · --repo 확인", file=sys.stderr)
        raise SystemExit(2)

    if target.is_dir():
        docs = sorted(p for p in target.rglob("*.md") if not any(x.lower().startswith("_backups") for x in p.parts))
    else:
        docs = [target]
    if not docs:
        print(f"오류: `{target}` 에 *.md 가 없다", file=sys.stderr)
        raise SystemExit(2)

    cache = {}

    def lines_of(rev, path):
        k = (rev, path)
        if k not in cache:
            r = run("show", f"{rev}:{path}")
            cache[k] = [x.strip() for x in split_lines(decode(r.stdout))] if r.returncode == 0 else None
        return cache[k]

    def resolve(name):
        base = re.split(r"[\\/]", name)[-1].lower()
        cands = paths.get(base, [])
        if len(cands) > 1 and ("/" in name or "\\" in name):
            tail = name.replace("\\", "/").lower()
            cands = [c for c in cands if c.lower().endswith(tail)] or cands
        return cands

    def judge(path, start, end):
        if start < 1:
            return "판정 불가", f"줄 번호 {start} — 1 부터 센다", None
        if end is not None and end < start:
            return "판정 불가", f"범위가 거꾸로다 (L{start}-{end})", None
        bl, cl = lines_of(a.base, path), lines_of(a.head, path)
        if bl is None:
            return "기준에 없음", f"기준 이후 추가된 파일 · 현재 {len(cl or [])}줄", None
        if start > len(bl):
            return "범위 밖", f"기준 파일 {len(bl)}줄", None
        last = min(end or start, len(bl), start + MAX_RANGE - 1)
        cut = f" · 앞 {MAX_RANGE}줄만 비교" if end and end - start + 1 > MAX_RANGE else ""
        lo, block = start, bl[start - 1:last]
        weak = last == start and len(re.sub(r"[\W_]", "", block[0])) < 3
        if weak:
            lo = max(1, start - 2)
            block = bl[lo - 1:min(len(bl), start + 2)]
        n = len(block)
        if cl[lo - 1:lo - 1 + n] == block:
            return "OK", cut.lstrip(" ·"), None
        hits = [i + 1 for i in range(len(cl) - n + 1) if cl[i] == block[0] and cl[i:i + n] == block]
        if len(hits) == 1:
            new = hits[0] + (start - lo)
            return "이동", f"→ L{new}" + (f"-{new + end - start}" if end else "") + f" ({new - start:+d})" + cut, new
        if hits:
            prev = bl[lo - 2] if lo > 1 else ""
            nxt = bl[lo - 1 + n] if lo - 1 + n < len(bl) else ""
            best = min(hits, key=lambda h: (-(int(h > 1 and cl[h - 2] == prev) + int(h - 1 + n < len(cl) and cl[h - 1 + n] == nxt)), abs(h - lo)))
            return "이동?", f"→ L{best + (start - lo)}? (후보 {len(hits)})" + cut, None
        if weak:
            # 기호뿐인 줄은 앞뒤 문맥이 한 줄이라도 맞는 같은 줄을 후보로 낸다
            target_line, ctx = bl[start - 1], [(d, bl[start - 1 + d]) for d in (-2, -1, 1, 2) if 0 < start + d <= len(bl)]
            scored = []
            for i, l in enumerate(cl, 1):
                if l == target_line:
                    score = sum(1 for d, t in ctx if 0 < i + d <= len(cl) and cl[i - 1 + d] == t)
                    if score:
                        scored.append((-score, abs(i - start), i))
            if scored:
                scored.sort()
                return "이동?", f"→ L{scored[0][2]}? (기호뿐인 줄 · 문맥 {-scored[0][0]}/{len(ctx)} 일치 · 후보 {len(scored)})", None
            return "변경", "기호뿐인 줄 — 앞뒤 문맥이 맞는 곳 없음", None
        if n > 1:
            first = [i + 1 for i, l in enumerate(cl) if l == block[0]] if block[0] else []
            where = f"시작 줄은 현재 L{first[0]}" if len(first) == 1 else "시작 줄도 못 찾음"
            return "변경", f"범위 안 내용 변경 · {where}" + cut, None
        return "변경", cell(bl[start - 1], 70), None

    def retoken(m, new, end, start):
        text, base0 = m.group(0), m.start()
        g1, g2 = next((g, ge) for g, ge in (("l1", "l1e"), ("l3", None), ("l2", "l2e")) if m.group(g))
        if g2 and m.group(g2):
            s, e = m.start(g2) - base0, m.end(g2) - base0
            text = text[:s] + str(new + end - start) + text[e:]
        s, e = m.start(g1) - base0, m.end(g1) - base0
        return text[:s] + str(new) + text[e:]

    def check(doc):
        raw = doc.read_bytes()
        if raw[:2] not in (b"\xff\xfe", b"\xfe\xff") and b"\x00" in raw:
            return None  # BOM 없는 UTF-16 등 — 0건으로 보고하면 거짓 통과다
        text = decode(raw)
        doc_lines = text.split("\n")
        head_hashes = []
        for line in doc_lines[:20]:
            if "기준" in line:
                for h in re.findall(r"(?<![0-9a-f])[0-9a-f]{7,40}(?![0-9a-f])", line):
                    if h not in head_hashes and commit(h):
                        head_hashes.append(h)
        results, missed, cur, cur_line = [], [], a.default_file, 0
        for no, line in enumerate(doc_lines, 1):
            if a.reset_on_heading and line.lstrip().startswith("#"):
                cur, cur_line = a.default_file, 0
            spans = [m.span("file") for m in TOK.finditer(line) if m.group("file")]
            for mm in MISS.finditer(line):
                if not any(s <= mm.start() < e or mm.start() <= s < mm.end() for s, e in spans):
                    missed.append(f"L{no} `{mm.group(0)}`")
            for m in TOK.finditer(line):
                if m.group("file"):
                    cur, cur_line = m.group("file"), no
                    if not (m.group("l1") or m.group("l3")):
                        continue
                    start, end = int(m.group("l1") or m.group("l3")), m.group("l1e")
                else:
                    if not cur or (a.strict and cur_line not in (0, no)):
                        continue
                    start, end = int(m.group("l2")), m.group("l2e")
                end = int(end) if end else None
                src = "기본" if cur_line == 0 else ("같은 줄" if cur_line == no else f"문서 L{cur_line}")
                row = {"doc": str(doc), "line": no, "file": cur, "start": start, "src": src,
                       "old": m.group(0), "new": "", "text": cell(line)}
                cands = resolve(cur)
                if len(cands) != 1:
                    row["verdict"], row["note"] = ("파일 없음", "") if not cands else ("파일 여러 개", ", ".join(cands[:3]))
                else:
                    row["verdict"], row["note"], new = judge(cands[0], start, end)
                    if new:
                        row["new"] = retoken(m, new, end, start)
                results.append(row)
        return results, head_hashes, missed

    out, fixes, total, missed_all = [], [], Counter(), []
    summary = ["| 문서 | 합계 | " + " | ".join(ORDER) + " | 인식 못한 후보 | 문서 머리 해시 후보 |", "|---|---|" + "---|" * (len(ORDER) + 2)]
    unreadable = []
    for doc in docs:
        name = doc.relative_to(target).as_posix() if target.is_dir() else doc.name
        checked = check(doc)
        if checked is None:
            unreadable.append(name)
            warnings.append(f"읽을 수 없음: `{name}` — UTF-8 · UTF-16(BOM) · CP949 가 아니다(BOM 없는 UTF-16 등). 대조하지 않았다")
            summary.append(f"| `{name}` | 읽을 수 없음 | " + " | ".join("-" for _ in ORDER) + " | - | - |")
            continue
        results, head_hashes, missed = checked
        c = Counter(r["verdict"] for r in results)
        total.update(c)
        missed_all += [f"`{name}` {x}" for x in missed]
        hint = " ".join(f"`{h}`" for h in head_hashes) or "없음"
        if head_hashes and shas["--base"] not in {commit(h) for h in head_hashes}:
            hint += " (주의: --base 가 후보에 없음)"
            warnings.append(f"주의: `{name}` 머리의 기준 해시 후보({', '.join(head_hashes)})에 --base `{a.base}` 가 없다")
        summary.append(f"| `{name}` | {len(results)} | " + " | ".join(str(c.get(k, 0)) for k in ORDER) + f" | {len(missed)} | {hint} |")
        shown = [r for r in results if a.all or r["verdict"] != "OK"]
        if shown:
            out += ["", f"## `{name}`", "", "| 문서 줄 | 인용 | 파일 출처 | 판정 | 비고 | 문서 줄 원문 |", "|---|---|---|---|---|---|"]
            out += [f"| {r['line']} | `{r['file']}` L{r['start']} | {r['src']} | {r['verdict']} | {r['note']} | {r['text']} |" for r in shown]
        moved = [r for r in results if r["new"]]
        if moved:
            out += ["", f"### 치환 목록 — `{name}` (이동 {len(moved)}건 · 자동 적용 안 함)", "", "| 문서 줄 | 옛 표기 | 새 표기 |", "|---|---|---|"]
            out += [f"| {r['line']} | `{r['old']}` | `{r['new']}` |" for r in moved]
            fixes += [{k: r[k] for k in ("doc", "line", "old", "new", "file")} for r in moved]

    if missed_all:
        out += ["", f"## 인식 못한 인용 후보 {len(missed_all)}건 (확장자 목록 밖 — 합계에 없음)", ""]
        out += [f"- {x}" for x in missed_all[:50]] + ([f"- …외 {len(missed_all) - 50}"] if len(missed_all) > 50 else [])
    label = f"`{target}`" if target.is_dir() else f"`{target.name}`"
    head = [f"# 라인 근거 대조 — {label}", ""]
    head += [f"> **{w}**" for w in warnings] + ([""] if warnings else [])
    head += [f"기준 `{a.base}` → 현재 {head_desc} · 문서 {len(docs)}개 · 합계 {sum(total.values())} · "
             + (" · ".join(f"{k} {total[k]}" for k in ORDER if total[k]) or "인용 0건")
             + (f" · 인식 못한 후보 {len(missed_all)}" if missed_all else ""), "", *summary]
    text = "\n".join(head + out) + "\n"
    for w in warnings:
        print(w, file=sys.stderr)
    if a.json:
        Path(a.json).write_text(json.dumps(fixes, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
        print(a.out)
    print("합계", sum(total.values()), {k: total[k] for k in ORDER if total[k]})
    if not a.out:
        print(text)
    if unreadable:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
