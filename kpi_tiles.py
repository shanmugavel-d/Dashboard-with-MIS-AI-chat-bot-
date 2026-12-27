"""KPI tiles with mini charts, drawn with HTML and SVG."""
from base64 import b64encode
from html import escape

import streamlit as st

import dashboard_logic as L

TEAL, BLUE, GREEN, RED, DIM = "#242F49", "#FFA586", "#2F7350", "#B51A2B", "#384358"
COLOURS = [BLUE, TEAL, "#B51A2B", "#541A2E"]

CSS = """<style>
.board{display:grid;
 grid-template-columns:repeat(auto-fit,minmax(215px,1fr));gap:10px;color:#181E2F}
.tile{background:#fff;border:1px solid #E6E1E5;box-shadow:0 4px 12px rgba(101,113,102,.14);
 border-top:5px solid #B51A2B;border-radius:14px;padding:10px 12px;min-height:128px;
 display:flex;flex-direction:column;justify-content:space-between}
.tile h4{margin:0;padding:0;font-size:12px;letter-spacing:.6px;color:#242F49}
.mid{display:flex;justify-content:space-between;align-items:center;gap:10px}
.num{font-size:22px;font-weight:700;color:#181E2F;white-space:nowrap}
.sub{font-size:11px;color:#242F49}
.chart{flex:1;max-width:55%}
.chart img{width:100%;height:62px}
.foot{font-size:10px;font-weight:700;letter-spacing:.8px;color:#242F49}
.tile:nth-child(3n+2){border-top-color:#FFA586}
.tile:nth-child(3n){border-top-color:#242F49}
</style>"""


def svg(body, width=120, height=70, stretch=True):
    ratio = "none" if stretch else "xMidYMid meet"
    image = ('<svg xmlns="http://www.w3.org/2000/svg" '
             f'viewBox="0 0 {width} {height}" preserveAspectRatio="{ratio}">{body}</svg>')
    # st.html removes inline SVG, so the chart is embedded as an image
    data = b64encode(image.encode()).decode()
    return f'<img alt="" src="data:image/svg+xml;base64,{data}">'


def area(values):
    values = list(values) or [0]
    if len(values) == 1:
        values *= 2
    low, high = min(min(values), 0), max(max(values), 0)
    span = (high - low) or 1
    step = 120 / (len(values) - 1)
    points = " ".join(f"{i * step:.1f},{66 - (v - low) / span * 60:.1f}"
                      for i, v in enumerate(values))
    return svg(f'<polygon points="0,70 {points} 120,70" fill="{TEAL}" opacity=".18"/>'
               f'<polyline points="{points}" fill="none" stroke="{TEAL}" '
               'stroke-width="2.5"/>')


def columns(values):
    values = list(values) or [0]
    high = max(max(values), 0) or 1
    width = 120 / len(values)
    return svg("".join(
        f'<rect x="{i * width + 1:.1f}" y="{70 - max(v, 0) / high * 66:.1f}" '
        f'width="{width - 3:.1f}" height="{max(v, 0) / high * 66:.1f}" rx="2" '
        f'fill="{TEAL if i % 2 else BLUE}"/>' for i, v in enumerate(values)))


def donut(shares):
    total = sum(shares) or 1
    start, rings = 25.0, ""
    for share, colour in zip(shares, COLOURS):
        part = share / total * 100
        rings += (f'<circle cx="21" cy="21" r="15.9" fill="none" stroke="{colour}" '
                  f'stroke-width="7" stroke-dasharray="{part:.1f} {100 - part:.1f}" '
                  f'stroke-dashoffset="{start:.1f}"/>')
        start -= part
    return svg(rings, 42, 42, stretch=False)


def gauge(percent):
    done = min(max(percent, 0), 100)
    arc = "M10,60 A50,50 0 0 1 110,60"
    return svg(
        f'<path d="{arc}" fill="none" stroke="#E6E1E5" stroke-width="12"/>'
        f'<path d="{arc}" fill="none" stroke="{TEAL}" stroke-width="12" '
        f'pathLength="100" stroke-dasharray="{done:.1f} 100"/>', stretch=False)


def bars(pairs):
    high = max((v for _, v in pairs), default=0) or 1
    return "".join(
        '<div style="display:flex;align-items:center;gap:8px;font-size:11px">'
        f'<span style="width:34%;overflow:hidden;white-space:nowrap">{escape(str(n))}</span>'
        '<div style="flex:1"><div style="height:9px;border-radius:5px;'
        f'width:{max(v, 0) / high * 100:.0f}%;background:{BLUE}"></div></div>'
        f'<span>{v:,.0f}</span></div>' for n, v in pairs)


def tile(title, value, note, chart, foot, colour=DIM):
    return (f'<div class="tile"><h4>{title}</h4><div class="mid"><div>'
            f'<div class="num">{value}</div>'
            f'<div class="sub" style="color:{colour}">{note}</div></div>'
            f'<div class="chart">{chart}</div></div>'
            f'<div class="foot">{foot}</div></div>')


def render(x):
    k = L.kpis(x)
    cy = x[x["fy_start"] == L.CUR_START]
    ly = x[x["fy_start"] == L.CUR_START - 1]
    cy_month = cy.groupby("m_idx")[L.VAL].sum().reindex(L.DONE, fill_value=0)
    ly_month = ly.groupby("m_idx")[L.VAL].sum()
    ly_same = ly_month.reindex(L.DONE, fill_value=0)
    trend = GREEN if k["var"] >= 0 else RED
    arrow = "▲" if k["var"] >= 0 else "▼"
    done = k["cy_ytd"] / k["target"] * 100 if k["target"] > 0 else 0

    sr_cy = cy[cy[L.VAL] > 0]["SR NAME"].nunique()
    sr_all = x["SR NAME"].nunique()
    brands = cy.groupby("Brand")[L.VAL].sum().sort_values(ascending=False)
    mix = list(brands.head(3).items())
    if len(brands) > 3:
        mix.append(("Others", brands.iloc[3:].sum()))
    total = sum(v for _, v in mix) or 1
    legend = "<br>".join(
        f'<span style="color:{c}">●</span> {escape(str(n))} {v / total:.0%}'
        for (n, v), c in zip(mix, COLOURS))
    districts = cy.groupby("DISTRICT")[L.VAL].sum().nlargest(4)

    tiles = [
        tile(f"CY SALES ({L.YTD})", f"{L.f1(k['cy_ytd'])} T",
             f"{arrow} {L.pct_txt(k['gr'])} vs LY", area(cy_month), "SALES", trend),
        tile("LY FULL YEAR", f"{L.f1(k['ly_full'])} T",
             f"Same period: {L.f1(k['ly_ytd'])} T", columns(ly_month), "LAST YEAR"),
        tile("VARIANCE VS LY", f"{L.sg(k['var'])} T", L.status(k["gr"]),
             area(cy_month - ly_same), "GROWTH", trend),
        tile("TARGET ACHIEVED", f"{done:.1f}%", f"Target {L.f1(k['target'])} T",
             gauge(done), "TARGET"),
        tile("YET TO ACHIEVE", f"{L.f1(k['yet'])} T",
             f"Growth needed: {L.need_txt(k)}<br>LY balance: {L.f1(k['ly_bal'])} T",
             gauge(100 - done), "BALANCE"),
        tile("NEEDED PER MONTH", f"{L.per_txt(k)} T",
             f"Average so far: {L.f1(cy_month.mean())} T<br>{L.N_BAL} months left",
             columns(cy_month), "RUN RATE"),
        tile("ACTIVE SRs", f"{sr_cy}", f"of {sr_all} with records",
             donut([sr_cy, max(sr_all - sr_cy, 0)]), "SALES TEAM"),
        tile("BRAND MIX", f"{len(brands)}", legend or "No sales",
             donut([v for _, v in mix]), "BRANDS"),
        ('<div class="tile"><h4>TOP DISTRICTS (T)</h4>'
         f'{bars(list(districts.items()))}<div class="foot">DISTRICTS</div></div>'),
    ]
    st.html(CSS + '<div class="board">' + "".join(tiles) + "</div>")