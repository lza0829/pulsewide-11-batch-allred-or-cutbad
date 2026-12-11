from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "data" / "fixtures"

# 旁路名单原貌：双线程并行读取必须逐字读到这两行，不得被邻路串改。
EXPECTED = {
    "slot_a_line": ["A_HIGH", "A_LOW"],
    "slot_b_line": ["B_HIGH", "B_LOW"],
}


def _read_marks(name: str) -> list[str]:
    p = FIX / name / "marks.txt"
    return [ln.strip() for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]


def probe_parallel() -> dict:
    """甲乙两路各在自己的线程里私有读取旁路名单。

    单份合法作业在邻路只跑自己的会话不得被牵连：两路读到的名单必须各自
    维持原貌（A_HIGH/A_LOW 与 B_HIGH/B_LOW），且彼此不同。
    """
    with ThreadPoolExecutor(max_workers=2) as pool:
        fa = pool.submit(_read_marks, "slot_a_line")
        fb = pool.submit(_read_marks, "slot_b_line")
        a, b = fa.result(), fb.result()
    intact = a == EXPECTED["slot_a_line"] and b == EXPECTED["slot_b_line"]
    ok = bool(a) and bool(b) and a != b and intact
    if ok:
        note = "甲乙两路私有标记分开，名单维持原貌"
    elif a == b:
        note = "旁路名单未分开或双线程读串了"
    else:
        note = "旁路名单被改动，未维持原貌"
    return {"ok": ok, "a": a, "b": b, "intact": intact, "note": note}
