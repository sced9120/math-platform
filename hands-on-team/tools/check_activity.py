"""만져보는 수학 활동 자동 점검 v2 (제작자·오르빗·아침 브리핑이 함께 쓴다)

    python3 hands-on-team/tools/check_activity.py content/hands-on/<slug>.html \
        [--spec hands-on-team/drafts/<id>/spec.md] [--height 660] [--out DIR] [--json]

실제 사이트처럼 sandbox="allow-scripts" iframe(srcdoc) 안에 활동을 띄우고 세 화면에서 잰다.
  pc 1280×800 · mobile 390×660 · mobile360 360×660 (휴대폰 첫 화면 = iframe 높이)
  1. 정적 검사: 외부 주소, 저장소·네트워크·alert 사용, $hands_on$, <title>, data-check 표시
  2. 실행 오류·외부 요청
  3. 첫 화면: data-check="hint|controls|result" 의 bottom ≤ 높이 (390·360, 조작 전)
  4. 가로 넘침, 글자 잘림(overflow 로 숨겨진 글), 글자끼리 겹침 — 처음과 버튼을 누를 때마다
  5. 글자 가림(다른 도형이 글자 위를 덮음) — 경고만
  5-1. 탐구 질문(<details>)을 펼쳐도 버튼·결과판이 덮이거나 밀리지 않는지
  6. 조작 스모크: 버튼 모두 누르기, range 끝값, SVG/캔버스 끌기
  7. 검산표: spec 의 ```json 검산표를 window.__handsOn.set → read 로 비교
기본 출력은 짧은 요약(토큰 절약). --json 이면 전체 JSON. 전체 결과는 항상 <out>/report.json 에 남는다.
종료 코드: 0 통과, 1 실패.
"""
import json
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MARKS = ("hint", "controls", "result")
MARK_KO = {"hint": "안내", "controls": "버튼", "result": "결과"}


def find_chrome():
    for p in (os.environ.get("CHROME_PATH"), shutil.which("google-chrome"),
              shutil.which("chromium"), shutil.which("chromium-browser")):
        if p and Path(p).exists():
            return p
    return None


def static_checks(html: str):
    probs = []
    for m in re.finditer(r"""(?:src|href)\s*=\s*["'](https?:)?//[^"']+""", html):
        probs.append(f"외부 자원 참조: {m.group(0)[:80]}")
    if re.search(r"\b(fetch|XMLHttpRequest)\s*\(", html):
        probs.append("네트워크 요청 코드(fetch/XMLHttpRequest)")
    if re.search(r"\b(localStorage|sessionStorage|indexedDB)\b", html):
        probs.append("브라우저 저장소 사용 — 샌드박스에서 예외")
    if re.search(r"\b(alert|confirm|prompt)\s*\(", html):
        probs.append("alert/confirm/prompt 사용 — 샌드박스에서 막힘")
    if "$hands_on$" in html:
        probs.append("$hands_on$ 문자열 — SQL 로 감쌀 수 없음")
    if "<title>" not in html:
        probs.append("<title> 없음")
    for k in MARKS:
        if not re.search(r"""data-check\s*=\s*["']%s["']""" % k, html):
            probs.append(f'data-check="{k}" 표시 없음 (STYLE.md)')
    return probs


def spec_cases(spec: Path):
    """spec 의 '검산표' 절 아래 첫 ```json 블록을 읽는다."""
    text = spec.read_text(encoding="utf-8")
    i = text.find("검산표")
    if i < 0:
        return None, "spec 에 검산표 절 없음"
    m = re.search(r"```json\s*(.*?)```", text[i:], re.S)
    if not m:
        return None, "검산표에 ```json 블록 없음"
    try:
        cases = json.loads(m.group(1))
        assert isinstance(cases, list)
        return cases, None
    except Exception as e:  # noqa: BLE001
        return None, f"검산표 JSON 오류: {e}"


WRAPPER = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<style>html,body{margin:0}iframe{border:0;width:100%;height:%HEIGHT%px;display:block}</style>
</head><body><iframe id="f" sandbox="allow-scripts"></iframe>
<script>document.getElementById('f').srcdoc = %SRC%;</script></body></html>"""

# 프레임 안에서 실행: 가로 넘침, 글자 잘림, 겹침, 가림
LAYOUT_JS = r"""
() => {
  const de = document.documentElement;
  const out = { overflow: de.scrollWidth - de.clientWidth, clipped: [], overlaps: [], covered: [] };
  const name = el => {
    if (!el || el.nodeType !== 1) return '?';
    if (el.id) return '#' + el.id;
    const p = el.closest('[id]');
    return (p ? '#' + p.id + ' ' : '') + el.tagName.toLowerCase();
  };
  // 글자 조각 모으기
  const pieces = [];
  const W = innerWidth, H = innerHeight;
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = walker.nextNode())) {
    if (!n.textContent.trim()) continue;
    const el = n.parentElement;
    if (!el || el.closest('script,style,title,defs')) continue;
    const d = el.closest('details');
    if (d && !d.open && !el.closest('summary')) continue;
    const r = document.createRange(); r.selectNodeContents(n);
    for (const b of r.getClientRects()) {
      if (b.width < 2 || b.height < 2 || b.bottom < 0 || b.top > H || b.right < 0 || b.left > W) continue;
      pieces.push({ el, t: n.textContent.trim().slice(0, 14), l: b.left, r: b.right, tp: b.top, bt: b.bottom });
    }
  }
  // 글자 잘림: overflow 로 숨기는 조상 칸 밖으로 글자 상자가 2px 넘게 나감
  const clipBox = new Map();
  const clipAnc = el => {
    for (let a = el; a && a !== document.body; a = a.parentElement) {
      if (a instanceof SVGElement) continue;
      const cs = getComputedStyle(a);
      if (cs.overflowY !== 'visible' || cs.overflowX !== 'visible') return a;
    }
    return null;
  };
  for (const p of pieces) {
    const a = clipAnc(p.el);
    if (!a) continue;
    if (!clipBox.has(a)) {
      const r = a.getBoundingClientRect();
      clipBox.set(a, { t: r.top + a.clientTop, b: r.top + a.clientTop + a.clientHeight,
                       l: r.left + a.clientLeft, r: r.left + a.clientLeft + a.clientWidth,
                       ell: getComputedStyle(a).textOverflow === 'ellipsis' });
    }
    const c = clipBox.get(a);
    const down = p.bt - c.b, up = c.t - p.tp, side = c.ell ? 0 : Math.max(p.r - c.r, c.l - p.l);
    const cut = Math.max(down, up, side);
    if (cut > 2) out.clipped.push(`${name(a)} 안 '${p.t}' ${Math.round(cut)}px 잘림`);
  }
  // 가림: 글자 가운데를 맨 위에서 덮는 것이 그 글자 요소가 아님
  for (const p of pieces) {
    const x = (p.l + p.r) / 2, y = (p.tp + p.bt) / 2;
    const top = document.elementFromPoint(x, y);
    if (!top || top === p.el || p.el.contains(top) || top.contains(p.el)) continue;
    if (top.closest && top.closest('button,summary,label') && top.closest('button,summary,label').contains(p.el)) continue;
    p.hidden = true;  // 덮인 글자는 보이지 않으므로 겹침 판정에서 뺀다
    out.covered.push(`'${p.t}' 위를 ${name(top)} 가 덮음`);
  }
  // 겹침: 서로 다른 글자 조각의 상자가 작은 쪽 넓이의 25% 넘게 겹침
  for (let i = 0; i < pieces.length; i++) for (let j = i + 1; j < pieces.length; j++) {
    const a = pieces[i], b = pieces[j];
    if (a.el === b.el || a.hidden || b.hidden) continue;
    const w = Math.min(a.r, b.r) - Math.max(a.l, b.l), h = Math.min(a.bt, b.bt) - Math.max(a.tp, b.tp);
    if (w <= 2 || h <= 2) continue;
    const small = Math.min((a.r - a.l) * (a.bt - a.tp), (b.r - b.l) * (b.bt - b.tp));
    if (w * h > 0.25 * small) out.overlaps.push(`'${a.t}' ↔ '${b.t}' (${name(a.el)} / ${name(b.el)})`);
  }
  return out;
}
"""

FIRST_JS = """(marks) => { const o = {}; for (const k of marks) {
  const el = document.querySelector('[data-check="' + k + '"]');
  o[k] = el ? Math.round(el.getBoundingClientRect().bottom) : null; } return o; }"""


def uniq(xs, limit=6, by=None):
    """같은 내용(뒤의 [상태] 꼬리표 무시)은 처음 하나만."""
    seen, out = set(), []
    for x in xs:
        key = re.sub(r" \[[^\]]*\]$", "", x)
        if by:
            m = re.search(by, key)
            key = m.group(0) if m else key
        if key not in seen:
            seen.add(key)
            out.append(x)
    return out[:limit], len(seen)


def run(path: Path, out: Path, height: int, spec: Path | None):
    from playwright.sync_api import sync_playwright

    html = path.read_text(encoding="utf-8")
    rep = {"file": str(path), "bytes": len(html.encode()), "problems": [], "warnings": [],
           "views": {}, "first_screen": {}, "probe": None}
    rep["problems"] += static_checks(html)
    cases, cerr = (spec_cases(spec) if spec else (None, None))
    if cerr:
        rep["problems"].append(cerr)
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.png"):
        old.unlink()
    wrapper = WRAPPER.replace("%HEIGHT%", str(height)).replace(
        "%SRC%", json.dumps(html).replace("</", "<\\/").replace("<!--", "<\\!--"))

    with sync_playwright() as p:
        chrome = find_chrome()
        browser = p.chromium.launch(executable_path=chrome) if chrome else p.chromium.launch()
        views = (("pc", {"width": 1280, "height": 800}, False),
                 ("mobile", {"width": 390, "height": height}, True),
                 ("mobile360", {"width": 360, "height": height}, True))
        for name, vp, touch in views:
            ctx = browser.new_context(viewport=vp, has_touch=touch, is_mobile=touch)
            page = ctx.new_page()
            errors, external = [], []
            page.on("console", lambda m, e=errors: m.type == "error" and e.append(m.text[:160]))
            page.on("pageerror", lambda ex, e=errors: e.append(f"예외: {str(ex)[:160]}"))
            page.on("request", lambda r, x=external: r.url.startswith("http") and x.append(r.url[:100]))
            page.set_content(wrapper, wait_until="load")
            page.wait_for_timeout(700)
            frame = next((f for f in page.frames if f != page.main_frame), None)
            view = {"buttons": 0, "ranges": 0, "drags": 0}
            if frame is None:
                rep["problems"].append(f"[{name}] iframe 을 찾지 못함")
                ctx.close()
                continue
            page.screenshot(path=str(out / f"{name}-start.png"))
            mobile = name != "pc"
            clipped, overlaps, covered, overflow = [], [], [], 0

            def layout(tag):
                nonlocal overflow
                lay = frame.evaluate(LAYOUT_JS)
                overflow = max(overflow, lay["overflow"])
                clipped.extend(f"{c} [{tag}]" for c in lay["clipped"])
                overlaps.extend(f"{c} [{tag}]" for c in lay["overlaps"])
                if tag != "질문 펼친 뒤":  # 펼친 질문 패널이 그림을 덮는 것은 의도일 수 있음(버튼·결과판은 따로 봄)
                    covered.extend(f"{c} [{tag}]" for c in lay["covered"])

            if mobile:
                fs = frame.evaluate(FIRST_JS, list(MARKS))
                rep["first_screen"][name] = fs
                for k, b in fs.items():
                    if b is not None and b > height:
                        rep["problems"].append(f"[{name}] 첫 화면 밖: {MARK_KO[k]} bottom {b} > {height}")
                layout("처음")

            # 검산표 (pc 에서 한 번, 조작 전 — 이후 상태에 영향 없게 끝나면 새로 불러옴)
            if name == "pc" and cases is not None:
                has = frame.evaluate("() => !!(window.__handsOn && window.__handsOn.set && window.__handsOn.read)")
                pr = {"total": len(cases), "ok": 0, "fails": []}
                if not has:
                    rep["problems"].append("window.__handsOn.set/read 검산 훅 없음 (STYLE.md)")
                else:
                    for c in cases:
                        try:
                            got = frame.evaluate("(s) => { window.__handsOn.set(s); return window.__handsOn.read(); }", c.get("set", {}))
                            tol = float(c.get("tol", 1e-3))
                            bad = []
                            for k, v in c.get("expect", {}).items():
                                g = got.get(k) if isinstance(got, dict) else None
                                if v is None:  # 기댓값 null = 정의되지 않음(화면에 값 대신 안내) → read() 도 null
                                    if g is not None:
                                        bad.append(f"{k}: 화면 {g} ≠ 기대 없음(null)")
                                    continue
                                if not isinstance(g, (int, float)) or abs(g - v) > tol * max(1, abs(v)):
                                    bad.append(f"{k}: 화면 {g} ≠ 기대 {v}")
                            if bad:
                                pr["fails"].append(f"{c.get('name', '?')} — " + "; ".join(bad))
                            else:
                                pr["ok"] += 1
                        except Exception as e:  # noqa: BLE001
                            pr["fails"].append(f"{c.get('name', '?')} — 실행 오류 {str(e)[:100]}")
                    for f in pr["fails"]:
                        rep["problems"].append(f"검산 틀림: {f}")
                rep["probe"] = pr
                page.set_content(wrapper, wait_until="load")
                page.wait_for_timeout(500)
                frame = next((f for f in page.frames if f != page.main_frame), None)

            # 조작 스모크 + 누를 때마다 배치 점검(휴대폰)
            for b in frame.query_selector_all("button")[:40]:
                try:
                    if b.is_visible() and b.is_enabled():
                        label = (b.inner_text() or "").strip()[:10]
                        b.click(timeout=1500)
                        view["buttons"] += 1
                        if mobile:
                            layout(f"'{label}' 누른 뒤")
                except Exception:
                    pass
            for r in frame.query_selector_all("input[type=range]")[:20]:
                try:
                    r.evaluate("""el => { for (const v of [el.min || 0, el.max || 100, (+el.min + +el.max) / 2]) {
                        el.value = v; el.dispatchEvent(new Event('input', {bubbles:true}));
                        el.dispatchEvent(new Event('change', {bubbles:true})); } }""")
                    view["ranges"] += 1
                except Exception:
                    pass
            for c in frame.query_selector_all("canvas, svg")[:4]:
                try:
                    bb = c.bounding_box()
                    if not bb or bb["width"] < 40 or bb["height"] < 40:
                        continue
                    x0, y0 = bb["x"] + bb["width"] * 0.3, bb["y"] + bb["height"] * 0.5
                    page.mouse.move(x0, y0)
                    page.mouse.down()
                    for i in range(1, 8):
                        page.mouse.move(x0 + i * bb["width"] * 0.05, y0 - i * 4)
                    page.mouse.up()
                    view["drags"] += 1
                except Exception:
                    pass
            page.wait_for_timeout(300)
            if mobile:
                layout("끈 뒤")
                # 탐구 질문을 펼쳐도 조작 버튼·결과판이 보이고 눌리는지 (가운데 점이 다른 것에 덮이지 않음)
                opened = frame.evaluate("""() => { const ds = [...document.querySelectorAll('details')];
                    ds.forEach(d => d.open = true); return ds.length; }""")
                if opened:
                    rep.setdefault("details_checked", []).append(name)
                    page.wait_for_timeout(150)
                    hidden = frame.evaluate("""(H) => { const bad = [];
                      for (const k of ['controls', 'result']) {
                        const el = document.querySelector('[data-check="' + k + '"]'); if (!el) continue;
                        const r = el.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
                        const top = document.elementFromPoint(x, Math.min(y, H - 2));
                        if (r.top >= H) bad.push(k + ':화면 아래로 밀림');
                        else if (!top || !(el === top || el.contains(top))) bad.push(k + ':펼친 질문에 덮임');
                      } return bad; }""", height)
                    for h in hidden:
                        rep["problems"].append(f"[{name}] 탐구 질문 펼침: {h.replace('controls:', '버튼이 ').replace('result:', '결과판이 ')}")
                    layout("질문 펼친 뒤")
                    frame.evaluate("() => document.querySelectorAll('details').forEach(d => d.open = false)")
            else:
                overflow = frame.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
            if overflow > 4:
                rep["problems"].append(f"[{name}] 가로 넘침 {overflow}px")
            if frame.evaluate("() => (document.body && document.body.innerText || '').trim().length") < 20:
                rep["problems"].append(f"[{name}] 화면에 보이는 글자가 거의 없음")
            page.screenshot(path=str(out / f"{name}-after.png"))
            cl, ncl = uniq(clipped, by=r"^\S+")
            ov, nov = uniq(overlaps, by=r"\([^()]*\)$")
            cv, ncv = uniq(covered, 4)
            rep["problems"] += [f"[{name}] 글자 잘림: {x}" for x in cl]
            rep["problems"] += [f"[{name}] 글자 겹침: {x}" for x in ov]
            rep["warnings"] += [f"[{name}] 글자 가림: {x}" for x in cv]
            for e in uniq(errors)[0]:
                rep["problems"].append(f"[{name}] 실행 오류: {e}")
            for u in uniq(external)[0]:
                rep["problems"].append(f"[{name}] 외부 요청: {u}")
            view.update(errors=len(errors), clipped=ncl, overlaps=nov, covered=ncv)
            rep["views"][name] = view
            ctx.close()
        browser.close()
    rep["passed"] = not rep["problems"]
    rep["screenshots_dir"] = str(out)
    (out / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    return rep


def summary(rep, height):
    v = rep["views"]
    g = lambda n, k: v.get(n, {}).get(k, "-")  # noqa: E731
    lines = [f"{'PASS' if rep['passed'] else 'FAIL'} · {Path(rep['file']).name} {rep['bytes'] / 1024:.1f}KB"]
    lines.append(f"오류: pc {g('pc','errors')} · 390 {g('mobile','errors')} · 360 {g('mobile360','errors')}"
                 f" | 조작: 버튼 {g('pc','buttons')} · 끌기 {g('pc','drags')} · range {g('pc','ranges')}")
    fs = []
    for n, lab in (("mobile", "390"), ("mobile360", "360")):
        d = rep["first_screen"].get(n)
        if d:
            fs.append(lab + " " + " · ".join(f"{MARK_KO[k]} {d[k] if d[k] is not None else '없음'}" for k in MARKS))
    lines.append(f"첫 화면(≤{height}): " + " | ".join(fs))
    lines.append("휴대폰 잘림 {} · 겹침 {} · 가림 경고 {}".format(
        g('mobile', 'clipped') if g('mobile', 'clipped') != '-' else 0,
        g('mobile', 'overlaps'), g('mobile', 'covered')) +
        " / 360: 잘림 {} · 겹침 {} · 가림 경고 {}".format(g('mobile360', 'clipped'), g('mobile360', 'overlaps'), g('mobile360', 'covered')))
    if rep.get("details_checked"):
        bad = any("탐구 질문 펼침" in x for x in rep["problems"])
        lines.append("탐구 질문 펼침: " + ("문제 있음(아래)" if bad else "버튼·결과판 보임 ✓"))
    pr = rep["probe"]
    lines.append(f"검산 {pr['ok']}/{pr['total']}" if pr else "검산: spec 없음(--spec 로 주면 확인)")
    if rep["problems"]:
        lines.append("문제:")
        lines += [f"- {x}" for x in rep["problems"][:15]]
    if rep["warnings"]:
        lines.append("경고(판단은 오르빗):")
        lines += [f"- {x}" for x in rep["warnings"][:6]]
    lines.append(f"스크린샷: {rep['screenshots_dir']}/ (mobile360-start.png 가 휴대폰 첫 화면)")
    return "\n".join(lines)


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args or args[0].startswith("-"):
        print(__doc__)
        sys.exit(2)

    def opt(k, d=None):
        return args[args.index(k) + 1] if k in args else d

    target = Path(args[0]).resolve()
    out = Path(opt("--out")) if opt("--out") else ROOT / "hands-on-team" / "drafts" / target.stem
    height = int(opt("--height", 660))
    spec = Path(opt("--spec")).resolve() if opt("--spec") else None
    result = run(target, out, height, spec)
    print(json.dumps(result, ensure_ascii=False, indent=1) if "--json" in args else summary(result, height))
    sys.exit(0 if result["passed"] else 1)
