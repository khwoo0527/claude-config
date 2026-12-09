# 상태 강제(하네스) 패턴

서버 응답·DB 데이터로는 만들기 어려운 상태를 화면에 띄우려고 넣는 **임시 코드**다. 커밋에 섞이면 그대로 배포 사고다.

## 규칙 [필수]

1. **넣기 전에 보여 준다** — 파일:줄 · 넣을 코드 전문 · 강제하는 값 · 지우는 방법을 사용자에게 먼저 보이고 승인을 받는다.
2. **표식** — 모든 하네스 줄 위에 `TODO: [harness] {작업명} 화면 테스트 전용 — 커밋 전 반드시 제거` 를 단다(주석 문법은 언어에 맞게).
3. **기본값은 운영 동작** — 강제 값이 없으면(환경변수 미설정 · 쿼리 없음) 원래 코드 경로 그대로 흐르게 짠다. 실서버 케이스는 강제 없이 돌린다.
4. **최소 지점** — 응답을 파싱한 직후 한 곳에서 값만 덮는다. 분기·UI 코드를 고치지 않는다.
5. **제거 확인** — 테스트 후 지우고 다시 빌드하고 아래 세 가지를 보고한다.
   - `git diff` 에 `[harness]` 0건
   - 강제 키 이름(예: `APP_TEST_STATUS`) 0건
   - 빌드 오류 0건
6. **인코딩 보호 파일**(예: UTF-8 이 아닌 지역 코드페이지로 저장된 레거시 소스)은 작업 저장소에 안전 편집 도구가 있으면 그 도구로만 넣고 지운다. 도구가 없으면 아래 원리로 한다.
   - Write·Edit 도구는 파일을 UTF-8 로 다시 써서 그 인코딩의 비ASCII 글자를 깨뜨리므로 쓰지 않는다.
   - 바이너리로 읽어 `decode(원래 인코딩)` → 바뀌는 부분만 치환 → `encode(원래 인코딩)` 으로 쓴다. 먼저 `text.encode(원래 인코딩) == raw` 로 무손실 왕복을 확인한다. 텍스트 모드면 읽기·쓰기 양쪽에 `newline=''` 을 줘 줄끝(CRLF)을 보존한다.
   - 기존 비ASCII 주석은 깨져 보여도 고치거나 지우지 않는다. 넣고 지운 뒤 `git diff` 에 바꾼 줄만 뜨는지(줄끝 전량 변경 없음) 확인한다.

## 언어별 예

### C# — 환경변수로 파싱 결과 덮기
```csharp
// TODO: [harness] {작업명} 화면 테스트 전용 — 커밋 전 반드시 제거
var forced = Environment.GetEnvironmentVariable("APP_TEST_STATUS");
if (!string.IsNullOrEmpty(forced) && Enum.TryParse(forced, true, out DisplayStatus fs))
    info.Status = fs;
```
레시피 `launch.env` 에 `"APP_TEST_STATUS": "${case}"`, 실서버 케이스는 `""`.

### C++ (Win32) — 환경변수 또는 실행 인수
```cpp
// TODO: [harness] {작업명} 화면 테스트 전용 — 커밋 전 반드시 제거
if (const char* forced = std::getenv("APP_TEST_STATUS"); forced && *forced)
    status = ParseStatus(forced, status);
```

### 웹(Vue 등) — 쿼리 파라미터 또는 응답 가로채기
- 코드 수정 없이 되면 그쪽을 먼저 쓴다: 레시피 `eval` 로 `localStorage` 값을 넣거나 `window.fetch` 를 감싸서 응답만 바꾼다(페이지 로드 직후 · 새로고침 시 다시 넣어야 한다).
- 코드에 넣어야 하면 `import.meta.env.DEV && new URLSearchParams(location.search).get('mockStatus')` 처럼 **개발 빌드에서만** 동작하게 한다.

## 코드 없이 되는 방법을 먼저 찾는다

| 방법 | 쓸 수 있을 때 |
|---|---|
| 테스트 DB 데이터 조정 | 상태가 DB 값에서 나온다 · 롤백 가능(백업 후) |
| 설정 파일·레지스트리 테스트 키 | 프로그램에 이미 테스트 옵션이 있다 |
| 테스트 서버·테스트 계정 | 서버 담당자에게 상태별 계정을 받을 수 있다 |
| 웹 `eval` 로 응답 가로채기 | 웹 화면 |

전부 안 될 때만 코드 하네스를 넣는다. 어느 방법을 썼는지 보고서 "테스트 방법"에 적는다.
