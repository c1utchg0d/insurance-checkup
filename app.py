"""保單健診平台（初版）

執行：  streamlit run app.py
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from core.analysis import coverage_frame, estimate_coverage, gap_summary
from core.categories import COVERAGE_ITEMS, classify_policy
from core.charts import fmt_money, illustration_chart, key_point_table
from core.ocr import IMAGE_TYPES, is_image
from core.parsers import (ILLUS_COLS, POLICY_COLS, to_number, extract_coverage, image_text,
                          normalise_illustration, parse_illustration,
                          parse_illustration_image, parse_passbook, parse_passbook_image,
                          read_pdf)
from core.recommend import PUBLIC_SOURCES, build_scripts, load_products, recommend
from core.report import full_report_html, life_sheet_html, nine_grid_html
from core.sample_data import sample_coverage, sample_illustrations, sample_policies

st.set_page_config(page_title="保單健診平台", page_icon="🩺", layout="wide")

# ───────────────────────── 狀態初始化 ─────────────────────────
ss = st.session_state
ss.setdefault("policies", pd.DataFrame(columns=POLICY_COLS))
ss.setdefault("coverage", {})
ss.setdefault("needs", {it["key"]: it["need"] for it in COVERAGE_ITEMS})
ss.setdefault("illus", {})          # {名稱: DataFrame}
ss.setdefault("illus_raw", {})      # 照片辨識出但認不出表頭的數字表
ss.setdefault("parsed_files", set())
ss.setdefault("raw_text", "")


def dedupe_policies(df: pd.DataFrame) -> pd.DataFrame:
    """多張照片拍到同一頁時，完全相同的保單列只留一筆。"""
    keys = [c for c in ("身分", "保單號碼", "通報險種", "險種名稱", "保額", "生效日", "狀態", "商品名稱")
            if c in df.columns]
    return df.drop_duplicates(subset=keys).reset_index(drop=True) if keys else df


def merge_coverage(new: dict):
    """同一項目取較大值，避免存摺與條款重複加總。"""
    for k, v in new.items():
        ss.coverage[k] = max(ss.coverage.get(k, 0) or 0, v)


def load_sample():
    ss.policies = sample_policies()
    ss.coverage = sample_coverage()
    ss.illus = sample_illustrations(int(ss.get("age", 30)))
    if not ss.get("client"):
        ss.client = "王小明"


def reset_all():
    for k in ["policies", "coverage", "illus", "illus_raw", "parsed_files", "raw_text", "needs", "client"]:
        ss.pop(k, None)


# ───────────────────────── 側邊欄 ─────────────────────────
with st.sidebar:
    st.header("客戶資料")
    client = st.text_input("客戶姓名", key="client")
    insured_age = st.number_input("客戶目前年齡", 0, 100, value=40, key="age")
    agent = st.text_input("服務人員（顯示在報告上）", key="agent")
    st.divider()
    st.button("載入範例資料（看效果用）", width="stretch", on_click=load_sample)
    st.button("清空重來", width="stretch", on_click=reset_all)
    st.caption("所有資料只存在這次瀏覽的記憶體，關掉網頁就消失，不會上傳到其他地方。")

st.title("🩺 保單健診平台")
st.caption("上傳保險存摺或保單條款＋試算表 → 自動整理保障 → 輸入需求算缺口 → 推薦商品與話術 → 下載報告")

tabs = st.tabs(["① 上傳檔案", "② 保單總覽", "③ 生命保障表", "④ 需求與缺口",
                "⑤ 試算趨勢圖", "⑥ 推薦商品", "⑦ 拜訪話術", "⑧ 下載報告"])

# ───────────────────────── ① 上傳 ─────────────────────────
DOC_TYPES = ["pdf"] + IMAGE_TYPES


def add_policies(pol: pd.DataFrame):
    if not pol.empty:
        ss.policies = pd.concat([ss.policies, pol], ignore_index=True)


def add_policy_name(name: str):
    if name not in ss.policies["商品名稱"].tolist():
        add_policies(pd.DataFrame([{"商品名稱": name, "險種分類": classify_policy(name), "幣別": "台幣"}]))


def add_illustration(name: str, df: pd.DataFrame, append: bool):
    if append and name in ss.illus:
        df = normalise_illustration(pd.concat([ss.illus[name], df], ignore_index=True))
    ss.illus[name] = df


with tabs[0]:
    st.info("📷 沒有 PDF 也可以：直接上傳手機拍照或截圖（JPG、PNG、HEIC），系統會自動辨識文字。"
            "拍照時請把文件拍正、拍清楚、不要反光，一頁一張。")
    c1, c2, c3 = st.columns(3)
    with c1:
        st.subheader("保險存摺")
        st.caption("保險存摺 App / 保發中心匯出的 PDF，或截圖、照片")
        passbooks = st.file_uploader("上傳保險存摺", type=DOC_TYPES, accept_multiple_files=True,
                                     key="up_passbook")
    with c2:
        st.subheader("保單條款 / 保單內容")
        st.caption("條款或保單首頁的 PDF 或照片，會用關鍵字抓保障金額")
        terms = st.file_uploader("上傳條款", type=DOC_TYPES, accept_multiple_files=True, key="up_terms")
    with c3:
        st.subheader("試算表")
        st.caption("建議書 / 試算表：Excel、CSV、PDF 或照片（需有『保單年度』或『年齡』欄）")
        illus_files = st.file_uploader("上傳試算表", type=["xlsx", "xls", "csv"] + DOC_TYPES,
                                       accept_multiple_files=True, key="up_illus")
        same_illus = st.checkbox("這次上傳的多張試算表照片是『同一張保單』的不同頁", value=False,
                                 help="勾選後會把多張照片接成一張圖表，名稱用第一張的檔名")

    if st.button("開始分析", type="primary"):
        msgs = []
        has_image = any(is_image(f.name) for f in (passbooks or []) + (terms or []) + (illus_files or []))
        with st.spinner("辨識中…" + ("照片文字辨識每張約 3～10 秒，第一次需要載入模型會久一點" if has_image else "")):
            for f in passbooks or []:
                if f.name in ss.parsed_files:
                    continue
                try:
                    if is_image(f.name):
                        pol, cov, text = parse_passbook_image(f.getvalue())
                    else:
                        pol, cov, text = parse_passbook(f.getvalue())
                    add_policies(pol)
                    merge_coverage(cov)
                    ss.raw_text += f"\n\n===== {f.name} =====\n{text}"
                    n_in = int(pol["計入保障"].sum()) if "計入保障" in pol and len(pol) else 0
                    msgs.append(f"✅ {f.name}：抓到 {len(pol)} 筆保單／險種（{n_in} 筆有效並計入保障）")
                except Exception as e:  # noqa: BLE001
                    msgs.append(f"⚠️ {f.name} 解析失敗：{e}")
                ss.parsed_files.add(f.name)
            for f in terms or []:
                if f.name in ss.parsed_files:
                    continue
                try:
                    if is_image(f.name):
                        text, _ = image_text(f.getvalue())
                    else:
                        text, _ = read_pdf(f.getvalue())
                    cov = extract_coverage(text)
                    merge_coverage(cov)
                    ss.raw_text += f"\n\n===== {f.name} =====\n{text}"
                    if not is_image(f.name):
                        add_policy_name(f.name.rsplit(".", 1)[0])
                    msgs.append(f"✅ {f.name}：抓到 {len(cov)} 個保障項目")
                except Exception as e:  # noqa: BLE001
                    msgs.append(f"⚠️ {f.name} 解析失敗：{e}")
                ss.parsed_files.add(f.name)
            first_name = None
            for f in illus_files or []:
                if f.name in ss.parsed_files:
                    continue
                name = f.name.rsplit(".", 1)[0]
                if same_illus:
                    first_name = first_name or name
                    name = first_name
                try:
                    if is_image(f.name):
                        df, raw, text = parse_illustration_image(f.getvalue(), int(insured_age))
                        ss.raw_text += f"\n\n===== {f.name} =====\n{text}"
                    else:
                        df, raw = parse_illustration(f.getvalue(), f.name, int(insured_age)), pd.DataFrame()
                    if not df.empty:
                        add_illustration(name, df, append=same_illus)
                        msgs.append(f"✅ {f.name}：{len(df)} 年資料，欄位 {', '.join(df.columns[2:])}")
                    elif not raw.empty:
                        ss.illus_raw[name] = raw
                        msgs.append(f"🟡 {f.name}：辨識到 {len(raw)} 列數字但認不出表頭，"
                                    "請到 ⑤ 分頁指定每一欄是什麼")
                    else:
                        msgs.append(f"⚠️ {f.name}：找不到『保單年度/年齡』欄位，請確認格式或照片清晰度")
                except Exception as e:  # noqa: BLE001
                    msgs.append(f"⚠️ {f.name} 解析失敗：{e}")
                ss.parsed_files.add(f.name)
        if passbooks:
            ss.policies = dedupe_policies(ss.policies)
            merge_coverage(estimate_coverage(ss.policies))
        for m in msgs or ["沒有新的檔案要分析"]:
            st.write(m)
        st.info("自動抓取不一定完整（照片、手寫字特別容易出錯），請到 ②③⑤ 分頁檢查並直接修改數字。")

    if ss.raw_text:
        with st.expander("查看抽出／辨識出的原始文字（對照用）"):
            st.text(ss.raw_text[:20000])

# ───────────────────────── ② 保單總覽 ─────────────────────────
with tabs[1]:
    st.subheader("客戶保單總覽表")
    st.caption("勾選「計入保障」的保單才會算進生命保障表（預設：有效、且客戶是被保險人）。"
               "表格可直接修改、新增或刪除列；改完到 ③ 按「依保單重新推算」。")
    pol_all = ss.policies.reindex(columns=POLICY_COLS).copy()
    for col in ("保額", "年繳保費"):  # 確保是數字欄，空白或文字一律轉成數字或空值
        pol_all[col] = pd.to_numeric(pol_all[col].map(to_number), errors="coerce")
    pol_all["計入保障"] = pol_all["計入保障"].map(lambda v: v is True or str(v) in ("True", "true", "1"))
    for col in POLICY_COLS:
        if col not in ("保額", "年繳保費", "計入保障"):
            pol_all[col] = pol_all[col].map(
                lambda x: "" if x is None or (isinstance(x, float) and pd.isna(x)) else str(x))
    hide = st.toggle("只顯示計入保障的保單（隱藏失效、只當要保人的）", value=True)
    mask = pol_all["計入保障"] if hide else pd.Series(True, index=pol_all.index)
    edited = st.data_editor(
        pol_all[mask], num_rows="dynamic", width="stretch", key=f"ed_policies_{hide}",
        column_config={
            "計入保障": st.column_config.CheckboxColumn(default=True),
            "保額": st.column_config.NumberColumn(format="%,.0f"),
            "年繳保費": st.column_config.NumberColumn(format="%,.0f"),
            "險種分類": st.column_config.SelectboxColumn(options=[
                "壽險保障", "保單資產", "長期照顧", "住院醫療", "實支實付", "重大疾病",
                "手術醫療", "意外傷害", "癌症醫療", "失能給付", "其他"]),
            "身分": st.column_config.SelectboxColumn(options=["", "被保險人", "要保人"]),
        })
    ss.policies = pd.concat([edited, pol_all[~mask]]).reset_index(drop=True)
    if not ss.policies.empty:
        inc = ss.policies["計入保障"].map(lambda v: v is True)
        prem = pd.to_numeric(ss.policies.loc[inc, "年繳保費"], errors="coerce")
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("計入保障", f"{int(inc.sum())} 筆")
        m2.metric("全部資料", f"{len(ss.policies)} 筆")
        if prem.notna().any():
            m3.metric("年繳保費合計", f"{prem.sum():,.0f} 元")
            m4.metric("月平均", f"{prem.sum() / 12:,.0f} 元")
            by_type = ss.policies[inc].assign(年繳保費=prem).groupby("險種分類")["年繳保費"].sum()
            if by_type.sum() > 0:
                st.caption("各險種年繳保費")
                st.bar_chart(by_type, horizontal=True, color="#257de0")
        else:
            m3.metric("年繳保費合計", "—")
            st.caption("這份資料沒有保費欄位（公會通報資料不含保費），需要的話請在「年繳保費」欄手動填入。")

# ───────────────────────── ③ 生命保障表 ─────────────────────────
with tabs[2]:
    left, right = st.columns([2, 3])
    with left:
        st.html(nine_grid_html(ss.coverage, ss.client))
    with right:
        st.subheader("已保額度（可修改）")
        st.caption("依保單總覽的險種、險種名稱、保額自動推估，請對照條款修正。")
        if st.button("依保單總覽重新推算", help="會用目前 ② 勾選計入保障的保單重新計算，覆蓋這張表"):
            ss.coverage = estimate_coverage(ss.policies)
            ss.pop("ed_cov", None)
            st.rerun()
        cov_edit = pd.DataFrame([{
            "key": it["key"], "區塊": it["section"], "項目": it["label"], "單位": it["unit"],
            "已保額度": to_number(ss.coverage.get(it["key"])) or 0.0} for it in COVERAGE_ITEMS])
        edited = st.data_editor(
            cov_edit, hide_index=True, width="stretch", height=420, key="ed_cov",
            disabled=["key", "區塊", "項目", "單位"], column_order=["區塊", "項目", "單位", "已保額度"],
            column_config={"已保額度": st.column_config.NumberColumn(format="%,.0f", min_value=0)})
        ss.coverage = {r.key: float(r.已保額度) for r in edited.itertuples()
                       if pd.notna(r.已保額度) and r.已保額度}
    st.subheader("保障明細")
    st.html(life_sheet_html(ss.coverage))

# ───────────────────────── ④ 需求與缺口 ─────────────────────────
with tabs[3]:
    st.subheader("輸入客戶預期需求金額")
    st.caption("預設值是一般建議，請依客戶收入、家庭責任調整；不需要的項目填 0")
    with st.expander("壽險需求快速試算"):
        a, b, c, d = st.columns(4)
        income = a.number_input("年收入", 0, value=800_000, step=100_000)
        years = b.number_input("需保障年數", 0, 40, value=10)
        debt = c.number_input("房貸/負債", 0, value=0, step=100_000)
        edu = d.number_input("子女教育金", 0, value=0, step=100_000)
        suggest = income * years + debt + edu
        st.write(f"建議壽險額度：**{suggest:,.0f} 元**")
        if st.button("套用到『一般身故』需求"):
            ss.needs["death_general"] = suggest
            st.rerun()
    need_df = pd.DataFrame([{
        "key": it["key"], "區塊": it["section"], "項目": it["label"], "單位": it["unit"],
        "已保額度": to_number(ss.coverage.get(it["key"])) or 0.0,
        "需求額度": to_number(ss.needs.get(it["key"], it["need"])) or 0.0} for it in COVERAGE_ITEMS])
    edited = st.data_editor(
        need_df, hide_index=True, width="stretch", height=420, key="ed_needs",
        disabled=["key", "區塊", "項目", "單位", "已保額度"],
        column_order=["區塊", "項目", "單位", "已保額度", "需求額度"],
        column_config={"已保額度": st.column_config.NumberColumn(format="%,.0f"),
                       "需求額度": st.column_config.NumberColumn(format="%,.0f", min_value=0)})
    ss.needs = {r.key: (float(r.需求額度) if pd.notna(r.需求額度) else 0.0) for r in edited.itertuples()}

    cov_df = coverage_frame(ss.coverage, ss.needs)
    gaps = gap_summary(cov_df)
    st.subheader("保障缺口")
    if gaps.empty:
        st.success("目前所有需求項目都已足額 👍")
    else:
        st.dataframe(
            gaps[["區塊", "項目", "單位", "已保額度", "需求額度", "缺口", "達成率"]],
            hide_index=True, width="stretch",
            column_config={
                "已保額度": st.column_config.NumberColumn(format="%,.0f"),
                "需求額度": st.column_config.NumberColumn(format="%,.0f"),
                "缺口": st.column_config.NumberColumn(format="%,.0f"),
                "達成率": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1),
            })

# ───────────────────────── ⑤ 試算趨勢圖 ─────────────────────────
figs = []
with tabs[4]:
    st.subheader("保單價值趨勢（x 軸年齡、y 軸金額）")
    st.caption("圓點＝每十歲與重要年份（投保、繳費期滿、回本點、65 歲）；滑鼠移到線上看每一年數字")
    for name, raw in list(ss.illus_raw.items()):
        with st.container(border=True):
            st.markdown(f"**🟡 {name}：請指定每一欄代表什麼**（照片辨識出數字，但認不出表頭）")
            st.dataframe(raw.head(8), hide_index=True, width="stretch")
            options = ["（不使用）"] + list(ILLUS_COLS)
            guess = ["保單年度", "年齡", "累計保費", "身故保障", "解約金", "帳戶價值", "累計生存金"]
            cols = st.columns(len(raw.columns))
            mapping = {}
            for i, (col, box) in enumerate(zip(raw.columns, cols)):
                default = guess[i] if i < len(guess) else "（不使用）"
                choice = box.selectbox(col, options, index=options.index(default), key=f"map_{name}_{col}")
                if choice != "（不使用）":
                    mapping[col] = choice
            b1, b2 = st.columns(2)
            if b1.button("套用並畫圖", key=f"apply_{name}", type="primary"):
                if len(set(mapping.values())) < len(mapping):
                    st.error("有兩欄選了同一個項目，請修改")
                else:
                    df = normalise_illustration(raw[list(mapping)].rename(columns=mapping), int(insured_age))
                    if df.empty:
                        st.error("至少要有『保單年度』或『年齡』其中一欄")
                    else:
                        ss.illus[name] = df
                        ss.illus_raw.pop(name)
                        st.rerun()
            if b2.button("捨棄", key=f"drop_{name}"):
                ss.illus_raw.pop(name)
                st.rerun()
    if not ss.illus:
        st.info("尚未上傳試算表。可以在 ① 上傳，或在下方手動貼上數字。")
    for name, df in list(ss.illus.items()):
        fig = illustration_chart(df, name)
        figs.append(fig)
        st.plotly_chart(fig, width="stretch")
        with st.expander(f"{name}：重要年份數字 / 修改原始資料"):
            st.dataframe(key_point_table(df), hide_index=True, width="stretch")
            new = st.data_editor(df, num_rows="dynamic", width="stretch", key=f"ed_il_{name}")
            if st.button("更新圖表", key=f"btn_{name}"):
                ss.illus[name] = normalise_illustration(new)
                st.rerun()
            if st.button("刪除這張試算表", key=f"del_{name}"):
                ss.illus.pop(name)
                st.rerun()
    with st.expander("➕ 手動新增一張試算表"):
        nm = st.text_input("保單名稱", key="manual_name")
        tmpl = pd.DataFrame({"保單年度": [1, 2, 3], "年齡": [None, None, None], "累計保費": [None] * 3,
                             "身故保障": [None] * 3, "解約金": [None] * 3, "帳戶價值": [None] * 3,
                             "累計生存金": [None] * 3})
        manual = st.data_editor(tmpl, num_rows="dynamic", key="manual_tbl", width="stretch")
        if st.button("加入") and nm:
            clean = manual.apply(pd.to_numeric, errors="coerce")
            ss.illus[nm] = normalise_illustration(clean, int(insured_age))
            st.rerun()

# ───────────────────────── ⑥ 推薦商品 ─────────────────────────
products = load_products()
recs = recommend(gaps, products) if not gaps.empty else {}
with tabs[5]:
    st.subheader("依缺口推薦商品（元大人壽優先）")
    st.caption("商品資料來自公開新聞稿與保險公司公告，存在 data/products.json，可自行新增其他公司商品。"
               "推薦前請到官網確認仍在售與最新條款。")
    if gaps.empty:
        st.info("沒有缺口，暫無推薦。")
    for sec, prods in recs.items():
        sec_gap = gaps[gaps["區塊"] == sec]
        st.markdown(f"### {sec}　<span style='color:#c62828;font-size:15px'>缺口："
                    + "、".join(f"{r.項目} {fmt_money(r.缺口)}" for r in sec_gap.itertuples())
                    + "</span>", unsafe_allow_html=True)
        if not prods:
            st.warning("商品庫目前沒有此類商品，請到下方公開資訊來源查詢後加入 data/products.json")
        for p in prods:
            with st.container(border=True):
                tag = "⭐ 元大人壽" if p["company"] == "元大人壽" else p["company"]
                st.markdown(f"**{p['name']}**　`{tag}`　繳費年期：{p.get('pay_years', '')}")
                st.markdown("\n".join(f"- {h}" for h in p["highlights"]))
                st.caption(f"來源：{p['source']}（{p.get('verified', '')}）")
    st.divider()
    st.markdown("**公開資訊來源**：" + "　".join(f"[{k}]({v})" for k, v in PUBLIC_SOURCES.items()))

# ───────────────────────── ⑦ 話術 ─────────────────────────
with tabs[6]:
    st.subheader("拜訪話術（業務員專用，不會出現在客戶報告）")
    scripts = build_scripts(ss.client, len(ss.policies), gaps)
    for title, text in scripts:
        st.markdown(f"**{title}**")
        st.info(text)
    st.download_button("下載話術（txt）",
                       "\n\n".join(f"【{t}】\n{x}" for t, x in scripts).encode("utf-8"),
                       file_name=f"{ss.client or '客戶'}_話術.txt")

# ───────────────────────── ⑧ 報告 ─────────────────────────
with tabs[7]:
    st.subheader("下載保單健診分析報告")
    st.caption("下載 HTML 後用瀏覽器開啟，可直接列印或『另存為 PDF』給客戶")
    report = full_report_html(ss.client, ss.policies, ss.coverage, cov_df, gaps, figs, recs,
                              scripts, agent)
    st.download_button("📄 下載報告（HTML）", report.encode("utf-8"), type="primary",
                       file_name=f"{ss.client or '客戶'}_保單健診報告.html", mime="text/html")
    with st.expander("預覽"):
        if hasattr(st, "iframe"):
            st.iframe(report, height=900)
        else:  # 舊版 Streamlit
            st.components.v1.html(report, height=900, scrolling=True)

st.caption("本平台產出內容僅供保障彙整參考，非理賠或契約履行依據，實際保障以保單條款為準。")
