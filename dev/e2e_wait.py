"""herdr-attention 0.4.0 입력 대기·끝냄 — 실제 herdr와 갈라진 herdr에서 끝까지 시험.

python3 -I e2e_wait.py <시험 폴더 X(짧게)> <고친 플러그인 사본>
- X/herdr = XDG_CONFIG_HOME/herdr, X/state = XDG_STATE_HOME. HERDR_* 변수는 모두 뺀다(실제 세션으로 새지 않게).
- 사본의 sounds/request.mp3 는 무음으로 바꿔 둔다. 소리 횟수는 플러그인 기록으로 센다.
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
PDIR = os.path.join(X, "state", "herdr", "plugins", "herdr-attention")
PLOG = os.path.join(PDIR, "attention.log")
STATE = os.path.join(PDIR, "state.json")
SOUND_TOML = os.path.join(X, "herdr", "plugins", "config", "herdr-attention", "sound.toml")
results = []


def h(*args, check=True):
    r = subprocess.run(["herdr", *args], env=ENV, capture_output=True, text=True, timeout=30)
    if check and r.returncode != 0:
        raise SystemExit(f"herdr {' '.join(args)} 실패 {r.returncode}: {r.stderr.strip()[:300]}")
    return r


def rep(pane, state):
    h("pane", "report-agent", pane, "--source", "user:test", "--agent", "claude", "--state", state)


def att():
    d = json.loads(h("agent", "list").stdout)
    return {a["pane_id"]: ((a.get("tokens") or {}).get("att_state"), a.get("agent_status") or a.get("state"))
            for a in d["result"]["agents"]}


def labels():
    """칸마다 써 둔 상태 글자(att_* 토큰 값)"""
    d = json.loads(h("agent", "list").stdout)
    out = {}
    for a in d["result"]["agents"]:
        t = a.get("tokens") or {}
        out[a["pane_id"]] = [v for k, v in t.items() if k.startswith("att_") and k != "att_state"]
    return out


def focused():
    return [p["pane_id"] for p in json.loads(h("pane", "list").stdout)["result"]["panes"] if p.get("focused")]


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(f"{'통과' if cond else '실패'}  {name}" + (f"  — {detail}" if detail else ""))


def wait_a_bit(sec=1.3):
    time.sleep(sec)


def sounds():
    try:
        with open(PLOG, encoding="utf-8") as f:
            return sum(1 for line in f if line.rstrip().endswith("입력 필요 소리"))
    except OSError:
        return 0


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
        h("plugin", "link", PLUGIN)
        os.makedirs(os.path.dirname(SOUND_TOML), exist_ok=True)
        with open(SOUND_TOML, "w", encoding="utf-8") as f:
            f.write("request = true\n")
        h("workspace", "create", "--cwd", X, "--label", "시험", "--focus")
        wait_a_bit(1.0)
        first = json.loads(h("pane", "list").stdout)["result"]["panes"][0]["pane_id"]
        h("pane", "split", first, "--direction", "right")
        wait_a_bit(1.0)
        ids = [p["pane_id"] for p in json.loads(h("pane", "list").stdout)["result"]["panes"]]
        b = focused()[0]                       # 보는 칸
        a = [p for p in ids if p != b][0]      # 안 보는 칸
        # 첫 칸이 왼쪽, 나눈 칸이 오른쪽
        to_a, to_b = ("right", "left") if a != first else ("left", "right")
        print("칸: A(안 보는 칸) =", a, "· B(보는 칸) =", b, f"· A로 가는 방향 {to_a}")

        # 1) 끝났는데 안 봄 → 노랑, 들어가 보면 → 입력 대기, 나와도 입력 대기
        rep(a, "working"); wait_a_bit()
        rep(a, "idle"); wait_a_bit()
        check("A 끝남(안 봄) = 노랑", att()[a][0] == "yellow", att()[a])
        h("pane", "focus", "--direction", to_a, "--pane", b); wait_a_bit()
        check("A에 들어가 봄 = 입력 대기", att()[a][0] == "wait", att()[a])
        h("pane", "focus", "--direction", to_b, "--pane", a); wait_a_bit()
        check("A에서 나와도 = 입력 대기 그대로", att()[a][0] == "wait", att()[a])
        check("A 표시 글자 = ⏸ 입력 대기", labels()[a] == ["⏸ 입력 대기"], labels()[a])

        # 2) 끝냄 표시: 보는 칸(A)에서 동작 done → 끝냄, 다시 → 입력 대기, 또 → 끝냄
        h("pane", "focus", "--direction", to_a, "--pane", b); wait_a_bit()
        h("plugin", "action", "invoke", "done", "--plugin", "herdr-attention"); wait_a_bit()
        check("A 끝냄 표시 = 초록", att()[a][0] == "green", att()[a])
        check("A 표시 글자 = ✓ 끝냄", labels()[a] == ["✓ 끝냄"], labels()[a])
        h("pane", "focus", "--direction", to_b, "--pane", a); wait_a_bit()
        h("pane", "focus", "--direction", to_a, "--pane", b); wait_a_bit()
        check("끝냄은 나갔다 들어와도 그대로", att()[a][0] == "green", att()[a])
        h("plugin", "action", "invoke", "done", "--plugin", "herdr-attention"); wait_a_bit()
        check("한 번 더 누르면 = 입력 대기로 되돌림", att()[a][0] == "wait", att()[a])
        h("plugin", "action", "invoke", "done", "--plugin", "herdr-attention"); wait_a_bit()
        check("또 누르면 = 끝냄", att()[a][0] == "green", att()[a])

        # 3) 끝냄인 칸에서 다시 일하면 풀림: 작업 중 → (보는 중) 끝남 = 입력 대기
        rep(a, "working"); wait_a_bit()
        check("끝냄 칸이 다시 일함 = 파랑", att()[a][0] == "blue", att()[a])
        rep(a, "idle"); wait_a_bit()
        check("보는 중에 끝남 = 입력 대기(끝냄 풀림)", att()[a][0] == "wait", att()[a])

        # 4) 작업 중·입력 필요 칸에는 끝냄이 안 붙음
        rep(a, "blocked"); wait_a_bit()
        h("plugin", "action", "invoke", "done", "--plugin", "herdr-attention"); wait_a_bit()
        check("입력 필요 칸에 끝냄 = 그대로 빨강", att()[a][0] == "red", att()[a])
        rep(a, "working"); wait_a_bit()
        h("plugin", "action", "invoke", "done", "--plugin", "herdr-attention"); wait_a_bit()
        check("작업 중 칸에 끝냄 = 그대로 파랑", att()[a][0] == "blue", att()[a])

        # 5) 흔들림 소리 규칙은 입력 대기에서도: 빨강 → (보는 중 끝남 = 입력 대기) → 빨강 0.2초 = 소리 없음
        rep(a, "blocked"); wait_a_bit()
        before = sounds()
        rep(a, "idle"); time.sleep(0.2); rep(a, "blocked"); wait_a_bit(1.6)
        check("입력 대기를 거친 흔들림 = 소리 없음", sounds() - before == 0, f"{sounds() - before}번")

        # 6) 예전 기억(0.3.0: green = 확인함) 옮기기: 형식 1판으로 되돌리고 초록을 심은 뒤 이벤트 한 번
        rep(a, "idle"); rep(b, "idle"); wait_a_bit()
        with open(STATE, encoding="utf-8") as f:
            data = json.load(f)
        data["schema"] = 1
        for mem in data["sessions"].values():
            for p in mem:
                mem[p] = "green"
        with open(STATE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        h("pane", "focus", "--direction", to_b, "--pane", a); wait_a_bit(1.8)
        now = att()
        check("옮긴 뒤 두 칸 모두 = 입력 대기", now[a][0] == "wait" and now[b][0] == "wait", now)
        check("옮긴 뒤 표시 글자도 바뀜", labels()[a] == ["⏸ 입력 대기"] and labels()[b] == ["⏸ 입력 대기"], labels())
        with open(PLOG, encoding="utf-8") as f:
            moved = [line.strip()[20:] for line in f if "기억 형식" in line]
        check("기록에 옮긴 줄", bool(moved), moved[-1] if moved else "")
        log = h("plugin", "log", "list", "--plugin", "herdr-attention", check=False).stdout
        bad = '"exit_code":0' not in log or log.count('"exit_code":1') > 0
        check("플러그인 실행 실패 없음", not bad)
    finally:
        h("server", "stop", check=False)
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.terminate()
    print(f"\n결과: {sum(results)}/{len(results)} 통과")


if __name__ == "__main__":
    main()
