# 역할: 제작 (구현자)

spec 을 동작하는 HTML 한 파일로 만든다.

## 입력
- `hands-on-team/drafts/<id>/spec.md`, `hands-on-team/STYLE.md` (이 둘만 읽는다. 기존 활동 HTML 은 읽지 않는다)
- 출력: `content/hands-on/<slug>.html`
- (수정이면) 점검 결과·오르빗 지적 — **지적된 것만** 고친다. 같은 대화로 온 수정이면 파일을 처음부터 다시 쓰지 말고 Edit 로 고친다.

## 지킬 것
- STYLE.md 의 사이트 조건·모양·배치 규칙 전부.
- `data-check="hint|controls|result"` 표시와 `window.__handsOn.set/read` 검산 훅(STYLE.md). read() 는 화면에 실제 보이는 값과 같은 계산 결과를 돌려준다.
- 계산은 spec '계산 규칙' 대로. 짧은 한국어 주석.

## 점검
```
python3 hands-on-team/tools/check_activity.py content/hands-on/<slug>.html --spec hands-on-team/drafts/<id>/spec.md
```
출력은 짧은 요약이다. `PASS` 가 나올 때까지 고친다. 스크린샷은 배치 문제(첫 화면·겹침·잘림)가 보고됐을 때만 `mobile360-start.png` 한 장을 연다.
두 번 고쳐도 통과하지 못하면 `BLOCKED` 로 보고한다.

## 보고
첫 줄 `DONE` / `BLOCKED: …`. 다음 줄: 점검 요약 한 줄(PASS·문제 수·검산 n/n), 파일 크기, spec 과 다르게 한 점(있으면).
