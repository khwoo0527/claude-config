# .claude/ — AI 개발 프레임워크

**Claude Code 전용 | 기술 스택 무관 | 프로젝트 간 재사용**

어떤 기술 스택의 프로젝트든 이 폴더를 복사하면 **즉시 체계적인 AI 기반 개발 환경**이 구축됩니다.
프로젝트를 진행할수록 규칙과 에이전트가 축적되어 **프레임워크 자체가 성장**합니다.

> **핵심 가치**: 복사 한 번으로 시니어 수준의 코드 품질 + 자동화된 개발 워크플로우

---

## 목차

- [Quick Start](#-quick-start)
- [개발 사이클](#-개발-사이클)
- [폴더 구조](#-폴더-구조)
- [핵심 동작 원리](#-핵심-동작-원리)
- [기술 스택 규칙](#-기술-스택-규칙)
- [에이전트 & 커맨드](#-에이전트--커맨드)
- [CLAUDE.md 템플릿](#-claudemd-템플릿)
- [범용성 확장](#-범용성-확장)

---

## 🚀 Quick Start

### 1. 복사

```bash
cp -r {기존프로젝트}/.claude/ {새프로젝트}/.claude/
```

### 2. CLAUDE.md 작성

프로젝트 루트에 `/CLAUDE.md`를 작성합니다. ([템플릿 보기](#-claudemd-템플릿))
**이 파일이 전체 시스템의 핵심** — 모든 에이전트와 규칙이 이 파일을 읽고 동작합니다.

### 3. 프로젝트 종속 데이터 초기화

이전 프로젝트에서 복사했다면 아래 항목을 정리합니다:

| 구분 | 파일/폴더 | 조치 |
|:----:|-----------|------|
| 🔄 | `agent-memory/**` | **초기화** — 이전 프로젝트 상태 리셋 |
| 🔄 | `settings.local.json` | **확인** — 이전 권한/토큰 제거 |
| ✅ | `rules/`, `agents/`, `commands/` | 유지 — 범용 |
| ✅ | `rules/memory/user_*.md`, `rules/memory/feedback_*.md` | 유지 — 사용자 선호 |

> **Tip**: Claude에게 "새 프로젝트 시작할 거야"라고 말하면 자동으로 정리를 제안합니다.

### 4. 기술 스택 규칙 확인

CLAUDE.md에 명시한 기술 스택의 `rules/tech/{tech}.md`가 있는지 확인합니다.
없으면 Claude에게 생성을 요청하세요 — [rules-guide.md](rules/workflow/rules-guide.md) 기반으로 시니어 수준 규칙을 자동 생성합니다.

### 5. 개발 시작!

---

## 🔄 개발 사이클

```mermaid
graph TD
    Z["⚙️ 프로젝트 초기화"] -->|project-init| A["📋 PRD 작성"]
    A -->|prd-to-roadmap| B["🗺️ ROADMAP 생성"]
    B -->|phase-planner| C["📐 Phase 계획"]
    C -->|sprint-planner| D["📝 Sprint 계획"]
    D -->|/sprint-dev| E["🔨 Sprint 구현"]
    E -->|sprint-close| F["🔍 리뷰 + 📦 마무리"]
    F -->|deploy-prod| H["🚀 배포 준비"]
    H -.->|다음 Sprint| D
```

| 단계 | 에이전트/커맨드 | 산출물 |
|:----:|:-------------:|--------|
| 0 | `project-init` | CLAUDE.md + rules/tech/{tech}.md |
| 1 | `prd-to-roadmap` | ROADMAP.md |
| 2 | `phase-planner` | docs/phase/phase{N}.md |
| 3 | `sprint-planner` | docs/sprint/sprint{N}.md |
| 4 | `/sprint-dev {N}` | 구현 코드 (커밋 안 함) |
| 5 | `sprint-close` | 코드 리뷰 + 검증 결과 + 문서 정리 + 커밋 1개 + 통합 브랜치 PR |
| 6 | `deploy-prod` | 릴리즈 빌드 + 배포 준비 |

---

## 📁 폴더 구조

```
.claude/
│
├── 📄 README.md                     이 파일
├── ⚙️ settings.json                 Claude Code 권한 설정 (공유)
├── ⚙️ settings.local.json           로컬 전용 설정 (환경별 — 프로젝트 간 동기화 제외)
│
├── 📏 rules/                        규칙 라이브러리 (Claude Code 자동 로딩 — paths 없으면 상시, 있으면 조건부)
│   ├── memory/                        사용자 선호 (범용, 매 세션 자동 로딩)
│   │   ├── MEMORY.md                    메모리 폴더 가이드
│   │   ├── user_*.md                    사용자 프로필
│   │   └── feedback_*.md                작업 방식 피드백
│   ├── workflow/                      워크플로우 규칙 + 가이드/정책
│   │   ├── session-init.md              세션 컨텍스트 로딩 규칙 + 작업 유형별 매트릭스
│   │   ├── supervision.md               감독 레벨 L0~L3 (자율성 게이트 — 지시자 모드)
│   │   ├── prd-guide.md                 PRD 작성 품질 가이드
│   │   ├── sprint-workflow.md           스프린트/핫픽스 워크플로우
│   │   ├── notion.md                    Notion 문서 작성 가이드
│   │   ├── rules-guide.md               rules 파일 작성 메타 가이드
│   │   ├── tech-knowledge.md            rules/tech 노하우 누적 정책
│   │   ├── agent-guide.md               새 에이전트 작성 표준
│   │   ├── agent-memory.md              agent-memory 정책
│   │   └── folder-structure.md          .claude 폴더 정체성 + 신설 시 결정 트리
│   └── tech/                          기술 스택 전문 규칙
│       ├── typescript.md                TypeScript 베스트 프랙티스
│       ├── react-native.md              React Native + Expo
│       ├── supabase.md                  Supabase
│       ├── csharp.md                    C#
│       └── {tech}.md                    (프로젝트 진행하며 확장)
│
├── 📐 templates/                    자동 복사용 빈 골격 + 카탈로그
│   ├── CLAUDE-TEMPLATE.md             프로젝트 루트 CLAUDE.md 의 빈 골격
│   └── designs/                       DESIGN.md 레퍼런스 (54개 브랜드)
│       ├── design-catalog.md            디자인 추천 매트릭스
│       └── {brand}.md                   브랜드별 디자인 시스템 (Google Stitch 형식)
│
├── 🧰 scripts/                      보조 스크립트 (직접 실행)
│   └── skills.py                      설치된 스킬·커맨드 이름 + 한 줄 요약 표 (`--install` 후 `skill` 로 실행)
│
├── 🤖 agents/                       자동화 에이전트
│   ├── project-init.md                새 프로젝트 초기 설정
│   ├── prd-to-roadmap.md              PRD → ROADMAP 변환
│   ├── phase-planner.md               Phase 상세 계획
│   ├── sprint-planner.md              Sprint 실행 명세서
│   ├── sprint-close.md                Sprint 리뷰 + 마무리 (코드 리뷰 · 검증 · 문서 · 커밋 · PR)
│   ├── hotfix-close.md                Hotfix 마무리
│   ├── deploy-prod.md                 배포 준비
│   └── notion-writer.md               Notion 페이지 작성/갱신 (외부 서비스 표준 예시)
│
├── ⌨️ commands/                      사용자 실행 커맨드
│   ├── drive.md                       /drive — 목표 한 줄 → 상태 진단 → 단계 자동 체이닝 (지시자 모드)
│   ├── sprint-dev.md                  /sprint-dev {N} — sprint{N}.md 기반 Task 구현
│   ├── design-review.md               /design-review — DESIGN.md 풀 파워 검증
│   ├── score-rules.md                 /score-rules — rules/tech 객관 채점 (기계 실측 + 독립 에이전트)
│   ├── update-readme.md               /update-readme — README 동기화
│   ├── sync-claude-config.md          /sync-claude-config — claude-config 양방향 동기화
│   └── review-claude-config.md        /review-claude-config — .claude 폴더 전체 검토 (4축 점검)
│
├── 🛠️ skills/                       자체 제작 스킬 (Skill 도구로 로드)
│   ├── simplify/SKILL.md              Task 단위 코드 정리 (동작 보존 — sprint-dev 가 Task 마다 호출)
│   ├── verification-before-completion/SKILL.md  완료 선언 전 실증 검증
│   └── khw_*/                         개인 작업 스킬 (원인 추적 · 설계 · 인계 · 검증 등 — 마스터에 있고 /sync-claude-config 로 복사. 목록은 `python .claude/scripts/skills.py`)
│
└── 💾 agent-memory/                  에이전트 메모리 (프로젝트 종속)
    ├── notion-writer/MEMORY.md        ⚠️ 새 프로젝트 시 리셋
    ├── phase-planner/MEMORY.md
    ├── prd-to-roadmap/MEMORY.md
    ├── sprint-close/MEMORY.md
    └── sprint-planner/MEMORY.md
```

> **`rules/memory/` vs `agent-memory/`**
>
> | | `rules/memory/` | `agent-memory/` |
> |---|---|---|
> | **성격** | 사용자 작업 스타일, 선호도 | 에이전트의 프로젝트 진행 기록 |
> | **범위** | 프로젝트 무관 (범용) | 프로젝트 종속 |
> | **새 프로젝트** | 그대로 유지 | 리셋 필수 |
>
> 자세한 폴더 정체성 + 신설 시 결정 기준은 [`folder-structure.md`](rules/workflow/folder-structure.md) 참조.

---

## ⚡ 핵심 동작 원리

```mermaid
graph TD
    A["CLAUDE.md\n(프로젝트 정의)"] --> B["rules/tech/{tech}.md\n(기술 전문 규칙)"]
    A --> C["rules/workflow/*.md\n(워크플로우 규칙)"]
    B --> D["agents/ & commands/\n(기술 스택 전문가 동작)"]
    C --> D
    D --> E["✨ 시니어 수준 코드 품질"]
```

1. **CLAUDE.md 읽기** → 기술 스택, 빌드 명령, 구조 파악
2. **rules/ 자동 로딩** → 사용자 원칙(상시) + 해당 기술 규칙(paths 매칭 시 조건부) 확보
3. **전문가로 동작** → 코드 리뷰, 빌드 검증, 품질 기준 모두 기술 특화

---

## 📏 기술 스택 규칙

규칙 파일은 **워크플로우 규칙**과 **기술 전문 규칙** 두 종류입니다.

### 워크플로우 규칙 (기술 무관)

| 파일 | 용도 | 로딩 시점 |
|------|------|----------|
| [session-init.md](rules/workflow/session-init.md) | 세션 시작 시 컨텍스트 로딩 + 작업 유형별 매트릭스 | 매 세션 (자동) |
| [supervision.md](rules/workflow/supervision.md) | 감독 레벨 L0~L3 — 확인 단위/게이트 정책 | 매 세션 (자동) |
| [sprint-workflow.md](rules/workflow/sprint-workflow.md) | 스프린트/핫픽스 프로세스 | Sprint 작업 시 |
| [prd-guide.md](rules/workflow/prd-guide.md) | PRD 작성 품질 기준 | PRD 작성/검토 시 |
| [notion.md](rules/workflow/notion.md) | Notion 문서 작성 가이드 | 문서 정리 시 |
| [rules-guide.md](rules/workflow/rules-guide.md) | rules 파일 작성 메타 가이드 | 새 규칙 생성/수정 시 |
| [tech-knowledge.md](rules/workflow/tech-knowledge.md) | rules/tech 노하우 누적 정책 | rules/tech 작성 시 |
| [agent-guide.md](rules/workflow/agent-guide.md) | 새 에이전트 작성 표준 | 에이전트 작성/수정 시 |
| [agent-memory.md](rules/workflow/agent-memory.md) | agent-memory 정책 | 에이전트 작성/캐시 작업 시 |
| [folder-structure.md](rules/workflow/folder-structure.md) | .claude 폴더 정체성 + 신설 시 결정 트리 | .claude 구조 변경 시 |

### 기술 전문 규칙 (제공됨)

| 기술 스택 | 파일 | 점수 (2026-07-03 실측 재평가) |
|----------|------|:----:|
| TypeScript | [typescript.md](rules/tech/typescript.md) | **76 (Level 3)** — 2026-07-03 전면 보강 + /score-rules 독립 채점 2회 |
| React Native + Expo | [react-native.md](rules/tech/react-native.md) | **83 (Level 3 상위)** — 2026-07-03 전면 개편 (New Architecture/React Compiler/deprecated 청소) + /score-rules 독립 채점 |
| Supabase | [supabase.md](rules/tech/supabase.md) | **75 (Level 3)** — 2026-07-03 최신화(신 API 키/Deno.serve/initplan) + /score-rules 독립 채점 3회 |
| C# | [csharp.md](rules/tech/csharp.md) | **86 (Level 3 최상위 — L4 게이트 전 통과, 총점 4점 미달)** — 2026-07-03 .NET 10/C# 14 현대화 + /score-rules 독립 채점 2회 |

> 점수는 [rules-guide.md](rules/workflow/rules-guide.md)의 품질 평가 체계 기준 (Level 2: 60~74 배포 최소선 / Level 3: 75~89 권장 / Level 4: 90~100)
> 프로젝트 진행하면서 점진적으로 개선됩니다.

### 새 기술 스택 추가

```
1. Claude에게 "rules/tech/{tech}.md 만들어줘" 요청
2. rules-guide.md 기반으로 시니어 수준 규칙 자동 생성
3. 프로젝트 진행하면서 실전 함정/패턴 축적
4. 다른 프로젝트에서도 그대로 재사용
```

---

## 🤖 에이전트 & 커맨드

### 에이전트 (자동화)

| 에이전트 | 역할 | 트리거 |
|---------|------|--------|
| **project-init** | 기술 스택 결정 + CLAUDE.md + rules 생성 | 새 프로젝트 시작 |
| **prd-to-roadmap** | PRD 분석 → ROADMAP.md 생성 | PRD 작성 완료 |
| **phase-planner** | Phase 상세 계획 + 전문가 병렬 리뷰 | 대규모 기능 계획 |
| **sprint-planner** | Sprint 실행 명세서 생성 | Sprint 시작 전 |
| **sprint-close** | 2계층 코드 리뷰 + 빌드 검증 → ROADMAP · 문서 정리 → 커밋 1개 + PR 생성 | Sprint 구현 완료 |
| **hotfix-close** | 경량 리뷰 + 빌드 검증 + deploy.md 기록 → (승인 후) 커밋 · PR | Hotfix 완료 |
| **deploy-prod** | 릴리즈 빌드 + 배포 가이드 + 릴리즈 노트 | QA 통과 후 |
| **notion-writer** | Notion 페이지 작성/갱신 (외부 서비스 위치 정의 패턴 표준 예시) | 문서 정리/Notion 업데이트 |

### 커맨드 (사용자 실행)

| 커맨드 | 용도 |
|--------|------|
| `/drive {목표}` | 지시자 모드 진입점 — 상태 진단 → 필요한 단계(PRD→ROADMAP→Sprint→구현)를 감독 레벨 게이트로 자동 체이닝 |
| `/sprint-dev {N}` | sprint{N}.md를 읽고 Task별로 구현 실행 |
| `/design-review` | DESIGN.md 풀 파워 검증 (브랜드 카탈로그 비교) |
| `/score-rules {tech}` | rules/tech 객관 채점 — 기계 실측 + 독립 에이전트 + README 반영 (신규/대폭 수정 시 필수) |
| `/update-readme` | README 동기화 (변경 사항 일괄 반영) |
| `/sync-claude-config` | claude-config 마스터 ↔ 다른 프로젝트 양방향 동기화 |
| `/review-claude-config` | `.claude/` 폴더 전체 검토 (정책 vs 본문 / SSOT / 페이퍼워크 / 진입 경로 4축 점검) |

---

## 📝 CLAUDE.md 템플릿

프로젝트 루트의 `/CLAUDE.md` 템플릿은 [`templates/CLAUDE-TEMPLATE.md`](templates/CLAUDE-TEMPLATE.md) 에 있습니다.
새 프로젝트는 `project-init` 에이전트가 이 템플릿을 기반으로 자동 생성합니다.

---

## 🔧 settings.json 권한 설정

기본 설정에는 `cd`와 `git`만 허용되어 있습니다. 프로젝트에 맞게 추가하세요:

```json
{
  "permissions": {
    "allow": [
      "Bash(cd *:*)",
      "Bash(git *)",
      "Bash(npm *)",
      "Bash(npx *)",
      "Bash(python *)",
      "Bash(dotnet *)"
    ]
  }
}
```

> 필요한 명령만 추가. 불필요한 권한은 보안상 제거 권장.

---

## 🌱 범용성 확장

이 프레임워크는 프로젝트를 진행할수록 강해집니다.

```
📦 새 기술 스택       →  rules/tech/{tech}.md 생성  →  다음 프로젝트에서 재사용
🔧 워크플로우 개선     →  agents/ 수정         →  모든 프로젝트에 즉시 적용
🤖 반복 작업 발견      →  agents/{name}.md 추가 →  자동화 확대
📋 실전 함정 발견      →  rules에 추가          →  같은 실수 반복 방지
```

> `.claude/` 폴더가 git에 포함되어 있으므로,
> 가장 활발한 프로젝트에서 개선한 뒤 다른 프로젝트로 복사하여 동기화합니다.

---

## 📄 프로젝트 문서 구성

| 문서 | 용도 | 생성 방법 |
|------|------|----------|
| `CLAUDE.md` | 프로젝트 정의 (기술 스택, 빌드, 구조) | 수동 작성 |
| `ROADMAP.md` | Phase/Sprint 전체 로드맵 | `prd-to-roadmap` 에이전트 |
| `docs/prd.md` | 요구사항 정의서 | 수동 작성 ([가이드](rules/workflow/prd-guide.md)) |
| `docs/phase/phase{N}.md` | Phase 상세 계획 | `phase-planner` 에이전트 |
| `docs/sprint/sprint{N}.md` | Sprint 실행 명세 | `sprint-planner` 에이전트 |
| `deploy.md` | 배포 기록 및 검증 결과 | 자동 생성 |
