"""保障項目定義：生命保障表的各區塊、九宮格與預設需求金額。

要調整項目、關鍵字或建議需求金額，改這個檔案就好。
"""

# 每個保障項目：
#   key        程式內部代號
#   section    所屬區塊（對應生命保障表的大框）
#   label      顯示名稱
#   unit       單位說明
#   keywords   從 PDF 文字自動抓金額時使用的關鍵字（越前面越優先）
#   need       建議的預設需求金額（業務員可在網頁上改）
COVERAGE_ITEMS = [
    # ── 壽險保障 ──
    dict(key="death_general", section="壽險保障", label="一般身故", unit="元",
         keywords=["一般身故", "身故保險金", "壽險保額", "身故"], need=10_000_000),
    dict(key="death_accident", section="壽險保障", label="一般意外身故(含一般身故)", unit="元",
         keywords=["意外身故", "一般意外身故"], need=15_000_000),
    dict(key="death_cancer", section="壽險保障", label="癌症身故(含一般身故)", unit="元",
         keywords=["癌症身故"], need=0),
    dict(key="death_transport", section="壽險保障", label="大眾運輸意外身故(另給付)", unit="元",
         keywords=["大眾運輸", "水陸大眾", "航空"], need=0),
    # ── 保單資產 ──
    dict(key="maturity", section="保單資產", label="還本金/滿期金", unit="元",
         keywords=["還本金", "滿期金", "生存保險金", "祝壽保險金"], need=0),
    # ── 長期照顧 ──
    dict(key="ltc_lump", section="長期照顧", label="長期照顧一次保險金", unit="元",
         keywords=["長期照顧一次", "長照一次", "長期照顧保險金"], need=500_000),
    dict(key="ltc_annual", section="長期照顧", label="長期照顧分期保險金(每年)", unit="元/年",
         keywords=["長期照顧分期", "長照分期", "長期照顧年金"], need=360_000),
    # ── 疾病醫療 ──
    dict(key="hosp_daily", section="疾病醫療", label="住院日額", unit="元/日",
         keywords=["住院日額", "住院醫療保險金"], need=3_000),
    dict(key="icu_daily", section="疾病醫療", label="加護/重大燒燙傷病房日額(另給付)", unit="元/日",
         keywords=["加護病房", "燒燙傷病房", "燒燙傷病房日額", "病房日額"], need=2_000),
    dict(key="discharge", section="疾病醫療", label="出院療養(每日)", unit="元/日",
         keywords=["出院療養"], need=0),
    dict(key="pre_post_outpatient", section="疾病醫療", label="住院前後門診", unit="元/次",
         keywords=["住院前後門診"], need=500),
    # ── 手術醫療 ──
    dict(key="surgery_outpatient", section="手術醫療", label="門診手術醫療", unit="元",
         keywords=["門診手術"], need=10_000),
    dict(key="surgery_inpatient", section="手術醫療", label="住院手術醫療", unit="元",
         keywords=["住院手術", "手術醫療保險金"], need=50_000),
    # ── 實支實付 ──
    dict(key="reim_room", section="實支實付", label="住院病房費限額(每日)", unit="元/日",
         keywords=["病房費"], need=3_000),
    dict(key="reim_misc", section="實支實付", label="醫療雜費限額", unit="元",
         keywords=["醫療雜費", "雜費限額", "住院醫療費用"], need=300_000),
    dict(key="reim_surgery", section="實支實付", label="手術費用限額", unit="元",
         keywords=["手術費用限額", "手術保險金限額"], need=100_000),
    dict(key="reim_outpatient_surgery", section="實支實付", label="門診手術費用限額", unit="元",
         keywords=["門診手術費用"], need=50_000),
    # ── 意外傷害 ──
    dict(key="acc_hosp_daily", section="意外傷害", label="意外住院日額", unit="元/日",
         keywords=["意外住院日額", "傷害住院日額"], need=3_000),
    dict(key="acc_medical", section="意外傷害", label="意外傷害醫療限額(實支)", unit="元",
         keywords=["意外傷害醫療", "傷害醫療保險金"], need=50_000),
    dict(key="acc_disability", section="意外傷害", label="意外失能(最高)", unit="元",
         keywords=["意外失能", "傷害失能"], need=3_000_000),
    dict(key="acc_burn", section="意外傷害", label="意外重大燒燙傷", unit="元",
         keywords=["重大燒燙傷"], need=0),
    dict(key="acc_fracture", section="意外傷害", label="意外骨折保險金", unit="元",
         keywords=["骨折"], need=0),
    # ── 重大疾病 ──
    dict(key="ci_severe", section="重大疾病", label="重度重大疾病", unit="元",
         keywords=["重度重大疾病", "重大疾病保險金"], need=1_000_000),
    dict(key="ci_mild", section="重大疾病", label="輕度重大疾病", unit="元",
         keywords=["輕度重大疾病"], need=300_000),
    dict(key="ci_nhi", section="重大疾病", label="重大傷病保險金(健保重大傷病證明)", unit="元",
         keywords=["重大傷病"], need=500_000),
    dict(key="ci_select", section="重大疾病", label="100%精選傷病保險金", unit="元",
         keywords=["精選傷病"], need=0),
    # ── 癌症醫療 ──
    dict(key="cancer_first", section="癌症醫療", label="首次罹患癌症(重度)", unit="元",
         keywords=["初次罹患癌症", "首次罹患癌症", "罹癌保險金"], need=1_000_000),
    dict(key="cancer_mild", section="癌症醫療", label="首次罹患輕度癌症", unit="元",
         keywords=["輕度癌症"], need=200_000),
    dict(key="cancer_in_situ", section="癌症醫療", label="首次罹患原位癌(初期)", unit="元",
         keywords=["原位癌"], need=0),
    dict(key="cancer_outpatient", section="癌症醫療", label="癌症門診醫療", unit="元/次",
         keywords=["癌症門診醫療", "癌症門診"], need=2_000),
    dict(key="cancer_hosp", section="癌症醫療", label="癌症住院日額", unit="元/日",
         keywords=["癌症住院日額", "癌症住院"], need=5_000),
    dict(key="cancer_radio", section="癌症醫療", label="癌症放射線治療", unit="元/次",
         keywords=["放射線"], need=3_000),
    dict(key="cancer_chemo", section="癌症醫療", label="癌症化學治療", unit="元/次",
         keywords=["化學治療"], need=3_000),
    # ── 失能給付 ──
    dict(key="dis_monthly", section="失能給付", label="失能扶助金(每月)", unit="元/月",
         keywords=["失能扶助金", "失能生活扶助"], need=30_000),
    dict(key="dis_lump", section="失能給付", label="失能保險金", unit="元",
         keywords=["失能保險金", "完全失能"], need=2_000_000),
]

ITEM_BY_KEY = {it["key"]: it for it in COVERAGE_ITEMS}

SECTIONS = ["壽險保障", "保單資產", "長期照顧", "疾病醫療", "手術醫療",
            "實支實付", "意外傷害", "重大疾病", "癌症醫療", "失能給付"]

# 九宮格：(格子名稱, 指標項目 key, 底色)
# 指標項目有金額 → 著色；沒有 → 灰色代表缺口
NINE_GRID = [
    ("壽險保障", "death_general", "#2f5fa7", "一般身故"),
    ("長期照顧", "ltc_annual", "#3b8a3e", "長期照顧分期保險金"),
    ("保單資產", "maturity", "#e0742a", "還本金/滿期金"),
    ("住院醫療", "hosp_daily", "#3b8a3e", "住院日額"),
    ("實支實付", "reim_misc", "#3b8a3e", "醫療雜費限額"),
    ("重大疾病", "ci_severe", "#3b8a3e", "重度重大疾病"),
    ("手術醫療", "surgery_inpatient", "#3b8a3e", "住院手術醫療"),
    ("意外傷害", "acc_disability", "#3b8a3e", "意外失能"),
    ("癌症醫療", "cancer_first", "#3b8a3e", "首次罹患癌症(重度)"),
]

# 商品名稱 → 險種分類（做保單總覽、推薦用）
POLICY_TYPE_KEYWORDS = [
    ("長期照顧", ["長期照顧", "長照", "類長照"]),
    ("失能給付", ["失能扶助", "失能照護", "失能保險"]),
    ("癌症醫療", ["癌症", "防癌"]),
    ("重大疾病", ["重大疾病", "重大傷病", "特定傷病"]),
    ("實支實付", ["實支", "醫療費用", "住院醫療費用"]),
    ("意外傷害", ["傷害", "意外", "旅行", "旅平", "平安"]),
    ("住院醫療", ["住院", "醫療", "健康保險"]),
    ("保單資產", ["還本", "年金", "儲蓄", "增額", "利率變動", "萬能", "變額", "投資"]),
    ("壽險保障", ["壽險", "人壽保險", "定期", "終身保險", "壽保險"]),
]


# 公會/存摺的制式險種分類 → 本平台分類（比商品名稱準，優先使用）
def _from_official_type(ptype: str, detail: str) -> str | None:
    p = (ptype or "").replace(" ", "")
    if not p:
        return None
    d = p + detail
    if p.startswith("年金"):
        return "保單資產"
    if p.startswith("人壽"):
        if "失能" in p:
            return "失能給付"
        return "壽險保障"
    if p.startswith("傷害"):
        return "意外傷害"
    if p.startswith("健康"):
        if "旅行" in p:
            return "意外傷害"
        if "防癌" in d or "癌症" in d:
            return "癌症醫療"
        if "重大" in d or "傷病" in d:
            return "重大疾病"
        if "長期照顧" in d or "長照" in d:
            return "長期照顧"
        if "失能" in d:
            return "失能給付"
        if "手術" in p:
            return "手術醫療"
        if "實支" in p:
            return "實支實付"
        return "住院醫療"
    return None


def classify_policy(name: str, ptype: str = "", detail: str = "") -> str:
    official = _from_official_type(ptype, detail or name or "")
    if official:
        return official
    name = (name or "") + (detail or "")
    for cat, kws in POLICY_TYPE_KEYWORDS:
        if any(k in name for k in kws):
            return cat
    return "其他"
