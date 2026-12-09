# -*- coding: utf-8 -*-
"""판단 기록 문서를 읽어 아침 보고 요약과 무결성 점검을 낸다. 읽기 전용.

사용: python -I jlog_summary.py <판단기록.md> [--since "2026-11-06 18:00"]
- J 표(색인)·D 표·Q 표를 읽는다. `## J-nn` 상세 절도 번호로 센다.
- --since 를 주면 그 시각 이후 판단만 집계한다(일시 칸이 yyyy-MM-dd HH:mm 인 행. 일시를 못 읽은 행은 따로 센다).
- 코드펜스(```) 안의 예시 표는 세지 않는다.
- 신 형식 행(그 행의 J 표에 `원복` 칸이 있음)은 원복 빈칸·상태 어휘 밖(완전 일치만 인정)·없는 D 번호 참조를 문제로 본다.
  구 형식 행은 같은 항목을 참고로만 낸다. 한 문서에 두 형식이 섞여 있으면 행마다 가른다.
- 문서 인코딩: UTF-8(BOM 무관) · UTF-16(BOM 있음) · CP949 를 판별해 읽는다(UTF-8 이 아니면 참고로 알린다).
종료코드: 0 통과 · 1 확인 필요(번호 중복·신 형식 규칙 위반) · 2 파일 없음·읽을 수 없음(BOM 없는 UTF-16 등)·J 행 없음·--since 형식 오류
"""
import argparse, re, sys
from collections import Counter
from datetime import datetime
from pathlib import Path

for s in (sys.stdout, sys.stderr):
    try:
        s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

STATES = ["확정", "정정", "종결", "확인대기", "보류"]


def cells(line):
    out, cur, tick, i = [], [], False, 0
    s = line.strip()
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s) and s[i + 1] == "|":
            cur.append("|")
            i += 2
            continue
        if ch == "`":
            tick = not tick
        if ch == "|" and not tick:
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
        i += 1
    out.append("".join(cur).strip())
    return out[1:-1] if s.startswith("|") and s.endswith("|") else out[1:] if s.startswith("|") else out


def plain(t):
    return re.sub(r"[*_`]|[☀-⟿\U0001f000-\U0001faff️]", "", t).strip()


def state_of(raw, strict=False):
    """strict(신 형식): 고정 어휘와 완전 일치만 인정한다. 확인대기는 (D-nn) 꼬리만 허용."""
    t = plain(raw).replace(" ", "")
    if strict:
        if t in ("확정", "정정", "종결", "보류"):
            return t
        return "확인대기" if re.fullmatch(r"확인대기(\(D-\d+(,D-\d+)*\))?", t) else None
    for name, keys in (("확인대기", ("확인대기", "담당자확인")), ("정정", ("정정",)), ("종결", ("종결",)),
                       ("보류", ("보류",)), ("확정", ("확정",))):
        if any(t.startswith(k) for k in keys):
            return name
    return None


def when_of(text):
    m = re.match(r"\s*(\d{4})-(\d{1,2})-(\d{1,2})\s+(\d{1,2}):(\d{2})", text)
    if not m:
        return None
    try:
        return datetime(*map(int, m.groups()))
    except ValueError:
        return None


def parse(text):
    rows = {"J": [], "D": [], "Q": []}
    header, new_format, detail, fence = None, False, [], None
    lines = text.splitlines()
    for i, line in enumerate(lines):
        f = re.match(r"\s*(`{3,}|~{3,})", line)
        if f:
            if fence is None:
                fence = f.group(1)[0]
            elif f.group(1)[0] == fence:
                fence = None
            header = None
            continue
        if fence:
            continue
        m = re.match(r"#{2,4}\s.*?\bJ-(\d+)\b", line)
        if m:
            detail.append(int(m.group(1)))
        if not line.lstrip().startswith("|"):
            header = None
            continue
        if i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{3,}", lines[i + 1]):
            header = [plain(c) for c in cells(line)]
            continue
        if re.match(r"^\s*\|?\s*:?-{3,}", line) or header is None:
            continue
        c = cells(line)
        m = re.match(r"([JDQ])-(\d+)$", plain(c[0])) if c else None
        if not m:
            continue
        rec = {h: (c[k] if k < len(c) else "") for k, h in enumerate(header)}
        rec["_kind"], rec["_no"], rec["_cols"] = m.group(1), int(m.group(2)), header
        rows[m.group(1)].append(rec)
        if m.group(1) == "J" and "원복" in header:
            new_format = True
    return rows, new_format, detail


def col(rec, *names):
    for exact in (True, False):
        for n in names:
            for h in rec["_cols"]:
                if (h == n) if exact else (n in h):
                    return rec.get(h, "")
    return ""


def filled(rec):
    return any(plain(v) for k, v in rec.items() if not k.startswith("_") and k != rec["_cols"][0])


def main():
    ap = argparse.ArgumentParser(description="판단 기록 요약·무결성 점검(읽기 전용)")
    ap.add_argument("path")
    ap.add_argument("--since", help='이 시각 이후 판단만 집계 (예: "2026-11-06 18:00")')
    a = ap.parse_args()
    p = Path(a.path)
    if not p.is_file():
        print(f"파일이 없다: {p}\n판정: 실패")
        sys.exit(2)
    since = None
    if a.since:
        since = when_of(a.since)
        if since is None or not re.fullmatch(r"\s*\d{4}-\d{2}-\d{2}\s+\d{1,2}:\d{2}\s*", a.since):
            print(f'--since 는 "yyyy-MM-dd HH:mm" 형식이다: {a.since}\n판정: 실패')
            sys.exit(2)
    # 깨진 글자로 읽으면 한글 헤더(원복·상태·결정)를 못 찾아 규칙이 참고로 내려가 거짓 통과가 된다 — 인코딩을 판별해 읽는다
    raw, enc_note = p.read_bytes(), None
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text, enc_note = raw.decode("utf-16"), "문서를 UTF-16(BOM)으로 읽었다 — 판단 기록은 UTF-8 로 쓴다"
    elif b"\x00" in raw:
        print(f"읽을 수 없다: {p} — BOM 없는 UTF-16 으로 보인다(NUL 바이트). UTF-8 로 다시 저장한다\n판정: 실패")
        sys.exit(2)
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                text, enc_note = raw.decode("cp949"), "문서를 CP949 로 읽었다 — 판단 기록은 UTF-8 로 쓴다"
            except UnicodeDecodeError:
                print(f"읽을 수 없다: {p} — UTF-8·UTF-16(BOM)·CP949 어느 것도 아니다\n판정: 실패")
                sys.exit(2)
    rows, _, detail = parse(text)
    js = rows["J"]
    j_nums = [r["_no"] for r in js] or detail
    if not j_nums:
        print(f"J-nn 행이 없다: {p}\n판정: 실패")
        sys.exit(2)
    problems, infos = [], ([enc_note] if enc_note else [])

    dup = sorted(n for n, c in Counter(j_nums).items() if c > 1)
    if dup:
        problems.append("J 번호 중복: " + " ".join(f"J-{n:02d}" for n in dup))
    gaps = sorted(set(range(1, max(j_nums) + 1)) - set(j_nums))
    if gaps:
        infos.append("비어 있는 J 번호: " + " ".join(f"J-{n:02d}" for n in gaps[:20]) + (" …" if len(gaps) > 20 else ""))

    scope, undated = js, 0
    if since:
        scope = []
        for r in js:
            when = when_of(plain(col(r, "일시")))
            if when is None:
                undated += 1
            elif when >= since:
                scope.append(r)
    counts, off, off_old, fixes, lessons = Counter(), [], [], 0, []
    d_have = {r["_no"] for r in rows["D"]}
    for r in scope:
        st_raw, judg = col(r, "상태"), col(r, "판단")
        strict = "원복" in r["_cols"]  # 구 형식 표 뒤에 새 형식 표를 붙인 문서도 있어 표(행)마다 가른다
        st = state_of(st_raw, strict=strict)
        counts[st or "어휘 밖"] += 1
        if st is None:
            (off if strict else off_old).append(f"J-{r['_no']:02d}({plain(st_raw)[:16] or '빈칸'})")
        if st == "정정" or plain(judg).startswith("오판 정정"):
            fixes += 1
        for m in re.finditer(r"교훈\s*[:：]\s*(.+?)(?=$|\s{2,}|<br>)", plain(judg)):
            lessons.append(f"J-{r['_no']:02d} {m.group(1)[:80]}")
        if strict:
            if not plain(col(r, "원복")):
                problems.append(f"J-{r['_no']:02d} 원복 칸이 비었다(해당 없으면 '-' 로 적는다)")
            refs = sorted({int(x) for x in re.findall(r"D-(\d+)", st_raw + " " + judg)})
            if st == "확인대기" and not refs:
                problems.append(f"J-{r['_no']:02d} 상태가 확인대기인데 D 번호가 없다")
            for x in refs:
                if x not in d_have:
                    problems.append(f"J-{r['_no']:02d} 가 가리키는 D-{x:02d} 가 D 표에 없다")
    no_state = bool(js) and not any("상태" in h for h in js[0]["_cols"])
    if no_state:
        infos.append("J 표에 상태 칸이 없다 — 상태별 집계 불가(건수만 센다)")
    else:
        for lst, dest in ((off, problems), (off_old, infos)):
            if lst:
                dest.append("상태가 고정 어휘 밖: " + " ".join(lst[:12]) + (" …" if len(lst) > 12 else ""))
    old_rows = sum(1 for r in scope if "원복" not in r["_cols"])
    if old_rows:
        infos.append(f"구 형식 행 {old_rows}건(J 표에 원복 칸 없음) — 원복·상태 어휘 규칙은 참고로만 본다")
    if not js:
        infos.append(f"J 표 없이 상세 절만 있다(J {len(detail)}건) — 상태별 집계 불가")

    pend_d = [r for r in rows["D"] if filled(r) and not plain(col(r, "결정"))]
    pend_q = [r for r in rows["Q"] if filled(r) and not plain(col(r, "답"))]
    if rows["D"] and "결정" not in " ".join(rows["D"][0]["_cols"]):
        infos.append("D 표에 결정 칸이 없다 — 모든 D 를 대기로 센다")

    print(f"# 판단 기록 요약 — {p.name}" + (f" ({a.since} 이후)" if a.since else ""))
    if no_state:
        print(f"판단 {len(scope)}건 (상태 칸 없음 — 오판 정정 {fixes})" + (f" · 일시를 못 읽어 뺀 행 {undated}" if undated else ""))
    else:
        print(f"판단 {len(scope)}건 (오판 정정 {fixes} · 종결 {counts['종결']} · 확정 {counts['확정']} · 보류 {counts['보류']}"
              f" · 확인대기 {counts['확인대기']}" + (f" · 어휘 밖 {counts['어휘 밖']}" if counts["어휘 밖"] else "") + ")"
              + (f" · 일시를 못 읽어 뺀 행 {undated}" if undated else ""))
    print(f"담당자 확인 필요 D {len(pend_d)}건" + (" (전부 싣는다)" if pend_d else ""))
    for r in pend_d:
        print(f"- D-{r['_no']:02d} {plain(col(r, '내용'))[:70]} | 권고: {plain(col(r, '권고'))[:50] or '-'} | 되돌리기: {plain(col(r, '되돌'))[:40] or '-'}")
    print(f"외부 질의 Q 미답 {len(pend_q)}건")
    for r in pend_q:
        print(f"- Q-{r['_no']:02d} {plain(col(r, '질문'))[:70]} | 답 없을 때: {plain(col(r, '기본'))[:40] or '-'}")
    if lessons:
        print(f"교훈 {len(lessons)}건 (다시 걸릴 것이면 함정 후보)")
        for x in lessons[:10]:
            print("-", x)
    for x in infos:
        print("참고:", x)
    for x in problems:
        print("확인 필요:", x)
    print("판정:", "확인 필요" if problems else "통과")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
