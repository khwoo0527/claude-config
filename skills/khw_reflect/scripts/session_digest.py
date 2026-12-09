"""Claude Code 세션 기록(jsonl)에서 교훈 회수에 필요한 것만 뽑아 짧은 마크다운으로 낸다.

읽기 전용이다. 뽑는 것: 사용자 발화 · 중단 · 도구 오류 · 불린 스킬과 명령 · 컴팩션 위치.
서브에이전트 줄(isSidechain)과 메타 줄(isMeta)은 기본으로 뺀다.
비밀번호 · 토큰 · 키처럼 보이는 값은 가린다. 가림은 패턴 기반이라 완전하지 않다 — 결과를 밖으로 내보내지 않는다.

사용:
  python -I -X utf8 session_digest.py --session <세션 ID>            # ~/.claude/projects 아래에서 찾는다
  python -I -X utf8 session_digest.py --file <경로.jsonl> --out <결과.md>
  옵션: --max-chars 400 (발화·오류 한 건 최대 글자) · --since-compact (마지막 컴팩션 이후만) · --sidechain (서브에이전트 줄 포함)
        --projects-dir 폴더 (--session 을 찾을 곳 · 기본 ~/.claude/projects)
UTF-8 이 아닌 줄은 건너뛰고 건수를 머리에 적는다.

종료코드: 0 정상 · 2 파일을 못 찾음 · 읽지 못함 · --out 폴더 없음 · 기록 형식을 알아보지 못함(발화·응답 줄 0건)
"""
import argparse
import collections
import json
import math
import os
import re
import sys

# ==== 비밀 값 기준 시작 — session_digest.py 와 leak_check.py 에 같은 블록이 있다. 한쪽을 고치면 다른 쪽도 같게 ====
_KW_STRONG = r"password|passwd|secret|token|credentials?|apikey|api[_-]?key|access[_-]?key|private[_-]?key"
_KW_WEAK = r"pwd|pass|key"
_NAME = r"(?:[A-Za-z0-9]+[_.-])*(?:[A-Za-z0-9]*(?:" + _KW_STRONG + r")|(?:" + _KW_WEAK + r"))(?!\w)"
_KO = r"비밀번호|패스워드|암호|토큰"
_QV = (r"(?:&quot;(?P<v1>[^\n]+?)&quot;|&#0*39;(?P<v2>[^\n]+?)&#0*39;|&#x27;(?P<v6>[^\n]+?)&#x27;"
       r"|\"(?P<v3>[^\"\n]+)\"|'(?P<v4>[^'\n]+)'|(?P<v5>(?:(?!&quot;|&#)[^\s\"'`<>,;|()\[\]{}])+))")
_CELL_TAG = r"(?:</?(?:b|strong|code|em|span)\b[^>]*>\s*)*"
_SECRET_RULES = [
    ("키=값", re.compile(r"(?i)(?<![\w.-])(?P<k>" + _NAME + r")(?:&quot;|&#0*39;|&#x27;|[\"'`])?\s*(?:=>|:=|[:=])\s*" + _QV)),
    ("키=값", re.compile(r"(?P<k>" + _KO + r")\s*(?P<sep>(?:은|는)?\s*[:=：]|은|는|이|가)\s*" + _QV)),
    ("키=값", re.compile(r"(?i)(?P<q>['\"])(?P<k>" + _NAME + r")(?P=q)\s*,\s*(?P<q2>['\"])(?P<v>[^'\"\n]+)(?P=q2)")),
    ("표", re.compile(r"(?i)\|[^|\n]*?(?<![\w.-])\**`?(?P<k>" + _NAME + "|" + _KO + r")`?\**\s*\|\s*`?(?P<v>[^|`\n]+?)`?\s*(?=\|)")),
    ("표", re.compile(r"(?i)<t[hd]\b[^>]*>\s*" + _CELL_TAG + r"[^<]*?(?<![\w.-])(?P<k>" + _NAME + "|" + _KO + r")\s*"
                     + _CELL_TAG + r"</t[hd]>\s*<td\b[^>]*>\s*" + _CELL_TAG + r"(?P<v>[^<\n]+?)\s*<")),
    ("접속 URL", re.compile(r"(?i)\b[a-z][a-z0-9+.-]*://[^\s:/@'\"<>]+:(?P<v>[^\s@/'\"<>]+)@")),
    ("인증 헤더", re.compile(r"(?i)\b(?:proxy-)?authorization[\"']?\s*[:=]\s*[\"']?(?:(?:basic|bearer|token|digest|negotiate)\s+)?(?P<v>[A-Za-z0-9._~+/=-]{4,})")),
    ("인증 헤더", re.compile(r"(?i)\b(?:bearer|basic)\s+(?P<v>[A-Za-z0-9._~+/-]{8,}={0,2})")),
    ("명령 인자", re.compile(r"(?i)\bmysql\w*\b[^\n|;&]*?\s-p(?P<v>[^\s'\"-][^\s'\"]{2,})")),
    ("토큰 형식", re.compile(r"(?P<v>glpat-[\w-]{10,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|sk-[A-Za-z0-9_-]{16,}"
                          r"|xox[abprs]-[\w-]{10,}|AKIA[0-9A-Z]{16})")),
    ("개인키", re.compile(r"(?P<v>-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z))", re.S)),
    ("긴 키", re.compile(r"(?<![\w+/=.-])(?P<v>[A-Za-z0-9+/_-]{32,}={0,2})(?![\w+/=.-])")),
]
_VAL_GROUPS = ("v", "v1", "v2", "v3", "v4", "v5", "v6")
_HEX = set("0123456789abcdefABCDEF")
_NOT_VALUE = {"true", "false", "null", "none", "nil", "undefined", "yes", "no", "on", "off",
              "user", "process", "machine", "required", "optional", "string", "env"}


def _entropy(s):
    n = len(s)
    return -sum(c / n * math.log2(c / n) for c in collections.Counter(s).values())


def _secret_ok(kind, m, v):
    """값처럼 보이는지. 자리표시(<…> {…} $env ****)·한글 낱말·짧은 낱말은 뺀다."""
    if (len(v) < 3 or v[0] in "<{$*…%(" or set(v) <= set("*xX.-_•●") or not re.search(r"[A-Za-z0-9]", v)
            or v.lower() in _NOT_VALUE):
        return False
    has_d, has_a = bool(re.search(r"\d", v)), bool(re.search(r"[A-Za-z]", v))
    k = (m.groupdict().get("k") or "").lower()
    if kind == "키=값":
        if k in ("pass", "key"):
            return (has_d and has_a) or len(v) >= 16
        if m.groupdict().get("sep") in ("은", "는", "이", "가"):
            return v.isascii() and has_d and len(v) >= 4
        return True
    if kind == "표":
        return v.isascii() and (has_d or len(v) >= 12)
    if kind == "인증 헤더" and not re.search(r"(?i)authorization", m.group(0)):
        return has_d
    if kind == "긴 키":
        if set(v) <= _HEX:
            return has_d and has_a and len(v) not in (40, 64)  # 40·64 자리 hex 는 커밋·파일 해시로 본다
        return (bool(re.search(r"[a-z]", v)) and bool(re.search(r"[A-Z]", v)) and has_d
                and v.count("/") < 3 and _entropy(v) >= 4.0)
    return True


def find_secrets(text):
    """반환: [{start, end, kind, key}] — start·end 는 값 부분(가릴 곳)만. 겹치면 먼저·긴 것을 남긴다."""
    found = []
    for kind, rx in _SECRET_RULES:
        for m in rx.finditer(text):
            g = next((g for g in _VAL_GROUPS if g in rx.groupindex and m.group(g) is not None), None)
            if g is None:
                continue
            v = m.group(g).strip()
            if _secret_ok(kind, m, v):
                s = m.start(g) + (len(m.group(g)) - len(m.group(g).lstrip()))
                found.append({"start": s, "end": s + len(v), "kind": kind, "key": m.groupdict().get("k") or ""})
    found.sort(key=lambda x: (x["start"], -x["end"]))
    out = []
    for f in found:
        if out and f["start"] < out[-1]["end"]:
            out[-1]["end"] = max(out[-1]["end"], f["end"])
            continue
        out.append(f)
    return out


def mask_secrets(text, spans=None, rep="<가림>"):
    """값 부분을 rep 로 바꾼다. 줄 수는 그대로 둔다(개인키 블록처럼 여러 줄이면 줄바꿈만 남긴다)."""
    for f in sorted(find_secrets(text) if spans is None else spans, key=lambda x: -x["start"]):
        text = text[:f["start"]] + rep + "\n" * text.count("\n", f["start"], f["end"]) + text[f["end"]:]
    return text
# ==== 비밀 값 기준 끝 ====
REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
COMMAND = re.compile(r"<command-name>(.*?)</command-name>", re.S)
COMMAND_ARGS = re.compile(r"<command-args>(.*?)</command-args>", re.S)
TAGS = re.compile(r"</?[a-z\-]+>")


def mask(text):
    return mask_secrets(text)


def clip(text, n):
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= n else text[:n] + " …(잘림)"


def find_file(session, projects_dir):
    for dirpath, _, files in os.walk(projects_dir):
        if session + ".jsonl" in files:
            return os.path.join(dirpath, session + ".jsonl")
    return None


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(x.get("text", "") for x in content if isinstance(x, dict) and x.get("type") == "text")
    return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--session")
    ap.add_argument("--file")
    ap.add_argument("--projects-dir", default=os.path.join(os.path.expanduser("~"), ".claude", "projects"))
    ap.add_argument("--out")
    ap.add_argument("--max-chars", type=int, default=400)
    ap.add_argument("--since-compact", action="store_true")
    ap.add_argument("--sidechain", action="store_true")
    a = ap.parse_args()

    path = a.file or (a.session and find_file(a.session, a.projects_dir))
    if not path or not os.path.isfile(path):
        print(f"세션 기록을 찾지 못했다: {a.file or a.session}", file=sys.stderr)
        return 2

    if a.out and not os.path.isdir(os.path.dirname(os.path.abspath(a.out))):
        print(f"--out 을 쓸 폴더가 없다: {os.path.dirname(os.path.abspath(a.out))}", file=sys.stderr)
        return 2

    rows, not_utf8 = [], 0
    try:
        with open(path, "rb") as f:
            for raw_line in f:
                try:
                    line = raw_line.decode("utf-8").strip()
                except UnicodeDecodeError:
                    not_utf8 += 1
                    continue
                if not line:
                    continue
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    rows.append({"type": "_broken"})
    except OSError as e:
        print(f"읽기 실패: {e}", file=sys.stderr)
        return 2
    rows = [o if isinstance(o, dict) else {"type": "_broken"} for o in rows]

    known = sum(1 for o in rows if o.get("type") in ("user", "assistant") and isinstance(o.get("message"), dict))
    if not known:
        print(f"기록 형식을 알아보지 못했다: user·assistant 줄 0건 (줄 {len(rows)} · UTF-8 아닌 줄 {not_utf8}). "
              "Claude Code 기록 형식이 바뀌었을 수 있다 — '교정 없음'으로 읽지 않는다", file=sys.stderr)
        return 2

    # 컴팩션 한 번에 경계 줄과 요약 줄이 함께 생긴다. 횟수는 경계 줄로 세고 없으면 요약 줄로 센다.
    compact_idx = [i for i, o in enumerate(rows) if o.get("subtype") == "compact_boundary"] \
        or [i for i, o in enumerate(rows) if o.get("isCompactSummary")]
    start = compact_idx[-1] if (a.since_compact and compact_idx) else 0

    tool_names = {}
    users, errors, interrupts = [], [], []
    skills, commands = collections.Counter(), collections.Counter()
    broken = sum(1 for o in rows if o.get("type") == "_broken")
    skipped_side = 0

    for i, o in enumerate(rows):
        if i < start:
            continue
        t = o.get("type")
        if t not in ("user", "assistant"):
            continue
        if o.get("isSidechain") and not a.sidechain:
            skipped_side += 1
            continue
        msg = o.get("message") or {}
        content = msg.get("content")
        ts = (o.get("timestamp") or "")[:16].replace("T", " ")

        if t == "assistant" and isinstance(content, list):
            for x in content:
                if isinstance(x, dict) and x.get("type") == "tool_use":
                    tool_names[x.get("id")] = x.get("name", "?")
                    if x.get("name") == "Skill":
                        skills[(x.get("input") or {}).get("skill", "?")] += 1
            continue

        if t != "user" or o.get("isMeta"):
            continue
        if isinstance(content, list):
            for x in content:
                if isinstance(x, dict) and x.get("type") == "tool_result" and x.get("is_error"):
                    body = x.get("content")
                    body = text_of(body) if not isinstance(body, str) else body
                    errors.append((ts, tool_names.get(x.get("tool_use_id"), "?"), clip(mask(body), a.max_chars)))
        raw = text_of(content)
        if not raw.strip():
            continue
        if o.get("isCompactSummary"):
            users.append((ts, "[컴팩션 요약 — 이 앞은 요약으로만 남았다]"))
            continue
        if "[Request interrupted" in raw:
            interrupts.append(ts)
            continue
        m = COMMAND.search(raw)
        if m:
            name = m.group(1).strip()
            commands[name] += 1
            args = COMMAND_ARGS.search(raw)
            users.append((ts, f"[명령] {name} {clip(mask(args.group(1) if args else ''), 120)}".rstrip()))
            continue
        body = TAGS.sub("", mask(REMINDER.sub("", raw))).strip()  # 태그(<td> 등)를 지우기 전에 가린다
        if body:
            users.append((ts, clip(mask(body), a.max_chars)))

    out = []
    out.append(f"# 세션 요약 — {os.path.basename(path)}")
    out.append(f"- 크기 {os.path.getsize(path):,} 바이트 · 줄 {len(rows):,} · 읽지 못한 줄 {broken}"
               + (f" · UTF-8 아닌 줄 {not_utf8}(건너뜀)" if not_utf8 else "") + f" · 컴팩션 {len(compact_idx)}회"
               + (" · 마지막 컴팩션 이후만" if a.since_compact and compact_idx else ""))
    out.append(f"- 뺀 것: 서브에이전트 줄 {skipped_side} · 메타 줄 · system-reminder")
    out.append("- 비밀 값 가림은 패턴 기반이라 완전하지 않다. 이 파일을 밖으로 보내지 않는다.")
    out.append("")
    out.append(f"## 사용자 발화 {len(users)}건")
    out += [f"{n}. `{ts}` {txt}" for n, (ts, txt) in enumerate(users, 1)]
    out.append("")
    out.append(f"## 중단 {len(interrupts)}회")
    out += [f"- `{ts}`" for ts in interrupts]
    out.append("")
    out.append(f"## 도구 오류 {len(errors)}건")
    out += [f"- `{ts}` {name}: {txt}" for ts, name, txt in errors]
    out.append("")
    out.append("## 불린 스킬 · 명령")
    out += [f"- 스킬 {k} ×{v}" for k, v in skills.most_common()] or ["- 스킬 없음"]
    out += [f"- 명령 {k} ×{v}" for k, v in commands.most_common()]

    text = "\n".join(out) + "\n"
    if a.out:
        try:
            with open(a.out, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        except OSError as e:
            print(f"쓰기 실패: {e}", file=sys.stderr)
            return 2
        print(f"썼다: {a.out} (발화 {len(users)} · 오류 {len(errors)} · 중단 {len(interrupts)})")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    sys.exit(main())
