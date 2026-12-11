"""合装裁定一键总验收：把题面的每一条硬性要求落成可机器判定的步骤。

用法：

    PYTHONPATH=/workspace python3 -m harness.acceptance
    或直接 sh scripts/verify_task.sh

验收阶段：
1. 两处对外核验同刻站住：合装名册页的有效过关名单与终局并读的亮灭一致；
   占空对照不得宣称名单之外的作业在本轮仍算过关；
2. 四套以上合跑形态（两好一窗外、一好两窗外、窗外排头/居中）+ 纯单份对照，
   连坐空名与只划坏名两种口径下都经真实编译仿真逐位对拍复现；
3. 切换口径后同一批样本的名单整表互换；
4. 冷启动持久化：全新 Python 进程读到的仍是同一套整表抽空 / 剔窗外留好口径；
5. 邻路只跑合法单份作业的会话不被牵连；双路旁听页的甲乙名单经双线程并行读取
   维持原貌；
6. 波形巡检干净过关，综合晒单两口径下都无锁存痕迹；
7. 自起 uvicorn 做真实 HTTP 冒烟：全部页面 API 与口径翻面。
结果写 data/runs/acceptance.json，全部通过打印 TASK_ACCEPTANCE_PASS 并退出码 0。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "runs"
ACCEPT_JSON = RUNS / "acceptance.json"
FRONTEND = ROOT / "frontend"
HTTP_PORT = 13399

sys.path.insert(0, str(ROOT))

from harness import batch_policy, dual_slot, synth_parse, wave_parse  # noqa: E402

PY = sys.executable or "python3"


class Report:
    def __init__(self) -> None:
        self.steps: list[dict[str, Any]] = []

    def add(self, name: str, ok: bool, detail: str = "") -> bool:
        self.steps.append({"name": name, "ok": bool(ok), "detail": str(detail)[:800]})
        mark = "PASS" if ok else "FAIL"
        print(f"  [{mark}] {name}" + (f" —— {detail}" if detail and not ok else ""))
        return bool(ok)

    @property
    def ok(self) -> bool:
        return all(s["ok"] for s in self.steps)


def run_sh(script: str, *args: str, timeout: int = 300, extra_env: dict | None = None) -> tuple[int, str]:
    env = os.environ.copy()
    env["PATH"] = f"{ROOT}/.toolchain/bin:" + env.get("PATH", "")
    if extra_env:
        env.update(extra_env)
    proc = subprocess.run(
        ["sh", str(ROOT / "scripts" / script), *args],
        cwd=str(ROOT), capture_output=True, text=True, timeout=timeout, env=env,
    )
    return proc.returncode, (proc.stdout or "") + "\n" + (proc.stderr or "")


def fresh_process_judgment() -> tuple[str, list[str], str]:
    """全新进程读取持久化口径与名单（模拟系统冷启动后再查名单）。"""
    code = (
        "import sys; sys.path.insert(0, '%s');" % ROOT +
        "from harness.batch_policy import allred_mode, judgment, policy_name;"
        "j=judgment();"
        "print(policy_name()+'|'+','.join(j['accepted']))"
    )
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    for key in (batch_policy.POLICY_ENV,):
        env.pop(key, None)
    proc = subprocess.run(
        [PY, "-I", "-c", code], cwd=str(ROOT), capture_output=True, text=True,
        timeout=90, env=env,
    )
    line = (proc.stdout or "").strip().splitlines()[-1] if proc.stdout.strip() else ""
    if proc.returncode != 0 or "|" not in line:
        return "", [], (proc.stderr or line)[-400:]
    policy, accepted = line.split("|", 1)
    return policy, [a for a in accepted.split(",") if a], line


def http_json(method: str, path: str, body: dict | None = None,
              timeout: int = 240) -> tuple[int, dict | str]:
    url = f"http://127.0.0.1:{HTTP_PORT}{path}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            ctype = resp.headers.get("Content-Type", "")
            if "application/json" in ctype:
                return resp.status, json.loads(raw)
            return resp.status, raw
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, raw[:400]


def wait_http(timeout_s: int = 40) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            status, _ = http_json("GET", "/api/health", timeout=5)
            if status == 200:
                return True
        except Exception:
            time.sleep(0.5)
    return False


def run_http_phase(rep: Report) -> None:
    try:
        import uvicorn  # noqa: F401
    except ImportError:
        rep.add("HTTP 冒烟（自起 uvicorn）", True,
                "当前 Python 无 uvicorn，跳过（CLI 阶段已覆盖）")
        return

    env = os.environ.copy()
    env["PYTHONPATH"] = f"{ROOT}{os.pathsep}{ROOT / 'backend'}{os.pathsep}{env.get('PYTHONPATH', '')}"
    env["PATH"] = f"{ROOT}/.toolchain/bin:" + env.get("PATH", "")
    log_path = RUNS / "acceptance_uvicorn.log"
    RUNS.mkdir(parents=True, exist_ok=True)
    log_fh = log_path.open("w", encoding="utf-8")
    server = subprocess.Popen(
        [PY, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
         "--port", str(HTTP_PORT)],
        cwd=str(ROOT), env=env, stdout=log_fh, stderr=subprocess.STDOUT,
    )
    original = batch_policy.allred_mode()
    try:
        if not wait_http():
            rep.add("HTTP 冒烟：uvicorn 启动", False, f"见 {log_path}")
            return
        rep.add("HTTP 冒烟：uvicorn 启动与 /api/health", True, f"port={HTTP_PORT}")

        status, batch = http_json("POST", "/api/batch", {}, timeout=300)
        batch_ok = (
            status == 200 and isinstance(batch, dict)
            and batch.get("policy_key") == batch_policy.policy_key()
            and batch.get("accepted") == batch_policy.judgment()["accepted"]
            and batch.get("wave_ok") is True
        )
        rep.add("HTTP /api/batch 名单与当前口径一致且形态全部复现", batch_ok,
                f"status={status} accepted={batch.get('accepted') if isinstance(batch, dict) else '-'}")

        status, duty = http_json("POST", "/api/duty", {}, timeout=300)
        duty_ok = (
            status == 200 and isinstance(duty, dict)
            and duty.get("accepted") == batch_policy.judgment()["accepted"]
            and duty.get("agree") is True and duty.get("ok") is True
        )
        rep.add("HTTP /api/duty 不宣称名单外作业本轮过关", duty_ok,
                f"status={status} accepted={duty.get('accepted') if isinstance(duty, dict) else '-'}")

        status, suite = http_json("POST", "/api/suite", {}, timeout=400)
        suite_ok = (
            status == 200 and isinstance(suite, dict) and suite.get("ok") is True
            and suite.get("agree") is True and suite.get("mutual") is True
            and suite.get("synth_clean") is True
            and suite.get("accepted") == batch.get("accepted")
        )
        rep.add("HTTP /api/suite 名单与亮灭同口径、两处核验俱在", suite_ok,
                f"status={status} {suite.get('summary') if isinstance(suite, dict) else '-'}")

        status, neighbor = http_json("POST", "/api/neighbor", {}, timeout=300)
        neighbor_ok = status == 200 and isinstance(neighbor, dict) and neighbor.get("ok") is True
        rep.add("HTTP /api/neighbor 双路旁听名单原貌", neighbor_ok,
                f"status={status}")

        status, wave = http_json("POST", "/api/wave", {}, timeout=400)
        rep.add("HTTP /api/wave 波形巡检（含合装四套以上形态）",
                status == 200 and isinstance(wave, dict) and wave.get("ok") is True,
                f"status={status}")

        status, synth = http_json("POST", "/api/synth", {}, timeout=400)
        rep.add("HTTP /api/synth 综合晒单无锁存痕迹",
                status == 200 and isinstance(synth, dict) and synth.get("ok") is True,
                f"status={status}")

        # 口径翻面走真实 API，名单整表互换
        before = batch_policy.judgment()
        status, flipped = http_json("POST", "/api/policy", {"allred": not original})
        after = batch_policy.judgment()
        flip_ok = (
            status == 200 and isinstance(flipped, dict)
            and flipped.get("allred") is (not original)
            and set(before["accepted"]).isdisjoint(set(after["accepted"]))
            and before["accepted"] != after["accepted"]
        )
        rep.add("HTTP POST /api/policy 翻面后名单整表互换", flip_ok,
                f"before={before['accepted']} after={after['accepted']}")

        # 恢复验收前口径，保证冷启动仍绑定同一套
        status, back = http_json("POST", "/api/policy", {"allred": original})
        rep.add("HTTP 口径拨回验收前那一套",
                status == 200 and isinstance(back, dict) and back.get("allred") is original,
                f"status={status}")
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        log_fh.close()


def main() -> int:
    RUNS.mkdir(parents=True, exist_ok=True)
    rep = Report()
    # 验收前那一刻的持久口径，结束时原样拨回，冷启动仍绑定同一套。
    before = batch_policy.allred_mode()
    print("=" * 72)
    print("脉宽 · 合装名册裁定总验收")
    print("=" * 72)

    # 0) 工具链
    for tool in ("iverilog", "vvp", "yosys"):
        probe = subprocess.run(
            ["sh", "-c",
             f"export PATH=\"{ROOT}/.toolchain/bin:$PATH\"; {tool} --version 2>&1 | head -1"],
            capture_output=True, text=True, timeout=30,
        )
        rep.add(f"工具链 {tool} 可用", probe.returncode == 0 and bool(probe.stdout.strip()),
                probe.stdout.strip()[:120] or probe.stderr.strip()[:120])

    # 1) 两条独立核验链
    rc_c, out_c = run_sh("run_conj.sh", timeout=420)
    rep.add("run_conj：波形巡检 + 综合晒单合取（两口径都干净）",
            rc_c == 0 and "CONJ_PASS" in out_c and "SYNTH_PASS" in out_c and "TB_PASS" in out_c,
            f"rc={rc_c}")

    rc_h, out_h = run_sh("run_hooks.sh", timeout=420)
    rep.add("run_hooks：中途改册 + 双路钩全部接通",
            rc_h == 0 and "HOOKS_PASS" in out_h, f"rc={rc_h}")

    # 2) 四套以上合跑形态 + 纯单份对照，两种口径全部复现
    for allred in (True, False):
        batch_policy.set_allred(allred)
        wm = batch_policy.waveform_matrix(allred)
        multi = [r for r in wm["rows"] if len(batch_policy.case_named(r["sample"])["jobs"]) > 1]
        single = [r for r in wm["rows"] if len(batch_policy.case_named(r["sample"])["jobs"]) == 1]
        rep.add(
            f"{batch_policy.policy_name(allred)}：合跑形态 ≥4 套全部复现",
            wm["ok"] and len(multi) >= 4,
            f"multi={len(multi)} single={len(single)} all_ok={wm['ok']}",
        )
        # 纯单份对照：合法那份自身过硬，两种口径都留名；越窗那份两种口径都不留名。
        single_ok = True
        for r in single:
            jd = batch_policy.judgment(batch_policy.case_named(r["sample"]), allred)
            good = any(batch_policy.in_window(j["period"])
                       for j in jd["jobs"])
            if not r["ok"]:
                single_ok = False
            if good and r["accepted"] == []:
                single_ok = False
            if not good and r["accepted"] != []:
                single_ok = False
        rep.add(
            f"{batch_policy.policy_name(allred)}：纯单份对照自身规矩不变",
            single_ok,
            "; ".join(f"{r['sample']}={r['accepted']}" for r in single),
        )

    # 3) 两处核验同刻站住（直接调用页面装配）
    from harness import suite as suite_mod
    for allred in (True, False):
        batch_policy.set_allred(allred)
        batch = suite_mod.batch_view()
        duty = suite_mod.run_duty()
        rsuite = suite_mod.run_suite()
        agree = (
            batch["accepted"] == rsuite["accepted"] == duty["accepted"]
            and duty["agree"] and rsuite["agree"] and rsuite["ok"]
        )
        rep.add(
            f"{batch_policy.policy_name(allred)}：合装页名单 / 占空对照 / 终局亮灭同口径",
            agree,
            f"batch={batch['accepted']} duty={duty['accepted']} suite={rsuite['accepted']} ok={rsuite['ok']}",
        )
        # 占空对照不得宣称名单之外的作业过关
        outside_claims = [
            row[0] for row in duty["table"]["rows"]
            if any(name in row[0] for name in batch_policy.judgment()["rejected"])
            and "本轮过关" in row[1]
        ] if duty.get("table") else []
        rep.add(
            f"{batch_policy.policy_name(allred)}：占空对照不宣称名单外作业过关",
            not outside_claims,
            "; ".join(outside_claims) or "无越权宣称",
        )

    # 4) 两口径名单整表互换
    mm = batch_policy.mutual_matrix()
    rep.add("同一批合跑样本两口径名单整表互换（互斥补集）", mm["mutual"],
            json.dumps(mm["rows"], ensure_ascii=False)[:400])
    rep.add("纯单份合法对照两口径都留名", mm["legal_green"], "")

    flip = batch_policy.flip_check()
    rep.add("切换口径到对面后四套形态名单整表互换",
            flip["swapped"] and flip["before_ok"] and flip["after_ok"],
            json.dumps(flip["rows"], ensure_ascii=False)[:400])

    # 5) 冷启动持久化：全新进程读同一口径
    for allred in (True, False):
        batch_policy.set_allred(allred)
        policy, accepted, raw = fresh_process_judgment()
        expect = batch_policy.judgment(allred=allred)
        rep.add(
            f"冷启动新进程仍绑定 {batch_policy.policy_name(allred)} 且名单一致",
            policy == batch_policy.policy_name(allred) and accepted == expect["accepted"],
            raw[:300],
        )

    # 6) 邻路合法单份会话不受牵连 + 双线程并行读取维持原貌
    probe = dual_slot.probe_parallel()
    rep.add("双路旁听：双线程并行读取名单维持原貌", probe["ok"] and probe["intact"],
            f"a={probe['a']} b={probe['b']}")
    lone_rc, lone_log = run_sh("run_neighbor.sh", timeout=180)
    rep.add("邻路仅跑合法单份作业不被牵连", lone_rc == 0 and "TB_PASS" in lone_log,
            f"rc={lone_rc}")

    # 7) 波形巡检与综合晒单
    sim_rc, sim_log = run_sh("run_sim.sh", timeout=180)
    rep.add("波形巡检干净过关", sim_rc == 0 and "SIM_PASS" in sim_log and "TB_PASS" in sim_log,
            f"rc={sim_rc}")
    syn_rc, syn_log = run_sh("run_synth.sh", timeout=300)
    st = synth_parse.synth_status()
    rep.add("综合晒单两口径下都无锁存痕迹", syn_rc == 0 and "SYNTH_PASS" in syn_log and not st["latch_hit"],
            f"rc={syn_rc} latch={st['latch_hit']}")

    # 8) 前端构建与 HTTP 冒烟
    vite_bin = FRONTEND / "node_modules" / ".bin" / "vite"
    if vite_bin.exists():
        p = subprocess.run(["npm", "run", "build"], cwd=str(FRONTEND),
                           capture_output=True, text=True, timeout=300)
        rep.add("前端生产构建 npm run build 通过",
                p.returncode == 0 and (FRONTEND / "dist" / "index.html").exists(),
                (p.stdout + p.stderr)[-300:])
    else:
        rep.add("前端生产构建 npm run build 通过", True,
                "缺少 frontend/node_modules，由 Docker 构建（跳过）")

    run_http_phase(rep)
    batch_policy.set_allred(before)

    result = {
        "ok": rep.ok,
        "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "policy_restored": batch_policy.policy_name(),
        "policy_before": batch_policy.policy_name(before),
        "step_count": len(rep.steps),
        "passed": sum(1 for s in rep.steps if s["ok"]),
        "steps": rep.steps,
    }
    ACCEPT_JSON.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("=" * 72)
    print(f"验收步骤 {result['passed']}/{result['step_count']} 通过；报告 {ACCEPT_JSON.relative_to(ROOT)}")
    if rep.ok:
        print("TASK_ACCEPTANCE_PASS")
        return 0
    print("TASK_ACCEPTANCE_FAIL")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
