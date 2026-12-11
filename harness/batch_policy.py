"""合装裁定口径：一处判定，三页共用。

一次合装最多塞入三份脉宽作业同跑。单份作业自身是否合格只看它自己的周期刻度
是否落在合法窗口 [PWM_PERIOD_MIN, PWM_PERIOD_MAX] 内，这条原有规矩不随合装
口径改变。

两种裁定口径只改变“有效过关名单”怎么由各份自身结论汇成：

  allred  连坐空名（整表抽空）：只要有一份越窗，名单必须为空集，
          哪怕另外两份各自单跑都能亮绿，也不得留名。
  cutbad  只划坏名（剔窗外留好）：只把越窗那份移出名单，其余自身合格的
          作业名称照常保留。

口径与当前样本都落盘，冷启动后仍认同一套；切换后三页判定同刻换面。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "data" / "fixtures" / "batch_cases.txt"
RUNS = ROOT / "data" / "runs"
STATE = RUNS / "batch_policy.json"
POLICY_DIR = ROOT / "policies"
ACTIVE_FILE = POLICY_DIR / "active_batch_policy"
ALLRED_MARK = POLICY_DIR / "batch_allred" / "selected"
CUTBAD_MARK = POLICY_DIR / "batch_cutbad" / "selected"

# 合法窗口与 rtl/pwm_params.vh 保持一致
PERIOD_MIN = 2
PERIOD_MAX = 64

POLICY_ENV = "PWM_BATCH_ALLRED"

_TRUTHY = ("1", "true", "on", "yes", "allred", "batch_allred", "连坐", "连坐空名", "整表抽空")
_FALSY = ("0", "false", "off", "no", "cutbad", "batch_cutbad", "只划坏名", "剔窗外留好")

POLICY_LABEL = {True: "连坐空名", False: "只划坏名"}
POLICY_KEY = {True: "allred", False: "cutbad"}


# ---------------------------------------------------------------- 口径读写
def _stored() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_state(patch: dict) -> None:
    st = _stored()
    st.update(patch)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")


def _parse_switch(text: str) -> bool | None:
    token = (text or "").strip().lower()
    if token in _TRUTHY:
        return True
    if token in _FALSY:
        return False
    return None


def _dir_mtime(dir_path: Path) -> float:
    newest = 0.0
    if not dir_path.is_dir():
        return newest
    for p in dir_path.iterdir():
        if not p.is_file() or p.name == ".gitkeep":
            continue
        if p.name == "axes.txt":
            try:
                text = p.read_text(encoding="utf-8")
            except OSError:
                continue
            if "策略空桩" in text and _parse_switch(text) is None:
                continue
        newest = max(newest, p.stat().st_mtime)
    return newest


def _marker_choice() -> bool | None:
    allred_t = _dir_mtime(POLICY_DIR / "batch_allred")
    cutbad_t = _dir_mtime(POLICY_DIR / "batch_cutbad")
    if not allred_t and not cutbad_t:
        return None
    if abs(allred_t - cutbad_t) < 1e-6:
        return None
    return allred_t > cutbad_t


def allred_mode() -> bool:
    """True=连坐空名，False=只划坏名。

    来源优先级：策略目录选取痕迹 → 现场显式切换 → 环境变量 → 落盘活动口径
    → 落盘普通口径 → 出厂默认（连坐空名）。冷启动时这些来源仍在，故口径不变。
    """
    marker = _marker_choice()
    if marker is not None:
        return marker
    st = _stored()
    if st.get("allred_explicit"):
        return bool(st["allred"])
    env = os.environ.get(POLICY_ENV)
    if env is not None and _parse_switch(env) is not None:
        return _parse_switch(env)  # type: ignore[return-value]
    if ACTIVE_FILE.exists():
        active = _parse_switch(ACTIVE_FILE.read_text(encoding="utf-8"))
        if active is not None:
            return active
    if "allred" in st:
        return bool(st["allred"])
    return True


def set_allred(value: bool) -> None:
    _write_state({"allred": bool(value), "allred_explicit": True})
    POLICY_DIR.mkdir(parents=True, exist_ok=True)
    ACTIVE_FILE.write_text(
        "batch_allred\n" if value else "batch_cutbad\n", encoding="utf-8"
    )
    ALLRED_MARK.parent.mkdir(parents=True, exist_ok=True)
    CUTBAD_MARK.parent.mkdir(parents=True, exist_ok=True)
    if value:
        ALLRED_MARK.write_text("连坐空名\n", encoding="utf-8")
        CUTBAD_MARK.unlink(missing_ok=True)
    else:
        CUTBAD_MARK.write_text("只划坏名\n", encoding="utf-8")
        ALLRED_MARK.unlink(missing_ok=True)


def policy_name(allred: bool | None = None) -> str:
    if allred is None:
        allred = allred_mode()
    return POLICY_LABEL[allred]


def policy_key(allred: bool | None = None) -> str:
    if allred is None:
        allred = allred_mode()
    return POLICY_KEY[allred]


# ---------------------------------------------------------------- 样本与判定
def cases() -> list[dict]:
    """夹具：两好一窗外、一好两窗外、窗外排头/居中、纯单份对照。"""
    rows: list[dict] = []
    for line in CASES.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        name = parts[0]
        jobs = []
        for token in parts[1:]:
            if ":" not in token:
                continue
            job_name, period = token.split(":", 1)
            jobs.append({"name": job_name, "period": int(period)})
        if jobs:
            rows.append({"name": name, "jobs": jobs[:3]})
    return rows


DEFAULT_CASE = {"name": "两好一窗外", "jobs": [
    {"name": "甲", "period": 16},
    {"name": "乙", "period": 20},
    {"name": "丙", "period": 200},
]}


def _stored_case() -> dict | None:
    st = _stored()
    c = st.get("case")
    if isinstance(c, dict) and isinstance(c.get("jobs"), list) and c["jobs"]:
        jobs = []
        for j in c["jobs"][:3]:
            jobs.append({"name": str(j.get("name") or "?"),
                         "period": max(0, min(255, int(j.get("period", 0))))})
        return {"name": str(c.get("name") or "写入样本"), "jobs": jobs}
    return None


def current_case() -> dict:
    return _stored_case() or dict(DEFAULT_CASE)


def case_named(name: str | None) -> dict:
    if name:
        for c in cases():
            if c["name"] == name:
                return {k: (v if k != "jobs" else [dict(j) for j in v]) for k, v in c.items()}
    return current_case()


def set_sample(name: str) -> dict:
    c = case_named(name)
    _write_state({"case": c})
    return c


def write_case(name: str, jobs: list[dict]) -> dict:
    c = {
        "name": name or "写入样本",
        "jobs": [
            {"name": str(j.get("name") or f"作业{i + 1}"),
             "period": max(0, min(255, int(j.get("period", 0))))}
            for i, j in enumerate(jobs[:3])
        ],
    }
    _write_state({"case": c})
    return c


def in_window(period: int) -> bool:
    return PERIOD_MIN <= period <= PERIOD_MAX


def _job_rows(case: dict) -> list[dict]:
    return [
        {
            "name": j["name"],
            "period": j["period"],
            "in_window": in_window(j["period"]),
            "self_ok": in_window(j["period"]),
        }
        for j in case["jobs"]
    ]


def judgment(case: dict | None = None, allred: bool | None = None) -> dict:
    """按当前口径把各份自身结论汇成有效过关名单。"""
    if case is None:
        case = current_case()
    if allred is None:
        allred = allred_mode()
    jobs = _job_rows(case)
    names = [j["name"] for j in jobs]
    win = [j["in_window"] for j in jobs]
    any_bad = not all(win)

    if allred:
        accepted = [] if any_bad else list(names)
        rejected = list(names) if any_bad else []
    else:
        accepted = [n for n, ok in zip(names, win) if ok]
        rejected = [n for n, ok in zip(names, win) if not ok]

    return {
        "sample": case["name"],
        "allred": allred,
        "policy": policy_name(allred),
        "policy_key": policy_key(allred),
        "jobs": jobs,
        "names": names,
        "accepted": accepted,
        "rejected": rejected,
        "any_bad": any_bad,
        "allred_hit": bool(allred and any_bad),
        "verdict": bool(accepted),
    }


def mask_of(case: dict, wanted: list[str]) -> int:
    """把名单翻译成按槽位的 3 位掩码（未用槽位为 0）。"""
    mask = 0
    for i, j in enumerate(case["jobs"]):
        if j["name"] in wanted:
            mask |= 1 << i
    return mask


# ---------------------------------------------------------------- 波形核验
_RESULT_RE = re.compile(
    r"BATCH_RESULT accepted=(?P<acc>[01]+) rejected=(?P<rej>[01]+) "
    r"count=(?P<cnt>\d+) first=(?P<first>\d+) allred=(?P<allred>[01])"
)


def _tb_env(allred: bool) -> dict:
    env = dict(os.environ)
    env[POLICY_ENV] = "1" if allred else "0"
    return env


def run_waveform_sample(case: dict, allred: bool | None = None) -> tuple[bool, str, dict]:
    """真实编译仿真一份合装样本，并与 Python 预言机逐位对拍。"""
    if allred is None:
        allred = allred_mode()
    jd = judgment(case, allred)
    expect_mask = mask_of(case, jd["accepted"])
    expect_rej = mask_of(case, jd["rejected"])
    used = (1 << len(case["jobs"])) - 1
    periods = [j["period"] for j in case["jobs"]] + [0, 0, 0]
    ids = [i + 1 for i in range(len(case["jobs"]))] + [0, 0, 0]
    try:
        proc = subprocess.run(
            [
                "sh",
                str(ROOT / "scripts" / "run_batch_case.sh"),
                str(periods[0]), str(periods[1]), str(periods[2]),
                str(used),
                str(ids[0]), str(ids[1]), str(ids[2]),
                str(expect_mask), str(expect_rej),
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            env=_tb_env(allred),
            timeout=180,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"合装波形未能执行：{exc}", {}
    text = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
    m = None
    for ln in text.splitlines():
        hit = _RESULT_RE.search(ln)
        if hit:
            m = hit
    detail = m.group(0) if m else ""
    measured = {}
    if m:
        measured = {
            "accepted_mask": int(m.group("acc"), 2),
            "rejected_mask": int(m.group("rej"), 2),
            "accepted_count": int(m.group("cnt")),
            "first_id": int(m.group("first")),
            "allred": m.group("allred") == "1",
        }
    ok = (
        proc.returncode == 0
        and "TB_PASS" in text
        and measured.get("accepted_mask") == expect_mask
        and measured.get("rejected_mask") == expect_rej
        and measured.get("accepted_count") == len(jd["accepted"])
    )
    return ok, detail, measured


def waveform_matrix(allred: bool | None = None) -> dict:
    if allred is None:
        allred = allred_mode()
    rows = []
    ok_all = True
    for c in cases():
        ok, detail, measured = run_waveform_sample(c, allred)
        jd = judgment(c, allred)
        rows.append(
            {
                "sample": c["name"],
                "ok": ok,
                "detail": detail,
                "accepted": jd["accepted"],
                "rejected": jd["rejected"],
                "measured": measured,
            }
        )
        ok_all = ok_all and ok
    return {"ok": ok_all, "rows": rows, "allred": allred, "policy": policy_name(allred)}


def _multi_bad_cases() -> list[dict]:
    return [c for c in cases() if len(c["jobs"]) > 1 and not all(in_window(j["period"]) for j in c["jobs"])]


def _good_set(case: dict) -> set[str]:
    """本样本里自身合格的作业名：两种口径下“可能有资格留名”的全集。

    越窗那份自身就不合格，任何口径都不会让它留名，故不在这份全集内。
    """
    return {j["name"] for j in case["jobs"] if in_window(j["period"])}


def _is_opposite(case: dict, a: set[str], b: set[str]) -> bool:
    """两份名单是否“整表互换”。

    对掺入窗外作业的样本：连坐空名给出空集，只划坏名给出全部自身合格作业；
    两份名单不相交、并集恰是自身合格全集、且彼此不同，即视为整表互换。
    """
    good = _good_set(case)
    return a.isdisjoint(b) and (a | b) == good and a != b


def mutual_matrix() -> dict:
    """两种口径下同一份样本的名单必须完全相反（整表互换），且各自可复现。"""
    rows = []
    mutual = True
    for c in _multi_bad_cases():
        a = judgment(c, True)
        b = judgment(c, False)
        opposite = _is_opposite(c, set(a["accepted"]), set(b["accepted"]))
        mutual = mutual and opposite
        rows.append(
            {
                "sample": c["name"],
                "allred": a["accepted"],
                "cutbad": b["accepted"],
                "opposite": opposite,
            }
        )
    legal = [c for c in cases() if all(in_window(j["period"]) for j in c["jobs"])]
    legal_green = all(
        judgment(c, True)["accepted"] == judgment(c, False)["accepted"] == [j["name"] for j in c["jobs"]]
        for c in legal
    )
    return {"rows": rows, "mutual": mutual, "legal_green": legal_green}


def flip_check() -> dict:
    """在四套以上合跑形态全部核验后切到对面，名单必须整表互换。

    对“两好一窗外 / 一好两窗外 / 窗外排头 / 窗外居中”这些多作业样本，
    切换口径后每份样本的名单必须与切换前完全相反（空集 ↔ 全部自身合格作业）。
    """
    original = allred_mode()
    before = waveform_matrix(original)
    try:
        set_allred(not original)
        after = waveform_matrix(not original)
    finally:
        set_allred(original)
    before_by = {r["sample"]: set(r["accepted"]) for r in before["rows"]}
    after_by = {r["sample"]: set(r["accepted"]) for r in after["rows"]}
    rows = []
    swapped = True
    for c in _multi_bad_cases():
        n = c["name"]
        b, a = before_by[n], after_by[n]
        opposite = _is_opposite(c, b, a)
        swapped = swapped and opposite
        rows.append(
            {
                "sample": n,
                "before": sorted(b),
                "after": sorted(a),
                "opposite": opposite,
            }
        )
    return {
        "before_policy": policy_name(original),
        "after_policy": policy_name(not original),
        "rows": rows,
        "swapped": swapped,
        "before_ok": before["ok"],
        "after_ok": after["ok"],
    }


# ---------------------------------------------------------------- 页面装配
def batch_rows(allred: bool | None = None) -> list[list[str]]:
    if allred is None:
        allred = allred_mode()
    rows = []
    for c in cases():
        jd = judgment(c, allred)
        rows.append(
            [
                c["name"],
                " / ".join(f"{j['name']}@{j['period']}" for j in c["jobs"]),
                "、".join(jd["accepted"]) or "（空集）",
                "、".join(jd["rejected"]) or "—",
            ]
        )
    return rows


def job_duty_rows(case: dict | None = None, allred: bool | None = None) -> list[list[str]]:
    """占空对照上的逐份作业行：名单之外的一律不得宣称本轮过关。"""
    if case is None:
        case = current_case()
    if allred is None:
        allred = allred_mode()
    jd = judgment(case, allred)
    accepted = set(jd["accepted"])
    rows = []
    for j in jd["jobs"]:
        setting = f"{j['name']} · 周期 {j['period']} 拍"
        if j["name"] in accepted:
            note = "本轮过关（在有效过关名单内）"
        elif j["in_window"]:
            note = "自身合格，但被连坐整表抽空，本轮不算过关"
        else:
            note = "周期越窗，本轮不算过关"
        rows.append([setting, note])
    return rows


def policy_view() -> dict:
    j = judgment()
    mm = mutual_matrix()
    return {
        "title": "合装裁定",
        "summary": f"当前口径 {j['policy']} · 样本 {j['sample']} · 有效过关名单 {len(j['accepted'])} 份",
        "lines": [
            f"有效过关名单：{'、'.join(j['accepted']) or '（空集）'}；被移出：{'、'.join(j['rejected']) or '—'}",
            "单份作业自身合格与否只看自己的周期是否落在合法窗口，原有规矩不改。",
            "连坐空名：一份越窗则整表抽空；只划坏名：仅剔除越窗那份。",
        ],
        "table": {
            "headers": ["样本", "各份作业（周期）", "有效过关名单", "移出名单"],
            "rows": batch_rows(),
        },
        "ok": True,
        "allred": j["allred"],
        "policy": j["policy"],
        "policy_key": j["policy_key"],
        "sample": j["sample"],
        "accepted": j["accepted"],
        "rejected": j["rejected"],
        "mutual": mm["mutual"],
        "legal_green": mm["legal_green"],
    }
