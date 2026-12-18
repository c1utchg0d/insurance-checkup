"""檔案解析：保險存摺 PDF、保單條款 PDF、試算表 (Excel / CSV / PDF)。

各家保險公司的格式差很多，初版採「自動抓 + 網頁上人工修正」的做法：
程式盡量抓，抓不到或抓錯的，業務員在網頁表格裡直接改。
"""
from __future__ import annotations

import io
import re

import pandas as pd

from .categories import COVERAGE_ITEMS, classify_policy

try:
    import pdfplumber
except ImportError:  # pragma: no cover
    pdfplumber = None


# ───────────────────────── 共用工具 ─────────────────────────
NUM_RE = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def to_number(val) -> float | None:
    """把 '1,234'、'80萬'、'NT$ 5,000'、'-' 之類轉成數字。"""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return None if pd.isna(val) else float(val)
    s = str(val).strip().replace("，", ",").replace(" ", "")
    if s in {"", "-", "--", "—", "N/A", "nan", "None"}:
        return None
    m = NUM_RE.search(s)
    if not m:
        return None
    num = float(m.group().replace(",", ""))
    tail = s[m.end():m.end() + 1]
    if tail == "萬":
        num *= 10_000
    elif tail == "億":
        num *= 100_000_000
    return num


def read_pdf(file_bytes: bytes) -> tuple[str, list[list[list]]]:
    """回傳 (全文, 所有表格)。"""
    if pdfplumber is None:
        raise RuntimeError("缺少 pdfplumber，請先 pip install pdfplumber")
    texts, tables = [], []
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        for page in pdf.pages:
            texts.append(page.extract_text() or "")
            for t in page.extract_tables() or []:
                tables.append(t)
    return "\n".join(texts), tables


# ───────────────────────── 保險存摺 → 保單總覽 ─────────────────────────
POLICY_COLS = ["保險公司", "商品名稱", "險種分類", "主/附約", "保額", "保額單位",
               "年繳保費", "繳費年期", "生效日", "保障期間", "幣別"]

_POLICY_HEADER_SYNONYMS = {
    "保險公司": ["保險公司", "公司名稱", "公司"],
    "商品名稱": ["商品名稱", "險種名稱", "保險商品", "險種", "商品"],
    "主/附約": ["主附約", "主/附約", "契約別"],
    "保額": ["保險金額", "保額", "投保金額"],
    "保額單位": ["單位", "保額單位", "計劃"],
    "年繳保費": ["年繳保費", "年化保費", "保費", "應繳保費"],
    "繳費年期": ["繳費年期", "繳費期間", "繳別"],
    "生效日": ["生效日", "契約生效日", "投保日"],
    "保障期間": ["保障期間", "保險期間", "到期日", "滿期日"],
    "幣別": ["幣別", "幣值"],
}

TW_INSURERS = [
    "元大人壽", "國泰人壽", "富邦人壽", "南山人壽", "新光人壽", "台灣人壽", "中國人壽",
    "全球人壽", "三商美邦", "遠雄人壽", "凱基人壽", "安聯人壽", "保誠人壽", "宏泰人壽",
    "臺銀人壽", "台銀人壽", "第一金人壽", "合作金庫人壽", "合庫人壽", "法國巴黎人壽",
    "安達人壽", "友邦人壽", "康健人壽", "國際康健", "新光", "國泰", "富邦", "南山",
]


def _map_header(header_row: list) -> dict[int, str]:
    mapping = {}
    for idx, cell in enumerate(header_row):
        cell = re.sub(r"\s", "", str(cell or ""))
        for std, syns in _POLICY_HEADER_SYNONYMS.items():
            if std in mapping.values():
                continue
            if any(s in cell for s in syns):
                mapping[idx] = std
                break
    return mapping


def parse_policies_from_tables(tables: list[list[list]]) -> pd.DataFrame:
    rows = []
    for table in tables:
        if not table or len(table) < 2:
            continue
        header_idx, mapping = None, {}
        for i, row in enumerate(table[:4]):
            m = _map_header(row)
            if "商品名稱" in m.values() and len(m) >= 2:
                header_idx, mapping = i, m
                break
        if header_idx is None:
            continue
        for row in table[header_idx + 1:]:
            rec = {std: (row[idx] if idx < len(row) else None) for idx, std in mapping.items()}
            name = str(rec.get("商品名稱") or "").replace("\n", "").strip()
            if not name:
                continue
            rec["商品名稱"] = name
            rows.append(rec)
    return _finalise_policies(pd.DataFrame(rows))


def parse_policies_from_text(text: str) -> pd.DataFrame:
    """表格抓不到時的備案：找『公司名 + 商品名稱(…保險/附約)』的行。"""
    rows = []
    prod_re = re.compile(r"([\u4e00-\u9fffA-Za-z0-9（）()\-]{4,40}(?:保險|附約|壽險))")
    for line in text.splitlines():
        line = line.strip()
        company = next((c for c in TW_INSURERS if c in line), None)
        m = prod_re.search(line)
        if not m:
            continue
        name = m.group(1)
        rest = line[m.end():]
        nums = [to_number(x) for x in NUM_RE.findall(rest)]
        nums = [n for n in nums if n is not None]
        rows.append({
            "保險公司": company or "",
            "商品名稱": name,
            "保額": nums[0] if nums else None,
            "年繳保費": nums[1] if len(nums) > 1 else None,
        })
    df = pd.DataFrame(rows).drop_duplicates(subset=["商品名稱"]) if rows else pd.DataFrame()
    return _finalise_policies(df)


def _finalise_policies(df: pd.DataFrame) -> pd.DataFrame:
    for col in POLICY_COLS:
        if col not in df.columns:
            df[col] = None
    if df.empty:
        return df[POLICY_COLS]
    df["保額"] = df["保額"].map(to_number)
    df["年繳保費"] = df["年繳保費"].map(to_number)
    df["險種分類"] = df["商品名稱"].map(classify_policy)
    df["主/附約"] = df.apply(
        lambda r: r["主/附約"] or ("附約" if "附約" in str(r["商品名稱"]) else "主約"), axis=1)
    df["幣別"] = df["幣別"].fillna("").map(lambda x: x or "台幣")
    df["保險公司"] = df.apply(
        lambda r: r["保險公司"] or next((c for c in TW_INSURERS if c in str(r["商品名稱"])), ""),
        axis=1)
    return df[POLICY_COLS].reset_index(drop=True)


def parse_passbook(file_bytes: bytes) -> tuple[pd.DataFrame, dict, str]:
    """保險存摺 PDF → (保單總覽, 保障金額, 全文)。"""
    text, tables = read_pdf(file_bytes)
    policies = parse_policies_from_tables(tables)
    if policies.empty:
        policies = parse_policies_from_text(text)
    coverage = extract_coverage(text)
    return policies, coverage, text


# ───────────────────────── 文字 → 保障金額 ─────────────────────────
def extract_coverage(text: str) -> dict[str, float]:
    """用關鍵字在文字中找金額，例如『住院日額 ...... 6,000』。

    同一項目在多張保單出現時加總（例如兩張醫療險的住院日額）。
    """
    result: dict[str, float] = {}
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    used_spans: set[tuple[int, int]] = set()
    # 先比對較長的關鍵字，避免「身故」吃掉「意外身故」
    pairs = sorted(
        ((kw, it["key"]) for it in COVERAGE_ITEMS for kw in it["keywords"]),
        key=lambda p: -len(p[0]))
    for li, line in enumerate(lines):
        for kw, key in pairs:
            start = line.find(kw)
            if start < 0:
                continue
            span = (li, start)
            if any(s[0] == li and s[1] <= start < s[1] + 6 for s in used_spans):
                continue
            after = line[start + len(kw):start + len(kw) + 30]
            m = re.search(r"(\d[\d,]*(?:\.\d+)?)\s*(萬|元)?", after)
            if not m:
                continue
            val = to_number(m.group(1) + (m.group(2) or ""))
            if not val or val < 100:  # 太小多半是年期、次數
                continue
            result[key] = result.get(key, 0) + val
            used_spans.add(span)
    return result


# ───────────────────────── 試算表 → 逐年數值 ─────────────────────────
ILLUS_COLS = {
    "保單年度": ["保單年度", "年度"],
    "年齡": ["保險年齡", "被保險人年齡", "年齡", "歲"],
    "累計保費": ["累計所繳保費", "累積所繳保費", "累計實繳保費", "累計保費", "累積保費", "總繳保費"],
    "身故保障": ["身故/完全失能", "身故或完全失能", "身故保險金", "身故保障", "壽險保障", "身故"],
    "解約金": ["解約金", "保單價值準備金", "保價金"],
    "帳戶價值": ["保單帳戶價值", "帳戶價值"],
    "累計生存金": ["累計生存", "累積生存", "累計還本", "累積還本", "生存保險金", "還本金"],
}


def _std_col(name: str) -> str | None:
    name = re.sub(r"\s", "", str(name or ""))
    for std, syns in ILLUS_COLS.items():
        if any(s in name for s in syns):
            return std
    return None


def _frame_from_rows(rows: list[list]) -> pd.DataFrame:
    """在前 15 列裡找表頭（含『年度』或『年齡』），可處理兩列合併表頭。"""
    header_i = None
    for i, row in enumerate(rows[:15]):
        joined = "".join(str(c or "") for c in row)
        if "年度" in joined or "年齡" in joined:
            header_i = i
            break
    if header_i is None:
        return pd.DataFrame()
    header = [str(c or "") for c in rows[header_i]]
    # 下一列如果不是數字，視為表頭第二列
    body_start = header_i + 1
    if body_start < len(rows) and to_number(rows[body_start][0]) is None:
        header = [h + str(rows[body_start][j] or "") if j < len(rows[body_start]) else h
                  for j, h in enumerate(header)]
        body_start += 1
    cols = {}
    for j, h in enumerate(header):
        std = _std_col(h)
        if std and std not in cols.values():
            cols[j] = std
    data = []
    for row in rows[body_start:]:
        rec = {std: to_number(row[j]) if j < len(row) else None for j, std in cols.items()}
        if any(v is not None for v in rec.values()):
            data.append(rec)
    return pd.DataFrame(data)


def parse_illustration(file_bytes: bytes, filename: str, insured_age: int | None = None
                       ) -> pd.DataFrame:
    """試算表 → 標準欄位 DataFrame（年齡為 x 軸）。"""
    fname = filename.lower()
    frames = []
    if fname.endswith((".xlsx", ".xls", ".xlsm")):
        sheets = pd.read_excel(io.BytesIO(file_bytes), sheet_name=None, header=None)
        for sheet in sheets.values():
            frames.append(_frame_from_rows(sheet.values.tolist()))
    elif fname.endswith(".csv"):
        try:
            raw = pd.read_csv(io.BytesIO(file_bytes), header=None, encoding="utf-8-sig")
        except UnicodeDecodeError:
            raw = pd.read_csv(io.BytesIO(file_bytes), header=None, encoding="big5")
        frames.append(_frame_from_rows(raw.values.tolist()))
    elif fname.endswith(".pdf"):
        _, tables = read_pdf(file_bytes)
        for t in tables:
            frames.append(_frame_from_rows(t))
    frames = [f for f in frames if not f.empty]
    if not frames:
        return pd.DataFrame()
    df = pd.concat(frames, ignore_index=True)
    return normalise_illustration(df, insured_age)


def normalise_illustration(df: pd.DataFrame, insured_age: int | None = None) -> pd.DataFrame:
    df = df.copy()
    if "年齡" not in df.columns or df["年齡"].isna().all():
        if "保單年度" in df.columns and insured_age is not None:
            df["年齡"] = insured_age + df["保單年度"] - 1
        else:
            return pd.DataFrame()
    if "保單年度" not in df.columns:
        df["保單年度"] = df["年齡"] - df["年齡"].min() + 1
    df = df.dropna(subset=["年齡"])
    df = df[(df["年齡"] >= 0) & (df["年齡"] <= 120)]
    df = df.drop_duplicates(subset=["年齡"]).sort_values("年齡").reset_index(drop=True)
    keep = ["保單年度", "年齡"] + [c for c in ILLUS_COLS if c not in ("保單年度", "年齡")
                                   and c in df.columns and df[c].notna().any()]
    return df[keep]
