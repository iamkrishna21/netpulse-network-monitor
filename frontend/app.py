import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st

from frontend.client import call
from frontend.pages import console

st.set_page_config(
    page_title="NetPulse · Network console", page_icon="∿", layout="wide", initial_sidebar_state="expanded"
)
st.markdown(
    """<style>
[data-testid="stAppViewContainer"] {background:#0c1119}
[data-testid="stHeader"] {background:transparent}
[data-testid="stSidebar"] {background:#101720;border-right:1px solid #263240}
.block-container {max-width:1470px;padding:2.4rem 2.5rem 3rem}
[data-testid="stSidebarUserContent"] {padding-top:1.5rem}
.np-brand {font:650 1.65rem/1.1 system-ui;letter-spacing:-.07rem;margin:0 0 1.35rem}
.np-brand span {color:#49d9b4;font-size:2rem;vertical-align:-.06rem;margin-right:.35rem}
h1 {font-size:2.3rem;letter-spacing:-.08rem} h2,h3 {letter-spacing:-.035rem}
[data-testid="stMetric"] {background:#131d28}
[data-testid="stMetricValue"] {font-variant-numeric:tabular-nums}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {font-size:.67rem;letter-spacing:.13em;font-weight:700;color:#92a4b9}
@media (max-width:760px){.block-container{padding:3rem 1rem 2rem}}
</style>""",
    unsafe_allow_html=True,
)


def render(title):
    st.title(title)
    if title == "Device Discovery":
        console.discovery()
        return
    if title == "System Configuration":
        console.configuration()
        return
    runs = call("/monitoring/runs")["runs"]
    if not runs:
        console.empty()
        return
    if "new_run_id" in st.session_state:
        st.session_state[f"run-{title}"] = st.session_state.pop("new_run_id")
    a, b = st.columns([3, 2])
    rid = a.selectbox(
        "Monitoring run",
        [r["id"] for r in runs],
        format_func=lambda i: console.run_label(next(r for r in runs if r["id"] == i)),
        key=f"run-{title}",
    )
    limit = b.selectbox(
        "History window",
        [20, 60, 120, 300, 1000],
        index=1,
        format_func=lambda v: f"Last {v} cycles",
        key=f"window-{title}",
    )
    params = {"run_id": rid, "limit": limit}
    if title == "Historical Reports":
        before = st.number_input(
            "End before cycle (optional)", value=None, min_value=1, step=1, placeholder="Latest cycle"
        )
        if before is not None:
            params["before"] = before
    running = next(r["state"] == "running" for r in runs if r["id"] == rid)

    @st.fragment(run_every="5s" if running and title != "Historical Reports" else None)
    def body():
        report = call("/reports", params=params)
        console.heading(report)
        console.VIEWS[title](report)

    body()


icons = [
    "space_dashboard",
    "radar",
    "monitor_heart",
    "show_chart",
    "dns",
    "route",
    "troubleshoot",
    "query_stats",
    "hub",
    "summarize",
    "tune",
]
pages = {
    name: st.Page(
        lambda name=name: render(name),
        title=name,
        url_path=name.lower().replace(" ", "-"),
        icon=f":material/{icon}:",
        default=i == 0,
    )
    for i, (name, icon) in enumerate(zip(console.TITLES, icons))
}
page = st.navigation(list(pages.values()), position="hidden")
with st.sidebar:
    st.markdown('<div class="np-brand"><span>∿</span>NetPulse</div>', unsafe_allow_html=True)
    for group, names in [
        ("WORKSPACE", console.TITLES[:4]),
        ("INVESTIGATION", console.TITLES[4:9]),
        ("MANAGEMENT", console.TITLES[9:]),
    ]:
        st.caption(group)
        for name in names:
            st.page_link(pages[name], label=name)
page.run()
