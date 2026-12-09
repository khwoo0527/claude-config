# 레시피 단계 문법

레시피는 **한 프로그램을 띄워 대상 화면까지 가서 캡처하는 순서**다. 케이스(상태)는 `${case}` 로 바꿔 끼운다.
레시피는 `references/apps/{프로그램}.json` 에 두고 다음 테스트에서 재사용한다.

## 공통

- 치환: `${case}` · `${var:이름}`(`-Var k=v` / `--var k=v`) · `${env:이름}`(데스크톱 · 웹 모두 프로세스 → 사용자 환경변수 순으로 읽는다 — 사용자가 사용자 환경변수로 넣었으면 Claude Code 를 다시 시작하지 않아도 읽힌다)
- **비밀번호·토큰은 레시피에 직접 쓰지 않는다** → `${env:SCREEN_TEST_PWD}` 처럼 환경변수로만. 실행 로그에는 입력값을 남기지 않는다(settext·type 은 항상 "값 비공개"). 데스크톱 `key` 로 글자를 칠 때는 자동으로 비공개다(ENTER·TAB·F1 같은 특수 키 이름만 로그에 남는다). 그 밖의 단계(`gettext` 로 비밀 칸을 읽을 때 등)는 그 단계에 `"secret": true` 를 주면 로그에 값을 남기지 않는다. `gettext` 에 `as` 를 주면 읽은 값이 result.json `windows` 에 저장되므로 비밀 칸에는 `as` 를 쓰지 않는다.
- 모든 단계에 `"if": "별칭"` / `"ifNot": "별칭"` — 앞 단계에서 찾은 창·요소가 있을 때만(없을 때만) 실행.
- 결과: `{out}/result.json` — `pid` · `windows`(별칭별 찾은 창, 못 찾았으면 null) · `shots`(이름·파일·화면 좌표 rect) · `log` · `error`(웹은 `console` 오류도)
- 종료코드: 0 성공 · 1 단계 실패(result.json `error`) · 2 인자 오류(웹 — 레시피 없음 · JSON 오류 · `steps` 없음 · 값 없는 옵션 · `=` 없는 `--var` · **모르는 옵션**. 오타 옵션은 무시되지 않고 2 로 멈춘다)

## 데스크톱 — `desktop.ps1`

```json
{
  "app": "my-app",
  "steps": [
    { "do": "launch", "exe": "C:\\...\\App.exe", "cwd": "D:\\App", "env": { "APP_TEST_STATUS": "${case}" } },
    { "do": "wait-window", "match": "로그인", "as": "login", "timeout": 40 },
    { "do": "settext", "win": "login", "class": "*EDIT*", "nth": 1, "value": "${env:SCREEN_TEST_PWD}" },
    { "do": "key", "win": "login", "class": "*EDIT*", "nth": 1, "keys": "ENTER" },
    { "do": "wait-window", "match": "^ConfirmDialog", "as": "confirm", "timeout": 15, "optional": true },
    { "do": "child", "win": "confirm", "nth": 0, "as": "confirmPanel", "if": "confirm" },
    { "do": "mouse", "win": "confirmPanel", "x": 200, "y": 280, "if": "confirm" },
    { "do": "wait-window", "match": "메인 창 제목", "as": "main", "timeout": 40 },
    { "do": "sleep", "sec": 10 },
    { "do": "capture", "win": "main", "name": "main" },
    { "do": "mouse", "win": "main", "x": 900, "y": 600 },
    { "do": "wait-window", "match": "^WindowsForms10\\.Window\\.20808", "as": "layer", "timeout": 2, "optional": true },
    { "do": "capture", "win": "layer", "name": "layer", "if": "layer" }
  ]
}
```

| 단계 | 인자 | 설명 |
|---|---|---|
| `launch` | `exe` `cwd` `args` `env` | 실행. `env` 값이 빈 문자열이면 그 변수를 지운다(실서버 케이스). `exe` · `args` 에 `${env:…}` 를 쓰면 로그 · result.json 에는 치환 전 틀(`${env:X}`)만 남는다 |
| `attach` | `process` `timeout` | 런처가 다른 프로세스를 띄울 때 그 프로세스로 갈아탄다(이름 · `launch` 시각 이후 시작된 것만 · `launch` 없이 쓰면 오류) |
| `wait-window` | `match`(정규식 · `"클래스 제목"` 에 대조) `as` `timeout` `optional` | 그 프로세스의 보이는 최상위 창. 팝업·드롭다운(ToolStripDropDown 등)도 여기서 잡힌다 |
| `child` | `win` `class` `nth` `as` | 보이는 자식 창을 별칭으로(창 없는 버튼이 그려진 패널 등) |
| `mouse` | `win` `x` `y` `action`(click·move·dblclick) | **그 창 핸들에만** 마우스 메시지(클라이언트 좌표). 실제 커서는 움직이지 않는다 |
| `settext` `click` `command` `key` `combo` `menu` `tree` `gettext` | `win` + `text`·`class`·`nth` + `value`·`keys`·`index`·`path` | `scripts/win.ps1` 그대로 |
| `sleep` | `sec` · `ms` | 조회 완료 대기. 가능하면 `wait-window` 로 조건 대기 |
| `capture` | `win` `name` | 그 창만 캡처(PrintWindow) + 화면 좌표 기록 → compose 에 쓰인다 |

- 창 없는 컨트롤(WPF 창 안 컨트롤 · 직접 그리는 버튼 · 툴바 단추 등)은 같은 기능의 메뉴·단축키가 없을 때 `mouse` 로 부모 창에 좌표 클릭한다. `mouse` 는 그 창 핸들에만 메시지를 보내므로 다른 창을 누르지 않는다(실제 커서를 움직이는 클릭과 다르다 — `window-control.md` §3). 좌표는 **캡처 이미지에서 재고 소스의 배치와 대조**한다.
- `-KeepOpen` 이면 끝나도 프로그램을 닫지 않는다. 닫을 때는 result.json 의 `pid` 만 `Stop-Process` 한다.
- `-KeepOpen` 이 아니면 끝에 launch · attach 한 pid 를 종료하되 **시작 시각이 잡을 때와 같을 때만** 종료한다(PID 재사용 방지). 다르면 `종료 안 함 pid=…` 를 로그에 남긴다(실행 시험 미측정 · 2026-12-02 코드 대조만).

## 웹 — `web.mjs`

```json
{
  "app": "my-web",
  "viewport": { "width": 1280, "height": 800 },
  "steps": [
    { "do": "goto", "url": "http://localhost:8080/login" },
    { "do": "type", "selector": "#userId", "value": "${env:SCREEN_TEST_ID}" },
    { "do": "type", "selector": "#password", "value": "${env:SCREEN_TEST_PWD}" },
    { "do": "click", "selector": "button[type=submit]" },
    { "do": "wait", "selector": ".dashboard", "timeout": 20 },
    { "do": "goto", "url": "http://localhost:8080/list?mockStatus=${case}" },
    { "do": "wait", "selector": ".toast", "as": "toast", "timeout": 3, "optional": true },
    { "do": "capture", "name": "page" },
    { "do": "capture", "selector": ".modal", "name": "modal", "pad": 8, "if": "toast" }
  ]
}
```

| 단계 | 인자 | 설명 |
|---|---|---|
| `goto` | `url` `timeout` `optional` `logUrl:false`(토큰이 든 URL) | 이동 후 `readyState=complete` 까지 대기. 제한 시간을 넘기면 실패(`optional` 이면 로그만 남기고 계속) |
| `wait` | `selector` `text` `as` `timeout` `optional` | 요소가 보일 때까지(크기 0 은 안 보임으로 본다) |
| `click` | `selector` | 화면에 스크롤 후 중앙에 실제 마우스 이벤트 |
| `type` | `selector` `value` `clear`(기본 true) | 포커스 → 지우기 → 입력 |
| `key` | `key`(Enter Tab Escape Backspace Arrow*) | |
| `eval` | `js` `as` | 상태 강제(localStorage·mock)나 값 읽기. 결과는 `windows["eval:as"]` |
| `capture` | `name` `selector` `pad` `fullPage` | 페이지 또는 요소만 |
| `sleep` | `sec` · `ms` | 고정 대기 |
| `pause` | `message` | 로그에 표시만 한다(멈추지 않는다) |

- 브라우저는 **임시 프로필**로 따로 뜬다 — 사용자 브라우저의 쿠키·세션은 쓰지 않는다. 기본 headless · `--headed` 는 같이 보기 모드에서만.
- 브라우저 찾는 순서: 환경변수 `SCREEN_TEST_BROWSER` → 레시피 `browser` → `ProgramFiles(x86)` · `ProgramFiles` · `LOCALAPPDATA` 아래 Edge → Chrome.
- 콘솔 오류·예외는 `result.console` 에 모인다 → 보고서 "확인 필요"에 올린다.
