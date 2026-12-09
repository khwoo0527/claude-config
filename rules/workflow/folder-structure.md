---
paths:
  - ".claude/**"
---

# .claude 폴더 구조 정책 (단일 진실 원천)

> `.claude/` 안에 새 문서/폴더를 추가할 때 **"어디에 두지?"** 를 결정하는 기준.
>
> README 의 폴더 트리는 "현재 무엇이 있는가" 의 스냅샷. 이 문서는 "왜 거기에 두는가 + 새로 추가할 때 어디에 두는가" 의 결정 기준이다.

---

## 1. 폴더 매트릭스 (정체성 한눈에)

| 폴더 | 정체성 | 자동 로딩 | 새 프로젝트 시 | 누적 자산? |
|---|---|:-:|---|:-:|
| `/CLAUDE.md` (프로젝트 루트) | 이 프로젝트의 정의 | ✅ Claude Code 기본 | 새로 작성 | ❌ |
| `rules/memory/` | 사용자 작업 스타일 + 핵심 원칙 | ✅ rules 상시 자동 (`paths` 없음) | 그대로 (범용) | ✅ |
| `rules/tech/` | 기술별 노하우 | ✅ 조건부 자동 (`paths` 매칭 파일 작업 시) | 그대로 (범용) | ✅ |
| `rules/workflow/` | 가이드/정책 (단일 진실 원천) | ✅ `paths` 유무 따라 상시/조건부 자동 | 그대로 (범용) | ✅ |
| `agents/` | 에이전트 정의 | (호출 시) | 그대로 (범용) | ✅ |
| `commands/` | 슬래시 커맨드 | (호출 시) | 그대로 (범용) | ✅ |
| `skills/` | 자체 제작 스킬 (Skill 도구로 로드) | (호출 시) | 그대로 (범용) | ✅ |
| `scripts/` | 보조 스크립트 (사용자가 직접 실행) | ❌ | 그대로 (범용) | ✅ |
| `agent-memory/{name}/` | 에이전트별 작업 컨텍스트 캐시 | ❌ 에이전트 진입 시 자기 캐시 Read | **리셋** | ❌ |
| `templates/` | 자동 복사용 빈 골격 + 카탈로그 | ❌ 수동 참조 | 그대로 (범용) | ✅ |
| `settings.json` | 권한/훅 (공유) | ✅ Claude Code | 검토 후 유지 | (범용) |
| `settings.local.json` | 로컬 권한/토큰 | ✅ Claude Code | **확인/리셋** | ❌ |

### 핵심 분류

- **누적 자산** = 다른 프로젝트에서도 그대로 통하는 가치
- **프로젝트 종속** = `agent-memory/`, `settings.local.json`, `/CLAUDE.md`

---

## 2. 새 문서 추가 결정 트리

```
새 문서를 추가하려고 한다 — 어디에 두지?

1️⃣ 다른 프로젝트에도 그대로 재사용 가능한가?
  ❌ NO (이 프로젝트만의 정보)
    → /CLAUDE.md (프로젝트 정의) 또는 agent-memory/{name}/ (작업 캐시)

  ✅ YES → 2️⃣

2️⃣ 어떤 종류인가?

  📌 사용자 작업 스타일 / 선호 / 원칙
    → rules/memory/feedback_*.md 또는 user_*.md
    → 폴더에 두기만 하면 자동 로딩 (인덱스/paths 불필요 — paths 넣으면 안 됨)

  📌 기술 스택 노하우 (안티패턴, 함정, 베스트 프랙티스)
    → rules/tech/{tech}.md
    → rules-guide.md 기준으로 작성

  📌 가이드 / 정책 (어떻게 작성하는가, 왜 그렇게 하는가)
    → rules/workflow/{name}.md
    → 단일 진실 원천 — 정책 변경 시 한 곳만 수정하면 전체 반영

  📌 에이전트 정의
    → agents/{name}.md
    → agent-guide.md 기준으로 작성

  📌 슬래시 커맨드 정의
    → commands/{name}.md

  📌 자동 복사용 빈 골격 (사용자가 수정해서 쓰는 시작점)
    → templates/{NAME}-TEMPLATE.md (CLAUDE-TEMPLATE.md 처럼)
    → 또는 templates/{folder}/ (designs/ 처럼 카탈로그)

3️⃣ 로딩 방식 결정 (가이드/정책/메모리 문서 한정)

  🔑 신 로딩 모델 (2026-07): `.claude/rules/**` 는 Claude Code 가 네이티브 자동 로딩한다.
     - `paths` 없음 → 매 세션 상시 로딩 (토큰 예산 소모 — 상시 총량 예산은 session-init.md 가 진실 원천, 수치는 그쪽 참조)
     - `paths` 있음 → 매칭 패턴 파일 작업 시 조건부 로딩
     - rules 밖 (templates/, agents/ 가 참조하는 문서 등) → 여전히 명시적 Read 필요

  📌 새 문서의 로딩 방식 선택:
    ✅ 모든 세션에 필요한 소형 문서 (사용자 원칙 등) → rules/ + paths 없음
    ✅ 특정 파일/작업에서만 필요 → rules/ + paths 글롭
       (글롭 적정성 필수 확인 — 과포괄 글롭은 무관 스택 프로젝트에서 대형 룰 오로딩 유발)
    ✅ 계획/검토성 작업용 (파일 매칭으로 못 잡음) → session-init.md 매트릭스에 작업 유형 등록
    ❌ rules 밖 문서인데 어디서도 참조 안 됨 → 페이퍼워크 — 진입 경로 추가 필요!

  📌 책임 분리
    - 상시/조건부 판단 기준 + 예산: `session-init.md` "자동 로딩" 섹션이 진실 원천
    - 에이전트 (agents/*) → Task tool 호출 메커니즘 별도, CLAUDE.md "에이전트 진입 절차" 가 강제
```

---

## 3. rules/workflow vs templates 구분 (자주 헷갈림)

| 구분 | rules/workflow/ | templates/ |
|---|---|---|
| 본질 | **가이드 + 정책** (어떻게 작성하는가) | **빈 골격 + 카탈로그** (자동 복사용 시작점) |
| 사용 방식 | 작업 시점 Read 해서 따름 | 새 프로젝트 시작 시 복사 → 수정 |
| 예시 | `rules-guide.md` (rules/tech 작성법), `agent-guide.md` (에이전트 작성법), `prd-guide.md` (PRD 작성법) | `CLAUDE-TEMPLATE.md` (프로젝트 루트 CLAUDE.md 의 빈 골격), `designs/{brand}.md` (DESIGN.md 레퍼런스) |
| 변경 빈도 | 정책 진화에 따라 가끔 | 거의 안 바뀜 (골격이라서) |

### 판별 기준 (한 줄)

> **읽고 따르는가 (rules/workflow) vs 복사하고 수정하는가 (templates)**

### 실제 적용 사례

- **prd-guide.md** — "PRD 를 어떻게 작성할까" 의 가이드 → `rules/workflow/`
- **CLAUDE-TEMPLATE.md** — 프로젝트 루트 CLAUDE.md 의 빈 골격 → `templates/`
- **agent-guide.md** — "새 에이전트를 어떻게 작성할까" 의 가이드 → `rules/workflow/`
- **designs/{brand}.md** — DESIGN.md 작성 시 참고할 브랜드 카탈로그 → `templates/`

---

## 4. memory vs agent-memory 구분 (자주 헷갈림)

| 구분 | rules/memory/ | agent-memory/{name}/ |
|---|---|---|
| 성격 | 사용자 작업 스타일 / 선호 / 원칙 | 에이전트별 작업 컨텍스트 캐시 |
| 범위 | 프로젝트 무관 (범용) | 프로젝트 종속 |
| 누적? | ✅ 누적 자산 | ❌ 새 프로젝트 시 리셋 |
| 자동 로딩 | ✅ rules 상시 자동 (paths 없음) | ❌ 에이전트 진입 시 자기 캐시만 |
| 인덱스 | 불필요 (폴더에 두면 자동) | MEMORY.md 단일 파일 |
| 다른 프로젝트로 복사? | ✅ 그대로 | ❌ 절대 X |

### 판별 기준 (한 줄)

> **새 프로젝트에서도 통하는가 (memory) vs 이 프로젝트만의 작업 캐시인가 (agent-memory)**

자세한 분기 룰: [`agent-memory.md`](agent-memory.md), [`tech-knowledge.md`](tech-knowledge.md) 참조.

---

## 5. 폴더별 추가 시 체크리스트

### rules/memory/ 에 추가
- [ ] `feedback_*.md` 또는 `user_*.md` 명명 규칙 따름
- [ ] frontmatter `name`, `description`, `type` (user/feedback/project/reference) 명시
- [ ] **`paths` frontmatter 넣지 않음** (넣으면 조건부로 바뀌어 세션 시작 시 누락)
- [ ] 다른 프로젝트에서도 그대로 통하는지 확인 (이 프로젝트 종속이면 X)

### rules/tech/ 에 추가
- [ ] [`tech-knowledge.md`](tech-knowledge.md) 의 누적 정책 따름
- [ ] [`rules-guide.md`](rules-guide.md) 의 품질 평가 체계 적용 + 신규/대폭 수정 시 [`/score-rules`](../../commands/score-rules.md) 객관 채점
- [ ] frontmatter `paths` 매칭 (자동 로딩 영역 정의)

### rules/workflow/ 에 추가
- [ ] 단일 진실 원천 위반 X (다른 곳에 같은 정책 있는지 확인)
- [ ] **🔑 로딩 방식 결정** (§ 2 결정 트리 3️⃣): 상시(paths 없음, 소형 한정) vs 조건부(paths 글롭 — 적정성 확인)
- [ ] 다른 문서에서 이 가이드 참조 가능하도록 명시적 제목
- [ ] 계획/검토성 작업용이면 `session-init.md` 매트릭스에 작업 유형 + 로딩 대상 등록
- [ ] 누락 시 발생 문제를 `session-init.md` "로딩하지 않았을 때 발생하는 문제" 표에 추가

### agents/ 에 추가
- [ ] [`agent-guide.md`](agent-guide.md) 의 표준 구조 따름
- [ ] description 에 한국어 자연 호출 `<example>` 2~3개
- [ ] 본문에 진입 절차 명시 X (CLAUDE.md 자동 로딩 강제)
- [ ] 자기 캐시 필요 여부 결정 → `agent-memory/{name}/MEMORY.md`

### commands/ 에 추가
- [ ] 슬래시 호출 형식 명확 (인수 / 옵션 명시)
- [ ] 에이전트 호출이면 위임 명시 (직접 구현 X)

### templates/ 에 추가
- [ ] **자동 복사용 빈 골격인가** 확인 (가이드면 rules/workflow/ 가 맞음)
- [ ] 또는 카탈로그/레퍼런스 모음인가 확인

### agent-memory/{name}/ 에 추가
- [ ] [`agent-memory.md`](agent-memory.md) 의 표준 형식 따름
- [ ] `MEMORY.md` 단일 파일 (다중 파일 모델 안티패턴)
- [ ] 다른 프로젝트에 통하는 노하우면 → `rules/tech/` 또는 `rules/workflow/` 로 이전

---

## 6. 안티패턴

### 폴더 정체성 위반
- ❌ `rules/workflow/` 에 빈 골격 (예: `*-TEMPLATE.md`) — `templates/` 가 맞음
- ❌ `templates/` 에 가이드/정책 — `rules/workflow/` 가 맞음
- ❌ `agent-memory/` 에 다른 프로젝트에 통할 일반 노하우 — `rules/tech/` 로
- ❌ `rules/memory/` 에 이 프로젝트 종속 정보 — `/CLAUDE.md` 또는 `agent-memory/` 로

### 단일 진실 원천 위반
- ❌ 같은 정책이 여러 위치에 박힘 (예: 외부 서비스 위치 정의를 본문 여러 곳에)
- ❌ 가이드 본문이 다른 가이드와 중복 (참조로 대체)
- ❌ `agents/` 본문에 진입 절차 명시 (CLAUDE.md 자동 로딩과 중복)

### 로딩 방식 / 메타데이터 위반
- ❌ 폐지된 frontmatter 키 사용 (예: `memory: project`)
- ❌ **paths 없는 대형/저빈도 문서를 rules/ 에 둠** → 매 세션 상시 로딩으로 토큰 예산 잠식
- ❌ **paths 글롭 과포괄** (예: 프레임워크 룰에 `**/*.ts`) → 무관 스택 프로젝트에서 대형 룰 오로딩
- ❌ `rules/memory/` 파일에 paths 부여 → 조건부로 바뀌어 세션 시작 시 사용자 원칙 누락
- ❌ rules 밖 문서가 어디서도 참조 안 됨 → 페이퍼워크 (진입 경로 필요)

### 다중 파일 모델 (옛 정책)
- ❌ `agent-memory/{name}/2026-04-25-task.md` 같은 날짜별 분리
- ✅ `agent-memory/{name}/MEMORY.md` 단일 파일 + 섹션별 누적

---

## 7. 연쇄 갱신 매트릭스 — "이걸 바꾸면 저것도 고쳐라"

> 문서/폴더 변경 시 함께 갱신해야 할 대상. **변경 작업의 마지막 단계에서 이 표를 확인**한다.
> 원칙: 파일 추가/삭제급 변경은 그 자리에서 연쇄 갱신 (지연 누적 금지). 문구 수준 변경은 연쇄 없음.

| 변경한 것 | 반드시 함께 갱신 | 확인 방법 |
|---|---|---|
| `agents/` 추가·삭제 | README 트리 + 에이전트 표 · `agent-memory/{name}/` 폴더 생성/삭제 결정 | README 표 행수 = `agents/*.md` 글롭 수 |
| `commands/` 또는 `skills/` 추가·삭제 | README 트리 + 커맨드 표 · (프로세스 스킬이면) sprint-planner·sprint-dev 의 스킬 매핑 | README 표 = 글롭 수, 문서 내 스킬 참조 실존 |
| `rules/tech/` 신규·대폭 수정 | [`/score-rules`](../../commands/score-rules.md) 채점 → README 점수 표 · `paths` 글롭 적정성 검토 | 채점 일자가 README 에 병기됨 |
| `rules/workflow/` 신규 | 로딩 방식 결정 (§ 2 결정 트리 3️⃣) · (계획성 문서면) session-init 매트릭스 · README 트리 + 워크플로우 표 | paths 유무 의도 확인 + README 표 |
| `rules/memory/` 추가 | 없음 (자동 로딩 — 인덱스 불필요) · 상시 예산만 확인 (session-init 예산) | paths 없는 rules 총 KB ≤ 예산 |
| 파일/폴더 **이동·개명** | 전체 참조 갱신 + **옛 명칭 전역 grep 0건 확인** · README 트리 · § 8 변경 이력 | `grep -rn "옛명칭" .claude/` = 0 |
| **정책 전환** (로딩 모델, 게이트, 채점 방식 등) | 그 정책을 서술하는 모든 문서 연쇄 갱신 + § 8 변경 이력 + **§ 7-1 독립 검증 필수** | 신·구 서술 모순 쌍 grep |
| `templates/designs/` 추가·삭제 | design-catalog.md 태그 매트릭스 행 + 테마별 목록 | 카탈로그 행 = 파일 실존 |
| 게이트/확인 절차 변경 | supervision.md + 그 문서의 "관련 문서" 목록 전부 정합 확인 (목록의 진실 원천은 supervision.md) | 레벨별 게이트 표 대조 |

> **README 동기화 이중 체계**: 파일 추가/삭제 시 그 자리에서 소규모 갱신(위 표) + 드리프트 누적 의심 시 [`/update-readme`](../../commands/update-readme.md) 로 전량 실측 동기화. 표 갱신을 깜빡한 채 발견되면 즉시 /update-readme.

### 7-1. 범용 문서 변경 후 독립 검증 (🔴 필수 — 생략 금지)

`.claude/` 범용 문서를 **3개 이상 수정하거나, 폴더 구조·정책이 바뀌는 변경**을 했으면, 작업의 마지막에 반드시 다음 절차를 수행한다:

1. **자가 검증** — 옛 명칭/옛 경로/깨진 참조를 작성자 본인이 grep 으로 1차 확인
2. **독립 서브에이전트 검증** — 작성자(현재 세션)가 **아닌** 별도 서브에이전트를 스폰하여 재검증:
   - 프롬프트에 명시: "무엇을 바꿨는지" 변경 목록 + 검증 항목 (잔존 참조 grep / 링크 무결성 / 문서 간 모순 쌍 / frontmatter·YAML 유효성 / README↔실제 정합 / 폴더 상태 실측)
   - **변경 단위가 크면 영역별로 여러 에이전트로 분할** (예: ① 경로/링크 검증 ② 정책 모순 검증 ③ README/카운트 정합 — 각각 독립 스폰)
3. **발견 사항 수정 → 재검증** — 🔴 급 발견은 수정 후 해당 항목 재확인. 통과 전에는 완료 선언 금지
4. **결과 보고** — 발견/수정 내역을 사용자에게 명시 (0건이어도 "독립 검증 통과" 명시)

**왜 필수인가 (실증)**:
- 작성자 단독 점검은 매몰됨 — 2026-04~07 반복 실증: 자기 점검 0~5건 vs 서브에이전트 추가 5건+
- 2026-07-03 사례: 대량 변경 후 크로스체크가 작성자가 못 본 실결함을 2회 연속 적발 (SKILL frontmatter YAML 파싱 실패, L3 게이트 4문서 모순 — 자동 로딩/오토파일럿이 조용히 깨질 뻔함)
- 범용 문서의 결함은 **모든 프로젝트·모든 세션으로 전파**되므로 코드 버그보다 파급이 크다

> 일반 코드/단일 파일 작업에는 적용하지 않는다 (토큰/속도 절약 — 사용자 명시 정책).

---

## 8. 변경 이력 (정책 진화)

### 2026-04-29: rules vs templates 통일
- **이전**: `templates/RULES-TEMPLATE.md` (rules 작성 가이드를 templates 에 둠 — 정체성 모호)
- **이후**: `rules/workflow/rules-guide.md` (가이드는 rules/workflow/ 가 맞음)
- **이유**: templates 는 "자동 복사용 빈 골격", rules/workflow/ 는 "가이드/정책" — 본질 기반 분리
- **연쇄**: 13개 파일 참조 일괄 갱신 + `agent-guide.md`, `folder-structure.md` 신설

### 2026-04-30: 진입 경로 자기 보호 메커니즘 추가
- **이전**: 신설 가이드 문서가 frontmatter `paths` 만 명시하고 진입 경로 없음 (페이퍼워크 리스크)
- **이후**: 결정 트리에 "3️⃣ 진입 경로 확보" 단계 추가 + rules/workflow/ 체크리스트에 매트릭스 등록 강제
- **이유**: `frontmatter paths` 는 자동 로딩 아님 (단순 메타데이터). 신설 4개 가이드(`rules-guide`, `tech-knowledge`, `agent-guide`, `folder-structure`) 가 진입 경로 없이 떠 있는 문제 발견 → `session-init.md` 매트릭스 3행 추가로 해결 + 같은 실수 재발 방지를 위해 본 가이드에 자기 보호 룰 박음
- **연쇄**: `session-init.md` 매트릭스 3행 + 누락 문제 표 3행 추가

### 2026-04-30: 자율 검토 사이클 iteration 1
- **자기 발견**: § 6 안티패턴 첫 항목 "frontmatter paths 누락 → 자동 로딩 영역 모호" 자기 모순 (paths 는 자동 로딩 아님이 본 정책) → 옛 인식 잔재 항목 제거
- **자기 발견**: tech-knowledge.md § 6 표의 `clubs` 테이블 — 프로젝트 종속 용어. rules-guide § 2-2 "프로젝트 종속 검증" 룰 위반 → `teams` 로 정정
- **자기 발견**: session-init.md 매트릭스 "검토 작업" 행 누락 → 추가 (`/review-claude-config` 자연어 호출 매칭)
- **Sub-agent 발견**: README mermaid 다이어그램에 0단계 (`project-init`) 누락 vs 표는 0~7 명시 → mermaid 에 Z 노드 추가
- **Sub-agent 발견**: notion-writer.md frontmatter `color` 누락 (다른 8개는 모두 명시) → `color: purple` 추가
- **Sub-agent 발견 → 룰화**: README mermaid ↔ 표 정합 검증을 `/update-readme` 2단계에 항목 추가 → 다음 갱신 시 자동 점검

### 2026-05-06: 자율 검토 사이클 iteration 2 + 권한 확장
- **인프라 변경**: settings.local.json 에 read-only Bash 권한 38개 추가 (`Bash(echo *)`, `Bash(for *)`, `Bash(grep *)` 등) — 자율 루프 진행 위해. git commit/push 는 별도 룰로 절대 X 유지
- **Sub-agent 발견**: 9개 에이전트 중 3개 (`hotfix-close`, `deploy-prod`, `project-init`) 가 "발견된 정보 분기 기록" 섹션 누락 → 박스 1줄 형태로 추가 (자기 캐시 없음 패턴)
- **Sub-agent 발견**: `notion-writer` 의 § 1 "디자인 철학" 이 핵심 원칙 도메인 변형 → agent-guide § 2 표준에 "도메인 변형 명칭 허용" 명시 (필수 섹션 표 + § 7 패턴별 변형 박스)
- **본질 통합**: agent-guide § 2 를 "필수 섹션" + "선택 섹션" + "본문 골격" 3 영역으로 재구성 — 도메인 변형 허용 명시로 일관성 + 변형 모두 수용

### 2026-05-06: 자율 루프 사후 검증 + 9건 통합 정정
- **자기 발견**: `prd-to-roadmap.md` 에 `## 에러 처리` 섹션 누락 (agent-guide § 2 필수 위반) → 5건 에러 케이스 추가
- **자기 발견**: `settings.local.json` 셸 키워드 5개 (`do/done/then/fi/if`) 불필요 (페이퍼워크) → 제거
- **Sub-agent 발견 (자기 매몰)**: 본 변경 이력의 "9개 중 4개" 카운트 모순 (실제 3개 나열) → "3개" 로 정정. 같은 안티패턴이 1축 점검 매몰의 사례 → `review-claude-config § 1축` 점검 대상에 "변경 이력 본문 내 카운트 정합" 항목 추가 (자기 보호 룰화)
- **Sub-agent 발견**: `session-init.md:43` "6 사전 컨텍스트" → "6개 사전 컨텍스트" (한국어 정정)
- **Sub-agent 발견 (위험)**: 권한 38개 중 11개 (`xargs/awk/find/test/true/false/do/done/then/fi/if`) 가 destructive 합성 우회 가능 (예: `find -delete`, `awk system()`, `xargs rm`, `if X; then rm Y; fi`) → 11개 제거. 27개 → 26개 read-only 한정
- **Sub-agent 발견**: `project-init.md` 분기 박스 "사용자 작업 스타일은 memory/feedback_*.md 추가 검토" 주체 모호 → "사용자 스타일 발견 시만 별도 컨펌 후 제안" 으로 명확화 (부트스트랩 패턴 빈도 낮음 명시)
- **Sub-agent 발견**: `notion-writer.md` `color: purple` 의미 정책 부재 → agent-guide § 1 frontmatter 표준에 "color 는 단순 시각 구분 — 의미 정책 X" 명시 박스 추가
- **자기 발견**: `folder-structure § 6` "자동 로딩 메커니즘 무시" 섹션 제목이 paths 정책과 부분 모순 → "진입 경로 / 메타데이터 위반" 으로 정정
- **메타 학습**: 자기 단독 검토 시 발견 5건, sub-agent 호출 시 추가 5건 — 매번 자기 매몰 안티패턴 입증. review-claude-config § 핵심 원칙 1번 (병행 필수) 의 가치 재확인.

---

### 2026-07-03: 신 로딩 모델 전환 (rules 네이티브 자동 로딩)
- **배경**: Claude Code 가 `.claude/rules/**` 네이티브 자동 로딩 도입 (paths 없음 = 상시 / paths 있음 = 매칭 파일 작업 시 조건부) — "paths 는 자동 로딩이 아니다" 전제가 플랫폼 업데이트로 뒤집힘 (이번 세션에서 session-init.md 자동 주입으로 실증)
- **변경**: `memory/` → `rules/memory/` 이동 (사용자 메모리 자동 로딩화), `/init-load` 를 수동 일괄 로딩에서 로딩 상태 점검 커맨드로 축소, 결정 트리 3️⃣ 을 "진입 경로 확보" 에서 "로딩 방식 결정" 으로 재정의
- **신규 관리 대상**: 상시 로딩 예산 (paths 없는 rules 총량 — 수치는 session-init.md 가 진실 원천), paths 글롭 적정성 (과포괄 시 무관 스택 오로딩 — 예: `**/*.ts` 가 tech 3개 파일에 중복)
- **자기 보호**: 플랫폼 기능 정기 재검증 원칙 — "우회 장치가 네이티브 기능으로 대체 가능해졌는가" 를 검토 시 점검 (review-claude-config 반영 예정)

---

### 2026-12-09: 개인 스킬(khw_*) 정리 · 흐름 연결
- **흐름 연결**: sprint-planner · sprint-dev 의 Task 전략 `systematic-debugging` · `brainstorming`(저장소에 없던 이름) → `khw_root_cause` · `khw_brainstorm`. 설치돼 있으면 Skill 로드, 없으면 인라인
- **동기화**: `/sync-claude-config` 제외 목록에서 `skills/khw_*` 를 뺌 — 개인 스킬도 프로젝트 `.claude/skills` 로 복사
- **역할 분리**: `simplify` = Task 단위 정리(sprint-dev 가 Task 파일 목록을 넘김), `khw_code_polish` = 작업 끝 커밋 전 일괄 점검. C# 스타일 정본은 `rules/tech/csharp.md`
- **공개 저장소 정리**: 스킬 22개의 회사 업무 전제(레거시 스택 예시 · 조직 개념 · hwp 절차)를 일반 예시로 교체 · 삭제, 스크립트 결함 수정. 기록은 사용자 홈 `skill-tune/records/`

### 2026-12-09: 커맨드 5개 개명 (kebab-case 통일) + 스킬 조회 스크립트
- **개명**: `commands/ReviewClaudeConfig.md` → `commands/review-claude-config.md`, `commands/ScoreRules.md` → `commands/score-rules.md` — 사용자 홈에 따로 있던 소문자 사본과 이름이 갈려 목록에 두 벌로 보이던 문제 정리 (홈 사본은 삭제)
- **연쇄**: 참조 11개 문서 일괄 치환, 옛 명칭 전역 grep 0건 확인
- **신규**: `scripts/skills.py` (스킬·커맨드 이름 + 한 줄 요약 표) + 각 SKILL.md / 커맨드 frontmatter 의 `summary:` 키
- **추가 개명 (같은 날)**: `commands/InitLoad.md` → `init-load.md`, `commands/SyncClaudeConfig.md` → `sync-claude-config.md`, `commands/UpdateReadme.md` → `update-readme.md` — 커맨드 파일명 전부 kebab-case 로 통일

### 2026-12-09: sprint-close + sprint-review 통합 · 커밋 1회화
- **통합**: `agents/sprint-review.md` 를 `agents/sprint-close.md` 에 합침 (리뷰 → 검증 → 문서 → 승인 → 커밋 · PR 순서). `agent-memory/sprint-review/` → `agent-memory/sprint-close/`
- **이유**: 사이의 "사용자 PR 검토" 게이트를 실제로 쓰지 않았고, close 가 "완료" 표시를 한 뒤에 리뷰가 오는 순서 결함이 있었음
- **게이트 변경**: 커밋을 Task 단위에서 "작업 전체 완료 시 1회"로 전환 (L0~L2 승인 후 / L3 자동, push 는 항상 승인). supervision 의 "PR 검토" 행 삭제, 독립 리뷰는 sprint-close 가 수행
- **같은 날 보완**: hotfix-close 도 같은 순서(리뷰 → 빌드 → 문서 → 승인 → 커밋 · PR)로 맞춤. L3 연속 스프린트는 push 승인 대기 중 직전 sprint 브랜치에서 이어 딴다 (sprint-dev 3단계)
- **연쇄**: supervision · feedback_work_style · sprint-dev · sprint-planner · drive · sprint-workflow · agent-guide · README · deploy-prod · hotfix-close (develop 고정 표현을 "통합 브랜치"로 통일 포함)

### 2026-12-09: 중복·반복 정리
- rules/tech 없음 안내 문단 9벌(삭제된 sprint-review 포함) → `session-init.md` 진입 절차 2번이 진실 원천 (각 파일은 한 줄 참조)
- `sprint-workflow.md` 완료 기준을 supervision 불변 원칙 3 으로 통일 (실환경 배포 확인은 배포 환경이 있는 프로젝트만)
- `review-claude-config.md` 파일 내 반복 대목 삭제, `project-init.md` 일반 지식 표 삭제 + `/score-rules` 단계 추가, `notion-writer.md` 예시를 범용 예시로 교체

### 2026-12-09: init-load 삭제 · Notion 정본 지정
- **삭제**: `commands/init-load.md` — 기능이 `session-init.md` "로딩 확인 원칙"에 이미 있음. README · MEMORY · session-init · CLAUDE-TEMPLATE 참조 정리 (이 템플릿으로 만든 기존 프로젝트의 `CLAUDE.md` 에 `/init-load` 문구가 남아 있을 수 있음)
- **Notion**: 색 · 이모지 · 페이지 구조의 정본을 `agents/notion-writer.md` 로 지정하고 `rules/workflow/notion.md` 의 충돌 값을 맞춤. notion-writer 1단계에 notion.md Read 추가

### 2026-12-09: 교차 검증(역할 5대) 반영
- sprint-close: 재개 호출에 스프린트 번호 · 감독 레벨 전달, 이미 커밋된 상태의 재개(push 부터), L3 연속 스프린트의 리뷰 기준(직전 sprint 브랜치 대비), Task 완료 기준 대조 복원
- 의도된 변경 명시: PR URL · CI 결과는 문서(deploy.md · sprint{N}.md · Phase 문서)에 적지 않고 최종 보고에만 적는다 (커밋이 PR 보다 먼저라 문서에 적으면 미커밋 변경이 남음). init-load 의 "압축 요약 1줄 보고" 형식은 폐기
- sprint-workflow 의 L3 자동 커밋 누락 · 옛 "실환경" 표현 정리, 게이트 정합 대상 목록을 supervision.md 한 곳으로 (개수 표기 제거)
- 범용성: 예시의 프로젝트 이름 · 도메인 용어 2곳 교체. `scripts/skills.py` BOM 파일 인식

---

## 9. 관련 문서

- [`agent-guide.md`](agent-guide.md) — 새 에이전트 작성 표준
- [`agent-memory.md`](agent-memory.md) — agent-memory 정책
- [`rules-guide.md`](rules-guide.md) — rules 작성 메타 가이드
- [`tech-knowledge.md`](tech-knowledge.md) — rules/tech 누적 정책
- [`session-init.md`](session-init.md) — 세션 시작 시 컨텍스트 로딩
- [`/README.md`](../../README.md) — 폴더 트리 스냅샷
- [`/commands/review-claude-config.md`](../../commands/review-claude-config.md) — `.claude/` 폴더 전체 검토 커맨드 (사용자 명시 호출형 — "검토해줘", "전체 점검" 등)
