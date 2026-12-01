# -*- coding: utf-8 -*-
"""받는 쪽에 나가면 안 되는 내부 정보가 문서에 남았는지 찾는다. 읽기 전용.

사용: python -I leak_check.py <파일 또는 폴더(.md .html .txt)> [--ignore 판단번호,로컬경로]
판정에 넣는 종류: 비밀값 · 로컬경로 · 계정명 · 이메일 · 내부주소 · 접속주소 · 판단번호 · 작업흔적
참고로만 내는 종류: 해시·id (커밋 해시·Notion id 등 — 받는 쪽에 필요할 수도 있다)
- 판단번호는 J-nn 은 어디서나, D-nn·Q-nn 은 표의 첫 칸일 때만 잡는다("배포 D-7" 같은 문장은 잡지 않는다).
- 비밀값은 값 자체를 출력하지 않는다(앞 3자만).
- HTML 은 HTML 파일의 줄 번호로 표시한다(원본 md 줄 번호와 다르다).
- 개발자(후임·본인)용 문서는 로컬경로·판단번호가 정상일 수 있다 → --ignore 로 뺀다.
종료코드: 0 없음 · 1 발견 · 2 입력 없음
"""
import argparse, os, pathlib, re, sys

for s in (sys.stdout, sys.stderr):
    try:
        s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

USER = os.environ.get("USERNAME", "")
PATH_END = r"""[^\s"'<>|)`*]+"""
RULES = [
    ("비밀값", re.compile(r"(?i)\b[\w-]*(?:password|passwd|pwd|api[ _-]?key|token|secret)\s*[:=]\s*\S+|비밀번호\s*[:=]\s*\S+"
                         r"|\bBearer\s+[\w.~+/=-]{8,}|glpat-[\w-]{10,}")),
    ("로컬경로", re.compile(r"(?<![\w/:])[A-Za-z]:[\\/]" + PATH_END + r"|\\\\[\w.$-]+\\" + PATH_END
                           + r"|(?<![\w.])/[a-z]/(?:Users|source|yTemp|work)/" + PATH_END, re.I)),
    ("이메일", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")),
    ("내부주소", re.compile(r"\b(?:127\.0\.0\.1|localhost|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}"
                           r"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b", re.I)),
    ("접속주소", re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}:\d{2,5}\b")),
    ("판단번호", re.compile(r"(?<![\w-])J-\d{1,3}(?![\w-])|(?:^\s*\|\s*\**|<td[^>]*>\s*)[DQ]-\d{1,3}(?![\w-])")),
    ("작업흔적", re.compile(r"scratchpad|workspace[\\/]#\d+|_review[\\/]|skills_backup", re.I)),
    ("해시·id", re.compile(r"(?<![\w-])(?:[0-9a-f]{40}|[0-9a-f]{32}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})(?![\w-])", re.I)),
]
if len(USER) >= 4:
    RULES.insert(2, ("계정명", re.compile(re.escape(USER), re.I)))
INFO_ONLY = {"해시·id"}


def scan(path, ignore=()):
    """반환: [(줄 번호, 종류, 주변 글자)]"""
    text = pathlib.Path(path).read_text(encoding="utf-8-sig", errors="replace")
    if str(path).lower().endswith((".html", ".xhtml", ".htm")):
        text = re.sub(r"(?is)<style.*?</style>", lambda m: "\n" * m.group(0).count("\n"), text)
        text = re.sub(r"data:[\w/+.-]+;base64,[A-Za-z0-9+/=]+", "data:…", text)
    hits = []
    for no, line in enumerate(text.splitlines(), 1):
        taken = []
        for kind, rx in RULES:
            if kind in ignore:
                continue
            for m in rx.finditer(line):
                if any(a < m.end() and m.start() < b for a, b in taken):
                    continue
                taken.append(m.span())
                if kind == "비밀값":
                    shown = m.group(0).strip()[:3] + "***"
                else:
                    a, b = max(0, m.start() - 15), min(len(line), m.end() + 15)
                    shown = line[a:b].strip()
                hits.append((no, kind, shown))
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
