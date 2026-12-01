# hwp / hwpx → PDF 변환과 검증

사용자는 한컴오피스가 없어 hwp/hwpx 를 열 수 없다. 첨부에 있으면 PDF 로 바꿔 **원본과 같은 폴더**에 넣고 대조 결과를 보고한다.
기준: **내용·표·그림만 같으면 된다. 줄바꿈 위치·글꼴은 무관.**

아래 명령의 `<스킬 폴더>` 는 이 스킬을 불렀을 때 표시되는 Base directory 다.

## 준비
```powershell
python -I -c "import hwp5, pypdf"       # 실패하면 멈추고 사용자에게 알린다(임의로 설치하지 않는다)
$work = "<scratchpad>\hwp_<날짜>"       # 원본은 여기로 복사해서만 다룬다 (신뢰할 수 없는 파일)
New-Item -ItemType Directory -Force $work | Out-Null
Copy-Item -LiteralPath "<원본 경로>" "$work\in.hwp"   # 또는 in.hwpx
```
- 폴더에서 고를 때 `-Filter *.hwp` 는 `.hwpx` 까지 잡는다. `Where-Object { $_.Extension -eq '.hwp' }` 로 가른다.
- 확장자와 실제 형식이 다를 수 있다. `Not an OLE2 Compound Binary File` 이 나오면 hwpx 다.

## 한 번에 (권장)
```powershell
python -I -X utf8 "<스킬 폴더>\scripts\handover_build.py" "$work\in.hwp" "$work\out"
```
- hwp : `hwp5html` → `out\in_html\index.xhtml` · `hwp5txt` → `out\in.txt` · Edge → `out\in.pdf` · 대조(xhtml + txt)
- hwpx: `hwpx2html.py` → `out\in.html` · Edge → `out\in.pdf` · 대조(html + **원본 hwpx 의 모든 글자 조각**)
- 종료코드 0 통과 · 1 확인 필요 · 2 실패.

## 판정 읽는 법
| 출력 줄 | 뜻 | 할 일 |
|---|---|---|
| `원문 글자 조각 N 중 반영 M` (hwpx2html) | 변환기가 원문을 HTML 로 다 옮겼나 | `반영 안 됨` 이 있으면 그 문장을 보고에 적는다 |
| `본문 조각` · `표 셀 조각` | 변환 HTML 의 내용이 PDF 에 있나 | `누락 의심` 을 PDF 에서 직접 찾아 확인 |
| `원문(hwpx) 조각` · `원문(txt) 조각` | 변환기가 떨어뜨린 내용까지 포함한 원문 대조 | 위와 같음. hwp 는 하이퍼링크 주소가 여기서 자주 걸린다 |
| `표 행 N 중 일치 M` | 한 행의 셀 값이 원래 순서대로 PDF 에 이어져 있나. `(행 순서 다름)` 은 행은 있는데 순서가 바뀐 것 | 해당 행을 PDF 에서 찾아 칸·행이 맞는지 본다 |
| `그림(같은 그림은 한 번): 원본 n · PDF m` | 원본은 파일·data URI 내용이 같은 그림을 하나로 센다(hwp 는 같은 그림을 다른 bindata 파일로 두기도 한다). PDF 쪽이 적으면 확인 필요 | 적을 때만 PDF 를 열어 본다 |
| `SVG 그림 n개는 … 세지 않았다` | SVG 는 PDF 에서 그림이 아니라 선으로 남아 셀 수 없다 | PDF 에서 눈으로 확인 |
| `그림 파일 없음(원본 HTML 이 가리키는 파일)` | 변환 HTML 의 그림 파일이 없다 — PDF 에는 깨진 그림이 들어간다 | 그림이 빠졌다고 보고한다 |
| `한컴 전용 기호 n개는 대조에서 뺐다` | ①② 같은 한컴 전용 글자는 PDF 글꼴에 없다 | PDF 에서 네모로 보이는지 눈으로 확인하고 보고에 적는다 |
| `그림 확인: …(브라우저 표시 불가 형식)` | emf·wmf 등은 PDF 에 안 나온다 | 그림이 빠졌다고 보고한다 |

- `누락 의심` 은 표 셀 줄바꿈·특수 기호 때문에 생길 수 있다. **확인하지 않고 "이상 없음"이라고 쓰지 않는다.**
- 확인이 끝나면 PDF 를 원본과 같은 폴더(원본 파일명 + `.pdf`)로 복사한다.

## 알려진 한계
- hwpx: 문단·표·그림·글상자·각주/미주·머리말/꼬리말·수식 스크립트를 옮긴다. 도형 배치·서식은 버린다. 각주와 머리말은 문서 끝에 모아 붙인다.
- hwp: `hwp5html` 이 하이퍼링크 필드 글자를 떨어뜨릴 수 있다 → `hwp5txt` 대조로 잡는다. `hwp5txt` 는 표·그림을 뺀 글만 낸다.
- hwp 의 HTML(`index.xhtml`)은 `styles.css`·`bindata\` 를 참조한다. **HTML 은 전달용이 아니다. PDF 만 전달한다.**
- PDF 의 표 개수는 셀 수 없다. 셀 값과 행 단위 대조로 대신 본다. 셀 하나짜리 행은 행 대조에서 빠진다.
- 같은 그림이 여러 번 나오던 것 중 일부만 빠진 경우와 SVG 가 빠진 경우는 그림 수로 못 잡는다.

## 단계별로 따로 돌릴 때
```powershell
$s = "<스킬 폴더>\scripts"
$edge = 'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
hwp5html --output "$work\html" "$work\in.hwp"
hwp5txt --output "$work\in.txt" "$work\in.hwp"
python -I -X utf8 "$s\hwpx2html.py" "$work\in.hwpx" "$work\in.html"
Start-Process -FilePath $edge -Wait -ArgumentList '--headless=new','--disable-gpu','--no-pdf-header-footer',"--print-to-pdf=$work\out.pdf","file:///$($work.Replace('\','/'))/html/index.xhtml"
python -I -X utf8 "$s\pdf_verify.py" --html "$work\html\index.xhtml" --pdf "$work\out.pdf" --txt "$work\in.txt"
python -I -X utf8 "$s\pdf_verify.py" --html "$work\in.html" --pdf "$work\out.pdf" --hwpx "$work\in.hwpx"
```
- Edge 를 `& $edge ...` 로 부르면 **바로 돌아오고 PDF 는 몇 초 뒤에 생긴다.** 반드시 `Start-Process -Wait` 를 쓰고 PDF 가 생겼는지 확인한 뒤 검증한다.
