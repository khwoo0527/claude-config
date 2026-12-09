# -*- coding: utf-8 -*-
"""개인 스킬 기계 점검. 읽기 전용(스킬 파일을 고치지 않는다. 쓰는 곳은 --json 파일뿐이다).

사용: python -I -X utf8 skill_scan.py [--only 이름,이름] [--json 결과.json] [--skills-dir 폴더] [--source 폴더]
        [--overlay 이름=사본폴더] [--prefix khw_] [--memory-dir 폴더] [--stale-days 90]
기본:
  --skills-dir  이 스크립트가 들어 있는 스킬의 상위 폴더(설치된 곳에서 돌리면 설치된 스킬 전부 ·
                원본 저장소에서 돌리면 원본 스킬 전부). 실행 폴더(cwd)와 무관하다.
  --source      ~/.claude/skill-tune/state.json 의 source_skills. 있으면 설치본과 원본의 차이를 함께 본다.
  금지어        ~/.claude/skill-tune/private_terms.txt (정규식 · 한 줄에 하나). 원본(git) 폴더의 스킬 전부(접두 밖 포함)에서 찾는다.
                "출처" 줄도 본다(걸리면 "출처 줄" 표시). 적중은 "금지어 #목록 줄번호"로만 내고 낱말·줄 내용은 내지 않는다.
  메모리        ~/.claude/projects/*/memory 전부(같은 문장이 스킬과 메모리에 둘 다 있는지만 본다)
--overlay       설치된 스킬 대신 사본 폴더를 읽는다(수정안을 적용하기 전에 사본으로 확인할 때).
하는 일: 사람이 읽고 판단할 **후보**를 줄 번호와 함께 모은다. 지워도 되는지는 판정하지 않는다.
         다른 스킬 폴더(프로젝트 · 플러그인 스킬)는 읽지 않는다.
종료코드: 0 실행 완료(후보 수는 출력 첫 줄) · 2 입력 오류
"""
import argparse, datetime, hashlib, json, os, re, sys
from collections import defaultdict
from pathlib import Path

for s in (sys.stdout, sys.stderr):
    try:
        s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HOME = Path.home() / ".claude"
TUNE = HOME / "skill-tune"
TEXT_EXT = {".md", ".json", ".txt"}
SCRIPT_EXT = {".ps1": "ps1", ".py": "py", ".mjs": "js", ".js": "js", ".sh": "sh"}
SCAN_EXT = TEXT_EXT | set(SCRIPT_EXT)
DATE_RE = re.compile(r"20\d\d-\d\d-\d\d|20\d{6}\b")
CHECKED_RE = re.compile(
    r"(20\d\d)-(\d\d)(?:-(\d\d))?\s*(?:에\s*)?(?:확인|실측|검증|시험)"
    r"|(?:확인|실측|검증|시험)[^\n]{0,12}?(20\d\d)-(\d\d)(?:-(\d\d))?")
ISSUE_RE = re.compile(r"(?<![#\w])#\d{6}(?![#\d])")
STATE_RE = re.compile(r"미확인|현재 위치")
CUE_RE = re.compile(r"실측|선례|실사례|J-\d+|함정 ?#\d|feedback_|reference_|project_|20\d\d-\d\d(?:-\d\d)?\s*(?:에\s*)?확인")
EMPH_RE = {
    "꼬리표": re.compile(r"\[(필수|생략 금지|정지점|우선)[^\]]*\]"),
    "반드시·절대": re.compile(r"반드시|절대|예외 없음"),
    "대문자 강조": re.compile(r"\b(MUST|NEVER|ALWAYS|CRITICAL|IMPORTANT)\b"),
    "굵은 글씨": re.compile(r"\*\*[^*]+\*\*"),
}
ABS_RE = re.compile(r"(?<![A-Za-z])([A-Z]:[\\/][^\s`\"'<>|*?)(\]]+)")
SPAN_RE = re.compile(r"[`\"]([A-Z]:[\\/][^`\"]+)[`\"]")
FIXED_INSTALL_RE = re.compile(r"(?:\$env:USERPROFILE|\$HOME|%USERPROFILE%|~)[\\/]\.claude[\\/]skills[\\/]([A-Za-z0-9_-]+)[\\/]([^\s`\"'<>|*?)(\]]+)")
SKILL_DIR_RE = re.compile(r"\$\{CLAUDE_SKILL_DIR\}[\\/]([^\s`\"'<>|*?)(\]]+)")
SKILL_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_\\/])(khw_[a-z0-9_]+)\b")
REL_RE = re.compile(r"`((?:scripts|references|assets)[\\/][^`\s]+)`")
SCRIPT_NAME_RE = re.compile(r"[\w.-]+\.(?:ps1|py|mjs|js|sh)\b")
FLAG_RE = re.compile(r"(?<![\w-])(--[A-Za-z][\w-]*|-[A-Za-z]\w+)")
QUOTE_RE = re.compile(r'"([^"]{2,40})"')
WORD_RE = re.compile(r"[가-힣A-Za-z]{2,}")
PLACEHOLDER = set("{}<>…$%#~*")
COMMON_FLAGS = {"whatif", "verbose", "debug", "confirm", "erroraction", "noprofile", "executionpolicy", "file",
                "i", "x", "m", "c", "command", "h", "help", "encoding", "path", "literalpath", "pattern", "first",
                "wait", "passthru", "workingdirectory", "argumentlist", "filepath", "raw", "recurse", "force", "utf8"}
STOP_WORDS = {"요청", "사용", "스킬", "해줘", "해봐", "어디", "이거", "코드", "문서", "확인", "작업", "있어", "이렇게"}


def read(path):
    raw = Path(path).read_bytes()
    try:
        return raw.decode("utf-8-sig"), raw[:3] == b"\xef\xbb\xbf"
    except UnicodeDecodeError:
        return raw.decode("cp949", "replace"), False


def files_of(d):
    return [p for p in Path(d).rglob("*") if p.is_file() and "__pycache__" not in p.parts]


def split_frontmatter(text):
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, lines
    meta, key = {}, None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return meta, lines[i + 1:]
        m = re.match(r"^([A-Za-z_-]+):\s*(.*)$", lines[i])
        if m:
            key = m.group(1)
            meta[key] = m.group(2).strip()
        elif key and lines[i].startswith((" ", "\t")):
            meta[key] = (meta[key] + " " + lines[i].strip()).strip()
    return {}, lines


def norm(line):
    s = re.sub(r"[`*_>#|\-\[\]()·:.,\s\"']", "", line)
    return s if len(s) >= 28 else ""


def cut(s, n=110):
    s = s.strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def doc_lines(text):
    """(줄 번호, 원문, 코드 블록 안인가). 코드 블록 안의 날짜 · 번호는 대개 명령 예시라 상태로 세지 않는다."""
    fenced = False
    for n, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
            yield n, line, True
        else:
            yield n, line, fenced


def abs_paths(line):
    """절대 경로와 존재 여부. 따옴표 · 백틱 안은 공백이 든 경로로 본다."""
    out, used = [], []
    for m in SPAN_RE.finditer(line):
        used.append(m.span())
        span = m.group(1).strip()
        cands = [span] + [span[:i] for i, ch in enumerate(span) if ch == " "]
        out.append((span, any(Path(c.rstrip(".,;:\\/")).exists() for c in cands if c)))
    for m in ABS_RE.finditer(line):
        if any(a <= m.start() < b for a, b in used):
            continue
        p = m.group(1).rstrip(".,;:)")
        ok = Path(p).exists()
        if not ok and line[m.end():].startswith(" ") and Path(p).parent.is_dir():
            ok = any(x.name.startswith(Path(p).name + " ") for x in Path(p).parent.iterdir())
        out.append((p, ok))
    return [(p, ok) for p, ok in out
            if not (set(p) & PLACEHOLDER) and "..." not in p and not re.search(r"\\\\", p)]


def in_doc_block(lines, lang):
    """스크립트 줄마다 도움말 · 주석 안인가(사용법 예시의 경로를 하드코딩으로 세지 않으려고)."""
    flags, block = [], False
    for line in lines:
        s = line.strip()
        if lang == "py":
            q = s.count('"""') + s.count("'''")
            inside = block or q > 0 or s.startswith("#")
            if q % 2 == 1:
                block = not block
        elif lang == "ps1":
            if "<#" in s:
                block = True
            inside = block or s.startswith("#")
            if "#>" in s:
                block = False
        else:
            inside = s.startswith(("//", "#", "*", "/*"))
        flags.append(inside)
    return flags


def function_bodies(text, lang):
    """함수 이름 → 본문 해시. 같은 이름이 실제로 같은 코드인지 가른다.
    본문 끝은 다음 함수가 아니라 들여쓰기(py) · 0열의 닫는 중괄호(ps1)로 자른다 —
    마지막 함수 뒤의 모듈 수준 코드가 본문에 섞이면 같은 함수가 "다르다"로 나온다."""
    rx = re.compile(r"^function\s+([\w-]+)" if lang == "ps1" else r"^def\s+(\w+)", re.I)
    lines = text.splitlines(keepends=True)
    out = {}
    for i, line in enumerate(lines):
        m = rx.match(line)
        if not m:
            continue
        j = i + 1
        if lang == "ps1":
            # 한 줄 함수(중괄호가 그 줄에서 닫힘)는 그 줄이 본문이다
            if line.count("{") == 0 or line.count("{") > line.count("}"):
                while j < len(lines) and not lines[j].startswith("}"):
                    j += 1
                j = min(j + 1, len(lines))
        else:
            # 빈 줄 · 들여쓴 줄 · 0열의 닫는 괄호(여러 줄 인자 목록)까지가 본문이다
            while j < len(lines) and (not lines[j].strip() or lines[j][0] in " \t)]}"):
                j += 1
        body = re.sub(r"\s+", "", "".join(lines[i:j]))[:4000]
        out[m.group(1)] = hashlib.md5(body.encode("utf-8", "replace")).hexdigest()[:8]
    return out


def scan_skill(d, name, ctx):
    r = {"name": name, "managed": name in ctx["managed"], "findings": defaultdict(list)}
    f = r["findings"]
    text, _ = read(d / "SKILL.md")
    meta, body = split_frontmatter(text)
    desc = meta.get("description", "")
    r.update(lines=len(text.splitlines()), body_words=len(" ".join(body).split()),
             desc_chars=len(desc) + len(meta.get("when_to_use", "")), keys=sorted(meta), desc=desc)
    if not meta:
        f["구조"].append("머리말(frontmatter)을 읽지 못함 — 설명문이 목록에 안 실린다")
    if meta.get("name") and meta["name"] != name:
        f["구조"].append(f"name '{meta['name']}' 이 폴더 이름과 다름")
    if r["lines"] >= 500:
        f["구조"].append(f"SKILL.md {r['lines']}줄 — 500줄 미만 권장")
    if r["desc_chars"] > 1536:
        f["구조"].append(f"설명문 {r['desc_chars']}자 — 목록에서 1,536자로 잘린다")
    if re.search(r"\(출처 |MIT|License", desc):
        f["구조"].append("설명문에 출처·라이선스 문구 — 발동에 기여하지 않고 항상 실린다")

    files = files_of(d)
    docs = [p for p in files if p.suffix.lower() in TEXT_EXT]
    scripts = [p for p in files if p.suffix.lower() in SCRIPT_EXT]
    r["refs"], r["scripts"] = len(docs) - 1, len(scripts)
    doc_text = {p: read(p)[0] for p in docs}
    joined = "\n".join(doc_text.values())
    for p in files:
        if (p.name == "SKILL.md" and p.parent == d) or p.name.upper().startswith("LICENSE"):
            continue
        parent = p.parent.name
        by_folder = parent not in {d.name, "scripts", "references", "assets"} and re.search(
            rf"{re.escape(parent)}[\\/]", joined)
        if p.name not in joined and not by_folder:
            f["고아 파일"].append(f"{p.relative_to(d)} — 어느 문서에서도 이름이 안 나온다")
    for p in docs:
        if p.name != "SKILL.md" and len(doc_text[p].splitlines()) > 300:
            f["구조"].append(f"{p.relative_to(d)} {len(doc_text[p].splitlines())}줄 — 목차가 있는지 확인")

    emph, cues = {k: 0 for k in EMPH_RE}, []
    today, stale = ctx["today"], ctx["stale_days"]
    for p, t in doc_text.items():
        rel = str(p.relative_to(d))
        is_md = p.name == "SKILL.md" and p.parent == d
        for n, line, fenced in doc_lines(t):
            loc = f"{rel}:{n}"
            for m in REL_RE.finditer(line):
                target = m.group(1).replace("\\", "/")
                if "{" in target or (d / target).exists():
                    continue
                others = sorted(o for o, od in ctx["all"].items() if o != name and (od / target).exists())
                if others and any(o in line for o in others):
                    continue
                f["깨진 참조"].append(f"{loc} `{m.group(1)}` 없음" + (f" (같은 경로가 {', '.join(others)} 에 있다)" if others else ""))
            for m in SKILL_DIR_RE.finditer(line):
                sub = m.group(1).rstrip(".,;:)").replace("\\", "/")
                if not (set(sub) & PLACEHOLDER) and not (d / sub).exists():
                    f["깨진 참조"].append(f"{loc} ${{CLAUDE_SKILL_DIR}}/{sub} 없음")
            for m in FIXED_INSTALL_RE.finditer(line):
                owner, sub = m.group(1), m.group(2).rstrip(".,;:)").replace("\\", "/")
                f["고정 설치 경로"].append(f"{loc} {owner}/{cut(sub, 50)} — 설치 위치가 바뀌면 깨진다"
                                       + (" · `${CLAUDE_SKILL_DIR}` 로" if owner == name else " · 다른 스킬은 이름으로 안내"))
                if owner in ctx["all"] and not set(sub) & PLACEHOLDER and not (ctx["all"][owner] / sub).exists():
                    f["깨진 참조"].append(f"{loc} {owner}/{sub} 없음")
            for m in SKILL_TOKEN_RE.finditer(line):
                tok = m.group(1)
                if tok.endswith("_"):
                    continue
                if tok not in ctx["all"]:
                    f["깨진 참조"].append(f"{loc} 스킬 `{tok}` 없음")
                elif r["managed"] and tok not in ctx["managed"]:
                    f["원본 밖 스킬 의존"].append(f"{loc} `{tok}` 는 원본 저장소에 없는 스킬이다 — 다른 설치 위치에는 없다")
            for path, ok in abs_paths(line):
                if ctx["user"] and ctx["user"].lower() in path.lower():
                    f["개인 경로"].append(f"{loc} {cut(path, 80)}")
                if not ok:
                    f["없는 경로"].append(f"{loc} {cut(path, 80)}")
            m = CHECKED_RE.search(line)
            if m and not fenced:
                g = [x for x in m.groups() if x]
                try:
                    when = datetime.date(int(g[0]), int(g[1]), int(g[2]) if len(g) > 2 else 1)
                    if (today - when).days > stale:
                        f["확인일 경과"].append(f"{loc} {(today - when).days}일 전 — {cut(line, 90)}")
                except ValueError:
                    pass
            elif is_md and not fenced and not line.lstrip().startswith("출처"):
                bare = re.sub(r"`[^`]*`", "", line)
                if DATE_RE.search(bare) or STATE_RE.search(bare):
                    f["날짜·가변 상태"].append(f"{loc} {cut(line)}")
                elif ISSUE_RE.search(bare):
                    f["이슈 번호"].append(f"{loc} {cut(line)}")
            if is_md:
                if CUE_RE.search(line):
                    cues.append(n)
                for k, rx in EMPH_RE.items():
                    emph[k] += len(rx.findall(line))
            names = list(SCRIPT_NAME_RE.finditer(line))
            for i, sm in enumerate(names):
                sname = sm.group(0)
                end = names[i + 1].start() if i + 1 < len(names) else len(line)
                tail = re.split(r"[|;]", line[sm.end():end])[0]
                owner = next((o for o in ctx["all"] if re.search(rf"{o}[\\/]scripts[\\/]{re.escape(sname)}", line)), name)
                source = ctx["sources"].get(owner, {}).get(sname)
                if source is None:
                    continue
                for fl in FLAG_RE.findall(tail):
                    key = fl.lstrip("-").lower()
                    if key not in COMMON_FLAGS and key not in source:
                        f["문서↔스크립트"].append(f"{loc} `{fl}` 가 {owner}/{sname} 에 없다")
    r["emphasis"], r["cue_lines"] = emph, cues

    r["functions"] = {}
    for p in scripts:
        t, bom = read(p)
        rel, lang = str(p.relative_to(d)), SCRIPT_EXT[p.suffix.lower()]
        if lang == "ps1" and not bom and re.search(r"[^\x00-\x7f]", t):
            f["스크립트"].append(f"{rel} 한글이 있는데 BOM 이 없다 — PowerShell 5.1 에서 깨진다")
        lines = t.splitlines()
        for n, (line, doc) in enumerate(zip(lines, in_doc_block(lines, lang)), 1):
            if doc:
                continue
            if ABS_RE.search(line):
                f["스크립트 경로"].append(f"{rel}:{n} {cut(line, 90)}")
            if ctx["user"] and re.search(rf"\b{re.escape(ctx['user'])}\b", line, re.I):
                f["스크립트 경로"].append(f"{rel}:{n} 사용자명 하드코딩")
            for m in re.finditer(r"khw_[a-z0-9_]+", line):
                if m.group(0) != name and m.group(0) in ctx["all"] and re.search(r"[\\/]", line):
                    f["스킬 간 의존"].append(f"{rel}:{n} → {m.group(0)}")
        r["functions"][rel] = function_bodies(t, lang)

    if r["managed"] and ctx["terms"]:
        hits = term_hits(ctx["source_dirs"].get(name, d), ctx["terms"])
        if hits:
            f["금지어(원본)"] += hits

    r["findings"] = {k: sorted(set(v)) for k, v in f.items()}
    r["doc_lines"] = {str(p.relative_to(d)): t.splitlines() for p, t in doc_text.items()}
    return r


def term_hits(src, terms):
    """금지어 적중 위치. 금지어 원문도 그 줄 내용도 내지 않는다(결과가 저장소·대화로 나가면 목록이 새어 나간다).
    terms = [(private_terms.txt 줄 번호, 정규식)]. "출처" 줄도 본다 — 걸리면 "출처 줄"로 표시만 한다."""
    out = []
    for p in files_of(src):
        if p.suffix.lower() not in SCAN_EXT:
            continue
        for n, line in enumerate(read(p)[0].splitlines(), 1):
            hit = [f"금지어 #{k}" for k, t in terms if t.search(line)]
            if hit:
                out.append(f"{p.relative_to(src)}:{n} {', '.join(hit)}" + (" (출처 줄)" if line.lstrip().startswith("출처") else ""))
    return out


def triggers(desc, prefix="khw_"):
    words = set()
    for q in QUOTE_RE.findall(desc):
        if q.startswith(prefix):
            continue
        words |= set(WORD_RE.findall(q))
    return words - STOP_WORDS


def cross(results, memory_dirs, prefix="khw_"):
    out = {"중복 문장": [], "설명문 겹침": [], "같은 이름의 함수": [], "메모리 겹침": []}
    seen = defaultdict(list)
    for r in results:
        for rel, lines in r["doc_lines"].items():
            for n, line in enumerate(lines, 1):
                k = norm(line)
                if k and not line.lstrip().startswith(("출처", "```")):
                    seen[k].append((r["name"], rel, n, line))
    for hits in seen.values():
        names = sorted({h[0] for h in hits})
        if len(names) >= 2:
            out["중복 문장"].append({"스킬": names, "문장": cut(hits[0][3], 90),
                                  "위치": [f"{a}/{b}:{c}" for a, b, c, _ in hits]})
    by_word = defaultdict(list)
    for r in results:
        for w in triggers(r["desc"], prefix):
            by_word[w].append(r["name"])
    for w, who in sorted(by_word.items(), key=lambda kv: -len(kv[1])):
        if len(who) >= 2:
            out["설명문 겹침"].append({"스킬": sorted(who), "발동 문구의 낱말": w})
    fn = defaultdict(list)
    for r in results:
        for rel, bodies in r["functions"].items():
            for fname, digest in bodies.items():
                if fname.lower() != "main":
                    fn[fname].append((r["name"], rel, digest))
    for fname, where in fn.items():
        names = sorted({w[0] for w in where})
        if len(names) >= 2:
            same = len({w[2] for w in where}) == 1
            out["같은 이름의 함수"].append({"스킬": names, "함수": fname, "본문": "같다" if same else "다르다",
                                       "위치": sorted(f"{a}/{b}" for a, b, _ in where)})
    out["같은 이름의 함수"].sort(key=lambda i: i["본문"] != "같다")
    for md_dir in memory_dirs:
        for p in sorted(Path(md_dir).glob("*.md")):
            for n, line in enumerate(read(p)[0].splitlines(), 1):
                k = norm(line)
                if k and k in seen:
                    out["메모리 겹침"].append({"스킬": sorted({h[0] for h in seen[k]}), "메모리": f"{p.name}:{n}",
                                           "위치": [f"{a}/{b}:{c}" for a, b, c, _ in seen[k]], "문장": cut(line, 90)})
    return out


def drift(installed, source):
    """설치본과 원본의 차이. 원본에 있는 스킬만 본다."""
    out = []
    for name, sd in sorted(source.items()):
        idir = installed.get(name)
        if idir is None:
            out.append({"스킬": [name], "상태": "원본에만 있음(설치 안 됨)"})
            continue
        sf = {p.relative_to(sd).as_posix(): p for p in files_of(sd)}
        inf = {p.relative_to(idir).as_posix(): p for p in files_of(idir)}
        changed = [k for k in sf if k in inf and sf[k].read_bytes() != inf[k].read_bytes()]
        missing = [k for k in sf if k not in inf]
        local = [k for k in inf if k not in sf]
        if changed or missing:
            out.append({"스킬": [name], "상태": "설치본이 원본과 다름", "다른 파일": changed, "설치 안 된 파일": missing})
        if local:
            out.append({"스킬": [name], "상태": "설치본에만 있는 파일(로컬 전용)", "파일": local})
    return out


def load_state():
    try:
        return json.loads((TUNE / "state.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


def fail(msg):
    print(msg, file=sys.stderr)
    return 2


def main():
    here = Path(__file__).resolve().parents[2]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skills-dir", default=str(here))
    ap.add_argument("--source", default="")
    ap.add_argument("--prefix", default="khw_")
    ap.add_argument("--only", default="")
    ap.add_argument("--overlay", action="append", default=[])
    ap.add_argument("--memory-dir", default="")
    ap.add_argument("--stale-days", type=int, default=90)
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    root = Path(a.skills_dir).resolve()
    if not root.is_dir():
        return fail(f"스킬 폴더 없음: {root}")
    if a.json and not Path(a.json).resolve().parent.is_dir():
        return fail(f"--json 을 쓸 폴더가 없다: {Path(a.json).resolve().parent}")

    def collect(base):
        found, no_md = {}, []
        for d in sorted(Path(base).iterdir()):
            if d.is_dir() and d.name.startswith(a.prefix):
                if (d / "SKILL.md").is_file():
                    found[d.name] = d
                else:
                    no_md.append(d.name)
        return found, no_md

    all_names, no_md = collect(root)
    if not all_names:
        return fail(f"'{a.prefix}' 로 시작하는 스킬이 {root} 에 없다")
    state = load_state()
    src_text = a.source or state.get("source_skills", "")
    src_path = Path(src_text).resolve() if src_text else None
    source = collect(src_path)[0] if src_path and src_path.is_dir() else {}
    same_place = bool(src_path) and src_path == root
    for ov in a.overlay:
        nm, _, path = ov.partition("=")
        if nm not in all_names or not (Path(path) / "SKILL.md").is_file():
            return fail(f"--overlay 는 '스킬 이름=SKILL.md 가 있는 폴더' 형식이다: {ov}")
        all_names[nm] = Path(path)
    only = {x.strip() for x in a.only.split(",") if x.strip()}
    if only - set(all_names):
        return fail(f"없는 스킬: {sorted(only - set(all_names))}")

    terms, bad_terms = [], []
    tf = TUNE / "private_terms.txt"
    if tf.is_file():
        for k, line in enumerate(read(tf)[0].splitlines(), 1):
            if line.strip() and not line.startswith("#"):
                try:
                    terms.append((k, re.compile(line.strip())))
                except re.error:
                    bad_terms.append(f"#{k}")
    # 원본 폴더에 있는 접두 밖 스킬(khw_ 가 아닌 것)도 금지어만 본다 — 같은 저장소로 함께 나간다
    outside = {d.name: d for d in sorted(src_path.iterdir()) if d.is_dir() and not d.name.startswith(a.prefix)
               and (d / "SKILL.md").is_file()} if source else {}
    mem_req = [a.memory_dir] if a.memory_dir else [str(p) for p in (HOME / "projects").glob("*/memory") if p.is_dir()]
    mem = [m for m in mem_req if Path(m).is_dir()]
    mem_skip = "" if mem else "건너뜀(" + ("지정한 폴더 없음: " + a.memory_dir if a.memory_dir else "~/.claude/projects/*/memory 없음") + ")"
    ctx = {
        "all": all_names, "managed": set(source), "source_dirs": source, "terms": terms,
        "today": datetime.date.today(), "stale_days": a.stale_days,
        "user": os.environ.get("USERNAME") or os.environ.get("USER") or "",
        "sources": {nm: {p.name: read(p)[0].lower() for p in files_of(d) if p.suffix.lower() in SCRIPT_EXT}
                    for nm, d in all_names.items()},
    }
    results = [scan_skill(d, nm, ctx) for nm, d in all_names.items()]
    x = cross(results, mem, a.prefix)
    if outside and terms:
        x["접두 밖 스킬 금지어"] = [{"스킬": [nm], "위치": h} for nm, od in outside.items() for h in term_hits(od, terms)]
    if source and not same_place:
        x["설치본과 원본"] = drift(all_names, source)
    shown = [r for r in results if not only or r["name"] in only]
    counts = {r["name"]: sum(len(v) for v in r["findings"].values()) for r in shown}
    xs = {k: [i for i in v if not only or only & set(i["스킬"])] for k, v in x.items()}
    total = sum(counts.values()) + sum(len(v) for v in xs.values())

    print(f"# 스킬 기계 점검 — {len(shown)}개 · 후보 {total}건 (전체 {len(results)}개 · 설명문 합 {sum(r['desc_chars'] for r in results)}자)\n")
    print(f"- 읽은 스킬 폴더: {root}" + (f" · 사본으로 읽음: {', '.join(o.partition('=')[0] for o in a.overlay)}" if a.overlay else ""))
    if source:
        print(f"- 원본(git): {src_path} · {len(source)}개" + (" (지금 읽은 폴더가 원본이다)" if same_place else ""))
    else:
        print("- 원본(git): 없음 — state.json 의 source_skills 가 비었거나 폴더가 없다. 금지어 · 설치 차이 검사는 건너뜀")
    print("- 금지어: " + ((f"{len(terms)}개" + (f" · 접두 밖 스킬 {len(outside)}개도 금지어만 봄" if outside else "") if source
                          else f"목록 {len(terms)}개 · 원본이 없어 검사 안 함") if terms
                         else ("건너뜀(private_terms.txt 에 유효한 줄 없음)" if tf.is_file() else "건너뜀(private_terms.txt 없음)"))
          + (f" · 읽지 못한 정규식 줄: {', '.join(bad_terms)}" if bad_terms else "") + " · 적중은 '금지어 #목록 줄번호'로만 낸다")
    print(f"- 메모리: {mem_skip or f'{len(mem)}곳'} · 확인일 기준 {ctx['today']} 에서 {a.stale_days}일")
    if no_md:
        print(f"- SKILL.md 가 없어 건너뛴 폴더: {', '.join(no_md)}")
    print("\n| 스킬 | 원본 | 줄 | 설명문 | 참조 | 스크립트 | 후보 | 근거 표기 줄 | 굵은 글씨 | 강조 표기 |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for r in sorted(shown, key=lambda r: -counts[r["name"]]):
        e = r["emphasis"]
        print(f"| {r['name']} | {'git' if r['managed'] else '로컬'} | {r['lines']} | {r['desc_chars']} | {r['refs']} | "
              f"{r['scripts']} | {counts[r['name']]} | {len(r['cue_lines'])} | {e['굵은 글씨']} | "
              f"{e['꼬리표'] + e['반드시·절대'] + e['대문자 강조']} |")
    for r in shown:
        if not r["findings"]:
            continue
        print(f"\n## {r['name']}")
        for k, v in r["findings"].items():
            print(f"- **{k}** {len(v)}건")
            for item in v[:12]:
                print(f"  - {item}")
            if len(v) > 12:
                print(f"  - … 외 {len(v) - 12}건(--json 참조)")
    print("\n## 스킬 사이")
    for k, v in xs.items():
        if k == "메모리 겹침" and mem_skip:
            print(f"- **{k}** {mem_skip}")
            continue
        print(f"- **{k}** {len(v)}건")
        for item in v[:10]:
            print("  - " + " · ".join(f"{a_}: {b if isinstance(b, str) else ', '.join(b)}" for a_, b in item.items()))
        if len(v) > 10:
            print(f"  - … 외 {len(v) - 10}건(--json 참조)")
    if a.json:
        for r in results:
            r.pop("doc_lines", None)
        meta = {"date": str(ctx["today"]), "skills_dir": str(root), "source": str(src_path) if source else "",
                "memory_dirs": mem, "overlay": a.overlay, "stale_days": a.stale_days, "terms": len(terms)}
        Path(a.json).write_text(json.dumps({"run": meta, "skills": results, "cross": x}, ensure_ascii=False, indent=1),
                                encoding="utf-8")
        print(f"\n전체 결과: {a.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
