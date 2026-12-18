"""缺口計算。"""
from __future__ import annotations

import pandas as pd

from .categories import COVERAGE_ITEMS, NINE_GRID
from .parsers import to_number


def coverage_frame(coverage: dict[str, float], needs: dict[str, float]) -> pd.DataFrame:
    rows = []
    for it in COVERAGE_ITEMS:
        have = to_number(coverage.get(it["key"])) or 0.0
        need_raw = needs.get(it["key"], it["need"])
        need = to_number(need_raw) or 0.0
        gap = max(need - have, 0)
        rows.append({
            "key": it["key"], "區塊": it["section"], "項目": it["label"], "單位": it["unit"],
            "已保額度": have, "需求額度": need, "缺口": gap,
            "達成率": (min(have / need, 1.0) if need > 0 else None),
        })
    return pd.DataFrame(rows)


def gap_summary(df: pd.DataFrame) -> pd.DataFrame:
    """只留有需求且有缺口的項目。"""
    return df[(df["需求額度"] > 0) & (df["缺口"] > 0)].reset_index(drop=True)


def nine_grid_status(coverage: dict[str, float]) -> list[dict]:
    out = []
    for name, key, color, indicator in NINE_GRID:
        have = to_number(coverage.get(key)) or 0.0
        out.append(dict(name=name, key=key, color=color, indicator=indicator,
                        have=have, covered=have > 0))
    return out
