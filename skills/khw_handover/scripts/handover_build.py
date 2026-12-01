# -*- coding: utf-8 -*-
"""한 번에: 변환(md·hwpx·hwp -> HTML) -> Edge 헤드리스 PDF(끝날 때까지 대기) -> 내용 대조 -> 판정.

사용:
  python -I handover_build.py <입력> <출력 폴더> [--footer "문구"] [--landscape] [--no-pdf] [--leak] [--leak-ignore 종류,종류]
  입력: 파일.md · md 폴더 · 파일.hwpx · 파일.hwp
- md   : md2html -> PDF -> pdf_verify
- hwpx : hwpx2html -> PDF -> pdf_verify --hwpx 원본(원문 직접 대조)
- hwp  : hwp5html + hwp5txt -> PDF -> pdf_verify --txt(2차 원문 대조)
- --leak 은 받는 쪽이 외부(QA·운영·타 파트)일 때 준다. 내부 정보가 남았으면 확인 필요.
종료코드: 0 통과 · 1 확인 필요 · 2 실패(입력 없음·Edge 없음·PDF 안 생김)
"""
import argparse, pathlib, shutil, subprocess, sys, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))  # -I 는 스크립트 폴더를 import 경로에 넣지 않는다
sys.dont_write_bytecode = True  # 스킬 폴더에 __pycache__ 를 남기지 않는다

import leak_check, md2html, pdf_verify  # noqa: E402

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


def tool(name):
    return shutil.which(name) or str(pathlib.Path(sys.executable).parent / "Scripts" / (name + ".exe"))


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
    a = ap.parse_args()
    a.leak = a.leak or bool(a.leak_ignore.strip())
    src, out = pathlib.Path(a.src), pathlib.Path(a.out)
    ext = src.suffix.lower()
    if src.is_dir():
        jobs = [("md", p) for p in sorted(src.glob("*.md")) if not p.name.startswith("_")]
    elif src.is_file() and ext in (".md", ".hwpx", ".hwp"):
        jobs = [(ext[1:], src)]
    else:
        print(f"입력이 없거나 지원하지 않는 형식이다(.md 폴더 .hwpx .hwp): {src}\n판정: 실패")
        sys.exit(2)
    if not jobs:
        print(f"변환할 .md 가 없다: {src}\n판정: 실패")
        sys.exit(2)
    edge = None if a.no_pdf else find_edge(a.edge)
    if not a.no_pdf and not edge:
        print("Edge 를 찾지 못했다. --edge 로 경로를 주거나 --no-pdf.\n판정: 실패")
        sys.exit(2)
    out.mkdir(parents=True, exist_ok=True)
    ignore = {x.strip() for x in a.leak_ignore.split(",") if x.strip()}
    worst = 0

    for kind, f in jobs:
        print(f"== {f.name}", flush=True)
        bad, hwpx, txt = False, None, None
        if kind == "md":
            try:
                page, problems, infos = md2html.convert(f, out, a.footer, a.landscape)
            except UnicodeDecodeError:
                print("  실패: UTF-8 이 아니다(CP949 등). UTF-8 로 저장한 사본으로 다시 변환한다")
                worst = 2
                continue
            md2html.report(page, problems, infos)
            bad = bool(problems)
        elif kind == "hwpx":
            page, hwpx = out / (f.stem + ".html"), f
            r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(HERE / "hwpx2html.py"), str(f), str(page)])
            if r.returncode == 2:
                worst = 2
                continue
            bad = r.returncode != 0
        else:
            work, txt = out / (f.stem + "_html"), out / (f.stem + ".txt")
            if work.exists():
                shutil.rmtree(work)
            r = subprocess.run([tool("hwp5html"), "--output", str(work), str(f)], capture_output=True)
            page = work / "index.xhtml"
            if r.returncode != 0 or not page.is_file():
                print("  hwp5html 실패:", r.stderr.decode("utf-8", "replace").strip()[-200:])
                worst = 2
                continue
            r = subprocess.run([tool("hwp5txt"), "--output", str(txt), str(f)], capture_output=True)
            if r.returncode != 0 or not txt.is_file():
                print("  hwp5txt 실패 — 2차 원문 대조 없이 진행")
                txt, bad = None, True
            print(f"  {page}  (styles.css·bindata 를 참조하므로 HTML 은 전달용이 아니다. PDF 만 전달)")
        if a.leak and kind == "md":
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
                ok, lines = pdf_verify.verify(page, pdf, hwpx, txt)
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
