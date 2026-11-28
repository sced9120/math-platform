# 만져보는 수학 전담팀 — 밤 실행 절차 (오케스트레이터용, v2 · 2026-11-28)

예약 작업이 이 문서를 따라 **활동 하나**를 만든다. 오케스트레이터(Sonnet)는 직접 만들지도, 파일을 읽지도 않는다.
정해진 일(항목 고르기·지시문·사다리·기록·커밋)은 `tools/pipeline.py` 가 하고, 오케스트레이터는 **팀원을 부르고 결과의 첫 줄을 스크립트에 넘기는 일**만 한다.
밤 실행은 선생님께 메시지를 보내지 않는다. 게시는 선생님 OK 뒤 아침 세션(`MORNING.md`)만 한다.

**토큰 규칙** — queue.json·spec·HTML·로그를 오케스트레이터가 직접 읽지 않는다(필요한 값은 pipeline 출력에 있다). 팀원 보고는 첫 줄로 판정한다.

## 그래프
```
pick ─▶ 설계 ─▶ 제작 ─▶ check ─PASS─▶ 오르빗 ─PASS─▶ finish(awaiting_ok) ─▶ commit
                  ▲        │FAIL           │FIX: 제작/설계
                  └────────┴── fail ◀──────┘   same: 같은 팀원에게 SendMessage
                                               bump: 사다리 다음 칸 새 팀원
                                               needs_teacher / 오르빗 3회 초과: finish(needs_teacher)
```
`P = python3 hands-on-team/tools/pipeline.py` (저장소 루트에서)

## 0. 준비
1. 저장소: `/home/claude/math-platform` 이 있으면 `git checkout -q main && git pull -q --rebase origin main`(분리된 HEAD 면 main 으로). 없으면 clone(--depth 1).
2. `python3 -c "import playwright"` 실패 시 `pip install --break-system-packages playwright`.
3. 팀원: 에이전트 목록에 `hands-on-sonnet-low` … 가 있으면 그 이름. 없으면 `general-purpose` + `model` 지정, 지시 첫머리에 `.claude/agents/<이름>.md` 본문을 붙인다.
4. `hands-on-team/LESSONS.md` 의 '미리 확인' 표만 본다(기록 절은 읽지 않아도 된다).

## 1. 고르기
`$P pick` →
- `{"id":…}` 이면 진행. `{"busy":…}` 이면 `$P fail-run "다른 실행 진행 중: <id>"` 후 commit 없이 push 만 하고 끝.
- `{"empty":true}` 이면 6절.

## 2. 설계
1. `$P prompt <id> 설계` 출력을 그대로 지시로, `$P agent <id> 설계` 의 팀원을 부른다.
2. 끝나면 `$P tokens <id> 설계 <subagent_tokens>`.
3. 첫 줄 `DONE` → 3절. `BLOCKED` → `$P fail <id> 설계 "<이유>"` 의 action 대로(아래 '실패 처리'). `NEEDS_TEACHER` → 5절(needs_teacher).

## 3. 제작 ⇄ 점검
1. `$P prompt <id> 제작` 으로 `$P agent <id> 제작` 팀원을 부른다. `$P tokens <id> 제작 <n>`.
2. `DONE` 이면 `$P check <id>` (종료코드 0 = PASS). FAIL 이면 출력 '문제:' 줄들을 파일에 적어 `$P fail <id> 제작 "점검 실패"` → 실패 처리.
3. PASS 면 4절.

## 4. 오르빗
1. `$P orbit-round <id>` → `over:true` 면 5절(needs_teacher, note "오르빗 3회 FIX").
2. 1회차: `$P prompt <id> 오르빗` 으로 `$P agent <id> 오르빗` 팀원을 부른다. **2회차부터는 같은 오르빗 팀원에게 SendMessage** 로 "고쳤음, 직전 지적만 다시 확인" + `$P check <id>` 요약을 준다.
   `$P tokens <id> 오르빗 <n>`. 보고 전문을 scratchpad 파일(예: `orbit.txt`)에 저장한다.
3. 첫 줄 `PASS` → 5절(awaiting_ok). `FIX: 제작`/`FIX: 설계` → '고칠 것'을 파일에 적어 `$P fail <id> <역할> "오르빗 FIX"` → 실패 처리 후 3절 2번(check)부터.
   `NEEDS_TEACHER` → 5절(needs_teacher). 오르빗 보고가 근거 없이 모호하면 `$P fail <id> 오르빗 "모호"`.

### 실패 처리 (`$P fail` 의 action)
- `same` — **방금 그 팀원에게 SendMessage**: `$P prompt <id> <역할> --fix <지적파일>` 출력 중 '지적 사항' 부분 + "이미 읽은 파일은 다시 읽지 말고 Edit 로 지적된 곳만 고쳐라".
- `bump` — 출력의 `agent` 로 새 팀원을 부르고 지시는 `$P prompt <id> <역할> --fix <지적파일>`.
- `needs_teacher` — 사다리 끝. 5절(needs_teacher).

## 5. 마무리
1. `$P finish <id> awaiting_ok --orbit <orbit.txt>` (또는 `needs_teacher --note "<이유 한 줄>"`). 큐·log/<id>.md·log/<id>.orbit.txt·runs.md 가 한 번에 갱신된다.
2. `$P commit <id> --trailers "<세션이 정한 Co-Authored-By/Claude-Session 줄들>"` → `{"pushed":"main"}` 확인. 브랜치로 올라갔으면 그대로 두고 끝.
3. 스크린샷은 커밋되지 않는다(.gitignore). `scripts/`·`supabase/` 가 바뀌어 있으면 commit 이 거부한다 — 되돌리고 다시.

## 4-1. 아침 6시를 넘겨 끝난 실행 (예외)
마지막 push 시각(서울)이 06:00 이후이고 `state.json` 의 `last_briefing_at` 이 이 실행 시작 이후면 `SendUserMessage` 한 통만:
```
🛰 오르빗 · 새벽 실행 완료
<id> <제목> — [<코드>] 부합 ●●●●○ · 오류 0 · 볼 것: …   (또는 ⚠ 확인 필요 — 이유 한 줄)
답장: "OK <id>" · "수정 <id>: 내용" · "건너뛰기 <id>"
```
그 밖에는 `SendUserMessage`·`SendUserFile` 을 쓰지 않는다.

## 5-1. 금지
- 기존 활동·앱 코드(`app/`, `components/`, `lib/`, `supabase/migrations/`)·`scripts/build-hands-on-sql.mjs`·`supabase/hands-on.sql` 은 건드리지 않는다.
- Supabase 에 접속하거나 키를 찾지 않는다. 한 실행에 활동 두 개 이상 만들지 않는다.

## 6. 큐 채우기 (todo 가 없을 때)
`next_subjects_when_empty` 첫 과목의 2022 개정 성취기준을 `hands-on-opus-high` 에게 조사시킨다(공식 원문 우선, 출처 기록).
같은 형식으로 `items` 끝에 추가하고 그 과목을 목록에서 빼고 커밋, `log/runs.md` 에 "새 과목 큐 추가: <과목> <n>개". 이번 실행은 그 첫 항목을 만든다.

## 오류가 나면
`LESSONS.md` '오류가 났을 때 할 일'대로 기록·가이드 수정·커밋(밤에는 메시지 없이).
