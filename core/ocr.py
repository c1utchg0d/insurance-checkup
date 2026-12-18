"""圖片文字辨識（拍照、截圖的保險存摺 / 條款 / 試算表）。

使用 RapidOCR（PaddleOCR 模型 + onnxruntime），只靠 pip 安裝、模型已包在套件裡，
Streamlit Community Cloud 不需要 packages.txt。
"""
from __future__ import annotations

import io
import re

import numpy as np
from PIL import Image, ImageOps

try:  # iPhone 的 HEIC 照片
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:  # pragma: no cover
    pass

IMAGE_TYPES = ["jpg", "jpeg", "png", "webp", "bmp", "heic", "heif"]

_ENGINE = None


def get_engine():
    """OCR 引擎第一次載入約需數秒，之後重複使用。"""
    global _ENGINE
    if _ENGINE is None:
        from rapidocr import RapidOCR
        _ENGINE = RapidOCR()
    return _ENGINE


def is_image(filename: str) -> bool:
    return filename.lower().rsplit(".", 1)[-1] in IMAGE_TYPES


# 模型偶爾輸出簡體字，轉回繁體才對得到關鍵字
_S2T = str.maketrans({
    "额": "額", "费": "費", "终": "終", "给": "給", "顾": "顧", "满": "滿", "输": "輸",
    "单": "單", "资": "資", "险": "險", "疗": "療", "护": "護", "伤": "傷", "术": "術",
    "门": "門", "诊": "診", "实": "實", "际": "際", "务": "務", "计": "計", "划": "劃",
    "约": "約", "寿": "壽", "残": "殘", "养": "養", "烧": "燒", "烫": "燙", "长": "長",
    "万": "萬", "亿": "億", "缴": "繳", "价": "價", "账": "帳", "户": "戶", "岁": "歲",
    "龄": "齡", "积": "積", "现": "現", "还": "還", "级": "級", "时": "時",
    "并": "並", "选": "選", "择": "擇", "轻": "輕", "灾": "災",
    "种": "種", "类": "類", "项": "項", "补": "補", "偿": "償", "检": "檢", "过": "過",
    "号": "號", "码": "碼", "统": "統", "总": "總",
    "币": "幣", "别": "別", "效": "效", "间": "間", "领": "領",
})


# 常見誤認字（只在特定詞組裡修正）
_FIXES = {
    "毒險": "壽險", "毒命": "壽命", "人游": "人壽", "游險": "壽險", "人譏": "人壽", "人海": "人壽",
    "外格": "外幣", "外帮": "外幣", "外帶": "外幣",
    "督療": "醫療", "督僚": "醫療", "督液": "醫療", "督療": "醫療", "餐液": "醫療", "醫液": "醫療",
    "傷咨": "傷害", "傷查": "傷害", "傷書": "傷害", "傷售": "傷害", "傷客": "傷害",
    "附的": "附約", "附药": "附約", "主的": "主約",
    "保量": "保單", "保取": "保單", "保服": "保單", "保陵": "保險",
    "燒提": "燒燙", "燒費": "燒燙", "燒漫": "燒燙",
    "計盛": "計畫", "計盏": "計畫", "計温": "計畫", "叶畫": "計畫", "計盖": "計畫", "計酮": "計劃",
    "修放": "條款", "合法傅": "含法傳", "不合法傳": "不含法傳", "減定": "減定",
    "日類": "日額", "失敗": "失效", "傷吉": "傷害", "傷青": "傷害", "傷杏": "傷害",
    "微害": "傷害", "需險": "壽險", "警療": "醫療", "醫僚": "醫療", "附构": "附約", "保驗": "保險",
    "修身": "終身", "撤費": "繳費",
}


def normalise_text(s: str) -> str:
    s = s.translate(_S2T)
    for wrong, right in _FIXES.items():
        s = s.replace(wrong, right)
    return s


def _prepare(file_bytes: bytes) -> np.ndarray:
    img = Image.open(io.BytesIO(file_bytes))
    img = ImageOps.exif_transpose(img).convert("RGB")  # 手機照片轉正
    # 太小放大、太大縮小，辨識效果與速度較平衡
    w, h = img.size
    long_side = max(w, h)
    if long_side < 1600:
        scale = 1600 / long_side
    elif long_side > 3200:
        scale = 3200 / long_side
    else:
        scale = 1.0
    if scale != 1.0:
        img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    return np.array(img)


def ocr_boxes(file_bytes: bytes) -> list[dict]:
    """回傳 [{text, x, y, h, x0, x1}]，座標為文字框中心。"""
    res = get_engine()(_prepare(file_bytes))
    out = []
    if res is None or res.txts is None:
        return out
    for box, txt in zip(res.boxes, res.txts):
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        out.append(dict(text=normalise_text(txt.strip()), x=sum(xs) / 4, y=sum(ys) / 4,
                        h=max(ys) - min(ys), x0=min(xs), x1=max(xs)))
    return [b for b in out if b["text"]]


def group_rows(boxes: list[dict]) -> list[list[dict]]:
    """把 y 座標接近的文字框合成同一列，列內依 x 排序。"""
    rows: list[list[dict]] = []
    for b in sorted(boxes, key=lambda b: b["y"]):
        if rows:
            last = rows[-1]
            ref_y = sum(c["y"] for c in last) / len(last)
            ref_h = max(c["h"] for c in last)
            if abs(b["y"] - ref_y) < max(ref_h, b["h"]) * 0.6:
                last.append(b)
                continue
        rows.append([b])
    return [sorted(r, key=lambda c: c["x"]) for r in rows]


def rows_to_text(rows: list[list[dict]]) -> str:
    return "\n".join("  ".join(c["text"] for c in r) for r in rows)


def rows_to_grid(rows: list[list[dict]], header_pred) -> list[list]:
    """找到表頭列後，依表頭各欄的 x 位置把下面每一格對齊到最近的欄。

    header_pred(row_texts) → True 代表這一列是表頭。
    回傳 [[表頭...], [列1...], ...]；找不到表頭回傳 []。
    """
    from .parsers import to_number

    def merged(i):
        """表頭常被拆成兩行（例如『累計所繳』/『保費』），把下一行接到最近的欄位上。"""
        head = [dict(c) for c in rows[i]]
        if i + 1 < len(rows) and all(to_number(c["text"]) is None for c in rows[i + 1]):
            for c in rows[i + 1]:
                j = min(range(len(head)), key=lambda k: abs(head[k]["x"] - c["x"]))
                head[j]["text"] += c["text"]
            return head, 2
        return head, 1

    hi, header, used = None, None, 1
    for i, r in enumerate(rows):
        if header_pred([c["text"] for c in r]):
            hi, header, used = i, r, 1
            break
        head, n = merged(i)
        if n == 2 and header_pred([c["text"] for c in head]):
            hi, header, used = i, head, 2
            break
    if hi is None:
        return []
    centers = [c["x"] for c in header]
    grid = [[c["text"] for c in header]]
    for r in rows[hi + used:]:
        line = [None] * len(centers)
        for c in r:
            j = min(range(len(centers)), key=lambda k: abs(centers[k] - c["x"]))
            line[j] = c["text"] if line[j] is None else f"{line[j]}{c['text']}"
        grid.append(line)
    return grid


def numeric_rows(rows: list[list[dict]], min_numbers: int = 3) -> list[list[float]]:
    """找不到表頭時的備案：把『大部分是數字』的列抽出來。"""
    from .parsers import to_number
    out = []
    for r in rows:
        nums = []
        for c in r:
            for piece in re.split(r"\s+", c["text"]):
                v = to_number(piece)
                if v is not None:
                    nums.append(v)
        if len(nums) >= min_numbers:
            out.append(nums)
    return out
