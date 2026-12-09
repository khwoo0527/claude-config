# -*- coding: utf-8 -*-
"""한 번에: 변환(md -> HTML) -> Edge 헤드리스 PDF(끝날 때까지 대기) -> 내용 대조 -> 판정.

사용:
  python -I handover_build.py <입력> <출력 폴더> [--footer "문구"] [--landscape] [--no-pdf] [--leak] [--leak-ignore 종류,종류] [--overwrite]
  입력: 파일.md · md 폴더(`_` 로 시작하는 파일은 건너뜀)
- md2html -> PDF -> pdf_verify
- 입력·출력 경로는 절대 경로로 바꿔 쓴다(Edge 는 상대 경로 --print-to-pdf 로는 PDF 를 만들지 않는다).
- --leak 은 받는 쪽이 사용자·협업자일 때 준다. 내부 정보가 남았으면 확인 필요.
- 출력 폴더에 만들 HTML · PDF 가 이미 있으면 아무것도 만들지 않고 실패(2)한다.
  손편집본을 덮지 않으려는 것이다. 덮어도 되면 --overwrite 를 준다.
종료코드: 0 통과 · 1 확인 필요 · 2 실패(입력 없음·Edge 없음·PDF 안 생김·기존 산출물 있음·UTF-8 아닌 md)
"""
import argparse, pathlib, subprocess, sys, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))  # -I 는 스크립트 폴더를 import 경로에 넣지 않는다
sys.dont_write_bytecode = True  # 스킬 폴더에 __pycache__ 를 남기지 않는다

try:
    import leak_check, md2html, pdf_verify  # noqa: E402
except ImportError as e:  # 모듈이 없으면 1(확인 필요)이 아니라 2(실패)로 끝낸다
    print(f"필요한 모듈이 없다: {e.name} (설치는 사용자 확인 뒤에 한다)\n판정: 실패")
    sys.exit(2)

EDGE = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"]


def find_edge(given):
    for p in ([given] if given else []) + EDGE:
        if p and pathlib.Path(p).is_file():
            return p
    return None


def to_pdf(edge, src, pdf, timeout):
    """Edge 는 창 프로그램이라 셸에서 부르면 바로 돌아온다. 여기서는 프로세스 종료와 파일 생성을 둘 다 기다린다."""
    if pdf.exists():
        pdf.unlink()
    subprocess.run([edge, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={pdf}", src.resolve().as_uri()],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout)
    end, last = time.time() + 30, -1
    while time.time() < end:
        size = pdf.stat().st_size if pdf.exists() else 0
        if size and size == last:
            return True
        last = size
        time.sleep(0.5)
    return pdf.exists() and pdf.stat().st_size > 0


def main():
    ap = argparse.ArgumentParser(description="변환 -> PDF -> 검증 -> 판정")
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--footer", default="")
    ap.add_argument("--landscape", action="store_true")
    ap.add_argument("--no-pdf", action="store_true", help="HTML 까지만")
    ap.add_argument("--leak", action="store_true", help="내부 정보 누출 점검을 판정에 넣는다")
    ap.add_argument("--leak-ignore", default="", help="누출 점검에서 뺄 종류(쉼표 구분). 주면 --leak 도 켜진다")
    ap.add_argument("--edge")
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--overwrite", action="store_true", help="출력 폴더의 같은 이름 HTML·PDF 를 덮는다")
    a = ap.parse_args()
    a.leak = a.leak or bool(a.leak_ignore.strip())
    src, out = pathlib.Path(a.src).resolve(), pathlib.Path(a.out).resolve()
    if src.is_dir():
        jobs = [p for p in sorted(src.glob("*.md")) if not p.name.startswith("_")]
    elif src.is_file() and src.suffix.lower() == ".md":
        jobs = [src]
    else:
        print(f"입력이 없거나 지원하지 않는 형식이다(.md 파일 또는 md 폴더): {src}\n판정: 실패")
        sys.exit(2)
    if not jobs:
        print(f"변환할 .md 가 없다: {src}\n판정: 실패")
        sys.exit(2)
    edge = None if a.no_pdf else find_edge(a.edge)
    if not a.no_pdf and not edge:
        print("Edge 를 찾지 못했다. --edge 로 경로를 주거나 --no-pdf.\n판정: 실패")
        sys.exit(2)
    targets = []
    for f in jobs:
        targets.append(out / (f.stem + ".html"))
        if not a.no_pdf:
            targets.append(out / (f.stem + ".pdf"))
    exist = [t for t in targets if t.exists()]
    if exist and not a.overwrite:
        print("출력 폴더에 이미 있다(손편집본일 수 있어 덮지 않는다):")
        for t in exist:
            print(f"  {t}")
        print("덮어도 되면 --overwrite 를 주거나 다른 출력 폴더를 준다.\n판정: 실패")
        sys.exit(2)
    out.mkdir(parents=True, exist_ok=True)
    ignore = {x.strip() for x in a.leak_ignore.split(",") if x.strip()}
    worst = 0

    for f in jobs:
        print(f"== {f.name}", flush=True)
        try:
            page, problems, infos = md2html.convert(f, out, a.footer, a.landscape)
        except UnicodeDecodeError:
            print("  실패: UTF-8 이 아니다(ANSI 코드페이지 등). UTF-8 로 저장한 사본으로 다시 변환한다")
            worst = 2
            continue
        # md2html 의 확인 문구는 원문 조각을 담으므로 비밀 값을 가린 뒤 낸다
        md2html.report(page, [leak_check.mask_secrets(p) for p in problems], [leak_check.mask_secrets(i) for i in infos])
        bad = bool(problems)
        if a.leak:
            hits = leak_check.scan(page, ignore)
            if hits:
                print("  누출 점검 (HTML 파일 줄 번호)")
            for no, k, shown in hits:
                info = k in leak_check.INFO_ONLY
                print(f"  {'참고' if info else '누출 의심'} {no}: [{k}] {shown}")
            bad = bad or any(k not in leak_check.INFO_ONLY for _, k, _ in hits)
        if not a.no_pdf:
            pdf = out / (f.stem + ".pdf")
            try:
                made = to_pdf(edge, page, pdf, a.timeout)
            except subprocess.TimeoutExpired:
                made = False
            if not made:
                print(f"  PDF 가 생기지 않았다: {pdf}")
                worst = 2
                continue
            print(f"  {pdf}  ({pdf.stat().st_size:,} bytes)")
            try:
                ok, lines = pdf_verify.verify(page, pdf)
            except Exception as e:
                ok, lines = False, [f"검증 실패: {type(e).__name__} {e}"]
            print("\n".join("  " + l for l in lines))
            bad = bad or not ok
        worst = max(worst, 1 if bad else 0)
    print("판정:", ["통과", "확인 필요", "실패"][worst])
    sys.exit(worst)


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    main()
