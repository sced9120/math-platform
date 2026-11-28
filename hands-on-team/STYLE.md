# 만져보는 수학 — 모양·배치 카드 (설계·제작 공통, 이것만 보면 된다)

기존 활동 HTML(특히 42KB 짜리 compass-straightedge.html)을 통째로 읽지 않는다. 필요한 규칙은 모두 여기 있다.

## 사이트 조건 (sandbox="allow-scripts" iframe 의 srcdoc)
- 한 파일에 CSS·JS·SVG 전부. 외부 주소·CDN·폰트·이미지·라이브러리 금지.
- 금지: localStorage·sessionStorage·indexedDB·fetch·XMLHttpRequest·alert·confirm·prompt, 문자열 `$hands_on$`.
- 필수: `<html lang="ko">`, `<meta charset="utf-8">`, viewport meta, `<title>`.
- 입력은 Pointer Events. SVG/캔버스에 `touch-action:none`. 정답 입력·채점·저장 없음.
- 수식은 유니코드(² √ π ∞ Σ ∫ → ′ ∘ Δ)나 MathML. NaN·Infinity 가 화면에 찍히지 않게.

## 모양
- 글꼴 `-apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Malgun Gothic", "Noto Sans KR", sans-serif`, 글자색 #1f2937, 흰 바탕.
- 버튼: 흰 바탕, 1px #d1d5db 테두리, 둥근 10px, 글자 13px. 선택된 버튼 `.on` = #2563eb 바탕·흰 글자. 누르는 버튼 높이 ≥ 36px.
- 안내(hint) 상자: #f9fafb 바탕, 1px #e5e7eb 테두리, 둥근 10px, 14px.
- 강조색 #2563eb, 보조 #16a34a(초록) #ea580c(주황) #dc2626(빨강, 음수·뒤집힘).

## 배치 — 지난 검수에서 걸린 것들을 막는 규칙
- 높이 기본 660. **휴대폰 390·360 폭 × 660 첫 화면(탐구 질문 접힘)에 안내·조작 버튼·결과가 모두 들어간다.**
- 위에서부터 영역마다 `height` 를 px 로 고정하고 합계 ≤ 640. 글이 바뀌어도 아래가 밀리지 않게 `overflow:hidden` — 대신 그 안의 글이 **잘리지 않을 만큼** 높이를 준다(360 폭에서 두 줄이면 두 줄 높이).
- 순서: 제목줄(36, 제목+[다시]) → 안내(44) → 고르기 버튼줄 → 그림 → 결과판 → 조작줄 → `<details>` 탐구 질문(접힘 28).
- 그림 SVG: viewBox 가로를 실제 픽셀 폭에 맞추고 resize 때 다시 그린다(글자 찌그러짐 방지). 2차원 그래프는 가로·세로 축척을 따로 정하고 함수별 실제 값 범위에 맞춘다(납작해지지 않게). 축척은 함수를 바꿀 때만 다시 정한다.
- 글자 겹침 금지: 눈금 숫자는 한 줄 최대 5개(겹치면 하나 걸러), 꼬리표·숫자는 막대·띠·다른 글자와 다른 자리에. 움직이는 상자(확대 창 등)가 글자를 덮지 않게 자리를 비켜 준다.
- 빗금·무늬는 확대 배율과 상관없이 같은 화면 간격으로 보이게(패턴을 scale 밖에서 정의).

## 점검 도구와 약속 (제작자가 꼭 넣는다)
- 첫 화면 판정용 표시: 안내 상자에 `data-check="hint"`, 조작 버튼 묶음에 `data-check="controls"`, 결과판에 `data-check="result"`.
- 검산 훅: spec 의 `검산표` 를 위해 전역에 다음을 둔다.
  ```js
  window.__handsOn = {
    set: function (s) { /* s 의 키(예: set, x, k, swap)로 상태를 바꾸고 다시 그린다 */ },
    read: function () { return { /* 검산표 expect 의 키: 화면에 보이는 숫자(Number) */ }; }
  };
  ```
  점검 도구가 `set(case.set)` → `read()` 를 불러 spec 의 기댓값과 비교한다.

## 말투
- 고등학생에게 존댓말, 짧게. 안내는 "무엇을 해 보세요" 한두 문장.
- 극한·무한은 화면이 유한 단계 근삿값임을 한 줄로 밝힌다.
