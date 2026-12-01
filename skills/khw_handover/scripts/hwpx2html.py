# -*- coding: utf-8 -*-
"""hwpx(OWPML zip) -> 단독 HTML. 문단·표·그림·글상자·각주·머리말/꼬리말의 내용만 옮긴다(서식은 버림).

사용: python -I hwpx2html.py <입력.hwpx> <출력.html>
- 그림은 BinData 를 data: URI 로 넣는다.
- 변환 뒤 원문의 모든 글자 조각(hp:t)이 결과에 들어갔는지 스스로 대조해 출력한다.
종료코드: 0 통과 · 1 확인 필요(반영 안 된 조각·표시 못 하는 그림) · 2 입력 오류
"""
import argparse, base64, html, re, sys, zipfile
from xml.etree import ElementTree as ET

for s in (sys.stdout, sys.stderr):
    try:
        s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
HC = "{http://www.hancom.co.kr/hwpml/2011/core}"
LABELS = {"footNote": "각주", "endNote": "미주", "header": "머리말", "footer": "꼬리말"}
MIME = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "bmp": "image/bmp", "gif": "image/gif", "svg": "image/svg+xml"}


def local(e):
    return e.tag.split("}")[-1]


def squash(t):
    return re.sub(r"\s+", "", t)


class Conv:
    def __init__(self):
        self.extra = []
        self.counts = {}

    def bump(self, k):
        self.counts[k] = self.counts.get(k, 0) + 1

    def text(self, t):
        out = [html.escape(t.text or "")]
        for sub in t:
            name = local(sub)
            if name == "lineBreak":
                out.append("<br>")
            elif name == "tab":
                out.append(" ")
            out.append(html.escape("".join(sub.itertext()) if name not in ("lineBreak", "tab") else ""))
            if sub.tail:
                out.append(html.escape(sub.tail))
        return "".join(out)

    def paras(self, parent):
        return "<br>".join(self.para(p) for p in parent.findall(HP + "p"))

    def para(self, p):
        return "".join(self.node(c) for run in p.findall(HP + "run") for c in run)

    def node(self, e):
        name = local(e)
        if name == "t":
            return self.text(e)
        if name == "tbl":
            self.bump("표")
            return self.table(e) + self.caption(e)
        if name == "pic":
            img = e.find(".//" + HC + "img")
            self.bump("그림")
            tag = '<img data-bin="%s" style="max-width:100%%">' % img.get("binaryItemIDRef", "") if img is not None else ""
            return tag + self.caption(e)
        if name == "equation":
            sc = e.find(HP + "script")
            self.bump("수식")
            return "<code>%s</code>" % html.escape("".join(sc.itertext())) if sc is not None else ""
        if name in LABELS:
            self.bump(LABELS[name])
            inner = "".join(self.node(c) for c in e)
            self.extra.append('<div class="note"><b>[%s]</b> %s</div>' % (LABELS[name], inner))
            return "<sup>[%s]</sup>" % LABELS[name] if name in ("footNote", "endNote") else ""
        if name == "subList":
            return self.paras(e)
        if name == "drawText":
            self.bump("글상자")
            return '<div class="box">%s</div>' % "".join(self.node(c) for c in e)
        return "".join(self.node(c) for c in e)

    def caption(self, e):
        cap = e.find(HP + "caption")
        return '<div class="cap">%s</div>' % "".join(self.node(c) for c in cap) if cap is not None else ""

    def table(self, tbl):
        rows = {}
        for tr in tbl.findall(HP + "tr"):
            for tc in tr.findall(HP + "tc"):
                addr, span = tc.find(HP + "cellAddr"), tc.find(HP + "cellSpan")
                r = int(addr.get("rowAddr", 0)) if addr is not None else len(rows)
                c = int(addr.get("colAddr", 0)) if addr is not None else 0
                cs = int(span.get("colSpan", 1)) if span is not None else 1
                rs = int(span.get("rowSpan", 1)) if span is not None else 1
                sub = tc.find(HP + "subList")
                rows.setdefault(r, []).append((c, cs, rs, self.paras(sub) if sub is not None else ""))
        h = ["<table>"]
        for r in sorted(rows):
            h.append("<tr>")
            for c, cs, rs, inner in sorted(rows[r], key=lambda x: x[0]):
                attrs = (' colspan="%d"' % cs if cs > 1 else "") + (' rowspan="%d"' % rs if rs > 1 else "")
                h.append("<td%s>%s</td>" % (attrs, inner))
            h.append("</tr>")
        h.append("</table>")
        return "".join(h)


def source_pieces(z, sections):
    """원문 글자 조각 전부(조상 무관). 검증의 기준."""
    out = []
    for s in sections:
        for t in ET.fromstring(z.read(s)).iter(HP + "t"):
            x = squash("".join(t.itertext()))
            if x:
                out.append(x)
    return out


def main():
    ap = argparse.ArgumentParser(description="hwpx -> 단독 HTML")
    ap.add_argument("src")
    ap.add_argument("dst")
    a = ap.parse_args()
    try:
        z = zipfile.ZipFile(a.src)
    except (OSError, zipfile.BadZipFile) as e:
        print(f"hwpx 를 열 수 없다({type(e).__name__}). 확장자만 hwpx 인 hwp 일 수 있다 → hwp5html 로.\n판정: 실패")
        sys.exit(2)
    names = z.namelist()
    sections = sorted(n for n in names if re.match(r"Contents/section\d+\.xml$", n))
    if not sections:
        print("Contents/section*.xml 이 없다.\n판정: 실패")
        sys.exit(2)
    bins, bad_img = {}, []
    for n in names:
        if n.startswith("BinData/") and not n.endswith("/"):
            key = n.split("/")[-1]
            ext = key.rsplit(".", 1)[-1].lower()
            bins[key.rsplit(".", 1)[0]] = (MIME.get(ext), n, ext)
    conv, body = Conv(), []
    for s in sections:
        for p in ET.fromstring(z.read(s)).findall(HP + "p"):
            t = conv.para(p)
            body.append("<p>%s</p>" % t if t.strip() else "<p>&nbsp;</p>")
    body.extend(conv.extra)

    def img(m):
        mime, name, ext = bins.get(m.group(1), (None, None, "?"))
        if name is None:
            bad_img.append(f"{m.group(1)}(파일 없음)")
            return 'alt="[그림 없음]"'
        if mime is None:
            bad_img.append(f"{m.group(1)}.{ext}(브라우저 표시 불가 형식)")
            return 'alt="[그림 %s.%s — 표시 불가 형식]"' % (m.group(1), ext)
        return 'src="data:%s;base64,%s"' % (mime, base64.b64encode(z.read(name)).decode())

    doc = re.sub(r'data-bin="([^"]*)"', img, "".join(body))
    out = ('<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>'
           'body{font-family:"Malgun Gothic",sans-serif;font-size:13px;line-height:1.5;margin:24px}'
           "p{margin:2px 0}table{border-collapse:collapse;margin:6px 0;font-size:12px}td{border:1px solid #444;padding:4px;vertical-align:top}"
           ".box{border:1px solid #888;padding:4px;margin:4px 0}.note{margin:6px 0;padding-top:4px;border-top:1px dotted #888;font-size:12px}"
           "@page{size:A4;margin:12mm}</style></head><body>%s</body></html>" % doc)
    with open(a.dst, "w", encoding="utf-8") as f:
        f.write(out)

    plain = squash(html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"(?is)<style.*?</style>", "", out))))
    pieces = source_pieces(z, sections)
    missing = [p for p in pieces if p not in plain]
    print("구역", len(sections), "· " + " · ".join(f"{k} {v}" for k, v in conv.counts.items()) if conv.counts else f"구역 {len(sections)}")
    print(f"원문 글자 조각 {len(pieces)} 중 반영 {len(pieces) - len(missing)}")
    for m in missing[:20]:
        print("  반영 안 됨:", m[:60])
    for b in bad_img:
        print("  그림 확인:", b)
    ok = not missing and not bad_img
    print("판정:", "통과" if ok else "확인 필요")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
