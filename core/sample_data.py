"""範例資料（虛構），用來展示網站效果。保障金額參考範例生命保障表圖片。"""
from __future__ import annotations

import pandas as pd

from .parsers import POLICY_COLS


def sample_policies() -> pd.DataFrame:
    rows = [
        ["範例人壽", "範例終身壽險", "壽險保障", "主約", 2_000_000, "元", 58_000, "20年", "2012/03/01", "終身", "台幣"],
        ["範例人壽", "範例定期壽險附約", "壽險保障", "附約", 7_091_131, "元", 12_600, "1年", "2012/03/01", "至65歲", "台幣"],
        ["範例人壽", "範例住院醫療附約", "住院醫療", "附約", 3, "計劃", 9_800, "1年", "2012/03/01", "1年期", "台幣"],
        ["範例人壽", "範例實支實付醫療附約", "實支實付", "附約", 2, "單位", 7_200, "1年", "2015/06/01", "1年期", "台幣"],
        ["範例產險", "範例傷害保險", "意外傷害", "主約", 3_000_000, "元", 4_500, "1年", "2020/01/01", "1年期", "台幣"],
        ["範例人壽", "範例癌症健康保險", "癌症醫療", "主約", 2, "單位", 15_000, "20年", "2016/09/01", "終身", "台幣"],
        ["範例人壽", "範例重大疾病終身保險", "重大疾病", "主約", 800_000, "元", 32_000, "20年", "2018/02/01", "終身", "台幣"],
        ["範例人壽", "範例美元利率變動型還本終身保險", "保單資產", "主約", 3_000, "美元", 100_000, "6年", "2022/05/01", "終身", "美元"],
    ]
    cols = ["保險公司", "商品名稱", "險種分類", "主/附約", "保額", "保額單位", "年繳保費",
            "繳費年期", "生效日", "保障期間", "幣別"]
    df = pd.DataFrame(rows, columns=cols).drop(columns=["保障期間"])
    df["狀態"] = "有效"
    df["計入保障"] = True
    return df.reindex(columns=POLICY_COLS).fillna("")


def sample_coverage() -> dict[str, float]:
    return {
        "death_general": 9_091_131, "death_accident": 9_091_131, "death_cancer": 11_091_131,
        "maturity": 100_000,
        "hosp_daily": 6_000, "icu_daily": 600, "pre_post_outpatient": 250,
        "surgery_outpatient": 1_000,
        "reim_misc": 200_000,
        "acc_hosp_daily": 6_000, "acc_medical": 50_000, "acc_disability": 3_000_000,
        "acc_fracture": 1_000_000,
        "ci_severe": 800_000, "ci_mild": 130_000,
        "cancer_first": 800_000, "cancer_mild": 130_000, "cancer_outpatient": 6_000,
        "cancer_hosp": 12_000, "cancer_radio": 4_000,
    }


def sample_illustrations(start_age: int = 30) -> dict[str, pd.DataFrame]:
    # 1) 20 年繳終身壽險
    rows = []
    prem, pay_years, face = 58_000, 20, 2_000_000
    sv = 0.0
    for y in range(1, 72):
        age = start_age + y - 1
        cum = prem * min(y, pay_years)
        if y <= pay_years:
            sv = sv * 1.022 + prem * (0.55 if y <= 3 else 0.93)
        else:
            sv *= 1.022
        death = max(face, sv * 1.05)
        rows.append([y, age, cum, round(death), round(sv)])
    life = pd.DataFrame(rows, columns=["保單年度", "年齡", "累計保費", "身故保障", "解約金"])

    # 2) 6 年繳還本型：第 7 年起每年領 10 萬
    rows = []
    prem2, sv, cum_surv = 1_000_000, 0.0, 0.0
    for y in range(1, 71):
        age = start_age + y - 1
        cum = prem2 * min(y, 6)
        sv = sv * 1.025 + (prem2 * 0.9 if y <= 6 else 0)
        if y > 6:
            sv -= 100_000
            cum_surv += 100_000
        rows.append([y, age, cum, round(max(sv, 0) * 1.1 + 300_000), round(max(sv, 0)), cum_surv])
    endow = pd.DataFrame(rows, columns=["保單年度", "年齡", "累計保費", "身故保障", "解約金", "累計生存金"])
    return {"範例終身壽險（20年繳）": life, "範例還本終身保險（6年繳）": endow}
