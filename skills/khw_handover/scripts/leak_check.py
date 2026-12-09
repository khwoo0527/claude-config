# -*- coding: utf-8 -*-
"""받는 쪽에 나가면 안 되는 내부 정보가 문서에 남았는지 찾는다. 읽기 전용.

사용: python -I leak_check.py <파일 또는 폴더(.md .html .txt)> [--ignore 판단번호,로컬경로]
판정에 넣는 종류: 비밀값 · 로컬경로 · 계정명 · 이메일 · 내부주소 · 접속주소 · 판단번호 · 작업흔적
참고로만 내는 종류: 해시·id (커밋 해시·Notion id 등 — 받는 쪽에 필요할 수도 있다)
- 판단번호는 J-nn 은 어디서나, D-nn·Q-nn 은 표의 첫 칸일 때만 잡는다("배포 D-7" 같은 문장은 잡지 않는다).
- 비밀값은 값을 한 글자도 출력하지 않는다(키 이름과 종류만). 다른 종류의 앞뒤 15자 문맥도 비밀값을 가린 뒤에 낸다.
  잡는 형식: 키=값·키: 값(따옴표·&quot; 포함) · JSON · 표(| 비밀번호 | 값 |) · "비밀번호는 값" · $env:X = '값'
  · Authorization: Basic/Bearer · URL 자격증명(scheme://user:pw@host) · 알려진 토큰 형식 · 32자 이상 hex/base64 키 · 개인키 블록.
- 해시·id(40자리 hex · UUID · 숫자만 또는 글자만인 32자리 hex)는 참고로만 내고 값은 보이지 않는다(길이만).
  64자리 hex(SHA-256 등)는 해시로 보고 아무것도 내지 않는다. 글자와 숫자가 섞인 32자리 hex 는 비밀값이다.
- HTML 은 HTML 파일의 줄 번호로 표시한다(원본 md 줄 번호와 다르다).
- 미래의 나(개발자)용 문서는 로컬경로·판단번호가 정상일 수 있다 → --ignore 로 뺀다.
종료코드: 0 없음 · 1 발견 · 2 입력 없음
"""
import argparse, collections, html, math, os, pathlib, re, sys

for s in (sys.stdout, sys.stderr):
    try:
        s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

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

USER = os.environ.get("USERNAME", "")
PATH_END = r"""[^\s"'<>|)`*]+"""
RULES = [  # 비밀값은 find_secrets 가 따로 잡는다
    ("로컬경로", re.compile(r"(?<![\w/:])[A-Za-z]:[\\/]" + PATH_END + r"|\\\\[\w.$-]+\\" + PATH_END
                           + r"""|(?<![\w.])/[a-z]/[^/\s"'<>|)`*]+/""" + PATH_END, re.I)),
    ("이메일", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")),
    ("내부주소", re.compile(r"\b(?:127\.0\.0\.1|localhost|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}"
                           r"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b", re.I)),
    ("접속주소", re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}:\d{2,5}\b")),
    ("판단번호", re.compile(r"(?<![\w-])J-\d{1,3}(?![\w-])|(?:^\s*\|\s*\**|<td[^>]*>\s*)[DQ]-\d{1,3}(?![\w-])")),
    ("작업흔적", re.compile(r"scratchpad|workspace[\\/]#\d+|_review[\\/]|skills_backup", re.I)),
    ("해시·id", re.compile(r"(?<![\w-])(?:[0-9a-f]{40}|[0-9a-f]{32}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})(?![\w-])", re.I)),
]
if len(USER) >= 4:
    RULES.insert(1, ("계정명", re.compile(re.escape(USER), re.I)))
INFO_ONLY = {"해시·id"}
HIDE_VALUE = {"해시·id"}  # 값 대신 길이만 낸다


def scan(path, ignore=()):
    """반환: [(줄 번호, 종류, 주변 글자)] — 주변 글자는 비밀값을 가린 뒤의 것이다."""
    text = pathlib.Path(path).read_text(encoding="utf-8-sig", errors="replace")
    if str(path).lower().endswith((".html", ".xhtml", ".htm")):
        text = re.sub(r"(?is)<style.*?</style>", lambda m: "\n" * m.group(0).count("\n"), text)
        text = html.unescape(text)  # &quot;password&quot; 같은 변환 뒤 표기도 원래 글자로 본다
    text = re.sub(r"data:[\w/+.-]+;base64,[A-Za-z0-9+/=]+", "data:…", text)
    secrets = find_secrets(text)
    masked = mask_secrets(text, secrets)
    hits = []
    if "비밀값" not in ignore:
        for s in secrets:
            no = text.count("\n", 0, s["start"]) + 1
            hits.append((no, "비밀값", f"{s['kind']}{' ' + s['key'] if s['key'] else ''} <가림>"))
    for no, line in enumerate(masked.splitlines(), 1):
        taken = [m.span() for m in re.finditer(r"<가림>", line)]
        for kind, rx in RULES:
            if kind in ignore:
                continue
            for m in rx.finditer(line):
                if any(a < m.end() and m.start() < b for a, b in taken):
                    continue
                taken.append(m.span())
                if kind in HIDE_VALUE:
                    shown = f"{len(m.group(0))}자 값(표시 안 함)"
                else:
                    a, b = max(0, m.start() - 15), min(len(line), m.end() + 15)
                    shown = line[a:b].strip()
                hits.append((no, kind, shown))
    hits.sort(key=lambda h: h[0])
    return hits


def main():
    ap = argparse.ArgumentParser(description="내부 정보 누출 점검")
    ap.add_argument("target")
    ap.add_argument("--ignore", default="", help="건너뛸 종류(쉼표 구분)")
    a = ap.parse_args()
    t = pathlib.Path(a.target)
    if t.is_file():
        files = [t]
    elif t.is_dir():
        files = sorted(p for p in t.iterdir() if p.suffix.lower() in (".md", ".html", ".htm", ".xhtml", ".txt"))
        if not files:
            print(f"점검할 파일(.md .html .htm .xhtml .txt)이 없다: {t}\n판정: 실패")
            sys.exit(2)
    else:
        print(f"입력 경로가 없다: {t}\n판정: 실패")
        sys.exit(2)
    ignore = {x.strip() for x in a.ignore.split(",") if x.strip()}
    total = 0
    for f in files:
        hits = scan(f, ignore)
        bad = [h for h in hits if h[1] not in INFO_ONLY]
        total += len(bad)
        if hits:
            unit = " (HTML 파일 줄 번호)" if f.suffix.lower() in (".html", ".htm", ".xhtml") else ""
            print(f"{f} — 확인 필요 {len(bad)}건 · 참고 {len(hits) - len(bad)}건{unit}")
            for no, kind, shown in hits:
                print(f"  {no}: [{kind}{'·참고' if kind in INFO_ONLY else ''}] {shown}")
    print(f"판정: {'확인 필요' if total else '통과'} (파일 {len(files)} · 발견 {total})")
    sys.exit(1 if total else 0)


if __name__ == "__main__":
    main()
