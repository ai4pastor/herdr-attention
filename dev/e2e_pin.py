"""herdr-attention 핀 표시(0.6.0) — 실제 herdr와 갈라진 herdr에서 시험.
python3 -I e2e_pin.py <시험 폴더 X(짧게)> <고친 플러그인 사본>
- X/herdr = XDG_CONFIG_HOME/herdr, X/state = XDG_STATE_HOME. HERDR_* 변수는 모두 뺀다(실제 세션으로 새지 않게).
- 상황판(a4p-agent-grid)이 쓰는 자리 X/state/herdr/plugins/a4p-agent-grid/pins.json 에 핀을 써 두고
  「다시 맞추기」(sync)를 부른 뒤, 칸의 표시 글자(토큰 pin)가 「📌 이름」으로 생겼는지 본다.
- 사이드바 줄 구성(sidebar-rows.toml, $pin 포함)이 herdr config check 를 통과하는지도 본다.
"""
import json
import os
import subprocess
import sys
import time

X, PLUGIN = sys.argv[1], sys.argv[2]
ENV = {k: v for k, v in os.environ.items() if not k.startswith("HERDR_")}
ENV.update(XDG_CONFIG_HOME=X, XDG_STATE_HOME=os.path.join(X, "state"))
PINS = os.path.join(X, "state", "herdr", "plugins", "a4p-agent-grid", "pins.json")
results = []


def h(*args, check=True):
    r = subprocess.run(["herdr", *args], env=ENV, capture_output=True, text=True, timeout=30)
    if check and r.returncode != 0:
        raise SystemExit(f"herdr {' '.join(args)} 실패 {r.returncode}: {r.stderr.strip()[:300]}")
    return r


def panes():
    return json.loads(h("pane", "list").stdout)["result"]["panes"]


def tokens_of(pane_id):
    """스냅숏에서 그 칸의 표시 글자(tokens)를 찾는다."""
    snap = json.loads(h("api", "snapshot").stdout or "{}")
    found = {}

    def walk(o):
        if isinstance(o, dict):
            if o.get("pane_id") == pane_id and isinstance(o.get("tokens"), dict):
                found.update(o["tokens"])
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(snap)
    return found


def check(name, ok, detail=""):
    results.append(ok)
    print(f"{'통과' if ok else '실패'}  {name}{('  (' + detail + ')') if detail else ''}")


def main():
    os.makedirs(os.path.join(X, "herdr"), exist_ok=True)
    os.makedirs(os.path.dirname(PINS), exist_ok=True)
    with open(os.path.join(PLUGIN, "sidebar-rows.toml"), encoding="utf-8") as f:
        rows = f.read()
    with open(os.path.join(X, "herdr", "config.toml"), "w", encoding="utf-8") as f:
        f.write('onboarding = false\n[ui.toast]\ndelivery = "off"\n[ui.sound]\nenabled = false\n' + rows)
    r = h("config", "check", check=False)
    check("사이드바 줄 구성($pin 포함) herdr config check", r.returncode == 0, (r.stdout + r.stderr).strip()[:160])

    server = subprocess.Popen(["herdr", "server"], env=ENV, stdout=open(os.path.join(X, "server.out"), "w"),
                              stderr=subprocess.STDOUT, start_new_session=True)
    try:
        for _ in range(100):
            if h("pane", "list", check=False).returncode == 0:
                break
            time.sleep(0.1)
        else:
            raise SystemExit("시험 서버가 안 뜸")
        h("plugin", "link", PLUGIN)
        h("workspace", "create", "--cwd", X, "--label", "시험", "--focus")
        time.sleep(1.0)
        first = panes()[0]["pane_id"]
        h("pane", "split", first, "--direction", "right")
        time.sleep(1.0)
        a, b = [p["pane_id"] for p in panes()][:2]
        for pane in (a, b):
            h("pane", "report-agent", pane, "--source", "user:test", "--agent", "claude", "--state", "idle")
        with open(PINS, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "pins": [
                {"pane_id": a, "name": "설교 준비", "session_ref": "", "title": "x"},
                {"pane_id": b, "name": "", "session_ref": "", "title": "y"},
                {"pane_id": "w99:p99", "name": "없는 칸", "session_ref": "", "title": "z"},
            ]}, f, ensure_ascii=False)
        h("plugin", "action", "invoke", "sync", "--plugin", "herdr-attention")
        time.sleep(2.0)
        ta, tb = tokens_of(a), tokens_of(b)
        check("이름 붙인 핀 → 📌 설교 준비", ta.get("pin") == "📌 설교 준비", repr(ta.get("pin")))
        check("이름 없는 핀 → 📌", tb.get("pin") == "📌", repr(tb.get("pin")))
        check("색 표시(att_state)는 그대로 함께", "att_state" in ta or "att_green" in ta or "att_yellow" in ta,
              ",".join(sorted(ta)))
        with open(PINS, encoding="utf-8") as f:
            kept = len(json.load(f)["pins"])
        check("핀 파일은 읽기만 (없는 칸 핀도 그대로 3개)", kept == 3, f"{kept}개")
        with open(PINS, "w", encoding="utf-8") as f:
            f.write("{깨진 파일")
        r = h("plugin", "action", "invoke", "sync", "--plugin", "herdr-attention", check=False)
        time.sleep(1.5)
        check("깨진 핀 파일이어도 다시 맞추기는 계속", r.returncode == 0, (r.stderr or "").strip()[:120])
    finally:
        h("server", "stop", check=False)
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.terminate()

    print(f"\n결과: {sum(results)}/{len(results)} 통과")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
