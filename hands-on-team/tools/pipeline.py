"""만져보는 수학 밤 제작 — 정해진 일은 이 스크립트가 한다(오케스트레이터는 팀원 호출과 판정 전달만).

그래프:  pick → 설계 → 제작 ⇄ 점검 → 오르빗 ─PASS→ finish → commit
                        ↑  FIX/실패: 같은 팀원 1번 → 그다음부터 사다리 한 칸
명령 (출력은 모두 짧은 JSON 한 줄):
  pick                               오늘 항목 고르기(멈춘 in_progress 3시간↑ 또는 첫 todo) → in_progress
  prompt <id> <설계|제작|오르빗> [--fix FILE]   팀원에게 줄 지시문 출력(FILE: 지적 사항)
  agent <id> <역할>                  지금 맡길 팀원 이름
  fail <id> <역할> "<이유>"           실패 기록 → {"action": "same"|"bump"|"needs_teacher", "agent": ...}
  orbit-round <id>                   오르빗 회차 +1 → {"round": n, "over": bool}  (최대 3)
  tokens <id> <역할> <n>             팀원 한 번 호출의 subagent_tokens 기록
  log <id> "<글>"                    log/<id>.md 에 한 줄
  check <id>                         자동 점검(요약 출력, 종료코드 0/1)
  finish <id> <awaiting_ok|needs_teacher> [--orbit FILE] [--note "<한 줄>"]
  commit <id> [--trailers "<줄들>"]   커밋·push (scripts/·supabase/ 가 바뀌었으면 거부)
  fail-run "<이유>"                   항목 없이 실패한 실행 기록
"""
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEAM = ROOT / "hands-on-team"
QUEUE = TEAM / "queue.json"
KST = dt.timezone(dt.timedelta(hours=9))
LADDER = {
    "설계": ["opus-low", "opus-medium", "opus-high", "opus-max"],
    "제작": ["sonnet-low", "sonnet-medium", "sonnet-high", "opus-medium", "opus-high", "opus-max"],
    "오르빗": ["opus-low", "opus-medium", "opus-high"],
}
ROLE_FILE = {"설계": "designer.md", "제작": "builder.md", "오르빗": "orbit.md"}
MAX_ORBIT = 3


def now():
    return dt.datetime.now(KST).strftime("%Y-%m-%dT%H:%M+09:00")


def out(**kw):
    print(json.dumps(kw, ensure_ascii=False))


def load_q():
    return json.loads(QUEUE.read_text(encoding="utf-8"))


def save_q(q):
    QUEUE.write_text(json.dumps(q, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def item(q, iid):
    for it in q["items"]:
        if it["id"] == iid:
            return it
    sys.exit(f"큐에 {iid} 없음")


def state_path(iid):
    return TEAM / "drafts" / iid / "state.json"


def load_st(iid):
    p = state_path(iid)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"level": {r: 0 for r in LADDER}, "fails_at_level": {r: 0 for r in LADDER},
            "history": {r: [LADDER[r][0]] for r in LADDER}, "orbit_round": 0, "tokens": {}}


def save_st(iid, st):
    p = state_path(iid)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def log(iid, text):
    with (TEAM / "log" / f"{iid}.md").open("a", encoding="utf-8") as f:
        f.write(text.rstrip() + "\n")


def spec_meta(iid):
    p = TEAM / "drafts" / iid / "spec.md"
    if not p.exists():
        return {}
    s = p.read_text(encoding="utf-8")
    g = lambda pat: (re.search(pat, s, re.M).group(1).strip() if re.search(pat, s, re.M) else None)  # noqa: E731
    h = g(r"^-\s*높이:\s*(\d+)")
    return {"title": g(r"^#\s+(.+)$"), "slug": g(r"^-\s*slug:\s*([a-z0-9-]+)"),
            "height": int(h) if h else 660}


def agent_name(st, role):
    return "hands-on-" + LADDER[role][st["level"][role]]


def cmd_pick():
    q = load_q()
    t = dt.datetime.now(KST)
    pick = None
    for it in q["items"]:
        if it["status"] == "in_progress" and it.get("started_at"):
            started = dt.datetime.fromisoformat(it["started_at"])
            if (t - started).total_seconds() > 3 * 3600:
                pick = it
                break
            out(busy=it["id"], note="3시간 안 된 in_progress 가 있음 — 다른 실행이 진행 중. 이번 실행은 기록만 남기고 끝낸다")
            return
    if not pick:
        pick = next((it for it in q["items"] if it["status"] == "todo"), None)
    if not pick:
        out(empty=True, next_subject=(q.get("next_subjects_when_empty") or [None])[0])
        return
    pick["status"], pick["started_at"] = "in_progress", now()
    save_q(q)
    (TEAM / "drafts" / pick["id"]).mkdir(parents=True, exist_ok=True)
    if not state_path(pick["id"]).exists():
        save_st(pick["id"], load_st(pick["id"]))
        log(pick["id"], f"- {now()} 시작 · 설계 opus-low")
    out(id=pick["id"], code=pick["code"], standard=pick["standard"], subject=pick["subject"], unit=pick["unit"])


def prior_index(q, upto):
    """앞서 만든 활동 한 줄 목록 — 설계자가 이전 spec 을 다 읽지 않게."""
    lines = []
    for it in q["items"]:
        if it["id"] == upto:
            break
        if it.get("title"):
            lines.append(f"- {it['id']} {it['code']} {it['title']}")
    return "\n".join(lines[-12:]) or "- (없음)"


def cmd_prompt(iid, role, fix=None):
    q = load_q()
    it = item(q, iid)
    m = spec_meta(iid)
    spec = f"hands-on-team/drafts/{iid}/spec.md"
    head = f"역할 파일: hands-on-team/roles/{ROLE_FILE[role]}\n저장소: {ROOT} (main). 커밋·push·큐 수정 금지. scripts/·supabase/·app/·기존 활동은 건드리지 않는다.\n"
    if role == "설계":
        body = (f"큐 항목: {iid} · {it['subject']} · {it['unit']} · {it['code']} {it['standard']}\n"
                f"출력: {spec}\n읽을 것: hands-on-team/STYLE.md 하나(기존 활동 HTML·이전 spec 은 읽지 않는다).\n"
                f"앞서 만든 활동(겹치지 않게):\n{prior_index(q, iid)}\n")
    elif role == "제작":
        body = (f"spec: {spec} · 출력: content/hands-on/{m.get('slug')}.html · 읽을 것: spec 과 hands-on-team/STYLE.md 만.\n"
                f"점검: python3 hands-on-team/tools/check_activity.py content/hands-on/{m.get('slug')}.html --spec {spec}\n")
    else:
        st = load_st(iid)
        lv = " · ".join(f"{r} {'→'.join(st['history'][r])}" for r in ("설계", "제작", "오르빗"))
        body = (f"검수: content/hands-on/{m.get('slug')}.html · spec {spec} · {it['code']} {it['standard']}"
                f" · 큐 verified={q.get('verified')}\n회차: {st['orbit_round']} / {MAX_ORBIT} · 수준 기록: {lv}\n"
                f"점검: python3 hands-on-team/tools/check_activity.py content/hands-on/{m.get('slug')}.html --spec {spec}\n")
    if fix:
        body += "\n지적 사항 — 이것만 고쳐라(나머지는 건드리지 않는다):\n" + Path(fix).read_text(encoding="utf-8").strip() + "\n"
    print(head + body)


def cmd_fail(iid, role, reason):
    st = load_st(iid)
    st["fails_at_level"][role] += 1
    if st["fails_at_level"][role] == 1:
        action = "same"  # 첫 실패: 방금 그 팀원이 같은 대화로 고친다(SendMessage)
    elif st["level"][role] + 1 < len(LADDER[role]):
        prev = agent_name(st, role)
        st["level"][role] += 1
        st["fails_at_level"][role] = 0
        st["history"][role].append(LADDER[role][st["level"][role]])
        action = "bump"
        log(iid, f"- {role}: {prev[9:]} → {LADDER[role][st['level'][role]]} ({reason})")
    else:
        action = "needs_teacher"
    if action == "same":
        log(iid, f"- {role}: {agent_name(st, role)[9:]} 같은 팀원이 이어서 고침 ({reason})")
    save_st(iid, st)
    out(action=action, agent=agent_name(st, role))


def cmd_orbit_round(iid):
    st = load_st(iid)
    st["orbit_round"] += 1
    save_st(iid, st)
    out(round=st["orbit_round"], over=st["orbit_round"] > MAX_ORBIT)


def cmd_tokens(iid, role, n):
    st = load_st(iid)
    st["tokens"].setdefault(role, []).append(int(n))
    save_st(iid, st)
    out(total=sum(sum(v) for v in st["tokens"].values()))


def cmd_check(iid):
    m = spec_meta(iid)
    r = subprocess.run([sys.executable, str(TEAM / "tools" / "check_activity.py"),
                        str(ROOT / "content" / "hands-on" / f"{m['slug']}.html"),
                        "--spec", str(TEAM / "drafts" / iid / "spec.md"), "--height", str(m["height"])],
                       capture_output=True, text=True)
    print(r.stdout.strip())
    sys.exit(r.returncode)


def cmd_finish(iid, status, orbit=None, note=None):
    q = load_q()
    it = item(q, iid)
    st = load_st(iid)
    m = spec_meta(iid)
    tok = {r: sum(v) for r, v in st["tokens"].items()}
    it.update(status=status, slug=m.get("slug"), title=m.get("title"), height=m.get("height", 660),
              levels_used={r: "→".join(st["history"][r]) for r in ("설계", "제작", "오르빗")},
              orbit_rounds=st["orbit_round"], tokens=tok, notes=note, finished_at=now())
    it.pop("orbit_summary", None)
    save_q(q)
    if orbit:
        rep = Path(orbit).read_text(encoding="utf-8").strip()
        body = rep.split("🛰 오르빗 보고", 1)[-1].strip()
        (TEAM / "log" / f"{iid}.orbit.txt").write_text(body + "\n", encoding="utf-8")
        log(iid, f"\n## 오르빗 검수 {st['orbit_round']}회차 — {rep.splitlines()[0]}\n\n{rep}\n")
    total = sum(tok.values())
    lv = ", ".join(f"{r} {it['levels_used'][r]}" for r in ("설계", "제작", "오르빗"))
    line = f"- {it['started_at']} · {iid} · {status} · 오르빗 {st['orbit_round']}회차 ({lv}) · 팀원 토큰 {total:,}"
    with (TEAM / "log" / "runs.md").open("a", encoding="utf-8") as f:
        f.write(line + (f" · {note}" if note else "") + "\n")
    out(ok=True, runs_line=line)


def git(*a, check=True):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, check=check)


def cmd_commit(iid, trailers=None):
    changed = git("status", "--porcelain").stdout
    if re.search(r"^.. (scripts|supabase)/", changed, re.M):
        sys.exit("거부: scripts/ 또는 supabase/ 가 바뀜 — 밤 실행은 건드리지 않는다")
    q = load_q()
    it = item(q, iid)
    verdict = {"awaiting_ok": "오르빗 PASS — 선생님 OK 대기", "needs_teacher": "선생님 확인 필요"}.get(it["status"], it["status"])
    msg = (f"만져보는 수학: {it.get('title') or iid} ({it['code']})\n\n{verdict} · 오르빗 {it.get('orbit_rounds', 0)}회차"
           f" · 팀원 토큰 {sum((it.get('tokens') or {}).values()):,}\n\n"
           f"{trailers or 'Co-Authored-By: Claude <noreply@anthropic.com>'}")
    git("add", "-A", "hands-on-team", "content/hands-on")
    git("commit", "-q", "-m", msg)
    for attempt in range(2):
        git("fetch", "-q", "origin", "main")
        rb = git("rebase", "-q", "origin/main", check=False)
        if rb.returncode != 0:
            git("rebase", "--abort", check=False)
            continue
        if git("push", "-q", "origin", "HEAD:main", check=False).returncode == 0:
            out(pushed="main", commit=git("rev-parse", "--short", "HEAD").stdout.strip())
            return
    br = f"hands-on-team/{iid}"
    git("push", "-q", "origin", f"HEAD:{br}", check=False)
    out(pushed=br, note="main push 실패 — 브랜치로 올림. runs.md 와 보고에 적을 것")


def cmd_fail_run(reason):
    with (TEAM / "log" / "runs.md").open("a", encoding="utf-8") as f:
        f.write(f"- {now()} · - · 실패: {reason}\n")
    out(ok=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        sys.exit(2)

    def opt(k):
        if k in a:
            i = a.index(k)
            v = a[i + 1]
            del a[i:i + 2]
            return v
        return None

    c = a[0]
    if c == "pick":
        cmd_pick()
    elif c == "prompt":
        fx = opt("--fix")
        cmd_prompt(a[1], a[2], fx)
    elif c == "agent":
        out(agent=agent_name(load_st(a[1]), a[2]))
    elif c == "fail":
        cmd_fail(a[1], a[2], a[3] if len(a) > 3 else "")
    elif c == "orbit-round":
        cmd_orbit_round(a[1])
    elif c == "tokens":
        cmd_tokens(a[1], a[2], a[3])
    elif c == "log":
        log(a[1], f"- {a[2]}")
        out(ok=True)
    elif c == "check":
        cmd_check(a[1])
    elif c == "finish":
        orb, note = opt("--orbit"), opt("--note")
        cmd_finish(a[1], a[2], orb, note)
    elif c == "commit":
        cmd_commit(a[1], opt("--trailers"))
    elif c == "fail-run":
        cmd_fail_run(a[1])
    else:
        print(__doc__)
        sys.exit(2)
