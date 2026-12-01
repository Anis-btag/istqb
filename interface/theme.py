"""Visual theme for TestIT: CSS (hover effects, cards, sidebar) and small HTML helpers."""
from __future__ import annotations

import html

import streamlit as st

from branding import ACCENT, ACCENT_DARK, ACCENT_LIGHT, APP_NAME, TAGLINE, logo_data_uri

STATUS_ICON = {"PASS": "✅", "FAIL": "❌", "BLOCKED": "⛔", "ERROR": "⚠️"}
STATUS_COLOR = {"PASS": "#16a34a", "FAIL": "#dc2626", "BLOCKED": "#d97706", "ERROR": "#7c3aed"}
SEV_ICON = {"Critical": "🟥", "Major": "🟧", "Minor": "🟨", "Low": "🟦"}

NAV_ICONS = {
    "Dashboard": "🏠", "Requirements": "📋", "Test Case Generation": "✨", "Generated Test Cases": "🧪",
    "Website Test Execution": "🚀", "Execution Results": "📊", "Bug Reports": "🐞", "Report History": "🗂️", "Settings": "⚙️",
}
PAGE_HELP = {
    "Dashboard": "Your project at a glance.",
    "Requirements": "Describe what the website must do: user stories and acceptance criteria.",
    "Test Case Generation": "Let the local AI write ISTQB test cases and check that every criterion is covered.",
    "Generated Test Cases": "Review, edit and clean up the test cases before running them.",
    "Website Test Execution": "Give a website address, translate the steps into robot actions, and run them.",
    "Execution Results": "See what passed or failed, open reports, and review failures.",
    "Bug Reports": "Confirmed bugs as professional reports. Search, update and export.",
    "Report History": "Every report you opened or exported.",
    "Settings": "Tester name, project info, and connection checks.",
}

CSS = f"""
<style>
:root {{ --accent:{ACCENT}; --accent-dark:{ACCENT_DARK}; --accent-light:{ACCENT_LIGHT}; --ink:#26201C; --muted:#6f655e;
         --card:#ffffff; --line:#eadfd7; --radius:14px; --ease:cubic-bezier(.2,.8,.2,1); }}
html, body, [class*="css"] {{ font-family: "Segoe UI", Inter, system-ui, -apple-system, sans-serif; }}
.block-container {{ padding-top: 1.6rem; max-width: 1240px; animation: tit-fade .45s var(--ease); }}
@keyframes tit-fade {{ from {{ opacity:0; transform: translateY(8px); }} to {{ opacity:1; transform:none; }} }}
header[data-testid="stHeader"] {{ background: transparent; }}
#MainMenu, footer {{ visibility: hidden; }}

/* ---------- sidebar ---------- */
section[data-testid="stSidebar"] {{ background: linear-gradient(180deg,#201a16 0%,#2b221c 100%); border-right: none; }}
section[data-testid="stSidebar"] * {{ color:#f3e9e2; }}
.tit-brand {{ display:flex; align-items:center; gap:12px; padding:6px 4px 14px; }}
.tit-brand img {{ width:46px; height:46px; border-radius:12px; box-shadow:0 6px 18px rgba(0,0,0,.35); transition: transform .35s var(--ease); }}
.tit-brand:hover img {{ transform: rotate(-6deg) scale(1.08); }}
.tit-brand b {{ font-size:1.35rem; letter-spacing:.3px; display:block; line-height:1.1; }}
.tit-brand span {{ font-size:.72rem; opacity:.65; }}
section[data-testid="stSidebar"] div[role="radiogroup"] {{ gap:4px; align-items:stretch !important; width:100%; }}
section[data-testid="stSidebar"] div[role="radiogroup"] > div {{ width:100% !important; }}
section[data-testid="stSidebar"] label[data-testid="stRadioOption"] {{
    width:100% !important; box-sizing:border-box; padding:10px 12px; border-radius:11px; cursor:pointer; border-left:3px solid transparent;
    transition: background .2s var(--ease), transform .2s var(--ease), border-color .2s, box-shadow .2s; }}
section[data-testid="stSidebar"] label[data-testid="stRadioOption"]:hover {{ background: rgba(255,255,255,.1); transform: translateX(6px); border-left-color: rgba(255,255,255,.45); }}
section[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"] {{
    background: linear-gradient(90deg, rgba(188,63,5,1), rgba(224,86,27,.75)); border-left-color:#ffd2bd; box-shadow: 0 6px 16px rgba(188,63,5,.4); }}
section[data-testid="stSidebar"] label[data-testid="stRadioOption"] > div > div:first-child {{ display:none; }}
section[data-testid="stSidebar"] label[data-testid="stRadioOption"] p {{ font-size:.98rem; font-weight:500; margin:0; }}
section[data-testid="stSidebar"] hr {{ border-color: rgba(255,255,255,.12); }}

/* ---------- page header ---------- */
.tit-hero {{ display:flex; align-items:center; gap:18px; padding:22px 26px; margin-bottom:20px; border-radius:18px; color:#fff;
    background: radial-gradient(1200px 300px at 90% -40%, rgba(255,255,255,.22), transparent 60%), linear-gradient(120deg, var(--accent-dark), var(--accent) 55%, #e0561b);
    box-shadow: 0 14px 34px rgba(188,63,5,.28); transition: transform .3s var(--ease), box-shadow .3s var(--ease); }}
.tit-hero:hover {{ transform: translateY(-2px); box-shadow: 0 20px 40px rgba(188,63,5,.34); }}
.tit-hero .ico {{ font-size:2.1rem; background: rgba(255,255,255,.18); border-radius:14px; width:62px; height:62px; display:flex; align-items:center; justify-content:center; }}
.tit-hero h1 {{ margin:0; font-size:1.75rem; color:#fff; padding:0; }}
.tit-hero p {{ margin:2px 0 0; opacity:.9; font-size:.98rem; }}

/* ---------- cards ---------- */
.tit-grid {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap:14px; margin: 6px 0 18px; }}
.tit-card {{ background:var(--card); border:1px solid var(--line); border-radius:var(--radius); padding:16px 18px; position:relative; overflow:hidden;
    transition: transform .25s var(--ease), box-shadow .25s var(--ease), border-color .25s; }}
.tit-card::before {{ content:""; position:absolute; left:0; top:0; bottom:0; width:4px; background:var(--c, var(--accent)); transition: width .25s var(--ease); }}
.tit-card:hover {{ transform: translateY(-4px); box-shadow: 0 14px 30px rgba(60,30,10,.13); border-color: var(--c, var(--accent)); }}
.tit-card:hover::before {{ width:8px; }}
.tit-card .lbl {{ padding-right:30px; color:var(--muted); font-size:.82rem; text-transform:uppercase; letter-spacing:.6px; }}
.tit-card .val {{ font-size:2rem; font-weight:700; color:var(--ink); line-height:1.15; }}
.tit-card .ico {{ position:absolute; right:14px; top:12px; font-size:1.5rem; opacity:.85; transition: transform .3s var(--ease); }}
.tit-card:hover .ico {{ transform: scale(1.25) rotate(-8deg); }}
.tit-step {{ --c: var(--accent); }} .tit-step span {{ line-height:1.35; display:block; }}
.tit-step .num {{ display:inline-flex; width:28px; height:28px; border-radius:50%; background:var(--accent); color:#fff; align-items:center; justify-content:center; font-weight:700; margin-bottom:8px; }}
.tit-step b {{ display:block; color:var(--ink); }} .tit-step span {{ color:var(--muted); font-size:.88rem; }}
.tit-bar {{ display:flex; height:14px; border-radius:99px; overflow:hidden; background:#efe6df; margin:8px 0 4px; }}
.tit-bar div {{ transition: flex .4s var(--ease), filter .2s; }} .tit-bar div:hover {{ filter: brightness(1.15); }}
.tit-legend span {{ margin-right:16px; font-size:.88rem; color:var(--muted); }}
.tit-pill {{ display:inline-block; padding:2px 11px; border-radius:99px; color:#fff; font-weight:600; font-size:.8rem; }}

/* ---------- streamlit widgets ---------- */
div[data-testid="stMetric"] {{ background:var(--card); border:1px solid var(--line); border-radius:var(--radius); padding:12px 16px;
    transition: transform .25s var(--ease), box-shadow .25s var(--ease), border-color .25s; }}
div[data-testid="stMetric"]:hover {{ transform: translateY(-3px); box-shadow: 0 10px 24px rgba(60,30,10,.12); border-color: var(--accent); }}
.stButton > button, .stDownloadButton > button, div[data-testid="stFormSubmitButton"] > button {{
    border-radius:11px; border:1.5px solid var(--accent); color:var(--accent-dark); background:#fff; font-weight:600; padding:.5rem 1.1rem;
    transition: transform .18s var(--ease), box-shadow .18s var(--ease), background .18s, color .18s; }}
.stButton > button:hover, .stDownloadButton > button:hover, div[data-testid="stFormSubmitButton"] > button:hover {{
    background: var(--accent-light); transform: translateY(-2px); box-shadow: 0 8px 18px rgba(188,63,5,.22); border-color: var(--accent); color: var(--accent-dark); }}
.stButton > button:active, .stDownloadButton > button:active {{ transform: translateY(0) scale(.98); box-shadow:none; }}
.stButton > button[kind="primary"], div[data-testid="stFormSubmitButton"] > button[kind="primaryFormSubmit"] {{
    background: linear-gradient(135deg, var(--accent), #e0561b); color:#fff; border-color: transparent; }}
.stButton > button[kind="primary"]:hover {{ background: linear-gradient(135deg, var(--accent-dark), var(--accent)); color:#fff; box-shadow: 0 10px 22px rgba(188,63,5,.4); }}
.stButton > button:disabled {{ opacity:.45; transform:none; box-shadow:none; }}
div[data-testid="stExpander"] {{ background:var(--card); border:1px solid var(--line) !important; border-radius:var(--radius); overflow:hidden;
    transition: box-shadow .25s var(--ease), border-color .25s, transform .25s var(--ease); }}
div[data-testid="stExpander"]:hover {{ box-shadow: 0 8px 22px rgba(60,30,10,.11); border-color: var(--accent) !important; }}
div[data-testid="stExpander"] summary:hover {{ background: var(--accent-light); }}
div[data-testid="stDataFrame"] {{ border:1px solid var(--line); border-radius:var(--radius); overflow:hidden; transition: box-shadow .25s; }}
div[data-testid="stDataFrame"]:hover {{ box-shadow: 0 8px 22px rgba(60,30,10,.1); }}
div[data-baseweb="input"] > div, div[data-baseweb="select"] > div, div[data-baseweb="textarea"] {{ border-radius:10px; transition: box-shadow .2s, border-color .2s; }}
div[data-baseweb="input"]:hover > div, div[data-baseweb="select"]:hover > div, div[data-baseweb="textarea"]:hover {{ border-color: var(--accent) !important; }}
div[data-baseweb="input"]:focus-within > div, div[data-baseweb="textarea"]:focus-within {{ border-color: var(--accent) !important; box-shadow: 0 0 0 3px rgba(188,63,5,.18); }}
div[data-testid="stAlert"] {{ border-radius:var(--radius); }}
div[data-testid="stFileUploaderDropzone"] {{ border:2px dashed #d9c3b6; border-radius:var(--radius); transition: background .2s, border-color .2s; }}
div[data-testid="stFileUploaderDropzone"]:hover {{ background: var(--accent-light); border-color: var(--accent); }}
h2, h3 {{ color: var(--ink); }} h3 {{ border-left:4px solid var(--accent); padding:2px 0 2px 10px; margin-top:.8rem; }}
::-webkit-scrollbar {{ width:10px; height:10px; }} ::-webkit-scrollbar-thumb {{ background:#d8c4b8; border-radius:99px; }} ::-webkit-scrollbar-thumb:hover {{ background: var(--accent); }}
</style>
"""


def apply_theme() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def sidebar_brand(project: str) -> None:
    logo = logo_data_uri(96)
    img = f'<img src="{logo}" alt="{APP_NAME}">' if logo else '<div style="font-size:2rem">🧪</div>'
    st.sidebar.markdown(f'<div class="tit-brand">{img}<div><b>{APP_NAME}</b><span>{html.escape(project)}</span></div></div>',
                        unsafe_allow_html=True)


def page_header(section: str) -> None:
    st.markdown(f'<div class="tit-hero"><div class="ico">{NAV_ICONS.get(section, "🧪")}</div>'
                f'<div><h1>{html.escape(section)}</h1><p>{html.escape(PAGE_HELP.get(section, TAGLINE))}</p></div></div>',
                unsafe_allow_html=True)


def stat_cards(items: list[tuple[str, object, str, str]]) -> None:
    """items: (label, value, icon, colour)."""
    cards = "".join(f'<div class="tit-card" style="--c:{c}"><div class="ico">{i}</div><div class="lbl">{html.escape(l)}</div>'
                    f'<div class="val">{html.escape(str(v))}</div></div>' for l, v, i, c in items)
    st.markdown(f'<div class="tit-grid">{cards}</div>', unsafe_allow_html=True)


def status_bar(counts: dict[str, int]) -> None:
    total = sum(counts.values()) or 1
    segs = "".join(f'<div style="flex:{n};background:{STATUS_COLOR[s]}" title="{s}: {n}"></div>' for s, n in counts.items() if n)
    legend = "".join(f'<span><i style="color:{STATUS_COLOR[s]}">●</i> {s} {n}</span>' for s, n in counts.items())
    st.markdown(f'<div class="tit-bar">{segs}</div><div class="tit-legend">{legend}</div>', unsafe_allow_html=True)


def steps_row(steps: list[tuple[str, str]]) -> None:
    min_w = 140
    cards = "".join(f'<div class="tit-card tit-step"><div class="num">{i}</div><b>{html.escape(t)}</b><span>{html.escape(d)}</span></div>'
                    for i, (t, d) in enumerate(steps, 1))
    st.markdown(f'<div class="tit-grid" style="grid-template-columns:repeat(auto-fit,minmax({min_w}px,1fr))">{cards}</div>', unsafe_allow_html=True)


def with_icon(status: str) -> str:
    return f"{STATUS_ICON.get(status, '')} {status}"
