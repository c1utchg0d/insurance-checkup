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
# 西元 2024/05/01、民國 114/05/01、114.05.01、114年5月1日
DATE_RE = re.compile(r"(?<!\d)(?:\d{4}|\d{2,3})\s*[/.\-年]\s*\d{1,2}\s*[/.\-月]\s*\d{1,2}日?")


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
POLICY_COLS = ["計入保障", "狀態", "身分", "保險公司", "商品名稱", "險種分類", "通報險種", "險種名稱",
               "主/附約", "保額", "保額單位", "年繳保費", "繳費年期", "繳別", "生效日", "保單號碼", "幣別"]
NUMERIC_POLICY_COLS = ("保額", "年繳保費")
INACTIVE_WORDS = ("失效", "停效", "終止", "解約", "滿期")

_POLICY_HEADER_SYNONYMS = {
    "保險公司": ["保險公司", "公司名稱", "公司"],
    "商品名稱": ["商品名稱", "險種名稱", "保險商品", "險種", "商品"],
    "主/附約": ["主附約", "主/附約", "契約別"],
    "保額": ["保險金額", "保額", "投保金額"],
    "保額單位": ["單位", "保額單位", "計劃"],
    "年繳保費": ["年繳保費", "年化保費", "保險費", "保費", "應繳保費"],
    "繳費年期": ["繳費年期", "繳費期間", "繳別"],
    "生效日": ["生效日", "契約生效日", "投保日"],
    "幣別": ["幣別", "幣值"],
    "狀態": ["有/失效", "有效", "狀態", "契約狀態"],
    "繳別": ["繳別", "繳費方式"],
}

TW_INSURERS = [
    "元大人壽", "國泰人壽", "富邦人壽", "南山人壽", "新光人壽", "台灣人壽", "中國人壽",
    "全球人壽", "三商美邦", "遠雄人壽", "凱基人壽", "安聯人壽", "保誠人壽", "宏泰人壽",
    "臺銀人壽", "台銀人壽", "第一金人壽", "合作金庫人壽", "合庫人壽", "法國巴黎人壽",
    "安達人壽", "友邦人壽", "康健人壽", "國際康健", "新光", "國泰", "富邦", "南山",
]


_CODE_WORDS = ("代號", "代碼", "號碼", "編號", "序號")


def _map_header(header_row: list) -> dict[int, str]:
    mapping = {}
    for idx, cell in enumerate(header_row):
        cell = re.sub(r"\s", "", str(cell or ""))
        if any(w in cell for w in _CODE_WORDS):  # 保單號碼、險種代號不是商品名稱
            continue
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
            # 表格下方的其他文字也可能被對進「商品名稱」欄，至少要有一個其他欄位有值
            if not any(str(v or "").strip() for k, v in rec.items() if k != "商品名稱"):
                continue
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
        if any(w in name for w in ("公會", "同業", "中心", "說明", "注意")):
            continue
        rest = line[m.end():]
        date_m = DATE_RE.search(rest)
        # 日期（含民國年 114/05/01）、年期（20年）先拿掉，避免被當成保額或保費
        rest_clean = DATE_RE.sub(" ", rest)
        rest_clean = re.sub(r"\d+\s*(?:年期?|歲|個月|月|日|天|次|%)", " ", rest_clean)
        nums = [to_number(x) for x in re.findall(r"\d[\d,]*(?:\.\d+)?\s*萬?", rest_clean)]
        nums = [n for n in nums if n is not None and n >= 100]
        if not company and not nums:  # 沒公司也沒金額，多半是說明文字，不當保單
            continue
        rows.append({
            "保險公司": company or "",
            "商品名稱": name,
            "保額": nums[0] if nums else None,
            "年繳保費": nums[1] if len(nums) > 1 else None,
            "生效日": date_m.group() if date_m else None,
        })
    df = (pd.DataFrame(rows).drop_duplicates(subset=["保險公司", "商品名稱", "保額"])
          if rows else pd.DataFrame())
    return _finalise_policies(df)


def _amount(v):
    """金額欄：日期或年份（例如 114/05/01 被拆出的 114）不算金額。"""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, str) and DATE_RE.search(v):
        return None
    return to_number(v)


def _finalise_policies(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for col in POLICY_COLS:
        if col not in df.columns:
            df[col] = None
    if df.empty:
        return df[POLICY_COLS]
    df["保額"] = df["保額"].map(_amount)
    df["年繳保費"] = df["年繳保費"].map(_amount)
    df["險種分類"] = df.apply(lambda r: classify_policy(
        str(r["商品名稱"] or ""), str(r["通報險種"] or ""), str(r["險種名稱"] or "")), axis=1)
    # 產險公司賣的認不出險種，多半是傷害險
    is_pc = df["保險公司"].fillna("").astype(str).str.contains("產物|產險")
    df.loc[is_pc & (df["險種分類"] == "其他"), "險種分類"] = "意外傷害"
    df["主/附約"] = df.apply(
        lambda r: r["主/附約"] or ("附約" if "附約" in str(r["商品名稱"]) else "主約"), axis=1)
    df["幣別"] = df["幣別"].fillna("").map(lambda x: x or "台幣")
    df["保險公司"] = df.apply(
        lambda r: r["保險公司"] or next((c for c in TW_INSURERS if c in str(r["商品名稱"])), ""),
        axis=1)
    is_pc = df["保險公司"].fillna("").astype(str).str.contains("產物|產險")
    df.loc[is_pc & (df["險種分類"] == "其他"), "險種分類"] = "意外傷害"
    for col in POLICY_COLS:
        if col not in NUMERIC_POLICY_COLS and col != "計入保障":
            df[col] = df[col].map(lambda x: "" if x is None or (isinstance(x, float) and pd.isna(x))
                                  else str(x).replace("\n", "").strip())
    df["計入保障"] = df.apply(default_include, axis=1)
    return df[POLICY_COLS].reset_index(drop=True)


def default_include(r) -> bool:
    """預設計入保障：有效（或沒寫狀態）且不是『只當要保人』的保單。"""
    status = str(r.get("狀態") or "")
    if any(w in status for w in INACTIVE_WORDS):
        return False
    return str(r.get("身分") or "") != "要保人"


def parse_records_df(tokens: list[dict]) -> pd.DataFrame:
    from .records import parse_records
    recs = parse_records(tokens)
    return _finalise_policies(recs) if not recs.empty else pd.DataFrame()


def parse_passbook(file_bytes: bytes) -> tuple[pd.DataFrame, dict, str]:
    """保險存摺 / 公會通報資料 PDF → (保單總覽, 保障金額, 全文)。

    先用通用逐筆解析（依制式用語判斷欄位），抓不到再退回表頭對應與逐行比對。
    """
    from .records import tokens_from_pdf
    text, tables = read_pdf(file_bytes)
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        policies = parse_records_df(tokens_from_pdf(pdf))
    # 逐筆解析成功時，保障額度由保單推算（較準）；否則才用關鍵字從全文抓
    has_official = not policies.empty and (policies["通報險種"] != "").any()
    coverage = {} if has_official else None
    if policies.empty:
        policies = parse_policies_from_tables(tables)
    if policies.empty:
        policies = parse_policies_from_text(text)
    if coverage is None:
        coverage = extract_coverage(text)
    return policies, coverage, text


# ───────────────────────── 文字 → 保障金額 ─────────────────────────
def extract_coverage(text: str) -> dict[str, float]:
    """用關鍵字在文字中找金額，例如『住院日額 ...... 6,000』。

    - 括號內的說明文字先拿掉，避免「一般意外身故(含一般身故)」被算兩次。
    - 同一行裡長的關鍵字優先，已被比對到的位置不再重複比對。
    - 同一項目在多張保單出現時加總（例如兩張醫療險的住院日額）。
    """
    result: dict[str, float] = {}
    pairs = sorted(
        ((kw, it["key"]) for it in COVERAGE_ITEMS for kw in it["keywords"]),
        key=lambda p: -len(p[0]))
    for raw in text.splitlines():
        line = re.sub(r"[（(][^）)]{0,30}[）)]", " ", raw).strip()
        if not line:
            continue
        taken = [False] * len(line)
        hits = []  # (start, end, key)
        for kw, key in pairs:
            for m in re.finditer(re.escape(kw), line):
                s0, e0 = m.span()
                if any(taken[s0:e0]):
                    continue
                for i in range(s0, e0):
                    taken[i] = True
                hits.append((s0, e0, key))
        hits.sort()
        seen_keys = set()
        for idx, (s0, e0, key) in enumerate(hits):
            if key in seen_keys:
                continue
            stop = hits[idx + 1][0] if idx + 1 < len(hits) else len(line)
            after = line[e0:min(stop, e0 + 30)]
            # 數字要緊跟在項目名稱後面（中間只能是名稱的延伸字或點線、冒號），
            # 避免多欄排版時抓到隔壁欄的數字
            m = re.match(r"[\u4e00-\u9fff/]{0,8}[\s:：.．·…_\-—＄$NT]*(\d[\d,]*(?:\.\d+)?)\s*(萬|元)?",
                         after)
            if not m:
                continue
            val = to_number(m.group(1) + (m.group(2) or ""))
            if not val or val < 100:  # 太小多半是年期、次數
                continue
            result[key] = result.get(key, 0) + val
            seen_keys.add(key)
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


# ───────────────────────── 圖片（OCR） ─────────────────────────
def _policy_header(cells: list[str]) -> bool:
    m = _map_header(cells)
    return "商品名稱" in m.values() and len(m) >= 2


def _illus_header(cells: list[str]) -> bool:
    joined = "".join(cells)
    return ("年度" in joined or "年齡" in joined) and sum(_std_col(c) is not None for c in cells) >= 2


def image_text(file_bytes: bytes) -> tuple[str, list]:
    from .ocr import group_rows, ocr_boxes, rows_to_text
    rows = group_rows(ocr_boxes(file_bytes))
    return rows_to_text(rows), rows


def parse_passbook_image(file_bytes: bytes) -> tuple[pd.DataFrame, dict, str]:
    """保險存摺截圖 / 照片 → (保單總覽, 保障金額, 辨識文字)。"""
    from .ocr import rows_to_grid
    from .records import tokens_from_ocr
    text, rows = image_text(file_bytes)
    policies = parse_records_df(tokens_from_ocr([b for r in rows for b in r]))
    if not policies.empty:
        # 有制式險種分類（公會通報格式）時，保障由保單推算；否則仍用關鍵字抓
        has_official = (policies["通報險種"] != "").any()
        return policies, ({} if has_official else extract_coverage(text)), text
    grid = rows_to_grid(rows, _policy_header)
    if grid:
        policies = parse_policies_from_tables([grid])
    if policies.empty:
        policies = parse_policies_from_text(text)
    return policies, extract_coverage(text), text


def parse_illustration_image(file_bytes: bytes, insured_age: int | None = None
                             ) -> tuple[pd.DataFrame, pd.DataFrame, str]:
    """試算表照片 → (標準化資料, 原始數字表, 辨識文字)。

    認得表頭就回傳標準化資料；認不得就回傳原始數字表，讓使用者在網頁上指定每一欄是什麼。
    """
    from .ocr import numeric_rows, rows_to_grid
    text, rows = image_text(file_bytes)
    grid = rows_to_grid(rows, _illus_header)
    df = pd.DataFrame()
    if grid:
        df = _frame_from_rows(grid)
        if not df.empty:
            df = normalise_illustration(df, insured_age)
    raw = pd.DataFrame()
    if df.empty:
        nums = numeric_rows(rows)
        if nums:
            width = max(set(len(r) for r in nums), key=[len(r) for r in nums].count)
            nums = [r for r in nums if len(r) == width]
            raw = pd.DataFrame(nums, columns=[f"欄{i + 1}" for i in range(width)])
    return df, raw, text
