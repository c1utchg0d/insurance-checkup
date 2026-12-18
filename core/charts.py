"""試算表折線圖：x 軸年齡、y 軸金額，標出每十歲與重要年份。"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

# 固定順序的類別色（色盲友善、已驗證），同一個數列在每張圖都是同一個顏色
SERIES_COLORS = {
    "累計保費": "#8a8f98",   # 中性灰：成本基準線
    "身故保障": "#257de0",
    "解約金": "#f47230",
    "帳戶價值": "#00b894",
    "累計生存金": "#f2a600",
}
SERIES_ORDER = ["身故保障", "解約金", "帳戶價值", "累計生存金", "累計保費"]


def key_points(df: pd.DataFrame) -> dict[float, str]:
    """回傳 {年齡: 說明}：起始、每十歲、繳費期滿、回本點、65 歲、最後一年。"""
    pts: dict[float, str] = {}
    ages = df["年齡"].tolist()
    if not ages:
        return pts
    pts[ages[0]] = "投保"
    for a in ages:
        if a % 10 == 0:
            pts.setdefault(a, f"{int(a)}歲")
    if 65 in ages:
        pts[65] = "65歲退休"
    if "累計保費" in df:
        prem = df["累計保費"].ffill()
        diffs = prem.diff().fillna(prem.iloc[0])
        paying = df.loc[diffs > 0, "年齡"]
        if len(paying) and paying.iloc[-1] < ages[-1]:
            pts[paying.iloc[-1]] = "繳費期滿"
        value = df.get("解約金", df.get("帳戶價值"))
        if value is not None:
            total = value.fillna(0) + df.get("累計生存金", pd.Series(0, index=df.index)).fillna(0)
            be = df.loc[(total >= prem) & (prem > 0), "年齡"]
            if len(be):
                pts[be.iloc[0]] = "回本點"
    pts[ages[-1]] = pts.get(ages[-1], f"{int(ages[-1])}歲")
    return dict(sorted(pts.items()))


def fmt_money(v) -> str:
    from .parsers import to_number
    v = to_number(v)
    if v is None:
        return "-"
    if abs(v) >= 10_000:
        return f"{v / 10_000:,.1f}萬".replace(".0萬", "萬")
    return f"{v:,.0f}"


SPECIAL = ("繳費期滿", "回本點", "65歲退休")


def illustration_chart(df: pd.DataFrame, title: str) -> go.Figure:
    pts = key_points(df)
    ages = df["年齡"].tolist()
    # 數字標籤只標在每十歲與頭尾，特殊年份用虛線標示，避免文字重疊
    label_ages = {a for a, lab in pts.items() if lab not in SPECIAL} | {ages[0], ages[-1]}
    fig = go.Figure()
    series = [c for c in SERIES_ORDER if c in df.columns]
    labelled = [c for c in series if c != "累計保費"][:2]
    for col in series:
        sub = df[["年齡", col]].dropna()
        is_key = sub["年齡"].isin(pts.keys())
        fig.add_trace(go.Scatter(
            x=sub["年齡"], y=sub[col], name=col, mode="lines",
            line=dict(color=SERIES_COLORS[col], width=2,
                      dash="dot" if col == "累計保費" else "solid"),
            hovertemplate=f"{col}：%{{y:,.0f}} 元<extra></extra>",
        ))
        fig.add_trace(go.Scatter(
            x=sub.loc[is_key, "年齡"], y=sub.loc[is_key, col], mode="markers",
            marker=dict(size=9, color=SERIES_COLORS[col], line=dict(color="white", width=2)),
            showlegend=False, hoverinfo="skip",
        ))
        if col in labelled:
            lab = sub[sub["年齡"].isin(label_ages)]
            fig.add_trace(go.Scatter(
                x=lab["年齡"], y=lab[col], mode="text",
                text=[fmt_money(v) for v in lab[col]],
                textposition="top center" if col == labelled[0] else "bottom center",
                textfont=dict(size=11, color="#333"), showlegend=False, hoverinfo="skip",
            ))
    # 特殊年份：虛線 + 上方說明，太靠近的錯開高度
    last_x, level = None, 0
    for age, label in pts.items():
        if label not in SPECIAL:
            continue
        level = level + 1 if last_x is not None and age - last_x < 6 else 0
        last_x = age
        fig.add_vline(x=age, line=dict(color="#bbb", width=1, dash="dash"))
        fig.add_annotation(x=age, y=1.03 + 0.08 * (level % 2), yref="paper",
                           text=f"{label} {int(age)}歲", showarrow=False,
                           font=dict(size=11, color="#555"), bgcolor="rgba(255,255,255,.85)")
    ticks = sorted(label_ages)
    fig.update_layout(
        title=dict(text=title, x=0, font=dict(size=16)),
        hovermode="x unified", template="plotly_white", height=480,
        margin=dict(l=10, r=10, t=100, b=40),
        legend=dict(orientation="h", y=-0.15),
        xaxis=dict(title="年齡（歲）", tickmode="array", tickvals=ticks,
                   ticktext=[str(int(a)) for a in ticks], tickangle=0,
                   showgrid=True, gridcolor="#f0f0f0"),
        yaxis=dict(title="金額（元）", tickformat=",.0f", gridcolor="#f0f0f0", rangemode="tozero"),
    )
    return fig


def key_point_table(df: pd.DataFrame) -> pd.DataFrame:
    pts = key_points(df)
    out = df[df["年齡"].isin(pts.keys())].copy()
    out.insert(0, "重點", out["年齡"].map(pts))
    return out
