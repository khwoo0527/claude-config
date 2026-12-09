# 점검 기준과 출처

이 문서는 **확인일이 붙은 사실 모음**이다. 모델이 바뀌면 1절의 출처를 다시 읽어 2~4절을 갱신하고 맨 위 확인 정보를 고친다. Claude Code 버전만 바뀐 것은 다시 읽는 이유가 아니다(사용자 결정 2026-12-01). 사용자가 따로 요청하면 그때 읽는다.

- 마지막 확인: 2026-12-02 · 모델 Claude Opus 5.5 (`claude-opus-5-5`) · Claude Code 2.1.334
- 확인 방식: 조사 에이전트 1대(원문 WebFetch) + 메인 세션 검토. 아래에서 "검증"은 원문 페이지를 열어 문장을 대조했다는 뜻이고 "조사만"은 조사 보고에만 있고 따로 대조하지 않았다는 뜻이다.
- 이전 확인: 2026-12-01 · Claude Fable 5.2 (`claude-fable-5-2`) · Claude Code 2.1.332(2.1.333 변경 내역 포함) · 조사 에이전트 2대 + 출처 대조 · 반증 검수 에이전트 2대. 이번에 다시 대조하지 않은 사실은 그 확인에 기댄다(5절에 적는다).

## 1. 다시 읽을 출처

| 무엇 | 어디 |
|---|---|
| 지금 모델의 프롬프트 안내서 | `https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-<모델>` (예: `prompting-claude-opus-5-5` · `-opus-5` · `-fable-5-2` · `-sonnet-5-5` · `-haiku-5-5`) |
| 앞 세대 안내서(지금 모델 안내서가 출발점으로 가리킬 때) | Opus 5.5 → `https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5` |
| 모델 공통 프롬프트 지침 | `https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices` |
| 스킬 작성 지침 | `https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices` · `https://agentskills.io/skill-creation/best-practices.md` · `https://agentskills.io/specification` |
| Claude Code 스킬 문서 | `https://code.claude.com/docs/en/skills.md` (머리말 필드 · 목록 예산 · 문제 해결) |
| Claude Code 모범 사례 | `https://code.claude.com/docs/en/best-practices.md` ("What you can stop doing" 표) |
| Claude Code 변경 내역 | `https://code.claude.com/docs/en/changelog.md` (마지막 확인 버전 이후만) |

스킬 문장 형식 참고(MIT · 아이디어만 · 번역 요약 · 문장은 옮기지 않음): obra/superpowers `writing-skills` https://github.com/obra/superpowers (실패 유형에 맞는 형식 · 더하기 전 실패 확인) · mattpocock/skills `writing-for-agents` https://github.com/mattpocock/skills (단계의 끝 조건 · 긍정문으로 쓰기). classify.md 3절 끝 · SKILL.md 4절 · measure.md 3절이 여기서 나왔다.

읽을 때 찾는 것: ① 이 모델에서 **빼라고** 하는 프롬프트 습관 ② 이 모델에서 **넣으라고** 하는 것 ③ 스킬 머리말이나 내장 기능에 새로 생긴 것 ④ 2~4절의 사실 가운데 달라진 것.

Opus 5.5 안내서는 Opus 5 안내서를 출발점으로 둔다. 원문(검증 · 2026-12-02): "Existing Claude Opus 5 prompts should perform well without changes, and the patterns in Prompting Claude Opus 5 remain a reasonable starting point." 그래서 Opus 5.5 일 때는 Opus 5 안내서도 읽는다. 공통 지침의 Opus 5.5 행(검증 · 2026-12-02): "Differences from Claude Opus 5: effort calibration, prompts written for thinking disabled, user-facing progress updates, safeguard refusals, and tools for complex visual inputs."

모델 이름이 붙은 권고는 그 모델에서 측정된 것이다. 공통 지침의 원문: "Treat a technique that names a model as measured on that model. Before you apply it to another model, test it against your own evaluations." (검증)

## 2. 모델별로 방향이 갈리는 것 (검증)

"Opus 5.5 에서" 열은 2026-12-02 판정이다. 원문은 표 아래에 있다.

| 습관 | 권고 | 대상 | Opus 5.5 에서 (2026-12-02) |
|---|---|---|---|
| 도구 · 스킬을 쓰게 하려는 강한 강조("CRITICAL: You MUST use…") | 평범한 표현으로 낮춘다. 과하게 발동할 수 있다 | Opus 4.5 · 4.6 에 대한 서술. 강조 일반이 아니라 발동 강조에 관한 말이다 | 그대로. Opus 5.5 안내서에 언급 없음 |
| "마지막에 검증 단계를 넣어라" "서브에이전트로 검증해라" | 뺀다. 과잉 검증을 일으킨다 | Opus 5 한정 | Opus 5.5 안내서에 언급 없음. Opus 5 원문만 있다(①) · Opus 5.5 에서 잰 것 아님 |
| 같은 검증 지시 | 넣는다. 낮은 effort 에서 검사 없이 끝났다고 보고할 때가 있다 | Sonnet 5.5 · Haiku 5.5 | 해당 없음(다른 모델 행) · 이번에 재대조 안 함 |
| 응답에 추론 과정을 쓰게 하는 지시("show your thinking" · 고정 형식 추론) | 뺀다. `reasoning_extraction` 거부를 부를 수 있다. 짧은 설명이나 요약 요청은 괜찮다 | Fable 5 · 5.2 · Opus 5 · Sonnet 5.5 · **Opus 5.5** | 대상에 들어간다(②) |
| "N번 호출마다 진행 상황을 요약해라" | 빼 본다 | Opus 4.8 | 해당 없음(Opus 4.8 행) · 이번에 재대조 안 함 |
| 진행 상황 보고 | 사람이 지켜보는 작업이면 시작 한 줄과 주기적 한 줄을 요청한다(조용한 편이다) | Fable 5.2 | 반대다. Opus 5.5 는 기본으로 도구 호출 사이에 짧은 보고를 쓴다. 형식을 고정하려면 시스템 프롬프트에 적는다. 무인 실행에서는 보고가 턴을 끝낼 수 있어 원하지 않는 멈춤을 이름으로 적는다(사람이 답하는 곳에서는 넣지 않는다)(③) |
| 서브에이전트 위임 지시 | 과하게 위임하면 뺀다 | Opus 4.6 · Opus 5 는 과위임 · Opus 4.8 은 과소위임 · Fable 5.2 는 하네스에 따라 다름 | Opus 5.5 안내서에 위임 경향 언급 없음. Opus 5 원문은 과위임(④) · Opus 5.5 는 병렬 서브에이전트로 오래 도는 작업을 장점으로 적는다(④) |
| "never" 가 든 규칙 | 절대 규칙으로 따른다. 승인을 받게 하려는 뜻이면 "삭제 전에 승인을 받는다"처럼 쓴다. 이유가 사라진 주의 문구는 지우고 절대 규칙에는 범위와 이유를 붙인다 | Fable 5.2 · 불필요한 승인 요청이 관찰될 때의 처방 | 그대로(Fable 5.2 한정). Opus 5.5 안내서에 언급 없음 |
| "심각한 것만 보고" "보수적으로" 같은 정성적 필터 | 구체적인 보고 기준으로 바꾼다. 찾고도 보고하지 않게 된다 | Opus 4.8 · Opus 5 | 방향 같음. Opus 5 는 전부 보고하고 거르기는 따로 하라 · Opus 5.5 는 피할 패턴을 이름으로 적으면 잘 따른다(프런트엔드 절)(⑤) |
| 채팅 앱 시스템 프롬프트에 든 "think carefully" 같은 답하기 전에 더 생각하라는 지시(원문 범위가 채팅 앱 시스템 프롬프트다 · 스킬 본문에 옮길 때는 그대로 들어맞는다고 보지 않는다) | 빼 본다. 얼마나 생각할지는 모델이 정하고 주된 조절 수단은 effort 다 | **Opus 5.5** (새 행) | ⑥ |
| effort 를 `xhigh` · `max` 로 올리기 | 기본 `medium` 에서 시작하고 `xhigh` · `max` 는 품질 이득을 잰 작업에만 쓴다. 같은 단계에서 Opus 5 보다 턴마다 더 생각한다 | **Opus 5.5** (새 행 · Opus 5 기본은 `high`) | ⑦ |

원문(검증 · 2026-12-02):
- ① Opus 5: "If your prompt contains explicit verification instructions (“include a final verification step for any non-trivial task,” “use a subagent to verify”), remove them: instructions like these cause over-verification on Claude Opus 5"
- ② Opus 5.5: "Requests that push the model to reproduce its internal reasoning in the response text might be declined with the `reasoning_extraction` category." · "You can still ask for a short explanation of the answer or a summary of the actions taken"
- ③ Opus 5.5: "Between tool calls, Claude Opus 5.5 writes short user-facing progress updates: what it just found and what it’s doing next." · 형식 고정은 "a one-line statement of intent before the first tool call and a short recap at the end, say so in the system prompt" · 무인 실행에서는 "some of those updates end the turn with text rather than a tool call" · 처방은 원하지 않는 멈춤을 이름으로 적되 "leave the addition out of human-in-the-loop applications, where someone is there to answer."
- ④ Opus 5: "Claude Opus 5 delegates to subagents more readily than prior models." · Opus 5.5: "multihour audits and migrations of large code bases run end to end with parallel subagents and little oversight."
- ⑤ Opus 5: "ask it to report everything and filter in a separate pass instead" · Opus 5.5(프런트엔드): "It responds well to instructions that name specific patterns to avoid"
- ⑥ Opus 5.5: 범위는 "In chat applications, if your system prompt contains instructions that tell Claude to think carefully before answering" · "consider removing them for Claude Opus 5.5. The model determines how much to think, and the effort level is the main control."
- ⑦ Opus 5.5: "Start at `medium`, the default on Claude Opus 5.5 (Claude Opus 5 defaults to `high`)" · "Reserve `xhigh` and `max` for work where you’ve measured a quality gain." · "At a given level, Claude Opus 5.5 tends to think more per turn than Claude Opus 5"

Fable 5 안내서 원문(검증 · 2026-12-01): "Skills developed for prior models are often too prescriptive for Claude Fable 5 and can degrade output quality. Review and consider removing older instructions if default performance is better." 조건이 붙어 있다. **기본 성능이 더 좋을 때** 지우라는 말이므로 SKILL.md 의 측정 단계가 필요하다.

## 3. 모델과 무관하게 유지하는 것 (검증)

- 깨지기 쉬운 작업 · 일관성이 중요한 작업 · 순서를 지켜야 하는 작업은 지시를 세세하게 쓴다(자유도를 낮춘다).
- 위험하거나 되돌릴 수 없는 동작 앞의 확인 단계는 유지한다.
- 범위를 제한하는 규칙은 낡은 습관이 아니다.
- 반드시 지켜져야 하는 규칙은 산문 지시보다 훅이나 deny 규칙이 맞다. 다만 예외가 전혀 없는 규칙에만 쓰고 수를 적게 유지한다.
- 한 번에 하나씩 바꾸고 자기 작업으로 효과를 잰다. 한꺼번에 급진적으로 덜어낸 시도는 성능을 맞추지 못했다(Anthropic 하네스 설계 글).
- 한 번 빼 보고 괜찮았던 것은 증거가 아니다. 결과는 실행마다 달라진다.
- "Claude Code 시스템 프롬프트의 80% 이상을 제거했다"는 수치는 시스템 프롬프트에 대한 것이다. 스킬 작성 지침의 원문은 "Match the level of specificity to the task’s fragility and variability."(2026-12-02 대조)

## 4. Claude Code 사실 (검증 · 2.1.332 · 2.1.333 · 2.1.334)

**스킬 목록과 본문**
- 스킬 이름은 항상 목록에 실린다. 설명문 예산은 컨텍스트 창의 1%(문자 수 기준)이고 넘치면 가장 적게 호출된 스킬의 설명문부터 빠진다.
- 스킬 한 개의 `description` + `when_to_use` 는 목록에서 1,536자로 잘린다(설정으로 바꿀 수 있다). 핵심 용도를 앞에 둔다.
- 목록 설정 키(2026-12-02 문서에서 이름 확인): 예산 `skillListingBudgetFraction` · `SLASH_COMMAND_TOOL_CHAR_BUDGET` · 한 개 한도 `skillListingMaxDescChars` · 스킬별로 `skillOverrides` 의 `"name-only"`(이름만 싣는다).
- 설명문에 든 `<` `>` 는 목록에 `&lt;` `&gt;` 로 표시된다(2026-12-02 문서).
- SKILL.md 는 500줄 미만으로 두고 상세는 연결 파일로 내린다.
- 스킬 본문은 호출될 때 한 번 들어가고 뒤 턴에서 다시 읽지 않는다. 컴팩션 뒤에는 스킬마다 앞 5,000토큰만(합계 25,000토큰) 다시 붙는다. 중요한 지시는 본문 앞쪽에 둔다.
- 머리말 YAML 이 깨지면 스킬은 뜨지만 설명문이 비어 자동으로 불리지 않는다. "스킬이 뜬다"는 정상 신호가 아니다.
- 줄끝이 CRLF 인 스킬 파일의 머리말에 따옴표 없는 콜론이나 glob 이 있으면 머리말이 무시되던 결함이 2.1.333 에서 고쳐졌다. 그보다 낮은 버전에서 스킬이 안 불리면 이것부터 본다.
- 2.1.334 에서 고쳐진 것: `paths` 의 중첩 중괄호 · `.git` 아래 스킬 폴더 재로드(변경 내역을 키워드로 추려 읽음 · 5절).
- 적기 전 시험: 읽으면 알 수 있는가 · 실제로 찾아볼 것인가. 둘 다 예면 적지 않는다. 문서는 이 기준이 스킬에도 적용된다고 적는다.

**머리말 필드** (`name` · `description` 외)
`when_to_use` · `argument-hint` · `arguments` · `disable-model-invocation` · `user-invocable` · `allowed-tools` · `disallowed-tools` · `model` · `effort` · `context: fork` · `agent` · `background` · `hooks` · `paths` · `shell`(bash | powershell) · `metadata` · `license` · `compatibility`
- `disable-model-invocation: true` 는 자동 호출을 막는다. `/이름` 으로만 불린다. 2026-12-02 문서 원문은 더 넓다: "Also prevents the skill from being preloaded into subagents and from running when a session-scoped scheduled task fires". 설명문을 목록에서 뺀다는 것도 문서로 확인됐다(2026-12-02 · skills.md 호출 제어 표의 "Description not in context").
- `allowed-tools` 로 준 허용은 다음 메시지를 보내면 풀린다. 원문(2026-12-02): "The grant clears when you send your next message."
- `paths` 는 형제 worktree 의 파일에서는 발동하지 않는다(2026-12-02 문서).
- 본문에서 치환 변수와 `` !`명령` `` 주입을 쓸 수 있다(주입 명령은 2분 제한).
- 치환 변수(2026-12-02 문서): `$ARGUMENTS` · `$ARGUMENTS[N]` · `$N` · `$name` · `${CLAUDE_SKILL_DIR}` · `${CLAUDE_SESSION_ID}` · `${CLAUDE_EFFORT}` · `${CLAUDE_PROJECT_DIR}` · `${CLAUDE_PLUGIN_ROOT}` · `${CLAUDE_PLUGIN_DATA}`.
- 치환 위치는 두 곳뿐이다. 원문(2026-12-02): "Claude Code substitutes `${CLAUDE_SKILL_DIR}` and `${CLAUDE_PROJECT_DIR}` in two places: the skill's markdown content, and Bash rules in the `allowed-tools` frontmatter." 바뀐 값은 `C:/Users/…/khw_x` 처럼 슬래시다(2026-12-01 실측 · 새 프로세스로 확인). references 처럼 Read 로 읽는 파일은 바뀌지 않으므로 `<스킬 폴더>` 로 쓴다.
- claude.ai 업로드와 Skills API 는 `name` · `description` · `license` · `compatibility` · `metadata` · `allowed-tools` 만 받고 다른 키는 오류다.

**이름 규칙**
- Claude Code 문서는 금지 문자(제어 문자 · `<` `>` 등)만 나열한다. 밑줄 이름은 이 PC 에서 동작한다(2026-12-01 실측).
- 예약된 이름(2026-12-02 문서): `anthropic-skills` · 폴더 이름 `synced`. 쓰지 않는다.
- agentskills.io 규격은 소문자 · 숫자 · 하이픈만 허용하고 64자 이하 · 폴더 이름과 일치를 요구한다. `khw_` 이름은 claude.ai 업로드나 패키지 내보내기에서 거부된다.

**내장 점검 도구**
- `claude plugin validate <skills 폴더>` — 머리말 구문 검사. 폴더 전체를 줘야 한다(실측 · 2.1.333 재확인). 심볼릭 링크는 따라가지 않는다. 원문(2026-12-02): "Requires Claude Code v2.1.233 or later."
- `claude -p "/skill-doctor"` — 스킬별 컨텍스트 비용과 사용 횟수(실측. 사용 횟수는 이름 기준 · 최근 7일 사용량은 `/doctor` 의 Usage 점검 쪽 표현이다).
- `claude -p "/doctor prompt-audit <경로>"` — 예전 모델용 지시 · 없는 파일 참조 · 모순을 찾아 수정안을 낸다. 스킬 하나에 몇 분(실측. 깨끗한 스킬에는 "0건"을 낸다).
- `claude plugin eval` 은 이 용도에 쓰지 않는다. 개인 설정 · 훅 · CLAUDE.md · 다른 스킬을 전부 빼고 돌리고 Windows 에서는 셸을 쓰는 평가를 돌릴 수 없다.

**"What you can stop doing" 표** (Claude Code 모범 사례 · 7행 · 2026-12-02 그대로)
컨텍스트 창 관리 조언 · 대문자와 IMPORTANT 강조 · 컨텍스트 절약만을 위한 서브에이전트 · 더 나은 답을 위한 서브에이전트 위임 · "think hard / be thorough" 문구 · "keep going / don't be lazy" 문구 · CLAUDE.md 의 아키텍처와 파일 구조 설명.
- 강조 행 원문: "piling on emphasis mostly makes Claude over-apply the rule. If it's a rule that can't bend, turn it into a hook or a deny rule."
- keep going 행 원문: "Giving Claude a check to pass is different, and still worth doing." 그만하라는 것은 독려 문구이고 통과할 검사를 주는 것은 여전히 할 만하다.

Opus 5.5 는 일찍 멈추는 것을 막을 때 피하고 싶은 멈춤의 종류를 이름으로 적으면 잘 따른다. 원문(2026-12-02): "Claude Opus 5.5 is responsive to instructions that name the specific kinds of early stop you want it to avoid". 무인 실행에서 진행 보고가 턴을 끝내는 경우는 2절 진행 보고 행을 본다. (Fable 5.2 는 안내서 "Finish the whole task" 절에 낮은 effort 에서 일찍 끝내는 것에 대한 처방 문단이 있다 · 2026-12-01 원문 대조.)

## 5. 조사만 하고 대조하지 않은 것 (쓰기 전에 원문 확인)

- 예시가 탐색 범위를 좁힌다는 서술(같은 글의 다른 대목은 요약 경유로만 확인).
- 남은 컨텍스트나 토큰 수를 보여 주면 일찍 마무리한다는 서술. Fable 5.2 안내서의 실제 서술은 다르다: 보여 준 예산 크기가 쓰는 양을 바꾸고 큰 예산을 빼니 같은 성능에 비용이 줄었다(2026-12-01 원문 대조). 다른 모델 안내서의 말일 수 있다.
- 병렬 도구 호출이 기본이라 병렬을 지시하는 문단은 대부분 불필요하다는 서술.
- 한국어 지시에서 준수율이 달라지는지에 대한 근거는 찾지 못했다.
- "Avoid making them overconstrained, except in highly important areas." — 2026-12-01 에 스킬에 대한 원문으로 3절에 적었으나 2026-12-02 에 스킬 작성 지침 · 공통 지침에서 찾지 못했다. 출처 미확인이라 인용하지 않는다.
- 2026-12-02 에 다시 대조하지 않은 것: Sonnet 5.5 · Haiku 5.5 · Fable 안내서(2절의 해당 행은 2026-12-01 확인 그대로) · agentskills.io 두 문서(열지 않음).
- Claude Code 2.1.334 변경 내역은 스킬 관련 키워드로 추려 읽었다. 키워드에 안 걸린 스킬 관련 변경은 놓쳤을 수 있다.
