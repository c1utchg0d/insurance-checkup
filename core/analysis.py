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


# ───────────────────────── 保單 → 保障額度（推估） ─────────────────────────
USD_RATE = 31.0  # 美元保單換算台幣用的概略匯率


def _unit_multiplier(unit: str) -> float | None:
    """保額單位換算成元；『計劃』『單位』無法換算回傳 None。"""
    unit = str(unit or "").strip()
    if unit in ("", "元", "台幣", "新台幣"):
        return 1.0
    if unit in ("萬", "萬元"):
        return 10_000.0
    if unit in ("美元", "USD"):
        return USD_RATE
    return None


def _dedupe_for_coverage(df: pd.DataFrame) -> pd.DataFrame:
    """同一張保單同一個險種只算一次（要保人、被保險人兩段重複列出時）。"""
    key_cols = [c for c in ("保單號碼", "通報險種", "保額", "生效日") if c in df.columns]
    if not key_cols:
        return df
    keyed = df.assign(_k=df[key_cols].apply(lambda r: "|".join(str(x) for x in r), axis=1))
    # 沒有保單號碼時用商品名稱補
    if "保單號碼" in df.columns and "商品名稱" in df.columns:
        no_code = df["保單號碼"].fillna("").astype(str) == ""
        keyed.loc[no_code, "_k"] = keyed.loc[no_code, "_k"] + "|" + df.loc[no_code, "商品名稱"].map(str)
    return keyed.drop_duplicates("_k").drop(columns="_k")


def _included(policies: pd.DataFrame) -> pd.DataFrame:
    if "計入保障" not in policies.columns:
        return policies
    flag = policies["計入保障"].map(lambda v: v is True or str(v).strip().lower() in ("true", "1", "是", "y"))
    return policies[flag]


def estimate_coverage(policies: pd.DataFrame) -> dict[str, float]:
    """依『險種分類 + 險種名稱 + 保額』推估生命保障表各項目，業務員再到 ③ 修正。

    只計入勾選「計入保障」的保單（預設：有效、且不是只當要保人的保單）。
    規則（概略，實際以條款為準）：
      人壽    → 一般身故、一般意外身故；人壽-失能扶助 → 失能扶助金
      健康    → 防癌→首次罹癌；重大疾病/傷病→重大疾病/重大傷病；長照；手術；
                日額或實支擇一：≦2 萬視為住院日額，否則醫療雜費限額
      傷害    → 日額→意外住院日額；實支/醫療→意外醫療；骨折；燒燙傷；
                大眾運輸/航空/特定意外→大眾運輸意外身故；失能→意外失能；
                一般/一年期→一般意外身故＋意外失能；旅行平安與一氧化碳、海外加額不計
    保額單位為「計劃 / 單位」者無法換算，略過。
    """
    out: dict[str, float] = {}

    def add(key, v):
        out[key] = out.get(key, 0.0) + v

    if policies is None or policies.empty:
        return out
    rows = _dedupe_for_coverage(_included(policies))
    for _, r in rows.iterrows():
        amt = to_number(r.get("保額"))
        if not amt or amt <= 0:
            continue
        unit = r.get("保額單位")
        if str(r.get("幣別") or "") == "美元" and not unit:
            unit = "美元"
        mult = _unit_multiplier(unit)
        if mult is None:
            continue
        amt *= mult
        ptype = str(r.get("通報險種") or "").replace(" ", "")
        detail = str(r.get("險種名稱") or "")
        name = str(r.get("商品名稱") or "")
        text = ptype + detail + name
        cat = str(r.get("險種分類") or "")

        if ptype.startswith("人壽") or (not ptype and cat == "壽險保障"):
            if "失能" in ptype or "失能扶助" in text:
                if amt >= 1_000:
                    add("dis_monthly" if amt < 100_000 else "dis_lump", amt)
            elif amt >= 10_000:
                add("death_general", amt)
                add("death_accident", amt)
        elif ptype.startswith("年金") or (not ptype and cat == "保單資產"):
            continue
        elif ptype.startswith("傷害") or (not ptype and cat == "意外傷害"):
            if "旅行" in text or "旅平" in text or "一氧化碳" in text or "海外" in text:
                continue
            if "日額" in text:
                add("acc_hosp_daily", amt)
            elif "骨折" in text:
                add("acc_fracture", amt)
            elif "燒燙" in text:
                add("acc_burn", amt)
            elif "實支" in text or "醫療" in text:
                add("acc_medical", amt)
            elif any(k in text for k in ("大眾運輸", "航空", "特定意外", "交通")):
                add("death_transport", amt)
            elif "失能" in text:
                add("acc_disability", amt)
            else:
                add("death_accident", amt)
                add("acc_disability", amt)
        else:  # 健康險或沒有制式分類的
            if "旅行" in text or "海外突發" in text:
                continue
            if "防癌" in text or "癌症" in text or cat == "癌症醫療":
                if amt >= 10_000:
                    add("cancer_first", amt)
            elif "重大傷病" in text or "傷病" in text:
                add("ci_nhi", amt)
            elif "重大疾病" in text or "重疾" in text or cat == "重大疾病":
                add("ci_severe", amt)
            elif "長期照顧" in text or "長照" in text or cat == "長期照顧":
                add("ltc_annual", amt * 12) if amt < 100_000 else add("ltc_lump", amt)
            elif "失能" in text or cat == "失能給付":
                if amt >= 1_000:
                    add("dis_monthly" if amt < 100_000 else "dis_lump", amt)
            elif "手術" in ptype:
                add("surgery_inpatient", amt)
            elif "實支" in text or "醫療費用" in text or "擇一" in text or cat in ("住院醫療", "實支實付"):
                if 300 <= amt <= 20_000:
                    add("hosp_daily", amt)
                elif amt > 20_000:
                    add("reim_misc", amt)
            elif "日額" in text or "住院" in text:
                if 300 <= amt <= 20_000:
                    add("hosp_daily", amt)
    return out
