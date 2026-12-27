# Generated from the last dashboard cell of Summary_ReportGT.ipynb
import os
from pathlib import Path
import pandas as pd
from dotenv import load_dotenv

load_dotenv(override=True)
HERE = Path(__file__).parent
CSV = os.environ.get("ERP_CSV_PATH", str(HERE / "Test_data.csv"))
try:
    data = pd.read_csv(CSV, encoding="utf-8-sig", low_memory=False)
except UnicodeDecodeError:
    data = pd.read_csv(CSV, encoding="cp1252", low_memory=False)
data.columns = data.columns.str.strip()
data = data.dropna(subset=["FY", "Month_1"]).copy()   # every row with FY and month
data["Total MTS"] = pd.to_numeric(                    # handles "1,234.5"
    data["Total MTS"].astype("string").str.replace(",", "", regex=False).str.strip(),
    errors="coerce")


def tail(s):                     # "F. Sep" -> "Sep"
    return s.astype("string").str.split(".").str[-1].str.strip()


data["Size Bucket"] = tail(data["Size Bucket"])
data["Product"] = tail(data["ProductX"])
name = tail(data["Month_1"]).str[:3].str.title()
# reads "FY 26-27", "FY26-27", "26-27" and "2026-27"
start = data["FY"].astype("string").str.extract(r"(?:20)?(\d{2})\s*[-/\u2013]")[0]
year = pd.to_numeric(start, errors="coerce")
year = (year + name.isin(["Jan", "Feb", "Mar"]).astype(int)).astype("Int64")
data["Month"] = name + "-" + year.astype("string")

# the chatbot reads this cleaned copy, so both pages use the same rows
CLEAN = HERE / "dashboard_data.csv"
data.to_csv(CLEAN, index=False, encoding="utf-8")
os.environ["ERP_CLEAN_CSV"] = str(CLEAN)

# pip install dash plotly openpyxl
import base64
import io
import json
import os
import re
import zipfile
from datetime import datetime

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.offline import get_plotlyjs
from dash import Dash, dcc, html, Input, Output, State, ctx

# ---------------- CONFIG ----------------
VAL = "Total MTS"
CUR_START = 2026           # FY starting April 2026
TARGET_GROWTH = 0.10       # CY target = LY full year +10%
NEUTRAL = 2.0              # growth within +/-2% = neutral (amber)
BANNER_PATH = "Naga_Inner_Banner_1-1140x300.png"   # keep the banner next to this notebook

# palette sampled from your colour image
INK, PINE, SAGE = "#2E1307", "#3D5C52", "#638068"
SAND, ORANGE, BARK = "#D9B893", "#C66518", "#3E3427"
YELLOW = "#FCB81F"                      # Naga banner yellow
PAGE, PAPER, LINE, CREAM = "#F7EFE3", "#FFFDF9", "#E6D5BD", "#F7EFE3"
GOOD, BAD, AMBER = "#2F7D52", "#B3261E", "#D99A00"
FONT = "Nunito, 'Trebuchet MS', 'Segoe UI', sans-serif"

MONTHS = ["Apr", "May", "Jun", "Jul", "Aug", "Sep",
          "Oct", "Nov", "Dec", "Jan", "Feb", "Mar"]
GROW_OPTIONS = {"District": "DISTRICT", "ASM": "TN_GT ASM", "SR": "SR NAME"}
LABEL_W = 1.3              # width of the label column in the chart table
# ----------------------------------------

# ---------- restore original column names if they were lowercased earlier ----------
rename_back = {
    "fy": "FY", "sr_name": "SR NAME", "month_1": "Month_1", "tn_zone": "TN_Zone",
    "db_type": "DB Type", "district": "DISTRICT", "tn_gt_asm": "TN_GT ASM",
    "distributor_code1": "Distributor Code1", "distributor_name": "Distributor Name",
    "status": "Status", "brand": "Brand", "sku_size": "SKU Size",
    "productx": "ProductX", "size_bucket": "Size Bucket",
    "w1": "W1", "w2": "W2", "w3": "W3", "w4": "W4",
    "total_mts": "Total MTS", "product": "Product", "month": "Month",
}
data = data.rename(columns={k: v for k, v in rename_back.items()
                            if k in data.columns})

# ---------- data prep ----------
KEYS = ["DISTRICT", "TN_GT ASM", "SR NAME", "Brand", "Product", "Size Bucket"]
d = data[["Month"] + KEYS + [VAL]].copy()
d = d.astype(object)                       # removes category dtype problems
d[VAL] = pd.to_numeric(d[VAL], errors="coerce").fillna(0)
for c in KEYS:
    d[c] = d[c].fillna("Unknown").astype(str).str.strip()
d["Month"] = d["Month"].astype(str).str.strip()

d["dt"] = pd.to_datetime(d["Month"], format="%b-%y", errors="coerce")
d = d.dropna(subset=["dt"])
d["fy_start"] = d["dt"].dt.year - (d["dt"].dt.month < 4).astype(int)
d["m_idx"] = (d["dt"].dt.month - 4) % 12          # 0 = Apr ... 11 = Mar
sold = d[d[VAL] > 0]
if sold.empty:
    raise ValueError(
        "No sales could be read. FY values: "
        f"{data['FY'].unique()[:5].tolist()}, Month_1 values: "
        f"{data['Month_1'].unique()[:5].tolist()}")
CUR_START = int(sold["fy_start"].max())   # latest FY that has sales
d = d[d["fy_start"].isin([CUR_START, CUR_START - 1])].copy()   # this FY and last FY

_cm = d[d["fy_start"] == CUR_START].groupby("m_idx")[VAL].sum()
DONE = sorted(int(i) for i in _cm[_cm > 0].index)
# DONE = DONE[:-1]   # uncomment to ignore the month that is still running
N_BAL = 12 - len(DONE)
YTD = f"{MONTHS[DONE[0]]}-{MONTHS[DONE[-1]]}"


def lab(i, start):
    year = start if i < 9 else start + 1
    return f"{MONTHS[i]} {str(year)[2:]}"


CUR_LAB = [lab(i, CUR_START) for i in DONE]
PREV_LAB = [lab(i, CUR_START - 1) for i in range(12)]

_mo = d.drop_duplicates("Month").sort_values("dt")
MONTH_LIST = _mo["Month"].tolist()
MONTH_OPTS = (
    [{"label": f"This year to date ({YTD})", "value": "CY_YTD"},
     {"label": f"Last year, same months ({YTD})", "value": "LY_YTD"}]
    + [{"label": m, "value": m} for m in MONTH_LIST])
MONTH_LABEL = {o["value"]: o["label"] for o in MONTH_OPTS}
BRAND_OPTS = ["All"] + sorted(d["Brand"].unique())
DIST_OPTS = ["All"] + sorted(d["DISTRICT"].unique())


# ---------- small helpers ----------
def f1(v):
    return f"{v:,.1f}"


def sg(v):
    return f"{v:+,.1f}"


def pct_txt(q):
    return "n/a" if pd.isna(q) else f"{q:+.1f}%"


def cls_of(p):
    if pd.isna(p):
        return "na"
    if p > NEUTRAL:
        return "pos"
    if p < -NEUTRAL:
        return "neg"
    return "neu"


COLOR = {"pos": GOOD, "neg": BAD, "neu": AMBER, "na": "#888888"}


def colour(p):
    return COLOR[cls_of(p)]


def status(p):
    return {"pos": "▲ Growth", "neg": "▼ Degrowth",
            "neu": "● Neutral", "na": "n/a"}[cls_of(p)]


def lbl(vals):
    return [f"{v:,.0f}" if v > 0 else "" for v in vals]


def filt(district="All", asm="All", sr="All", brand="All", product="All"):
    x = d
    if district != "All":
        x = x[x["DISTRICT"] == district]
    if asm != "All":
        x = x[x["TN_GT ASM"] == asm]
    if sr != "All":
        x = x[x["SR NAME"] == sr]
    if brand != "All":
        x = x[x["Brand"] == brand]
    if product != "All":
        x = x[x["Product"] == product]
    return x


def month_filter(x, month):
    if month == "CY_YTD":
        return x[(x["fy_start"] == CUR_START) & x["m_idx"].isin(DONE)]
    if month == "LY_YTD":
        return x[(x["fy_start"] == CUR_START - 1) & x["m_idx"].isin(DONE)]
    return x[x["Month"] == month]


def r2(v):
    return None if pd.isna(v) else round(float(v), 2)


# ---------- KPI calculation ----------
def kpis(x):
    cur = x[x["fy_start"] == CUR_START]
    prev = x[x["fy_start"] == CUR_START - 1]
    ly_full = prev[VAL].sum()
    ly_ytd = prev[prev["m_idx"].isin(DONE)][VAL].sum()
    cy_ytd = cur[cur["m_idx"].isin(DONE)][VAL].sum()
    var = cy_ytd - ly_ytd
    gr = var / ly_ytd * 100 if ly_ytd > 0 else np.nan
    target = ly_full * (1 + TARGET_GROWTH)
    yet = max(target - cy_ytd, 0)
    ly_bal = ly_full - ly_ytd
    need = (yet / ly_bal - 1) * 100 if (ly_bal > 0 and yet > 0) else np.nan
    per_m = yet / N_BAL if N_BAL > 0 else np.nan
    return dict(ly_full=ly_full, ly_ytd=ly_ytd, cy_ytd=cy_ytd, var=var,
                gr=gr, target=target, yet=yet, ly_bal=ly_bal,
                need=need, per_m=per_m)


def need_txt(k):
    if k["yet"] <= 0:
        return "Achieved"
    return "n/a" if pd.isna(k["need"]) else f"{k['need']:+.1f}%"


def per_txt(k):
    return "n/a" if pd.isna(k["per_m"]) else f1(k["per_m"])


def kpi_items(x):
    k = kpis(x)
    c = cls_of(k["gr"])
    row1 = [
        ("LY Full Year (T)", f1(k["ly_full"]), ""),
        (f"LY YTD ({YTD}) (T)", f1(k["ly_ytd"]), ""),
        (f"CY YTD ({YTD}) (T)", f1(k["cy_ytd"]), ""),
        ("Variance (T)", sg(k["var"]), c),
        ("Growth %", pct_txt(k["gr"]), c),
        ("Status", status(k["gr"]), c),
    ]
    row2 = [
        (f"CY Target (LY +{TARGET_GROWTH:.0%}) (T)", f1(k["target"]), ""),
        ("Yet to Achieve (T)", f1(k["yet"]), "neg" if k["yet"] > 0 else "pos"),
        ("LY Balance Months (T)", f1(k["ly_bal"]), ""),
        ("Growth Needed on Balance", need_txt(k), "neu"),
        (f"Needed per Month (T) x{N_BAL}", per_txt(k), ""),
    ]
    return row1, row2


def kpi_cards(x):
    r1, r2_ = kpi_items(x)

    def cell(it):
        l, v, c = it
        return html.Div([html.Div(l, className="l"),
                         html.Div(v, className=f"v {c}")], className="kpi")
    return [
        html.Div(f"CY vs LY, year to date {YTD}, in tonnes", className="kpi-title"),
        html.Div([cell(i) for i in r1], className="kpi-row"),
        html.Div(f"Target tracker, target is last year's full year +{TARGET_GROWTH:.0%}",
                 className="kpi-title"),
        html.Div([cell(i) for i in r2_], className="kpi-row"),
    ]


# ---------- product-wise table (rows follow the brand drill-down) ----------
def table_level(brand, product):
    if brand == "All":
        return "Brand"
    if product == "All":
        return "Product"
    return "Size Bucket"


FIRST_COL = {"Brand": "Brand", "Product": "Product / Category",
             "Size Bucket": "Size Bucket"}


def product_recs(x, level):
    cur_ytd = x[(x["fy_start"] == CUR_START) & (x["m_idx"].isin(DONE))]
    order = (cur_ytd.groupby(level)[VAL].sum()
             .sort_values(ascending=False).index.tolist())
    others = [p for p in x[level].unique() if p not in order]
    names = order + sorted(others)
    recs = [(p, kpis(x[x[level] == p])) for p in names]
    recs.append(("TOTAL", kpis(x)))
    return [(p, k) for p, k in recs if (k["ly_full"] > 0 or k["cy_ytd"] > 0)]


def product_heads(level):
    return [FIRST_COL[level], "LY Full Year", f"LY YTD ({YTD})", f"CY YTD ({YTD})",
            "Variance (T)", "Growth %", "Status",
            f"CY Target (LY +{TARGET_GROWTH:.0%})", "Yet to Achieve (T)",
            "LY Balance Months (T)", "Growth Needed on Balance",
            "Needed per Month (T)"]


def product_df(x, level):
    rows = []
    for p, k in product_recs(x, level):
        rows.append({
            FIRST_COL[level]: p,
            "LY Full Year (T)": r2(k["ly_full"]),
            f"LY YTD {YTD} (T)": r2(k["ly_ytd"]),
            f"CY YTD {YTD} (T)": r2(k["cy_ytd"]),
            "Variance (T)": r2(k["var"]),
            "Growth %": r2(k["gr"]),
            "Status": status(k["gr"]),
            f"CY Target LY+{TARGET_GROWTH:.0%} (T)": r2(k["target"]),
            "Yet to Achieve (T)": r2(k["yet"]),
            "LY Balance Months (T)": r2(k["ly_bal"]),
            "Growth Needed on Balance %":
                "Achieved" if k["yet"] <= 0 else r2(k["need"]),
            "Needed per Month (T)": r2(k["per_m"]),
        })
    return pd.DataFrame(rows)


def product_table(x, level):
    recs = product_recs(x, level)
    if not recs:
        return html.Div("No data for this selection", className="empty")
    head = html.Tr([html.Th(h) for h in product_heads(level)])
    body = []
    for p, k in recs:
        c = cls_of(k["gr"])
        tds = [html.Td(p), html.Td(f1(k["ly_full"])), html.Td(f1(k["ly_ytd"])),
               html.Td(f1(k["cy_ytd"])),
               html.Td(sg(k["var"]), className=c),
               html.Td(pct_txt(k["gr"]), className=c),
               html.Td(status(k["gr"]), className=c),
               html.Td(f1(k["target"])), html.Td(f1(k["yet"])),
               html.Td(f1(k["ly_bal"])), html.Td(need_txt(k)),
               html.Td(per_txt(k))]
        body.append(html.Tr(tds, className="total" if p == "TOTAL" else ""))
    return html.Div(html.Table([html.Thead(head), html.Tbody(body)],
                               className="tbl"), className="tbl-wrap")


# ---------- trends and growth ----------
def monthly_data(x):
    cur = x[x["fy_start"] == CUR_START]
    prev = x[x["fy_start"] == CUR_START - 1]
    cur_m = cur.groupby("m_idx")[VAL].sum().reindex(range(12), fill_value=0)
    prev_m = prev.groupby("m_idx")[VAL].sum().reindex(range(12), fill_value=0)
    cur_v = [float(cur_m[i]) for i in DONE]
    ly_v = [float(prev_m[i]) for i in DONE]
    diff = [a - b for a, b in zip(cur_v, ly_v)]
    pct = [(a - b) / b * 100 if b > 0 else np.nan for a, b in zip(cur_v, ly_v)]
    return dict(cur_v=cur_v, ly_v=ly_v, diff=diff, pct=pct,
                prev_all=[float(v) for v in prev_m.values])


def growth_data(x, grow_by):
    col = GROW_OPTIONS[grow_by]
    cur = x[(x["fy_start"] == CUR_START) & x["m_idx"].isin(DONE)]
    prev = x[(x["fy_start"] == CUR_START - 1) & x["m_idx"].isin(DONE)]
    cg = cur.groupby(col)[VAL].sum()
    pg = prev.groupby(col)[VAL].sum()
    g = pd.concat([cg.rename("cur"), pg.rename("prev")], axis=1).fillna(0)
    g = g[g["prev"] > 0]
    g["pct"] = (g["cur"] - g["prev"]) / g["prev"] * 100
    return g.sort_values("pct")


def y_max(t):
    return max(max(t["cur_v"] + t["ly_v"] + [0]), max(t["prev_all"]), 1) * 1.2


def base_layout(h, **kw):
    lay = dict(height=h, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
               font=dict(family=FONT, color=INK, size=12),
               margin=dict(l=12, r=12, t=10, b=10), bargap=0.3)
    lay.update(kw)
    return lay


def empty_fig(msg, h=300):
    fig = go.Figure()
    fig.add_annotation(text=msg, showarrow=False, font=dict(size=14, color=PINE))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    fig.update_layout(**base_layout(h))
    return fig


def fig_cy(x):
    """This year bars + last-year line, with the data table aligned under the bars."""
    t = monthly_data(x)
    n = len(CUR_LAB)
    f = LABEL_W / (n + LABEL_W)
    bar = go.Bar(x=CUR_LAB, y=t["cur_v"], name="This year", marker_color=ORANGE,
                 text=lbl(t["cur_v"]), textposition="outside", cliponaxis=False,
                 hovertemplate="%{x}<br>%{y:,.1f} T<extra>This year</extra>")
    line = go.Scatter(x=CUR_LAB, y=t["ly_v"], mode="lines+markers", name="Last year",
                      line=dict(color=PINE, width=3), marker=dict(size=8),
                      hovertemplate="%{x}<br>%{y:,.1f} T<extra>Last year</extra>")
    labels = ["This year (T)", "Last year (T)", "Variance (T)", "Growth %"]
    cells, fills, fonts = [], [], []
    for a, b, dv, q in zip(t["cur_v"], t["ly_v"], t["diff"], t["pct"]):
        cells.append([f1(a), f1(b), sg(dv), pct_txt(q)])
        fills.append(["#FBE9D5", "#E3EEE9", PAPER, PAPER])
        fonts.append([INK, INK, colour(q), colour(q)])
    table = go.Table(
        domain=dict(x=[0, 1], y=[0, 0.36]),
        columnwidth=[LABEL_W] + [1] * n,
        header=dict(values=[""] + CUR_LAB, fill_color=INK,
                    font=dict(color=CREAM, size=12, family=FONT),
                    line_color=INK, align="center", height=26),
        cells=dict(values=[labels] + [list(c) for c in cells],
                   fill_color=[["#EAD7BC"] * 4] + fills,
                   font=dict(color=[[INK] * 4] + fonts, size=12, family=FONT),
                   align=["left"] + ["center"] * n, height=26, line_color=LINE))
    fig = go.Figure([bar, line, table])
    fig.update_layout(**base_layout(
        500, margin=dict(l=12, r=12, t=34, b=10),
        xaxis=dict(type="category", domain=[f, 1], anchor="y", showgrid=False,
                   showticklabels=False),
        yaxis=dict(domain=[0.38, 1], anchor="x", range=[0, y_max(t)], visible=False),
        legend=dict(orientation="h", x=f, y=1.0, xanchor="left", yanchor="bottom"),
        showlegend=True))
    return fig


def fig_ly(x):
    t = monthly_data(x)
    colors = [PINE if i in DONE else "#A9BDB1" for i in range(12)]
    fig = go.Figure(go.Bar(
        x=PREV_LAB, y=t["prev_all"], marker_color=colors,
        text=lbl(t["prev_all"]), textposition="outside", cliponaxis=False,
        hovertemplate="%{x}<br>%{y:,.1f} T<extra>Last year</extra>"))
    fig.update_layout(**base_layout(
        300, xaxis=dict(type="category", showgrid=False),
        yaxis=dict(range=[0, y_max(t)], visible=False), showlegend=False))
    return fig


def fig_growth(x, grow_by):
    g = growth_data(x, grow_by)
    if g.empty:
        return empty_fig("No last-year volume to compare for this selection", 220)
    lo, hi = min(g["pct"].min(), 0), max(g["pct"].max(), 0)
    pad = ((hi - lo) or 1) * 0.14
    fig = go.Figure(go.Bar(
        y=g.index.astype(str).tolist(), x=g["pct"].tolist(), orientation="h",
        marker_color=[colour(q) for q in g["pct"]],
        text=[f"{q:+.1f}%" for q in g["pct"]], textposition="outside",
        cliponaxis=False, customdata=np.c_[g["cur"], g["prev"]].tolist(),
        hovertemplate=("%{y}<br>Growth: %{x:+.1f}%<br>This year: %{customdata[0]:,.1f} T"
                       "<br>Last year: %{customdata[1]:,.1f} T<extra></extra>")))
    fig.add_vline(x=0, line_color=INK, line_width=1)
    fig.update_layout(**base_layout(
        max(260, 28 * len(g) + 70), margin=dict(l=12, r=24, t=10, b=30),
        xaxis=dict(range=[lo - pad, hi + pad], ticksuffix="%", showgrid=True,
                   gridcolor="#EFE3D0", zeroline=False),
        yaxis=dict(type="category", automargin=True), showlegend=False))
    return fig


# ---------- brand explorer: funnel + decision tree ----------
FUN_COLORS = [ORANGE, PINE, SAGE, BARK, SAND]
FUN_TEXT = ["#FFF8EE", "#FFF8EE", "#FFF8EE", "#FFF8EE", INK]


def funnel_fig(g, base, level):
    if len(g) == 0:
        return empty_fig("No data for this selection")
    n = len(g)
    fig = go.Figure(go.Funnel(
        y=[str(i) for i in g.index], x=g.values.tolist(),
        text=[f"{v:,.1f} T  |  {v / base * 100:.1f}%" for v in g.values],
        textinfo="text", textposition="inside",
        textfont=dict(color=[FUN_TEXT[i % 5] for i in range(n)], size=12),
        marker=dict(color=[FUN_COLORS[i % 5] for i in range(n)]),
        connector=dict(fillcolor="#EAD7BC"),
        hovertemplate="%{y}<br>%{x:,.2f} T<extra></extra>"))
    fig.update_layout(**base_layout(
        max(380, 62 * n + 40), margin=dict(l=150, r=20, t=10, b=10)))
    return fig


def tree_fig(y, base):
    t = y.groupby(["Brand", "Product", "Size Bucket"])[VAL].sum().reset_index()
    t = t[t[VAL] > 0].nlargest(40, VAL)
    if t.empty:
        return empty_fig("No data for this selection")

    bsum = t.groupby("Brand")[VAL].sum()
    psum = t.groupby(["Brand", "Product"])[VAL].sum()
    idx, labels, colors = {}, [], []

    def node(key, name, val, color):
        if key not in idx:
            idx[key] = len(labels)
            labels.append(f"{name} | {val:,.1f} T | {val / base * 100:.1f}%")
            colors.append(color)
        return idx[key]

    src, tgt, val = [], [], []
    for (b, p), v in psum.items():
        src.append(node(("b", b), b, bsum[b], ORANGE))
        tgt.append(node(("p", b, p), p, v, PINE))
        val.append(float(v))
    for b, p, s, v in zip(t["Brand"], t["Product"], t["Size Bucket"], t[VAL]):
        src.append(node(("p", b, p), p, psum[(b, p)], PINE))
        tgt.append(node(("s", b, p, s), s, v, SAND))
        val.append(float(v))

    fig = go.Figure(go.Sankey(
        node=dict(label=labels, color=colors, pad=14, thickness=16,
                  line=dict(color=CREAM, width=0.5)),
        link=dict(source=src, target=tgt, value=val,
                  color="rgba(99,128,104,0.32)")))
    fig.update_layout(**base_layout(
        max(450, 22 * len(t) + 60), margin=dict(l=10, r=10, t=10, b=10),
        font=dict(family=FONT, size=11, color=INK)))
    return fig


def explorer_data(x, brand, product, month):
    x = month_filter(x, month)
    base = x[VAL].sum() or 1          # % = share of the selected period's total
    y = x
    if brand != "All":
        y = y[y["Brand"] == brand]
    if product != "All":
        y = y[y["Product"] == product]
    level = table_level(brand, product)
    g = y.groupby(level)[VAL].sum()
    g = g[g > 0].sort_values(ascending=False)
    return y, base, level, g


def explorer(x, brand, product, month):
    y, base, level, g = explorer_data(x, brand, product, month)
    return funnel_fig(g.head(15), base, level), tree_fig(y, base), level


def explorer_dfs(x, brand, product, month):
    y, base, level, g = explorer_data(x, brand, product, month)
    f = g.rename("MTS").reset_index()
    f.columns = [level, "MTS"]
    f["% of period total"] = f["MTS"] / base * 100
    p = (y.groupby(["Brand", "Product", "Size Bucket"])[VAL].sum()
         .reset_index().rename(columns={VAL: "MTS"}))
    p = p[p["MTS"] > 0].sort_values("MTS", ascending=False)
    p["% of period total"] = p["MTS"] / base * 100
    return f.round(2), p.round(2), level


# ---------- export helpers (CSV / Excel) ----------
def summary_df(x):
    k = kpis(x)
    rows = [
        ("LY Full Year (T)", r2(k["ly_full"])),
        (f"LY YTD {YTD} (T)", r2(k["ly_ytd"])),
        (f"CY YTD {YTD} (T)", r2(k["cy_ytd"])),
        ("Variance (T)", r2(k["var"])),
        ("Growth %", r2(k["gr"])),
        ("Status", status(k["gr"])),
        (f"CY Target LY+{TARGET_GROWTH:.0%} (T)", r2(k["target"])),
        ("Yet to Achieve (T)", r2(k["yet"])),
        ("LY Balance Months (T)", r2(k["ly_bal"])),
        ("Growth Needed on Balance %",
         "Achieved" if k["yet"] <= 0 else r2(k["need"])),
        (f"Needed per Month (T) x{N_BAL}", r2(k["per_m"])),
    ]
    return pd.DataFrame(rows, columns=["Metric", "Value"])


def trend_dfs(x, grow_by):
    t = monthly_data(x)
    monthly = pd.DataFrame({
        "Month": CUR_LAB, "CY MTS": t["cur_v"], "LY MTS (same month)": t["ly_v"],
        "Variance (T)": t["diff"], "Growth %": t["pct"]}).round(2)
    last = pd.DataFrame({"Month": PREV_LAB, "LY MTS": t["prev_all"]}).round(2)
    gr = growth_data(x, grow_by).sort_values("pct", ascending=False).reset_index()
    gr.columns = [grow_by, "CY YTD MTS", "LY YTD MTS", "Growth %"]
    return monthly, last, gr.round(2)


def filters_df(district, asm, sr, brand, product, grow_by, month):
    return pd.DataFrame({
        "Filter": ["District", "ASM", "SR", "Brand", "Product / Category",
                   "Growth chart by", "Period (funnel and tree)", "Generated"],
        "Value": [district, asm, sr, brand, product, grow_by,
                  MONTH_LABEL.get(month, month),
                  datetime.now().strftime("%d-%b-%Y %H:%M")]})


def tag_of(*vals):
    parts = [v for v in vals if v != "All"]
    s = "_".join(parts) or "Overall"
    return re.sub(r"[^A-Za-z0-9_-]+", "_", s)[:60]


def send_csv(tables, base):
    if len(tables) == 1:
        df = next(iter(tables.values()))
        return dcc.send_data_frame(df.to_csv, f"{base}.csv", index=False)

    def w(buf):
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for name, df in tables.items():
                z.writestr(f"{name}.csv", df.to_csv(index=False))
    return dcc.send_bytes(w, f"{base}_csv.zip")


def send_xlsx(tables, base):
    from openpyxl.styles import Font, PatternFill, Alignment

    def w(buf):
        with pd.ExcelWriter(buf, engine="openpyxl") as xw:
            for name, df in tables.items():
                sh = re.sub(r"[\[\]\*\?/\\:]", "-", name)[:31]
                df.to_excel(xw, sheet_name=sh, index=False)
                ws = xw.sheets[sh]
                ws.freeze_panes = "A2"
                for cell in ws[1]:
                    cell.font = Font(bold=True, color=CREAM.lstrip("#"))
                    cell.fill = PatternFill("solid", fgColor=INK.lstrip("#"))
                    cell.alignment = Alignment(wrap_text=True, vertical="center")
                for col in ws.columns:
                    width = max(len(str(c.value)) if c.value is not None else 0
                                for c in col)
                    ws.column_dimensions[col[0].column_letter].width = \
                        min(max(width + 2, 12), 42)
    return dcc.send_bytes(w, f"{base}.xlsx")


def deliver(trig, tables, base, fdf):
    if str(trig).endswith("csv"):
        return send_csv(tables, base)
    return send_xlsx({"Filters": fdf, **tables}, base)