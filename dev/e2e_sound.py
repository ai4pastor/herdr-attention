"""herdr-attention 소리(입력 필요 0.3.0 · 끝남 0.5.0) — 실제 herdr와 갈라진 herdr에서 끝까지 시험.

python3 -I e2e_sound.py <시험 폴더 X(짧게)> <고친 플러그인 사본>
- X/herdr = XDG_CONFIG_HOME/herdr (설정·플러그인 등록부·소켓), X/state = XDG_STATE_HOME
- 실제 세션으로 새지 않게 HERDR_* 변수는 모두 뺀다.
- HERDR_ATTENTION_SOUND_LOG 를 주어 소리 대신 기록만 남긴다(시험 중 소리 안 남). 울림 횟수는 플러그인 기록으로 센다.
"""
import json
import os
import subprocess
import sys
import time

X, PLUGIN = sys.argv[1], sys.argv[2]
ENV = {k: v for k, v in os.environ.items() if not k.startswith("HERDR_")}
ENV.update(XDG_CONFIG_HOME=X, XDG_STATE_HOME=os.path.join(X, "state"),
           HERDR_ATTENTION_SOUND_LOG=os.path.join(X, "sound.log"))
PLOG = os.path.join(X, "state", "herdr", "plugins", "herdr-attention", "attention.log")
SOUND_TOML = os.path.join(X, "herdr", "plugins", "config", "herdr-attention", "sound.toml")
LABEL = {"request": "입력 필요 소리", "done": "끝남 소리"}
results = []


def h(*args, check=True):
    r = subprocess.run(["herdr", *args], env=ENV, capture_output=True, text=True, timeout=30)
    if check and r.returncode != 0:
        raise SystemExit(f"herdr {' '.join(args)} 실패 {r.returncode}: {r.stderr.strip()[:300]}")
    return r


def panes():
    return json.loads(h("pane", "list").stdout)["result"]["panes"]


def rep(pane, state):
    h("pane", "report-agent", pane, "--source", "user:test", "--agent", "claude", "--state", state)


def sounds(kind):
    try:
        with open(PLOG, encoding="utf-8") as f:
            return sum(1 for line in f if line.rstrip().endswith(LABEL[kind]))
    except OSError:
        return 0


def step(name, expect, actions, kind="request", wait=1.5):
    before = sounds(kind)
    for item in actions:
        if isinstance(item, (int, float)):
            time.sleep(item)
        else:
            rep(*item)
    time.sleep(wait)
    got = sounds(kind) - before
    ok = got == expect
    results.append(ok)
    print(f"{'통과' if ok else '실패'}  {name}: {LABEL[kind]} {got}번 (기대 {expect}번)")


def set_sound(request, done=False):
    os.makedirs(os.path.dirname(SOUND_TOML), exist_ok=True)
    with open(SOUND_TOML, "w", encoding="utf-8") as f:
        f.write(f"# 시험\nrequest = {'true' if request else 'false'}\ndone = {'true' if done else 'false'}\n")


def main():
    os.makedirs(os.path.join(X, "herdr"), exist_ok=True)
    os.makedirs(os.path.join(X, "state"), exist_ok=True)
    with open(os.path.join(X, "herdr", "config.toml"), "w", encoding="utf-8") as f:
        f.write('onboarding = false\n[ui.toast]\ndelivery = "off"\n[ui.sound]\nenabled = false\n')
    server = subprocess.Popen(["herdr", "server"], env=ENV, stdout=open(os.path.join(X, "server.out"), "w"),
                              stderr=subprocess.STDOUT, start_new_session=True)
    try:
        for _ in range(100):
            if h("pane", "list", check=False).returncode == 0:
                break
            time.sleep(0.1)
        else:
            raise SystemExit("시험 서버가 안 뜸")
        print("시험 서버 소켓:", h("pane", "list").stdout[:0] or "준비됨")
        h("plugin", "link", PLUGIN)
        set_sound(True)
        h("workspace", "create", "--cwd", X, "--label", "시험", "--focus")
        time.sleep(1.0)
        first = panes()[0]["pane_id"]
        h("pane", "split", first, "--direction", "right")
        time.sleep(1.0)
        listing = panes()
        focused = [p["pane_id"] for p in listing if p.get("focused")]
        others = [p["pane_id"] for p in listing if not p.get("focused")]
        print("칸:", [(p["pane_id"], "보는 중" if p.get("focused") else "") for p in listing])
        a, b = others[0], focused[0]

        print("\n── 입력 필요 소리 (request = true · done = false)")
        for pane, who in ((a, "안 보는 칸"), (b, "보는 칸")):
            rep(pane, "idle")
            time.sleep(1.2)
            step(f"[{who} {pane}] 작업 중 → 입력 필요 (진짜)", 1, [(pane, "working"), 1.2, (pane, "blocked")])
            step(f"[{who} {pane}] 흔들림 1번 (0.2초)", 0, [(pane, "idle"), 0.2, (pane, "blocked")])
            step(f"[{who} {pane}] 흔들림 3번 연달아 (1초 간격)", 0,
                 [(pane, "idle"), 0.2, (pane, "blocked"), 1.0, (pane, "idle"), 0.2, (pane, "blocked"),
                  1.0, (pane, "idle"), 0.3, (pane, "blocked")])
            step(f"[{who} {pane}] 6.5초 쉬었다 입력 필요 (진짜)", 1, [(pane, "idle"), 6.5, (pane, "blocked")])
            step(f"[{who} {pane}] 답한 뒤 다시 질문 (진짜)", 1, [(pane, "working"), 1.2, (pane, "blocked")])
        step(f"[done = false] 안 보는 칸 작업 중 → 끝남", 0, [(a, "working"), 1.2, (a, "idle")], kind="done", wait=2.5)

        print("\n── 끝남 소리 (request = true · done = true)")
        set_sound(True, True)
        step(f"[안 보는 칸 {a}] 작업 중 → 끝남 (진짜)", 1, [(a, "working"), 1.2, (a, "idle")], kind="done", wait=2.5)
        step(f"[보는 칸 {b}] 작업 중 → 끝남 (보고 있으니 안 울림)", 0, [(b, "working"), 1.2, (b, "idle")],
             kind="done", wait=2.5)
        step(f"[안 보는 칸 {a}] 끝남 0.3초 뒤 다시 작업 중 (흔들림)", 0,
             [(a, "working"), 1.2, (a, "idle"), 0.3, (a, "working")], kind="done", wait=2.5)
        step(f"[안 보는 칸 {a}] 작업 중 → 입력 필요 → 끝남 (빨강에서 온 노랑)", 0,
             [(a, "working"), 1.2, (a, "blocked"), 1.2, (a, "idle")], kind="done", wait=2.5)
        step(f"[안 보는 칸 {a}] 끝남 켠 뒤에도 입력 필요 (진짜)", 1, [(a, "working"), 1.2, (a, "blocked")])
        step(f"[안 보는 칸 {a}] 답한 뒤 다시 끝남 (진짜)", 1, [(a, "working"), 1.2, (a, "idle")],
             kind="done", wait=2.5)

        set_sound(False, False)
        step(f"[sound.toml 둘 다 false] 작업 중 → 입력 필요", 0, [(a, "working"), 1.2, (a, "blocked")])
        step(f"[sound.toml 둘 다 false] 작업 중 → 끝남", 0, [(a, "working"), 1.2, (a, "idle")], kind="done", wait=2.5)
        print("\n플러그인 실행 기록(실패만):")
        log = h("plugin", "log", "list", "--plugin", "herdr-attention", check=False)
        bad = [l for l in log.stdout.splitlines() if "fail" in l.lower() or "error" in l.lower()]
        print("  ", bad[:5] or "실패 없음", "|", (log.stdout.splitlines() or ["(기록 없음)"])[0][:120])
    finally:
        h("server", "stop", check=False)
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.terminate()
    print(f"\n결과: {sum(results)}/{len(results)} 통과")


if __name__ == "__main__":
    main()
