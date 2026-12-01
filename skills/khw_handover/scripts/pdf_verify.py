# -*- coding: utf-8 -*-
"""변환 PDF 가 원본 내용을 다 담았는지 기계 대조 — 본문 조각 · 표 셀 · 표 행 · 그림 · (선택) 원문 직접 대조.

사용:
  python -I pdf_verify.py --html 변환.html(.xhtml/.txt) --pdf 결과.pdf [--hwpx 원본.hwpx] [--txt hwp5txt결과.txt] [--show 20]
- 공백을 모두 지운 문자열로 비교한다. 줄바꿈 위치·글꼴은 무시(기준: 내용·표·그림만 같으면 됨).
- 본문: 10자 이상 조각은 포함 여부. 10자 미만 조각은 PDF 의 한 줄 안에서 찾고 등장 횟수가 원본 이상인지 본다.
- 표 셀: 셀 값을 길이 무관하게 등장 횟수로 본다.
- 표 행: 한 행의 셀 값을 이은 문자열이 PDF 에 그대로 있는지, 행 순서가 원본과 같은지 본다.
  값이 같은 행의 다른 칸으로 옮겨 가거나(맞바꿈) 다른 행으로 옮겨 가거나 행 순서가 바뀌면 여기서 걸린다.
- 그림: 원본은 같은 그림을 한 번만 센다(data URI·파일 내용 기준). PDF 도 같은 그림은 한 번. SVG 는 PDF 에서 그림으로 안 남아 참고로만.
- --hwpx / --txt 는 변환기가 떨어뜨린 내용을 잡기 위한 원문 직접 대조다. 가능하면 항상 준다.
- 한계: PDF 의 표 개수는 셀 수 없다. 셀 하나짜리 행과 빈 셀만 있는 행은 행 대조에서 뺀다.
  같은 그림이 여러 번 나오던 것 중 일부만 빠지거나 SVG 가 빠지면 못 잡는다.
종료코드: 0 통과 · 1 확인 필요 · 2 입력 오류
"""
import argparse, hashlib, re, sys, unicodedata, zipfile
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree as ET

from pypdf import PdfReader

for s in (sys.stdout, sys.stderr):
    try:
        s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

BLOCK = {"p", "div", "br", "li", "tr", "td", "th", "h1", "h2", "h3", "h4", "h5", "h6", "table", "pre",
         "blockquote", "ul", "ol", "title", "hr", "section", "dt", "dd"}
SKIP = {"style", "script", "head"}
HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"


def dropped(ch):
    """한컴 전용 기호(사용자 정의 영역)와 제어 문자는 PDF 에서 같은 글자로 추출되지 않는다(U+E000 이 \\x00 으로 나오는 등)."""
    return unicodedata.category(ch) in ("Co", "Cc")


def squash(t):
    return "".join(ch for ch in re.sub(r"\s+", "", unicodedata.normalize("NFKC", t)) if not dropped(ch))


def split_pieces(text):
    return [p for p in (squash(x) for x in re.split(r"\n|(?<=[.!?。])\s+", text)) if p]


class Source(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip, self.cells, self.body, self.done = 0, [], [], []
        self.tables, self.imgs, self.rows, self.row = 0, [], [], None

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.skip += 1
        if tag == "table":
            self.tables += 1
        if tag == "img":
            self.imgs.append(dict(attrs).get("src") or "")
        if tag == "tr":
            self.row = []
        if tag in ("td", "th"):
            self.cells.append([])
        elif tag in BLOCK:
            self._add("\n")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag in SKIP:
            self.skip -= 1

    def handle_endtag(self, tag):
        if tag in SKIP and self.skip:
            self.skip -= 1
        if tag in ("td", "th") and self.cells:
            cell = "".join(self.cells.pop())
            self.done.append(cell)
            if self.row is not None and not self.cells:
                self.row.append(cell)
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None
        elif tag in BLOCK:
            self._add("\n")

    def handle_data(self, data):
        if not self.skip:
            self._add(data)

    def _add(self, data):
        (self.cells[-1] if self.cells else self.body).append(data)


def hwpx_pieces(path):
    z = zipfile.ZipFile(path)
    out, pics = [], 0
    for n in sorted(x for x in z.namelist() if re.match(r"Contents/section\d+\.xml$", x)):
        root = ET.fromstring(z.read(n))
        pics += sum(1 for _ in root.iter(HP + "pic"))
        for t in root.iter(HP + "t"):
            x = squash("".join(t.itertext()))
            if x:
                out.append(x)
    return out, pics


def compare(pieces, flat, by_line=None):
    """반환: (전체 수, 누락 목록). 긴 조각은 포함 여부, 짧은 조각은 등장 횟수(by_line 이 있으면 한 줄 안에서만)."""
    missing = []
    for p, n in Counter(pieces).items():
        if len(p) >= 10:
            if p not in flat:
                missing.extend([p] * n)
        else:
            have = (by_line or flat).count(p)
            if have < n:
                missing.extend([p] * (n - have))
    return len(pieces), missing


def check_rows(rows, flat):
    """반환: (대상 행 수, 없는 행, 순서가 다른 행)"""
    lost, moved, pos, total = [], [], 0, 0
    for cells in rows:
        vals = [squash(c) for c in cells]
        if sum(1 for v in vals if v) < 2:
            continue
        total += 1
        key = "".join(vals)
        at = flat.find(key, pos)
        if at >= 0:
            pos = at + len(key)
        elif key in flat:
            moved.append(" | ".join(v for v in vals))
        else:
            lost.append(" | ".join(v for v in vals))
    return total, lost, moved


def source_images(srcs, base):
    """반환: (래스터 그림 고유 수, SVG 수, 없는 파일 목록)"""
    raster, svg, broken = set(), 0, []
    for src in srcs:
        if not src:
            broken.append("(src 없음 — 변환기가 넣지 못한 그림)")
            continue
        if src.startswith("data:"):
            head, _, payload = src.partition(",")
            if "svg" in head:
                svg += 1
            else:
                raster.add(hashlib.sha1(payload.encode()).hexdigest())
            continue
        if re.match(r"(?i)https?:|//", src):
            raster.add(src)
            continue
        if src.lower().split("?")[0].endswith(".svg"):
            svg += 1
            continue
        p = (base / unquote(src.split("?")[0].split("#")[0]))
        if p.is_file():
            raster.add(hashlib.sha1(p.read_bytes()).hexdigest())
        else:
            broken.append(src)
    return len(raster), svg, broken


def pdf_images(reader):
    seen = set()
    for pg in reader.pages:
        try:
            for im in pg.images:
                seen.add(hashlib.sha1(im.data).hexdigest())
        except Exception:
            continue
    return len(seen)


def verify(src_path, pdf_path, hwpx=None, txt=None, show=20):
    """반환: (통과 여부, 출력 줄 목록)"""
    lines, ok = [], True
    raw = open(src_path, encoding="utf-8", errors="replace").read()
    is_txt = str(src_path).lower().endswith(".txt")
    reader = PdfReader(pdf_path)
    page_text = "\n".join((pg.extract_text() or "") for pg in reader.pages)
    flat = squash(page_text)
    by_line = "\n".join(squash(l) for l in page_text.splitlines())
    lines.append(f"PDF 페이지 {len(reader.pages)} · 추출 글자 {len(flat)}")
    if not flat:
        lines.append("  PDF 에서 글자를 못 뽑았다(이미지 PDF 이거나 변환 실패)")
        ok = False

    def report(label, total, missing, word="포함", tag="누락 의심"):
        nonlocal ok
        if not total:
            return
        lines.append(f"{label} {total} 중 {word} {total - len(missing)} ({(1 - len(missing) / total) * 100:.1f}%)")
        for m in missing[:show]:
            lines.append(f"  {tag}[{label}]: {m[:70]}")
        if len(missing) > show:
            lines.append(f"  … 외 {len(missing) - show}건")
        ok = ok and not missing

    src_imgs = None
    if is_txt:
        report("본문 조각", *compare(split_pieces(raw), flat, by_line))
    else:
        s = Source()
        s.feed(raw)
        report("본문 조각", *compare(split_pieces("".join(s.body)), flat, by_line))
        report(f"표 셀 조각(표 {s.tables}개)", *compare([p for c in s.done for p in split_pieces(c)], flat))
        total, lost, moved = check_rows(s.rows, flat)
        if total:
            report("표 행", total, lost + ["(행 순서 다름) " + m for m in moved], "일치", "확인 필요")
        raster, svg, broken = source_images(s.imgs, Path(src_path).parent)
        src_imgs = raster
        for b in broken:
            lines.append(f"  그림 파일 없음(원본 HTML 이 가리키는 파일): {b}")
        ok = ok and not broken
        src_urls = len(set(re.findall(r"https?://[^\s\"'<>]+", raw)))
    if hwpx:
        pieces, pics = hwpx_pieces(hwpx)
        report("원문(hwpx) 조각", *compare(pieces, flat, by_line))
        if not is_txt and pics != len(s.imgs):
            lines.append(f"  그림 수 불일치: hwpx 원문 {pics} · 변환 HTML {len(s.imgs)}")
            ok = False
    if txt:
        body = open(txt, encoding="utf-8", errors="replace").read()
        report("원문(txt) 조각", *compare(split_pieces(re.sub(r"<(표|그림|수식|[^<>\s]{1,6})>", "\n", body)), flat, by_line))
    private = sum(1 for ch in raw if unicodedata.category(ch) == "Co")
    if private:
        lines.append(f"참고: 한컴 전용 기호 {private}개는 대조에서 뺐다 — PDF 에서 네모로 보일 수 있으니 눈으로 한 번 본다")
    if src_imgs is not None:
        got = pdf_images(reader)
        img_ok = got >= src_imgs
        lines.append(f"그림(같은 그림은 한 번): 원본 {src_imgs} · PDF {got} → {'통과' if img_ok else '확인 필요(PDF 쪽이 적다)'}")
        if svg:
            lines.append(f"참고: SVG 그림 {svg}개는 PDF 에서 그림으로 남지 않아 세지 않았다 — 눈으로 확인")
        ok = ok and img_ok
        pdf_urls = len(set(re.findall(r"https?://\S+", page_text)))
        lines.append(f"URL(참고): 원본 {src_urls} · PDF 본문 {pdf_urls} — 링크 주소는 PDF 글자로 안 나올 수 있어 판정에 넣지 않는다")
    lines.append("판정: " + ("통과" if ok else "확인 필요"))
    return ok, lines


def main():
    ap = argparse.ArgumentParser(description="PDF 가 원본 내용을 담았는지 대조")
    ap.add_argument("--html", required=True, help="PDF 를 만든 HTML/xhtml 또는 원문 .txt")
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--hwpx", help="원본 hwpx (변환기가 떨어뜨린 내용 검출)")
    ap.add_argument("--txt", help="hwp5txt 결과 등 2차 원문")
    ap.add_argument("--show", type=int, default=20)
    a = ap.parse_args()
    try:
        ok, lines = verify(a.html, a.pdf, a.hwpx, a.txt, a.show)
    except Exception as e:
        print(f"입력을 열 수 없다: {type(e).__name__} {e}\n판정: 실패")
        sys.exit(2)
    print("\n".join(lines))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
