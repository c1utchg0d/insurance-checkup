"""通用保單清單解析：不靠固定表頭，用保險制式用語判斷每一格是什麼。

適用於壽險公會「保險業通報作業資訊系統資料查詢結果表」、保險存摺、各公司保單明細等
「一列一張保單（或一個險種）」的表格，不論是 PDF 文字或照片 OCR。

做法：
1. 把文件拆成一個個文字框（PDF 文字或 OCR 結果，都帶 x/y 座標）。
2. 依內容判斷每個文字框的類型：公司、主/附約、險種分類、金額、日期、年期、繳別、有效/失效、
   保單號碼……（保險文件用語很制式，大部分格子光看內容就知道是什麼）。
3. 「金額 / 日期 / 年期 / 繳別 / 有效失效」聚在同一水平線上的，就是一筆保單的錨點。
4. 其他文字框（商品名稱折行、保單號碼、險種名稱）依 y 座標歸到最近的那一筆。
5. 商品名稱與險種名稱依欄位 x 位置區分；被保險人姓名等個資欄位直接忽略。
"""
from __future__ import annotations

import re
from statistics import median

import pandas as pd

# ───────────────────────── 文字框類型判斷 ─────────────────────────
COMPANY_SUFFIX = ("人壽", "產物", "產險", "保險公司", "人壽保險")
KNOWN_COMPANIES = [
    "元大", "國泰", "富邦", "南山", "新光", "台灣", "中國", "全球", "三商美邦", "遠雄", "凱基",
    "安聯", "保誠", "宏泰", "臺銀", "台銀", "第一金", "合作金庫", "合庫", "法國巴黎", "安達",
    "友邦", "康健", "玉山", "國際康健", "和泰", "新安東京", "旺旺友聯", "兆豐", "明台",
    "泰安", "第一", "華南", "臺灣", "台壽", "保德信", "中華郵政", "郵局",
]
STATUS_WORDS = ("有效", "失效", "停效", "終止", "滿期", "繳清", "展期", "解約")
PAYMODE_RE = re.compile(r"^(年繳|半年繳|季繳|月繳|躉繳|彈性繳|一次繳|[蠆薑]繳|躉)$")
MAINRIDER_RE = re.compile(r"^(主約|附約|主|附)$")
MEDIA_RE = re.compile(r"^(電子|紙本)(保單)?$")
DATE_RE = re.compile(r"^(?:\d{4}|\d{2,3})\s*[/.\-年]\s*\d{1,2}\s*[/.\-月]\s*\d{1,2}日?$")
TERM_RE = re.compile(r"^(\d{1,3})\s*年(期)?$|^(至|到)?\d{2,3}歲$|^終身$")
AMOUNT_RE = re.compile(r"^(?:NT\$|US\$|\$)?\s*\d{1,3}(?:,\d{3})+(?:\.\d+)?$|^\d{2,9}(?:\.\d+)?$")
# 公會險種分類：人壽-一般、傷害-一年期、健康-日額或實支實付擇一……
PTYPE_RE = re.compile(r"^(人壽|傷害|健康|年金|投資|團體)\s*[-－—_～~·．。，,、.]\s*\S+")
CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9\-_./]{5,}$")
NOISE_WATERMARK = "中華民國人壽保險商業同業公會產物保險"
SECTION_INSURED = re.compile(r"被保險人之?保險資料|被保險人資料|被保險人保單")
SECTION_HOLDER = re.compile(r"要保人之?保險資料|要保人資料|要保人保單")


HEADER_WORDS = ["公司名稱", "商品名稱", "保單號碼", "主/附約", "主附約", "險種分類", "險種名稱",
                "電子/紙本", "保險金額", "契約生效日", "保費繳費年期", "繳費年期", "保費繳別",
                "有/失效", "被保險人", "要保人", "(NT$)", "（NT$）"]


def strip_headers(t: str) -> str:
    for w in HEADER_WORDS:
        t = t.replace(w, "")
    return t


def classify(text: str) -> str:
    t = text.strip().replace(" ", "")
    if not t:
        return "skip"
    if SECTION_INSURED.search(t) or SECTION_HOLDER.search(t):
        pass
    elif not strip_headers(t).strip("/()（）"):
        return "skip"  # 純表頭
    if re.match(r"^第\d+頁", t) or "列印日期" in t or t.startswith("備註"):
        return "skip"
    if SECTION_INSURED.search(t):
        return "sec_insured"
    if SECTION_HOLDER.search(t):
        return "sec_holder"
    if t in STATUS_WORDS or (len(t) <= 3 and any(w in t for w in STATUS_WORDS)):
        return "status"
    if PAYMODE_RE.match(t):
        return "paymode"
    if MAINRIDER_RE.match(t):
        return "mainrider"
    if MEDIA_RE.match(t):
        return "media"
    if len(t) <= 3 and any(t in w for w in HEADER_WORDS):
        return "skip"  # 被拆開的表頭碎片，例如「主/附」「約」
    if DATE_RE.match(t):
        return "date"
    if TERM_RE.match(t):
        return "term"
    if PTYPE_RE.match(t):
        return "ptype"
    if AMOUNT_RE.match(t):
        return "amount"
    if CODE_RE.match(t) and re.search(r"\d", t):
        return "code"
    if len(t) <= 8 and (t.endswith(COMPANY_SUFFIX) or t in KNOWN_COMPANIES) and \
            not any(k in t for k in ("保險金", "保單")):
        return "company"
    # 浮水印碎片、純英文說明
    if len(t) <= 10 and t in NOISE_WATERMARK:
        return "skip"
    if re.fullmatch(r"[A-Za-z®©\s.,]+", t):
        return "skip"
    if re.search(r"[\u4e00-\u9fff]", t):
        return "text"
    return "other"


# ───────────────────────── 主程式 ─────────────────────────
ANCHOR_TYPES = {"amount", "date", "term", "paymode", "status"}


def _rows_by_y(tokens: list[dict]) -> list[list[dict]]:
    rows: list[list[dict]] = []
    for t in sorted(tokens, key=lambda t: t["y"]):
        if rows:
            last = rows[-1]
            ref = sum(c["y"] for c in last) / len(last)
            tol = max(max(c["h"] for c in last), t["h"]) * 0.7
            if abs(t["y"] - ref) <= tol:
                last.append(t)
                continue
        rows.append([t])
    return rows


def parse_records(tokens: list[dict]) -> pd.DataFrame:
    """tokens: [{text, x, y, h}]，y 需跨頁遞增。回傳保單 DataFrame（可能為空）。"""
    for t in tokens:
        t["kind"] = classify(t["text"])
    toks = [t for t in tokens if t["kind"] != "skip"]

    # 1) 錨點列：同一水平線上至少 2 種「金額/日期/年期/繳別/狀態」
    anchors = []
    for row in _rows_by_y([t for t in toks if t["kind"] in ANCHOR_TYPES]):
        kinds = {t["kind"] for t in row}
        if len(kinds) >= 2 and ("amount" in kinds or "date" in kinds):
            anchors.append({"y": median(t["y"] for t in row), "cells": row})
    if len(anchors) < 1:
        return pd.DataFrame()

    # 2) 區段（要保人 / 被保險人）
    sections = sorted(((t["y"], "被保險人" if t["kind"] == "sec_insured" else "要保人")
                       for t in toks if t["kind"] in ("sec_insured", "sec_holder")))

    def role_at(y):
        role = ""
        for sy, r in sections:
            if sy <= y:
                role = r
        return role

    # 3) 其他文字框歸到最近的錨點（但不能跨過區段標題）
    anchor_ys = [a["y"] for a in anchors]
    gaps = [b - a for a, b in zip(anchor_ys, anchor_ys[1:]) if b > a]
    max_dist = (median(gaps) if gaps else 200) * 0.9
    for a in anchors:
        a["others"] = []
    for t in toks:
        if t["kind"] in ANCHOR_TYPES or t["kind"].startswith("sec_"):
            continue
        i = min(range(len(anchors)), key=lambda k: abs(anchors[k]["y"] - t["y"]))
        if abs(anchors[i]["y"] - t["y"]) <= max_dist and role_at(t["y"]) == role_at(anchors[i]["y"]):
            anchors[i]["others"].append(t)

    # 4) 欄位 x 位置：商品名稱在「主/附約」左邊；險種名稱跟險種分類同一欄
    def med_x(kind):
        xs = [t["x"] for a in anchors for t in a["others"] if t["kind"] == kind]
        return median(xs) if xs else None

    x_main = med_x("mainrider")
    x_ptype = med_x("ptype")
    x_media = med_x("media")
    x_company = med_x("company")
    amount_xs = [t["x"] for a in anchors for t in a["cells"] if t["kind"] == "amount"]
    x_amount = median(amount_xs) if amount_xs else None
    # 商品名稱欄的右界
    if x_main is not None:
        name_right = x_main
    elif x_ptype is not None:
        name_right = x_ptype - 1
    else:
        name_right = x_amount or 1e9
    # 險種名稱欄的右界（再過去是電子/紙本、被保險人姓名等，不收）
    if x_ptype is not None:
        right = x_media if x_media is not None else x_amount
        pname_right = (x_ptype + right) / 2 if right else x_ptype + 200
    else:
        pname_right = name_right

    records = []
    for a in anchors:
        cells = {}
        for t in a["cells"]:
            cells.setdefault(t["kind"], t["text"])
        others = sorted(a["others"], key=lambda t: (t["y"], t["x"]))
        get = lambda k: next((t["text"] for t in others if t["kind"] == k), "")  # noqa: E731
        name_parts, pname_parts, codes = [], [], []
        for t in others:
            if t["kind"] == "code" and t["x"] < pname_right:
                codes.append(t["text"])
            elif t["kind"] in ("text", "other"):
                t = dict(t, text=strip_headers(t["text"]))
                if not t["text"]:
                    continue
                if x_company is not None and abs(t["x"] - x_company) < 20 and len(t["text"]) <= 4:
                    continue  # 公司名被拆成兩行的尾巴，例如「法國巴黎人」+「壽」
                if t["x"] < name_right:
                    name_parts.append(t["text"])
                elif t["x"] < pname_right:
                    pname_parts.append(t["text"])
        name = "".join(name_parts)
        currency = "外幣" if re.search(r"[（(]外幣保單[）)]", name) else "台幣"
        if "美元" in name or "美金" in name:
            currency = "美元"
        name = re.sub(r"[（(](非)?外幣保單[）)]", "", name).strip()
        ptype_txt = get("ptype").replace(" ", "")
        pname = "".join(pname_parts)
        # 險種分類折行：「人壽-定期壽險(不含一」+「年期)…」
        if "(" in ptype_txt and ")" not in ptype_txt and ")" in pname[:12]:
            cut = pname.index(")") + 1
            ptype_txt, pname = ptype_txt + pname[:cut], pname[cut:]
        company = get("company")
        if company and len(company) <= 5 and not company.endswith(COMPANY_SUFFIX):
            company += "人壽"
        amount = cells.get("amount")
        records.append({
            "狀態": cells.get("status", ""),
            "身分": role_at(a["y"]),
            "保險公司": company,
            "商品名稱": name,
            "保單號碼": codes[0] if codes else "",
            "通報險種": re.sub(r"^(人壽|傷害|健康|年金|投資|團體)\s*[-－—_～~·．。，,、.]\s*", r"\1-",
                               ptype_txt),
            "險種名稱": pname,
            "主/附約": get("mainrider").replace("主", "主約").replace("附", "附約").replace("約約", "約"),
            "保額": float(amount.replace(",", "").replace("NT$", "").replace("$", "")) if amount else None,
            "繳費年期": cells.get("term", ""),
            "繳別": cells.get("paymode", "").replace("蠆", "躉").replace("薑", "躉"),
            "生效日": cells.get("date", ""),
            "幣別": currency,
        })
    df = pd.DataFrame(records)
    if df.empty:
        return df
    # 至少要像保單：有名稱或險種
    df = df[(df["商品名稱"] != "") | (df["通報險種"] != "")]
    # 同一份資料常重複出現（要保人、被保險人兩段；或同一頁拍兩次）
    df = df.drop_duplicates(subset=["身分", "保單號碼", "商品名稱", "險種名稱", "保額", "生效日", "狀態"])
    return df.reset_index(drop=True)


# ───────────────────────── 文字框來源 ─────────────────────────
def tokens_from_pdf(pdf) -> list[dict]:
    """pdfplumber PDF → tokens（跨頁 y 累加）。"""
    tokens, offset = [], 0.0
    for page in pdf.pages:
        for w in page.extract_words(x_tolerance=2, y_tolerance=2, keep_blank_chars=False):
            tokens.append(dict(text=w["text"], x=(w["x0"] + w["x1"]) / 2,
                               y=offset + (w["top"] + w["bottom"]) / 2, h=w["bottom"] - w["top"]))
        offset += float(page.height) + 50
    return tokens


def tokens_from_ocr(boxes: list[dict], y_offset: float = 0.0) -> list[dict]:
    return [dict(text=b["text"], x=b["x"], y=b["y"] + y_offset, h=b["h"]) for b in boxes]
