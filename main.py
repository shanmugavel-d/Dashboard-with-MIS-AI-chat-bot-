import io
from html import escape

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Sales performance", layout="wide")

import dashboard_logic as L
import kpi_tiles

# ---------- theme ----------
BG, CARD, EDGE = "#F7F5F6", "#FFFFFF", "#E6E1E5"
TEAL, BLUE, INK, DIM = "#242F49", "#FFA586", "#181E2F", "#384358"
GOOD, BAD, PAPER = "#2F8057", "#C34E4E", CARD

# repaint the notebook charts for a dark page
L.INK, L.PINE, L.SAGE, L.BARK, L.SAND = INK, TEAL, DIM, BLUE, EDGE
L.ORANGE, L.CREAM, L.PAPER, L.LINE = BLUE, CARD, CARD, EDGE
L.COLOR.update(pos=GOOD, neg=BAD, neu="#9A6B00")
L.GOOD, L.BAD = GOOD, BAD
L.FUN_COLORS = [TEAL, BLUE, "#B51A2B", "#384358", "#541A2E"]
L.FUN_TEXT = [CARD, INK, CARD, CARD, CARD]

st.markdown(f"""<style>
.stApp {{background:{BG}; color:{INK};}}
header[data-testid="stHeader"] {{background:transparent;}}
section[data-testid="stSidebar"] {{background:#181E2F;}}
section[data-testid="stSidebar"] * {{color:white;}}
section[data-testid="stSidebar"] button[kind="secondary"] {{background:transparent;
  border-color:#FFA586;}}
.block-container {{padding:3rem 1.5rem 2rem; max-width:1500px;}}
.hero {{background:linear-gradient(115deg,#181E2F,#541A2E); border:1px solid {EDGE};
  border-bottom:4px solid #FFA586; border-radius:14px; padding:14px 22px;
  text-align:center; margin-bottom:6px;}}
.hero h1 {{color:white; font-size:24px; margin:0; padding:0; letter-spacing:2px;
  text-transform:uppercase;}}
.hero p {{margin:4px 0 0; color:#FFD9CC; font-size:13px;}}
div[data-testid="stVerticalBlockBorderWrapper"] {{border-color:{EDGE};}}
.wrap {{overflow-x:auto; background:{CARD}; border:1px solid {EDGE};
  border-radius:14px; padding:8px;}}
table.t {{width:100%; border-collapse:collapse; font-size:13px; color:{INK};}}
.t th {{background:{TEAL}; color:white; padding:10px; text-align:right;}}
.t td {{white-space:nowrap; padding:8px 10px; text-align:right; border:0; border-bottom:1px solid {EDGE};}}
.t th:first-child, .t td:first-child {{text-align:left;}}
.t tr:last-child td {{background:#FFE6DD; font-weight:700;}}
.t td.pos {{color:{GOOD};}} .t td.neg {{color:{BAD};}}
</style>""", unsafe_allow_html=True)


def hero(title, subtitle):
    st.markdown(f'<div class="hero"><h1>{title}</h1><p>{subtitle}</p></div>',
                unsafe_allow_html=True)


def html_table(x, level):
    head = "".join(f"<th>{escape(h)}</th>" for h in L.product_heads(level))
    rows = ""
    for name, k in L.product_recs(x, level):
        c = L.cls_of(k["gr"])
        values = [
            (escape(str(name)), ""), (L.f1(k["ly_full"]), ""),
            (L.f1(k["ly_ytd"]), ""), (L.f1(k["cy_ytd"]), ""),
            (L.sg(k["var"]), c), (L.pct_txt(k["gr"]), c), (L.status(k["gr"]), c),
            (L.f1(k["target"]), ""), (L.f1(k["yet"]), ""), (L.f1(k["ly_bal"]), ""),
            (L.need_txt(k), ""), (L.per_txt(k), "")]
        rows += "<tr>" + "".join(f'<td class="{s}">{v}</td>' for v, s in values) + "</tr>"
    st.markdown(f'<div class="wrap"><table class="t"><thead><tr>{head}</tr></thead>'
                f'<tbody>{rows}</tbody></table></div>', unsafe_allow_html=True)


def plot(fig, title):
    fig.update_layout(paper_bgcolor=PAPER, plot_bgcolor=PAPER)
    for trace in fig.data:
        if trace.type == "table":       # table under the monthly bars
            rows = len(trace.cells.fill.color[0])
            trace.cells.fill.color = [["#F1ECEF"] * rows] + [[CARD] * rows] * 3
            trace.cells.font.color = INK
            trace.header.fill.color = TEAL
            trace.header.font.color = CARD
        if trace.type == "funnel":
            trace.connector.fillcolor = EDGE
        if trace.type == "sankey":
            trace.link.color = "rgba(255,165,134,0.45)"
    with st.container(border=True):
        st.markdown(f"**{title}**")
        st.plotly_chart(fig, width="stretch", theme=None)


def options(frame, column):
    return ["All"] + sorted(frame[column].unique())


def reset_filters():
    for key in ("district", "asm", "sr", "brand", "product"):
        st.session_state[key] = "All"


def tracker(x):
    k = L.kpis(x)
    done = k["cy_ytd"] / k["target"] * 100 if k["target"] > 0 else 0
    expected = len(L.DONE) / 12 * 100
    colour = (GOOD if done >= expected
              else "#C18A28" if done >= expected * 0.9 else BAD)
    st.html(
        f'<div style="background:white;border:1px solid {EDGE};border-radius:15px;'
        f'padding:18px 22px;color:{INK}">'
        f'<div style="display:flex;justify-content:space-between">'
        f'<b>Annual target achievement: {done:.1f}%</b>'
        f'<b>Remaining: {k["yet"]:,.1f} T</b></div>'
        '<div style="height:12px;background:#F1ECEF;border-radius:20px;margin:12px 0 8px">'
        f'<div style="height:12px;border-radius:20px;background:{colour};'
        f'width:{min(max(done, 0), 100):.1f}%"></div></div>'
        f'<div style="font-size:12px;color:{DIM}">Achieved {k["cy_ytd"]:,.1f} T of '
        f'{k["target"]:,.1f} T. Even monthly pace would be {expected:.0f}%.</div></div>')


def dashboard():
    now, last = L.CUR_START % 100, (L.CUR_START - 1) % 100
    hero("Sales performance review",
         f"FY {now}-{now + 1} compared with FY {last}-{last + 1}, "
         f"{L.YTD} year to date, in tonnes")

    body, side = st.columns([4.2, 1], gap="medium")
    with side, st.container(border=True):
        st.markdown("**REPORT FILTERS**")
        district = st.selectbox("District", options(L.d, "DISTRICT"), key="district")
        asm = st.selectbox("ASM", options(L.filt(district), "TN_GT ASM"), key="asm")
        sr = st.selectbox("SR", options(L.filt(district, asm), "SR NAME"), key="sr")
        brand = st.selectbox("Brand", options(L.d, "Brand"), key="brand")
        product = st.selectbox("Product", options(L.filt(brand=brand), "Product"), key="product")
        st.button("Reset filters", on_click=reset_filters, width="stretch")
    with body:
        report(district, asm, sr, brand, product)


def report(district, asm, sr, brand, product):
    x = L.filt(district, asm, sr, brand, product)
    if x.empty:
        st.warning("No sales data available for the selected filters.")
        return
    kpi_tiles.render(x)
    tracker(x)

    level = L.table_level(brand, product)
    table_data = x if level == "Size Bucket" else L.filt(district, asm, sr, brand)

    tab1, tab2, tab3, tab4 = st.tabs(
        ["Performance table", "Monthly trend", "Growth", "Brand mix"])
    with tab1:
        html_table(table_data, level)
    with tab2:
        plot(L.fig_cy(x), "This year vs last year")
        plot(L.fig_ly(x), "Last year by month")
    with tab3:
        grow_by = st.radio("Compare by", list(L.GROW_OPTIONS), horizontal=True)
        plot(L.fig_growth(x, grow_by), f"Growth by {grow_by}")
    with tab4:
        month = st.selectbox("Period", [o["value"] for o in L.MONTH_OPTS],
                             format_func=L.MONTH_LABEL.get)
        funnel, tree, mix_level = L.explorer(x, brand, product, month)
        left, right = st.columns([2, 3])
        with left:
            plot(funnel, f"{mix_level} contribution")
        with right:
            plot(tree, "Brand, product and size flow")

    monthly, last_year, growth = L.trend_dfs(x, grow_by)
    sheets = {"Summary": L.summary_df(x), "Products": L.product_df(table_data, level),
              "Monthly": monthly, "Last year": last_year, "Growth": growth}
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for sheet, frame in sheets.items():
            frame.to_excel(writer, sheet_name=sheet, index=False)
    st.download_button("Download Excel report", buffer.getvalue(),
                       file_name="sales_report.xlsx")


def chatbot():
    hero("Sales assistant", "Ask for Total MTS by district, brand, product or SR")
    try:
        from chat_core import run_question, show
    except ImportError as exc:
        st.error(f"The chatbot could not start: {exc}")
        return
    history = st.session_state.setdefault("history", [])
    for i, (question, result) in enumerate(history):
        st.chat_message("user").write(question)
        with st.chat_message("assistant"):
            show(result, key=f"download_{i}")

    question = st.chat_input("Example: Show district-wise Total MTS")
    if question:
        st.chat_message("user").write(question)
        with st.chat_message("assistant"):
            with st.spinner("Reading your data..."):
                try:
                    result = run_question(question)
                except Exception as exc:
                    result = {"error": f"{type(exc).__name__}: {exc}"}
            show(result, key=f"download_{len(history)}")
        history.append((question, result))


def set_page(page):
    st.session_state.page = page


st.sidebar.markdown("## SALES360")
st.sidebar.caption(f"Management analytics | FY {L.CUR_START}-{(L.CUR_START + 1) % 100:02d}")
current = st.session_state.setdefault("page", "Dashboard")
for name in ("Dashboard", "Chatbot"):
    st.sidebar.button(name, on_click=set_page, args=(name,), width="stretch",
                      type="primary" if current == name else "secondary")
if current == "Dashboard":
    dashboard()
else:
    chatbot()