# report.json 형식

`python -X utf8 "<스킬 폴더>/scripts/report.py" report.json out.html` → 이미지가 들어간 HTML 한 장. `<스킬 폴더>` 는 SKILL.md 실행 예시에 나온 실제 경로다.

```json
{
  "title": "#1234 알림 레이어 화면 테스트 (3차)",
  "meta": "2026-11-30 · 브랜치 … · 빌드본 … · 로컬 PostgreSQL · 계정 tester",
  "verdict": { "level": "ok", "text": "결과: 이상 없음 — 11개 상태 모두 통과" },
  "sections": [
    { "type": "text", "title": "테스트 방법", "items": ["…", "…"] },
    { "type": "table", "title": "요약",
      "columns": ["상태", "레이어 문구", "크기", "판정"],
      "rows": [
        ["Expired", "기간 만료 안내", "420×92", { "status": "ok", "text": "이상 없음" }],
        ["Disabled", { "text": "버튼 숨김", "colspan": 2 }, { "status": "ok" }]
      ] },
    { "type": "cases", "title": "변경된 화면 — 기대값 대조",
      "cases": [
        { "title": "Expired 기간 만료 안내", "tag": "신규",
          "images": [{ "src": "shots/run3/combo_Expired.png", "caption": "메인 화면 + 레이어" }],
          "fields": [["기대", "사용 기간이 끝났습니다.\n계속 쓰려면 …"], ["근거", "기획서 화면 2"]],
          "status": "ok", "status_text": "문구 · 줄바꿈 · 아이콘 일치" }
      ] },
    { "type": "gallery", "title": "기존 화면 — 동작 보존", "images": [{ "src": "…", "caption": "…" }] },
    { "type": "table", "title": "이전 회차 대비", "columns": ["화면", "크기", "다른 픽셀", "판정"], "rows": [] },
    { "type": "note", "title": "확인 못 한 것 · 참고", "items": ["…"] },
    { "type": "code", "title": "사용한 하네스(제거됨)", "body": "…" }
  ]
}
```

- `status`: `ok`(통과) · `warn`(확인 필요) · `fail`(실패) · `skip`(미검사). 셀에 `{ "status": "ok" }` 만 주면 기본 문구가 들어간다.
- `verdict.level` 도 같은 값. **하나라도 fail 이면 verdict 는 fail, 미검사가 있으면 결론에 그 사실을 적는다.** `report.py` 는 표 · 케이스에 fail 이 있는데 verdict 가 fail 이 아니면 HTML 을 만들지 않고 종료 1 로 멈추고, skip 이 있는데 결론 문장에 "미검사"가 없으면 경고를 찍는다.
- 줄바꿈이 있는 `fields` 값은 인용 상자로 그려진다(기대 문구 대조용).

## 보고서에 반드시 들어가는 것

1. **결론 한 줄** — 통과/실패 수 · 미검사 수
2. **테스트 방법** — 빌드본 경로 · 환경(DB·서버) · 상태를 만든 방법(하네스·데이터·테스트 계정) · 하네스 제거 확인 결과
3. **요약표** — 테스트 목록의 모든 케이스(건너뛴 것은 `skip` 과 이유)
4. **변경된 화면 카드** — 캡처 + 기대값(기획서·피그마·이슈 문구) + 판정
5. **기존 화면** — 바뀌지 않아야 할 화면이 그대로인지(가능하면 이전 회차와 픽셀 비교)
6. **확인 못 한 것** — 실서버에서 못 본 값 · 환경 부재 · 콘솔 오류 등. 비워 두지 않는다(없으면 "없음")
7. 회차가 2회 이상이면 **회차별 변경 표**
