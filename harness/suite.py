from __future__ import annotations

import subprocess
from pathlib import Path

from harness import batch_policy, duty_table, dual_slot, synth_parse, wave_parse

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "runs"

_NOISE = (
    "TB_PASS",
    "TB_FAIL",
    "SIM_PASS",
    "SIM_FAIL",
    "SYNTH_PASS",
    "CONJ_PASS",
    "HOOKS_PASS",
    "Yosys",
    "End of script",
    "Time spent",
    "Logfile hash",
    "CPU:",
    "MEM:",
    "$ne",
    "$not",
    "$reduce",
    "$sub",
    "opt_merge",
    "opt_expr",
    "Number of ",
    "Executing ",
    "Printing ",
    "Removed ",
    "Wire ",
    "Module ",
    "Dumping ",
    "Generating ",
)


def _run(script: str) -> tuple[bool, str]:
    path = ROOT / "scripts" / script
    RUNS.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        ["sh", str(path)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=180,
    )
    text = ((proc.stdout or "") + chr(10) + (proc.stderr or "")).strip()
    return proc.returncode == 0, text


def _clean_lines(log: str, fallback: list[str]) -> list[str]:
    """只留可读短句；丢掉仿真/综合工具原文与结构包痕迹。"""
    out: list[str] = []
    for ln in (log or "").splitlines():
        s = ln.strip()
        if not s:
            continue
        if s[0] in "{[":
            continue
        if s.startswith("     $") or s.startswith("$"):
            continue
        if any(tok in s for tok in _NOISE):
            continue
        if "=" in s and any(k in s for k in ("period", "duty", "expect_")):
            # 设定行留给表格，不进正文行
            continue
        out.append(s)
    return out[-6:] if out else list(fallback)


def catalog_view() -> dict:
    names = (ROOT / "data" / "fixtures" / "scenario_names.txt").read_text(
        encoding="utf-8"
    ).splitlines()
    return {
        "title": "脉册开场",
        "summary": f"已装夹具 {len(names)} 套，覆盖占空、死区、中途改册、双路与合装",
        "lines": [
            "本册主骨是周期占空与死区，不是片选移位，也不是起止位成帧。",
            "夹具只作现象样本；通关要仿真、综合晒单与页面对拍同时站住。",
        ],
        "table": {
            "headers": ["序号", "夹具"],
            "rows": [[str(i), n] for i, n in enumerate(names, 1)],
        },
        "ok": True,
    }


def period_view() -> dict:
    return {
        "title": "周期刻度",
        "summary": "一圈从零数到期末再回绕",
        "lines": [
            "周期长度决定高低轮换的一圈有多长。",
            "改周期听边由策略空桩决定，题面不点名路径。",
        ],
        "table": {
            "headers": ["刻度", "对外观感"],
            "rows": [["回绕", "期末回到起点"], ["使能", "关掉则停在原地"]],
        },
        "ok": True,
    }


def run_duty() -> dict:
    ok_base, log = _run("run_duty.sh")
    j = batch_policy.judgment()
    wm = batch_policy.run_waveform_sample(batch_policy.current_case(), j["allred"])
    wave_ok = wm[0]
    rows = batch_policy.job_duty_rows()
    # 反读表格核对：每份作业是否被占空表宣称本轮过关，须与名单严格一致；
    # 名单之外的作业一律不得出现“本轮过关（在有效过关名单内）”。
    table_claims = {}
    for row in rows:
        label = row[0].split(" · 周期")[0]
        table_claims[label] = "本轮过关（在有效过关名单内）" in row[1]
    claimed = sorted(n for n, c in table_claims.items() if c)
    agree = claimed == sorted(j["accepted"])
    ok = ok_base and wave_ok and agree
    return {
        "title": "占空对照",
        "summary": (
            f"当前口径 {j['policy']} · 样本 {j['sample']} · "
            f"有效过关 {len(j['accepted'])} 份"
        ),
        "lines": [
            "、".join(f"{j_['name']} 周期 {j_['period']} 拍" for j_ in j["jobs"]),
            "有效过关名单：" + ("、".join(j["accepted"]) or "（空集）"),
            "名单之外的作业本轮不算过关",
            *_clean_lines(log, ["高电平拍数已与设定对上"])[:1],
        ],
        "table": {"headers": ["设定", "说明"], "rows": rows},
        "ok": ok,
        "policy": j["policy"],
        "policy_key": j["policy_key"],
        "sample": j["sample"],
        "allred": j["allred"],
        "accepted": j["accepted"],
        "rejected": j["rejected"],
        "wave_ok": wave_ok,
        "agree": agree,
    }


def edges_view() -> dict:
    return {
        "title": "高低边沿",
        "summary": "高脚与低脚对外可核，死区时可同低",
        "lines": [
            "上升沿会记一记戳。",
            "死区空隙里高低可以同时安静。",
        ],
        "table": {
            "headers": ["边沿", "观感"],
            "rows": [["升高", "高脚亮起"], ["降低", "高脚落下"], ["空隙", "高低都安静"]],
        },
        "ok": True,
    }


def run_dead() -> dict:
    ok, log = _run("run_dead.sh")
    return {
        "title": "死区空隙",
        "summary": "死区夹具已跑通" if ok else "死区空隙未过",
        "lines": _clean_lines(
            log,
            ["高低同低的空隙拍数已核"] if ok else ["死区空隙拍数未核过"],
        ),
        "table": {"headers": ["设定", "说明"], "rows": duty_table.dead_rows()},
        "ok": ok,
    }


def run_mid() -> dict:
    ok, log = _run("run_mid.sh")
    return {
        "title": "中途改册",
        "summary": "中途改册激励已跑通" if ok else "中途改册未过",
        "lines": _clean_lines(
            log,
            ["中途改动已按激励走完一圈"] if ok else ["中途改册激励未过"],
        ),
        "ok": ok,
    }


def neighbor_view() -> dict:
    ok_n, log = _run("run_neighbor.sh")
    probe = dual_slot.probe_parallel()
    ok = ok_n and probe["ok"]
    return {
        "title": "双路旁听",
        "summary": probe["note"] if ok else "双路旁听未过",
        "lines": [
            f"甲路私有读：{' '.join(probe['a'])}",
            f"乙路私有读：{' '.join(probe['b'])}",
            *_clean_lines(
                log,
                ["双路激励已分开核对"] if ok_n else ["双路激励未过"],
            ),
        ],
        "table": {
            "headers": ["项", "结果"],
            "rows": [["激励", "通过" if ok_n else "失败"], ["私有读", "分开" if probe["ok"] else "串了"]],
        },
        "ok": ok,
    }


def batch_view() -> dict:
    ok_base, log = _run("run_batch.sh")
    wm = batch_policy.waveform_matrix()
    j = batch_policy.judgment()
    ok = ok_base and wm["ok"]
    return {
        "title": "合装名册",
        "summary": (
            f"当前口径 {j['policy']} · 样本 {j['sample']} · "
            f"有效过关名单 {len(j['accepted'])} 份"
        ),
        "lines": [
            "有效过关名单：" + ("、".join(j["accepted"]) or "（空集）"),
            "被移出名单：" + ("、".join(j["rejected"]) or "—"),
            f"四套以上合跑形态按当前口径全部复现：{'是' if wm['ok'] else '否'}",
            *_clean_lines(log, ["合装名册基线已齐"] if ok_base else ["合装名册基线未过"])[:2],
        ],
        "table": {
            "headers": ["样本", "各份作业（周期）", "有效过关名单", "移出名单"],
            "rows": batch_policy.batch_rows(),
        },
        "ok": ok,
        "policy": j["policy"],
        "policy_key": j["policy_key"],
        "sample": j["sample"],
        "allred": j["allred"],
        "accepted": j["accepted"],
        "rejected": j["rejected"],
        "wave_ok": wm["ok"],
    }


def wave_view() -> dict:
    ok_base, log = _run("run_sim.sh")
    wm = batch_policy.waveform_matrix()
    rows = [
        [str(i), "基线 " + n, "可核" if ok_base else "待跑", ""]
        for i, (_idx, n, *_rest) in enumerate(wave_parse.scenario_rows()[:4], 1)
    ]
    rows += [
        [f"合{i}", r["sample"], "已复现" if r["ok"] else "未过",
         "有效过关：" + ("、".join(r["accepted"]) or "（空集）")]
        for i, r in enumerate(wm["rows"], 1)
    ]
    ok = ok_base and wm["ok"]
    return {
        "title": "波形巡检",
        "summary": (
            "基线波形已绿，合装四套以上形态也全部复现" if ok else "波形巡检未过"
        ),
        "lines": _clean_lines(
            log,
            ["基线高低轮换已能对上夹具"] if ok_base else ["基线波形巡检未过"],
        )
        + [
            f"合装口径：{wm['policy']}；合跑形态：{'全部复现' if wm['ok'] else '仍有形态未过'}"
        ],
        "table": {
            "headers": ["序号", "夹具", "状态", "名单读数"],
            "rows": rows,
        },
        "ok": ok,
        "policy": wm["policy"],
        "wave_ok": wm["ok"],
    }


def run_synth() -> dict:
    ok, log = _run("run_synth.sh")
    st = synth_parse.synth_status()
    clean = ok and not st["latch_hit"]
    return {
        "title": "综合晒单",
        "summary": "综合无锁存痕迹" if clean else "综合晒单未过或仍见锁存痕迹",
        "lines": st["lines"]
        or _clean_lines(
            log,
            ["综合晒单已干净"] if clean else ["综合晒单仍见异常"],
        ),
        "ok": clean,
    }


def run_suite() -> dict:
    ok_c, _log_c = _run("run_conj.sh")
    ok_h, _log_h = _run("run_hooks.sh")
    j = batch_policy.judgment()
    wm = batch_policy.waveform_matrix(j["allred"])
    mm = batch_policy.mutual_matrix()
    nm = neighbor_view()
    synth_clean = not synth_parse.synth_status()["latch_hit"]
    duty = run_duty()
    # 两处核验：合装页名单与终局亮灭同口径；占空对照不得宣称名单外作业过关。
    batch_ok = (wm["ok"] and duty["agree"]
                and duty["accepted"] == j["accepted"])
    neighbor_ok = nm["ok"]
    hard = (
        ok_c and ok_h and synth_clean and batch_ok and mm["mutual"] and mm["legal_green"]
        and neighbor_ok
    )
    # 两处核验站住即算过：连坐空名口径下名单为空是应当的结果（灯灭），
    # 不是失败；终局页亮灭与名单仍严格一致。
    ok = hard
    return {
        "title": "终局并读",
        "summary": (
            f"合取已过，名单与亮灭同口径，灯{'亮' if j['verdict'] else '灭'}"
            if hard else "终局并读未齐"
        ),
        "lines": [
            "波形与综合合取已齐" if ok_c else "波形与综合合取未齐",
            "中途与旁路钩子已核" if ok_h else "中途与旁路钩子未核",
            f"合装四套以上形态：{'全部复现' if wm['ok'] else '仍有形态未过'}；"
            f"两口径名单互斥：{'是' if mm['mutual'] else '否'}",
            f"当前口径：{j['policy']}；样本：{j['sample']}；"
            f"有效过关名单：{'、'.join(j['accepted']) or '（空集）'}",
            "合装页名单与终局亮灭一致" if batch_ok else "合装页名单与终局亮灭不一致",
            "综合晒单干净无锁存" if synth_clean else "综合晒单仍见锁存痕迹",
        ],
        "table": {
            "headers": ["项", "结果"],
            "rows": [
                ["波形与综合合取", "通过" if ok_c else "失败"],
                ["中途与旁路钩子", "通过" if ok_h else "失败"],
                ["合装形态复现", "全部复现" if wm["ok"] else "未过"],
                ["两口径名单互斥", "是" if mm["mutual"] else "否"],
                ["名单与亮灭同口径", "一致" if batch_ok else "不一致"],
                ["有效过关名单", "、".join(j["accepted"]) or "（空集）"],
                ["终局灯", "亮" if j["verdict"] else "灭"],
                ["综合晒单", "干净" if synth_clean else "仍见锁存"],
            ],
        },
        "ok": ok,
        "policy": j["policy"],
        "policy_key": j["policy_key"],
        "sample": j["sample"],
        "allred": j["allred"],
        "accepted": j["accepted"],
        "rejected": j["rejected"],
        "verdict": j["verdict"],
        "wave_ok": wm["ok"],
        "mutual": mm["mutual"],
        "agree": batch_ok,
        "synth_clean": synth_clean,
    }


def set_batch_policy(
    allred: bool | None = None,
    sample: str | None = None,
    case: dict | None = None,
) -> dict:
    """切换裁定口径 / 当前样本，返回切换后的同一判定。"""
    if allred is not None:
        batch_policy.set_allred(bool(allred))
    if case:
        batch_policy.write_case(
            str(case.get("name") or "写入样本"),
            list(case.get("jobs") or []),
        )
    if sample:
        batch_policy.set_sample(sample)
    return batch_policy.policy_view()


def policy_view() -> dict:
    return batch_policy.policy_view()


def guide_view() -> dict:
    return {
        "title": "入门导读",
        "summary": "先看脉册夹具，再跑波形与综合，最后看终局并读",
        "lines": [
            "本观测面只给可读摘要和表格，不展示原始结构包。",
            "主骨是脉宽发生：周期、占空、死区；不要做成片选移位或起止位成帧。",
            "题面只写现象与合取终点，不点名空桩目录。",
        ],
        "ok": True,
    }
