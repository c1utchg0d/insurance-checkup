"""HTML 呈現：九宮格、生命保障表、可下載的完整報告。"""
from __future__ import annotations

import html
from datetime import date

import pandas as pd

from .analysis import nine_grid_status
from .categories import COVERAGE_ITEMS, SECTIONS
from .charts import fmt_money
from .parsers import to_number

CSS = """
<style>
.hc-wrap{font-family:"Noto Sans TC","Microsoft JhengHei",sans-serif;color:#222}
.hc-title{font-size:26px;font-weight:700;margin:4px 0 14px}
.hc-title .nm{background:#111;color:#ffd400;padding:2px 12px;border-radius:6px;margin-right:8px}
.hc-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;max-width:420px}
.hc-cell{border-radius:6px;padding:16px 6px 10px;text-align:center;min-height:92px;
         border:3px solid #fff;box-shadow:0 0 0 1px #ccc}
.hc-cell .t{font-size:20px;font-weight:700;letter-spacing:2px}
.hc-cell .s{font-size:11px;margin-top:6px;opacity:.9}
.hc-cell .v{font-size:13px;margin-top:4px;font-weight:600}
.hc-gap{background:#f3f3f3;color:#888;box-shadow:0 0 0 2px #c9c9c9 inset}
.hc-note{font-size:12px;color:#666;margin-top:8px}
.hc-sheet{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:10px}
.hc-box{border:2px solid #3b8a3e;border-radius:6px;padding:0 0 6px}
.hc-box h4{margin:0 0 6px;padding:4px 10px;color:#fff;font-size:15px}
.hc-row{display:flex;justify-content:space-between;padding:2px 10px;font-size:13px;
        border-bottom:1px dashed #ddd}
.hc-row .a{font-variant-numeric:tabular-nums;font-weight:600}
.hc-row.zero .a{color:#bbb;font-weight:400}
table.hc{border-collapse:collapse;width:100%;font-size:13px}
table.hc th,table.hc td{border:1px solid #ddd;padding:5px 8px;text-align:left}
table.hc th{background:#f5f7fa}
table.hc td.num{text-align:right;font-variant-numeric:tabular-nums}
.gap-bad{color:#c62828;font-weight:700}
</style>
"""

SECTION_COLORS = {
    "壽險保障": "#2f5fa7", "保單資產": "#e0742a", "失能給付": "#666666",
}


def _money(v, unit=""):
    """金額格式化；空白、文字、NaN 都不會出錯。認不出數字的文字原樣顯示。"""
    num = to_number(v)
    if num is None:
        text = "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v).strip()
        return html.escape(text) if text else "—"
    if num == 0:
        return "—"
    return f"{num:,.0f}" + (f" {unit}" if unit else "")


def nine_grid_html(coverage: dict, client_name: str = "") -> str:
    cells = []
    for c in nine_grid_status(coverage):
        if c["covered"]:
            style = f'style="background:{c["color"]};color:#fff"'
            cls = "hc-cell"
            val = fmt_money(c["have"])
        else:
            style, cls, val = "", "hc-cell hc-gap", "缺口"
        cells.append(f'<div class="{cls}" {style}><div class="t">{c["name"]}</div>'
                     f'<div class="s">*{c["indicator"]}</div><div class="v">{val}</div></div>')
    nm = html.escape(client_name or "客戶")
    return (f'{CSS}<div class="hc-wrap"><div class="hc-title"><span class="nm">{nm}</span>生命保障表'
            f'<span style="font-size:13px;color:#777">（新台幣）</span></div>'
            f'<div class="hc-grid">{"".join(cells)}</div>'
            f'<div class="hc-note">＊各格對應的保障項目指標；灰色格子代表保障缺口</div></div>')


def life_sheet_html(coverage: dict) -> str:
    boxes = []
    for sec in SECTIONS:
        color = SECTION_COLORS.get(sec, "#3b8a3e")
        rows = []
        for it in (i for i in COVERAGE_ITEMS if i["section"] == sec):
            v = to_number(coverage.get(it["key"])) or 0
            rows.append(f'<div class="hc-row{" zero" if not v else ""}"><span>{it["label"]}</span>'
                        f'<span class="a">{_money(v)}</span></div>')
        boxes.append(f'<div class="hc-box" style="border-color:{color}">'
                     f'<h4 style="background:{color}">{sec}</h4>{"".join(rows)}</div>')
    return f'{CSS}<div class="hc-wrap hc-sheet">{"".join(boxes)}</div>'


def df_to_html(df: pd.DataFrame, money_cols=()) -> str:
    head = "".join(f"<th>{html.escape(str(c))}</th>" for c in df.columns)
    body = []
    for _, r in df.iterrows():
        tds = []
        for c in df.columns:
            v = r[c]
            if c in money_cols:
                cls = "num gap-bad" if c == "缺口" and (to_number(v) or 0) > 0 else "num"
                tds.append(f'<td class="{cls}">{_money(v)}</td>')
            elif c == "達成率":
                rate = to_number(v)
                tds.append(f'<td class="num">{"—" if rate is None else f"{rate:.0%}"}</td>')
            else:
                tds.append(f"<td>{html.escape('' if v is None or (isinstance(v, float) and pd.isna(v)) else str(v))}</td>")
        body.append("<tr>" + "".join(tds) + "</tr>")
    return f'<table class="hc"><tr>{head}</tr>{"".join(body)}</table>'


def full_report_html(client_name: str, policies: pd.DataFrame, coverage: dict,
                     cov_df: pd.DataFrame, gaps: pd.DataFrame, figs: list,
                     recs: dict, scripts: list[tuple[str, str]], agent: str = "") -> str:
    parts = [f"<!DOCTYPE html><html lang='zh-Hant'><head><meta charset='utf-8'>"
             f"<title>{html.escape(client_name)} 保單健診報告</title>"
             f"{CSS}<style>body{{max-width:1100px;margin:24px auto;padding:0 16px}}"
             "h2{border-left:6px solid #2f5fa7;padding-left:10px;margin-top:36px}</style></head>"
             "<body class='hc-wrap'>"]
    parts.append(f"<h1>{html.escape(client_name or '客戶')} 保單健診分析報告</h1>"
                 f"<p>製表日期：{date.today():%Y/%m/%d}　{('服務人員：' + html.escape(agent)) if agent else ''}</p>")
    parts.append("<h2>一、保單總覽</h2>")
    pol = policies
    if "計入保障" in pol.columns:
        pol = pol[pol["計入保障"].map(lambda v: v is True or str(v) in ("True", "true", "1"))]
    show_cols = [c for c in ("保險公司", "商品名稱", "險種分類", "險種名稱", "主/附約", "保額",
                             "年繳保費", "繳費年期", "生效日") if c in pol.columns]
    pol = pol[show_cols]
    # 整欄都是空的就不顯示
    pol = pol[[c for c in show_cols
               if pol[c].map(lambda x: to_number(x) if c in ("保額", "年繳保費") else str(x or "").strip()).any()]]
    parts.append(df_to_html(pol, money_cols=("保額", "年繳保費")))
    if "年繳保費" in pol:
        total = sum(to_number(x) or 0 for x in pol["年繳保費"])
        parts.append(f"<p>年繳保費合計：<b>{total:,.0f}</b> 元</p>")
    parts.append("<h2>二、生命保障表</h2>")
    parts.append(nine_grid_html(coverage, client_name))
    parts.append("<br>" + life_sheet_html(coverage))
    parts.append("<h2>三、需求對照與保障缺口</h2>")
    show = cov_df[cov_df["需求額度"] > 0][["區塊", "項目", "單位", "已保額度", "需求額度", "缺口", "達成率"]]
    parts.append(df_to_html(show, money_cols=("已保額度", "需求額度", "缺口")))
    if figs:
        parts.append("<h2>四、保單價值趨勢（依試算表）</h2>")
        # 第一張圖內嵌 plotly.js，報告離線也能開
        for i, fig in enumerate(figs):
            parts.append(fig.to_html(full_html=False, include_plotlyjs=(i == 0)))
    parts.append("<h2>五、建議補強商品</h2>")
    for sec, prods in recs.items():
        parts.append(f"<h3>{sec}</h3>")
        if not prods:
            parts.append("<p>（商品庫暫無此類商品，請至元大人壽官網或壽險公會查詢）</p>")
        for p in prods:
            lis = "".join(f"<li>{html.escape(h)}</li>" for h in p["highlights"])
            parts.append(f"<p><b>{html.escape(p['name'])}</b>　繳費年期：{p.get('pay_years', '')}"
                         f"<ul>{lis}</ul><small>資料來源：<a href='{p['source']}'>{p['source']}</a></small></p>")
    parts.append("<p style='font-size:12px;color:#888;margin-top:40px'>本報告僅供保障彙整參考，"
                 "非理賠或契約履行之依據，實際保障內容以保單條款為準。商品資訊以保險公司公告為準。</p>")
    parts.append("</body></html>")
    return "".join(parts)
