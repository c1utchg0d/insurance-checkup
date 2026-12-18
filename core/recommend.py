"""依缺口推薦商品（元大人壽優先）與產生拜訪話術。"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .charts import fmt_money

PRODUCTS_PATH = Path(__file__).resolve().parent.parent / "data" / "products.json"
PRIORITY_COMPANY = "元大人壽"

PUBLIC_SOURCES = {
    "元大人壽官網 商品專區": "https://www.yuantalife.com.tw/",
    "壽險公會 保險商品資訊": "https://www.lia-roc.org.tw/",
    "保險事業發展中心（保發中心）": "https://www.tii.org.tw/",
}


def load_products(path: Path = PRODUCTS_PATH) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def recommend(gaps: pd.DataFrame, products: list[dict]) -> dict[str, list[dict]]:
    """回傳 {區塊: [商品,...]}，同區塊內元大人壽排前面。"""
    result: dict[str, list[dict]] = {}
    for section in gaps["區塊"].unique():
        matched = [p for p in products if section in p.get("sections", [])]
        matched.sort(key=lambda p: (p.get("company") != PRIORITY_COMPANY, p["name"]))
        result[section] = matched
    return result


# ───────────────────────── 話術 ─────────────────────────
SECTION_SCRIPTS = {
    "壽險保障": "{name}，壽險是留給家人的責任額，一般建議是年收入的 5～10 倍再加上房貸等負債。"
              "您現在「{item}」是 {have}，跟您希望的 {need} 還差 {gap}。萬一真的發生，"
              "家人的生活費、房貸還能撐幾年？我們用最少的預算先把這塊補起來。",
    "保單資產": "{name}，前面都是在處理『風險』，這一塊是在幫您『存錢』。您的「{item}」目前是 {have}，"
              "離目標 {need} 還差 {gap}。退休後的現金流要靠什麼？可以先用一小筆預算建立一個穩定領回的帳戶。",
    "長期照顧": "{name}，台灣平均需要長期照顧的時間大約 7 到 8 年，請看護一個月就要 3 到 4 萬。"
              "您目前「{item}」是 {have}，跟需求 {need} 差了 {gap}。這筆錢不準備，"
              "最後就是子女要扛，或是動用退休金。",
    "疾病醫療": "{name}，現在健保病房常常排不到，自費單人房一天 3,000～6,000 元很常見。"
              "您目前「{item}」是 {have}，建議到 {need}，還差 {gap}。",
    "手術醫療": "{name}，很多手術現在都改成門診或微創、要自費耗材。"
              "您「{item}」目前是 {have}，跟建議的 {need} 差 {gap}。",
    "實支實付": "{name}，實支實付是醫療險裡最重要的一張，達文西手術、自費耗材動輒 20～30 萬。"
              "您「{item}」目前 {have}，建議至少 {need}，差了 {gap}，這是最優先要補的。",
    "意外傷害": "{name}，意外沒辦法預測，而且意外險保費便宜、CP 值很高。"
              "您「{item}」目前 {have}，建議 {need}，缺口 {gap}。",
    "重大疾病": "{name}，重大疾病（癌症、心肌梗塞、中風）一確診就一次給付，"
              "讓您可以安心休養、不用擔心收入中斷，一般建議準備 1～2 年的年收入。"
              "您「{item}」目前 {have}，建議 {need}，還差 {gap}。",
    "癌症醫療": "{name}，癌症連續多年是十大死因第一名，新式標靶、免疫療法一年可能上百萬。"
              "您「{item}」目前 {have}，建議 {need}，缺口 {gap}。",
    "失能給付": "{name}，失能是『人還在、但收入沒了』，而且每個月都還要花錢。"
              "您「{item}」目前 {have}，建議 {need}，還差 {gap}。",
}

OPENING = ("{name} 您好，今天幫您把手上 {n} 張保單整理成一張『生命保障表』。"
           "我們先看保障的全貌，有顏色的格子代表已經有保障，灰色的格子就是目前的缺口。"
           "整理完之後，我再跟您討論哪些需要優先補強。")

CLOSING = ("整體來看，最需要優先處理的是「{top}」。保險不是買越多越好，"
           "而是把錢花在最關鍵的缺口上。我先用您可以負擔的預算做一份建議書，"
           "您看完覺得合適我們再往下走，好嗎？")


def build_scripts(client_name: str, n_policies: int, gaps: pd.DataFrame) -> list[tuple[str, str]]:
    """回傳 [(標題, 話術)]。"""
    name = client_name or "您"
    out = [("開場", OPENING.format(name=name, n=n_policies))]
    # 每個區塊取達成率最低（同分取缺口比例最大）的項目當代表
    for section, grp in gaps.groupby("區塊", sort=False):
        row = grp.sort_values(["達成率", "缺口"], ascending=[True, False]).iloc[0]
        tmpl = SECTION_SCRIPTS.get(section)
        if not tmpl:
            continue
        unit = row["單位"].replace("元", "")
        out.append((f"{section}（{row['項目']}）", tmpl.format(
            name=name, item=row["項目"],
            have=fmt_money(row["已保額度"]) + ("元" if row["已保額度"] < 10_000 else "") + unit,
            need=fmt_money(row["需求額度"]) + ("元" if row["需求額度"] < 10_000 else "") + unit,
            gap=fmt_money(row["缺口"]) + ("元" if row["缺口"] < 10_000 else "") + unit,
        )))
    if not gaps.empty:
        top = gaps.sort_values("達成率", na_position="first")["區塊"].drop_duplicates().head(2)
        out.append(("收尾", CLOSING.format(top="、".join(top))))
    return out
