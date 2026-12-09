# -*- coding: utf-8 -*-
"""코드 변경 경위 조사 — 파일(또는 라인 범위·함수·문자열)의 커밋 이력 + (있으면) GitHub 이슈·PR 제목을 시간순 표로.

사용:
  python code_history.py <파일> [--lines 120,160 | --func 함수명 | --pick "문자열"]
                         [--rev 브랜치·커밋] [--max 30] [--repo 저장소] [--out 결과.md] [--no-issues]

  --func   Delphi(.pas .dpr .inc)·C 계열(.cs .cpp .h ...) 함수 범위를 스크립트가 계산해 -L 시작,끝 으로 넘긴다.
           찾은 범위는 결과 머리에 적힌다(오버로드는 범위 여러 개).
  --pick   문자열이 추가·삭제된 커밋(git log -S). <파일> 자리에 폴더를 줘도 된다.
  --rev    체크아웃을 바꾸지 않고 다른 브랜치·커밋 기준으로 조회(기본 HEAD).

종료 코드: 0 정상 · 1 git 오류·함수 못 찾음·인자 오류·지원 안 하는 --func 대상 · 2 이력 0건 또는 그 리비전에 경로 없음
이슈: 커밋 메시지의 `#번호` 를 이슈·PR 번호로 본다. GitHub CLI(`gh`)가 있고 로그인돼 있으면 제목·상태·마일스톤을 조회하고,
      없거나 실패하면 번호만 남긴다. --no-issues 는 조회를 건너뛴다.
읽기만 한다 — git·GitHub 어디에도 쓰지 않는다.
"""
import argparse, json, re, shutil, subprocess, sys
from pathlib import Path

for s in (sys.stdout, sys.stderr):
    try:
        s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

MARK = "\x1dCOMMIT\x1d"
PAS_EXT = (".pas", ".dpr", ".inc")
C_EXT = (".cs", ".c", ".cc", ".cpp", ".cxx", ".c++", ".h", ".hh", ".hpp", ".hxx", ".java", ".js", ".jsx", ".ts", ".tsx",
         ".go", ".kt", ".kts", ".swift", ".scala", ".rs", ".php", ".m", ".mm", ".dart")
PAS_HEAD = r"(?:class\s+)?(?:procedure|function|constructor|destructor)\b"
C_SKIP = {"return", "await", "throw", "new", "else", "yield", "case", "goto", "using"}


def run_git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), "-c", "core.quotepath=false", *args], capture_output=True)


def git(repo, *args):
    r = run_git(repo, *args)
    if r.returncode != 0:
        raise SystemExit("git 실패: " + r.stderr.decode("utf-8", "replace").strip())
    return r.stdout.decode("utf-8", "replace")


def decode(raw):
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp949", "replace")


def split_lines(text):
    # git 은 LF 로만 줄을 센다. str.splitlines 는 홀로 있는 CR 도 줄로 세서 -L 번호가 밀린다
    lines = [l[:-1] if l.endswith("\r") else l for l in text.split("\n")]
    if lines and lines[-1] == "" and text.endswith("\n"):
        lines.pop()
    return lines


PAS_TOKEN = re.compile(r"\{|\(\*|//|'|[A-Za-z_]\w*|[=:;]")
PAS_OPEN = {"begin", "asm", "try", "case", "record", "object"}
PAS_ROUTINE = {"procedure", "function", "constructor", "destructor"}


def pascal_tokens(lines, i, pos):
    state = None
    for ln in range(i, len(lines)):
        text, k = lines[ln], (pos if ln == i else 0)
        while k < len(text):
            if state == "{":
                e = text.find("}", k)
                if e < 0:
                    break
                state, k = None, e + 1
                continue
            if state == "(*":
                e = text.find("*)", k)
                if e < 0:
                    break
                state, k = None, e + 2
                continue
            m = PAS_TOKEN.search(text, k)
            if not m:
                break
            t = m.group(0)
            if t == "//":
                break
            if t in ("{", "(*"):
                state, k = t, m.end()
                continue
            if t == "'":
                e = text.find("'", m.end())
                k = len(text) if e < 0 else e + 1
                continue
            yield ln, t.lower()
            k = m.end()


def pascal_end(lines, i, pos):
    opens, nested, prev = [], 0, ""
    for ln, t in pascal_tokens(lines, i, pos):
        if not opens:
            if t in ("forward", "external"):
                if nested == 0:
                    return None
                nested -= 1
            elif t in PAS_ROUTINE and prev not in ("=", ":"):
                nested += 1
            elif t in ("initialization", "finalization", "implementation"):
                return None
        if t in PAS_OPEN and not (t == "object" and prev == "of"):
            opens.append(t)
        elif t == "end" and opens:
            opener = opens.pop()
            if not opens and opener in ("begin", "asm"):
                if nested == 0:
                    return ln
                nested -= 1
        prev = t
    return None


def pascal_ranges(lines, name):
    impl = next((i for i, l in enumerate(lines) if re.match(r"\s*implementation\b", l, re.I)), -1)
    head = re.compile(rf"\s*{PAS_HEAD}\s+(?:[\w.]+\.)?{re.escape(name)}\b", re.I)
    out = []
    for i in range(impl + 1, len(lines)):
        m = head.match(lines[i])
        if not m:
            continue
        e = pascal_end(lines, i, m.end())
        if e is not None:
            out.append((i + 1, e + 1))
    return out


def c_ranges(lines, name):
    sig = re.compile(rf"^\s*(?P<pre>[\w<>\[\],.?:*&~ \t]+?)[ \t*&]+(?:\w+(?:::|\.))?{re.escape(name)}\s*(?:<[^>()]*>)?\s*\(")
    last = len(lines) - 1
    out = []
    for i, line in enumerate(lines):
        m = sig.match(line)
        pre = m.group("pre").split() if m else []
        if not pre or pre[0] in C_SKIP:
            continue
        depth, seen, kind, j, k = 0, False, None, i, m.end() - 1
        while j <= last and j < i + 40 and kind is None:
            text = lines[j]
            while k < len(text):
                ch = text[k]
                if ch == "(":
                    depth, seen = depth + 1, True
                elif ch == ")":
                    depth -= 1
                elif seen and depth == 0:
                    if ch == "{":
                        kind = "block"
                    elif ch == ";":
                        kind = "decl"
                    elif text.startswith("=>", k):
                        kind = "expr"
                    if kind:
                        break
                k += 1
            if kind is None:
                j, k = j + 1, 0
        if kind == "expr":
            e = j
            while e < last and ";" not in lines[e][(k if e == j else 0):]:
                e += 1
            out.append((i + 1, e + 1))
        elif kind == "block":
            out.append((i + 1, block_end(lines, j, k) + 1))
    return out


STR_OPEN = (('$@"', "iv"), ('@$"', "iv"), ('"""', "raw"), ('$"', "i"), ('@"', "v"), ('"', "s"), ("'", "c"))


def block_end(lines, e, pos):
    # 문자열·문자 리터럴·주석·보간 구멍 안의 중괄호는 세지 않는다 (RTF 파서처럼 '{' 를 다루는 코드에서 범위가 틀어진다)
    braces, stack, last = 0, [], len(lines) - 1
    while True:
        text, n = lines[e], len(lines[e])
        while pos < n:
            ch, two = text[pos], text[pos:pos + 2]
            top = stack[-1] if stack else None
            if top == "block":
                if two == "*/":
                    stack.pop()
                    pos += 1
            elif top == "raw":
                if text.startswith('"""', pos):
                    stack.pop()
                    pos += 2
            elif top in ("s", "c", "i", "v", "iv"):
                verbatim = top in ("v", "iv")
                if not verbatim and ch == "\\":
                    pos += 1
                elif verbatim and two == '""':
                    pos += 1
                elif top in ("i", "iv") and two in ("{{", "}}"):
                    pos += 1
                elif top in ("i", "iv") and ch == "{":
                    stack.append(0)
                elif ch == ('"' if top != "c" else "'"):
                    stack.pop()
            else:
                if two == "//":
                    break
                if two == "/*":
                    stack.append("block")
                    pos += 2
                    continue
                opened = next(((s, kind) for s, kind in STR_OPEN if text.startswith(s, pos)), None)
                if opened:
                    stack.append(opened[1])
                    pos += len(opened[0])
                    continue
                if isinstance(top, int):
                    if ch == "{":
                        stack[-1] += 1
                    elif ch == "}":
                        if top == 0:
                            stack.pop()
                        else:
                            stack[-1] -= 1
                elif ch == "{":
                    braces += 1
                elif ch == "}":
                    braces -= 1
                    if braces == 0:
                        return e
            pos += 1
        cut = next((k for k, x in enumerate(stack) if x in ("s", "c", "i")), None)
        if cut is not None:
            del stack[cut:]
        if e >= last:
            return e
        e, pos = e + 1, 0


def issue_subject(repo, num, cache):
    """GitHub 이슈·PR 제목 조회. gh 가 없거나 한 번 실패하면 이후 조회를 건너뛴다(None)."""
    if num in cache:
        return cache[num]
    if cache.get("off") or not shutil.which("gh"):
        cache["off"] = True
        return None
    try:
        r = subprocess.run(["gh", "api", f"repos/{{owner}}/{{repo}}/issues/{num}"], cwd=repo, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=20)
        if r.returncode != 0:
            if "404" in r.stderr or "Not Found" in r.stdout:
                cache[num] = ("(해당 번호 없음)", "", "")
                return cache[num]
            cache["off"] = True
            return None
        d = json.loads(r.stdout)
        kind = "PR" if d.get("pull_request") else ""
        cache[num] = (d.get("title", ""), " ".join(x for x in (kind, d.get("state", "")) if x), (d.get("milestone") or {}).get("title", ""))
    except Exception:
        cache["off"] = True
        return None
    return cache[num]


def cell(text):
    return " ".join(str(text).split()).replace("|", "\\|")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--lines", help="시작,끝 (예: 120,160)")
    ap.add_argument("--func", help="함수·메서드 이름 (범위는 스크립트가 계산)")
    ap.add_argument("--pick", help="이 문자열을 추가·삭제한 커밋 (git log -S)")
    ap.add_argument("--rev", default="HEAD", help="조회 기준 브랜치·커밋 (기본 HEAD)")
    ap.add_argument("--max", type=int, default=30)
    ap.add_argument("--repo")
    ap.add_argument("--out")
    ap.add_argument("--no-issues", action="store_true", help="이슈·PR 제목 조회를 건너뛴다")

    def arg_error(msg):  # argparse 기본은 2 라서 "이력 0건"(2)과 구분되지 않는다
        ap.print_usage(sys.stderr)
        print(f"{ap.prog}: error: {msg}", file=sys.stderr)
        sys.exit(1)

    ap.error = arg_error
    a = ap.parse_args()
    if sum(bool(x) for x in (a.lines, a.func, a.pick)) > 1:
        raise SystemExit("--lines · --func · --pick 은 하나만 쓴다")

    f = Path(a.file)
    if not f.is_absolute() and a.repo:
        f = Path(a.repo) / f
    f = f.resolve()
    # 폴더(저장소 루트 포함)를 주면 그 폴더에서 저장소를 찾는다 — 부모로 올라가면 루트의 부모는 저장소 밖이다
    start = Path(a.repo).resolve() if a.repo else (f if f.is_dir() else f.parent)
    while not start.exists() and start != start.parent:
        start = start.parent
    repo = Path(git(start, "rev-parse", "--show-toplevel").strip()).resolve()
    try:
        rel = f.relative_to(repo).as_posix()
    except ValueError:
        raise SystemExit(f"`{f}` 은 저장소 `{repo}` 밖이다 — --repo 를 확인한다")

    if run_git(repo, "rev-parse", "--verify", "--quiet", a.rev + "^{commit}").returncode != 0:
        raise SystemExit(f"git 실패: 리비전 `{a.rev}` 을 찾을 수 없다")
    # 저장소 루트는 rel 이 "." 인데 `rev:.` 은 git 이 받지 않는다 — 루트 트리는 `rev:` 로 확인한다(log 의 `-- .` 은 저장소 전체)
    if run_git(repo, "cat-file", "-e", f"{a.rev}:{'' if rel == '.' else rel}").returncode != 0:
        hint = ("작업 트리에는 있다 · 아직 커밋하지 않은 새 파일이면 이력이 없다 · 다른 리비전을 보려던 것이면 --rev 를 확인한다"
                if f.exists() else "다른 브랜치 파일이면 --rev <브랜치> 로 지정한다")
        print(f"경고: `{a.rev}` 에 `{rel}` 이 없다 — {hint}", file=sys.stderr)
        raise SystemExit(2)

    fmt = f"--format={MARK}%H%x1f%ad%x1f%an%x1f%P%x1f%s%x1f%b%x1e"
    common = ["--date=short", fmt, f"-n{a.max + 1}"]
    note = ""
    if a.func:
        if not rel.lower().endswith(PAS_EXT + C_EXT):
            raise SystemExit(f"--func 는 Delphi·C 계열(중괄호) 파일만 지원한다 — `{rel}` 은 --lines 로 범위를 준다")
        lines = split_lines(decode(run_git(repo, "show", f"{a.rev}:{rel}").stdout))
        ranges = (pascal_ranges if rel.lower().endswith(PAS_EXT) else c_ranges)(lines, a.func)
        if not ranges:
            raise SystemExit(f"함수 `{a.func}` 의 구현부를 `{rel}` 에서 찾지 못했다 — --lines 로 범위를 직접 준다")
        spec = [x for s, e in ranges for x in ("-L", f"{s},{e}:{rel}")]
        raw = git(repo, "log", a.rev, *spec, *common)
        note = "함수 범위 " + " · ".join(f"L{s}-L{e}" for s, e in ranges) + " (스크립트 계산 — 어긋나면 --lines)"
        scope = f"{rel} {a.func}"
    elif a.lines:
        raw = git(repo, "log", a.rev, "-L", f"{a.lines}:{rel}", *common)
        scope = f"{rel} L{a.lines}"
    elif a.pick:
        raw = git(repo, "log", a.rev, "-S", a.pick, *common, "--", rel)
        scope = f"{rel} -S `{a.pick}`"
    else:
        raw = git(repo, "log", a.rev, "--follow", *common, "--", rel)
        scope = rel

    rows, seen = [], set()
    for chunk in raw.split(MARK)[1:]:
        head = chunk.split("\x1e", 1)[0]
        h, date, author, parents, subj, body = (head.split("\x1f") + [""] * 6)[:6]
        if h in seen:
            continue
        seen.add(h)
        main_nums = sorted(set(re.findall(r"(?<![\w&])#(\d{1,7})(?![\w])", subj)), key=int)
        body_nums = [n for n in sorted(set(re.findall(r"(?<![\w&])#(\d{1,7})(?![\w])", body)), key=int) if n not in main_nums]
        rows.append((date, h[:10], author, subj, len(parents.split()) > 1, main_nums, body_nums))
    truncated = len(rows) > a.max
    rows = rows[: a.max]

    if not rows:
        print(f"경고: `{a.rev}` 기준 `{scope}` 이력 0건", file=sys.stderr)
        raise SystemExit(2)

    cache, table = ({"off": True} if a.no_issues else {}), []
    for date, h, author, subj, merge, main_nums, body_nums in reversed(rows):
        title = ("(병합) " if merge else "") + cell(subj)
        if not main_nums and not body_nums:
            table.append(f"| {date} | `{h}` | {cell(author)} | 이슈 없음 | | | {title} |")
            continue
        for n, tag in [(n, "") for n in main_nums] + [(n, " (본문 언급)") for n in body_nums]:
            info = issue_subject(repo, n, cache)
            if info:
                rt, st = cell(info[0]), " · ".join(cell(x) for x in info[1:] if x)
            else:
                rt, st = "(조회 안 함)", ""
            table.append(f"| {date} | `{h}` | {cell(author)} | #{n}{tag} | {rt} | {st} | {title} |")

    out = [f"# 변경 경위 — `{scope}`", "",
           f"저장소 `{repo}` · 기준 `{a.rev}` · 커밋 {len(rows)}건 · 행 {len(table)}개 · 오래된 것부터"]
    if note:
        out.append(note)
    if truncated:
        out.append(f"**잘림**: 더 오래된 이력이 있다 — 처음 들어간 커밋을 보려면 `--max` 를 {a.max} 보다 늘린다")
    out += ["", "| 일시 | 커밋 | 작성자 | 이슈 | 이슈 제목 (원문) | 상태·버전 | 커밋 제목 |", "|---|---|---|---|---|---|---|"]
    text = "\n".join(out + table) + "\n"
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
        print(a.out, f"커밋 {len(rows)}건" + (" (잘림)" if truncated else ""))
    else:
        print(text)


if __name__ == "__main__":
    main()
