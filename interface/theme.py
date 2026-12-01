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
:root {{ --accent:{ACCENT}; --accent-dark:{ACCENT_DARK}; --accent-light:{ACCENT_LIGHT}; --ink:#171717; --muted:#6b6b6b;
        --card:#ffffff; --line:#e7e5e4; --line-strong:#d6d3d1; --radius:12px; --ease:cubic-bezier(.2,.8,.2,1); }}
html, body, [class*="css"] {{ font-family: Inter, "Segoe UI", system-ui, -apple-system, sans-serif; }}
.block-container {{ padding-top: 1.8rem; max-width: 1200px; animation: tit-fade .3s var(--ease); }}
@keyframes tit-fade {{ from {{ opacity:0; }} to {{ opacity:1; }} }}
header[data-testid="stHeader"] {{ background: transparent; }}
#MainMenu, footer {{ visibility: hidden; }}

/* ---------- sidebar ---------- */
section[data-testid="stSidebar"] {{ background:#ffffff; border-right:1px solid var(--line); }}
.tit-brand {{ display:flex; align-items:center; gap:12px; padding:6px 4px 16px; }}
.tit-brand img {{ width:40px; height:40px; border-radius:10px; }}
.tit-brand b {{ font-size:1.2rem; font-weight:700; letter-spacing:.2px; display:block; line-height:1.1; color:var(--ink); }}
section[data-testid="stSidebar"] .tit-brand span {{ font-size:.74rem; color:var(--muted); }}
section[data-testid="stSidebar"] div[role="radiogroup"] {{ gap:2px; align-items:stretch !important; width:100%; }}
section[data-testid="stSidebar"] div[role="radiogroup"] > div {{ width:100% !important; }}
section[data-testid="stSidebar"] label[data-testid="stRadioOption"] {{
    width:100% !important; box-sizing:border-box; padding:9px 12px; border-radius:9px; cursor:pointer; border-left:3px solid transparent;
    transition: background .15s var(--ease), border-color .15s; }}
section[data-testid="stSidebar"] label[data-testid="stRadioOption"]:hover {{ background:#f5f5f4; }}
section[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"] {{ background: var(--accent-light); border-left-color: var(--accent); }}
section[data-testid="stSidebar"] label[data-testid="stRadioOption"] > div > div:first-child {{ display:none; }}
section[data-testid="stSidebar"] label[data-testid="stRadioOption"] p {{ font-size:.95rem; font-weight:500; margin:0; color:var(--ink); }}
section[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"] p {{ color:var(--accent-dark); font-weight:600; }}
section[data-testid="stSidebar"] hr {{ border-color: var(--line); }}
section[data-testid="stSidebar"] [data-testid="stCaptionContainer"], section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] * {{ color: var(--muted); }}

/* ---------- page header ---------- */
.tit-hero {{ display:flex; align-items:center; gap:16px; padding:0 0 18px; margin-bottom:20px; border-bottom:1px solid var(--line); color:var(--ink); }}
.tit-hero .ico {{ font-size:1.5rem; background: var(--accent-light); border-radius:12px; width:52px; height:52px; display:flex; align-items:center; justify-content:center; }}
.tit-hero h1 {{ margin:0; font-size:1.6rem; font-weight:700; color:var(--ink); padding:0; letter-spacing:-.2px; }}
.tit-hero p {{ margin:2px 0 0; color:var(--muted); font-size:.95rem; }}

/* ---------- cards ---------- */
.tit-grid {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap:14px; margin: 6px 0 18px; }}
.tit-card {{ background:var(--card); border:1px solid var(--line); border-radius:var(--radius); padding:16px 18px; position:relative; overflow:hidden;
    transition: box-shadow .2s var(--ease), border-color .2s; }}
.tit-card::before {{ content:""; position:absolute; left:18px; top:0; width:28px; height:3px; border-radius:0 0 3px 3px; background:var(--c, var(--accent)); }}
.tit-card:hover {{ border-color: var(--line-strong); box-shadow: 0 6px 18px rgba(0,0,0,.06); }}
.tit-card .lbl {{ padding-right:30px; color:var(--muted); font-size:.78rem; text-transform:uppercase; letter-spacing:.7px; }}
.tit-card .val {{ font-size:2rem; font-weight:700; color:var(--ink); line-height:1.15; }}
.tit-card .ico {{ position:absolute; right:14px; top:14px; font-size:1.25rem; opacity:.6; }}
.tit-step {{ --c: var(--accent); }} .tit-step span {{ line-height:1.35; display:block; }}
.tit-step .num {{ display:inline-flex; width:26px; height:26px; border-radius:50%; background:var(--accent); color:#fff; align-items:center; justify-content:center; font-weight:600; font-size:.85rem; margin-bottom:8px; }}
.tit-step b {{ display:block; color:var(--ink); }} .tit-step span {{ color:var(--muted); font-size:.88rem; }}
.tit-bar {{ display:flex; height:10px; border-radius:99px; overflow:hidden; background:#ececeb; margin:8px 0 4px; }}
.tit-bar div {{ transition: flex .3s var(--ease); }}
.tit-legend span {{ margin-right:16px; font-size:.88rem; color:var(--muted); }}
.tit-pill {{ display:inline-block; padding:2px 11px; border-radius:99px; color:#fff; font-weight:600; font-size:.8rem; }}

/* ---------- streamlit widgets ---------- */
div[data-testid="stMetric"] {{ background:var(--card); border:1px solid var(--line); border-radius:var(--radius); padding:12px 16px; transition: box-shadow .2s var(--ease), border-color .2s; }}
div[data-testid="stMetric"]:hover {{ border-color: var(--line-strong); box-shadow: 0 6px 18px rgba(0,0,0,.06); }}
.stButton > button, .stDownloadButton > button, div[data-testid="stFormSubmitButton"] > button {{
    border-radius:10px; border:1px solid var(--line-strong); color:var(--ink); background:#fff; font-weight:500; padding:.45rem 1.1rem;
    transition: background .15s, color .15s, border-color .15s; }}
.stButton > button:hover, .stDownloadButton > button:hover, div[data-testid="stFormSubmitButton"] > button:hover {{
    background:#fff; border-color: var(--accent); color: var(--accent); }}
.stButton > button:active, .stDownloadButton > button:active {{ background: var(--accent-light); }}
.stButton > button[kind="primary"], div[data-testid="stFormSubmitButton"] > button[kind="primaryFormSubmit"] {{ background: var(--accent); color:#fff; border-color: var(--accent); }}
.stButton > button[kind="primary"]:hover, div[data-testid="stFormSubmitButton"] > button[kind="primaryFormSubmit"]:hover {{ background: var(--accent-dark); border-color: var(--accent-dark); color:#fff; }}
.stButton > button:disabled {{ opacity:.45; }}
div[data-testid="stExpander"] {{ background:var(--card); border:1px solid var(--line) !important; border-radius:var(--radius); overflow:hidden; }}
div[data-testid="stExpander"] summary:hover {{ background: #fafaf9; }}
div[data-testid="stDataFrame"] {{ border:1px solid var(--line); border-radius:var(--radius); overflow:hidden; }}
div[data-baseweb="input"] > div, div[data-baseweb="select"] > div, div[data-baseweb="textarea"] {{ border-radius:10px; transition: box-shadow .15s, border-color .15s; }}
div[data-baseweb="input"]:hover > div, div[data-baseweb="select"]:hover > div, div[data-baseweb="textarea"]:hover {{ border-color: var(--line-strong) !important; }}
div[data-baseweb="input"]:focus-within > div, div[data-baseweb="textarea"]:focus-within {{ border-color: var(--accent) !important; box-shadow: 0 0 0 3px rgba(188,63,7,.15); }}
div[data-testid="stAlert"] {{ border-radius:var(--radius); }}
div[data-testid="stFileUploaderDropzone"] {{ border:1.5px dashed var(--line-strong); border-radius:var(--radius); transition: background .15s, border-color .15s; }}
div[data-testid="stFileUploaderDropzone"]:hover {{ background: var(--accent-light); border-color: var(--accent); }}
h2, h3 {{ color: var(--ink); font-weight:600; letter-spacing:-.1px; }}
::-webkit-scrollbar {{ width:10px; height:10px; }} ::-webkit-scrollbar-thumb {{ background:#d6d3d1; border-radius:99px; }} ::-webkit-scrollbar-thumb:hover {{ background: var(--accent); }}

/* ---------- animated test-lab background ---------- */
.stApp [data-testid="stMain"], .stApp section.main {{ position:relative; z-index:1; }}
.tit-bg {{ position:fixed; inset:0; z-index:-1; pointer-events:none; overflow:hidden; }}
.tit-bg::before {{ content:""; position:absolute; inset:0; background-image: radial-gradient(#d6d3d1 1px, transparent 1.3px); background-size:26px 26px; opacity:.6;
    -webkit-mask-image: radial-gradient(ellipse 85% 75% at 62% 30%, #000 15%, transparent 78%); mask-image: radial-gradient(ellipse 85% 75% at 62% 30%, #000 15%, transparent 78%);
    animation: tit-grid 90s linear infinite; }}
@keyframes tit-grid {{ to {{ background-position: 260px 260px; }} }}
.tit-scan {{ position:absolute; top:0; left:0; right:0; height:2px; overflow:hidden; }}
.tit-scan::after {{ content:""; position:absolute; top:0; bottom:0; width:30%; background: linear-gradient(90deg, transparent, var(--accent), transparent); animation: tit-scan 3.4s ease-in-out infinite; }}
@keyframes tit-scan {{ from {{ transform: translateX(-100%); }} to {{ transform: translateX(340%); }} }}
.tit-fl {{ position:absolute; top:100%; left:var(--x); opacity:0; white-space:nowrap; color:var(--muted); border:1px solid currentColor; border-radius:99px; padding:3px 11px;
    font: 600 .72rem ui-monospace, "Cascadia Code", Consolas, monospace; letter-spacing:.5px; animation: tit-float var(--d) linear infinite; animation-delay:var(--w); }}
.tit-fl.pass {{ color:#16a34a; }} .tit-fl.fail {{ color:#dc2626; }} .tit-fl.err {{ color:#7c3aed; }} .tit-fl.acc {{ color:var(--accent); }}
.tit-fl.big {{ border:none; padding:0; font-size:2.2rem; font-weight:700; }}
@keyframes tit-float {{ 0% {{ transform: translateY(0) rotate(-4deg); opacity:0; }} 10% {{ opacity:.3; }} 90% {{ opacity:.3; }} 100% {{ transform: translateY(-118vh) rotate(6deg); opacity:0; }} }}
.tit-live {{ margin-left:auto; display:flex; align-items:center; gap:8px; padding:5px 13px; border:1px solid var(--line); border-radius:99px; background:#fff; color:var(--muted);
    font: 600 .72rem ui-monospace, "Cascadia Code", Consolas, monospace; letter-spacing:.4px; white-space:nowrap; }}
.tit-live i {{ width:8px; height:8px; border-radius:50%; background:#16a34a; animation: tit-pulse 2s ease-out infinite; }}
@keyframes tit-pulse {{ 0% {{ box-shadow:0 0 0 0 rgba(22,163,74,.45); }} 70% {{ box-shadow:0 0 0 8px rgba(22,163,74,0); }} 100% {{ box-shadow:0 0 0 0 rgba(22,163,74,0); }} }}
@media (prefers-reduced-motion: reduce) {{ .tit-bg::before, .tit-scan::after, .tit-live i {{ animation:none; }} .tit-fl {{ animation:none; opacity:.12; top:auto; bottom:12%; }} }}
</style>
"""


# Floating test-themed chips: (text, style, left %, duration s, start offset s). Pure decoration, behind the content.
BG_ITEMS = [
    ("✓ PASS", "pass", 22, 34, -4), ("TC-001", "", 29, 40, -22), ("</>", "", 36, 46, -10), ("✕ FAIL", "fail", 43, 38, -30),
    ("✓", "acc big", 49, 44, -16), ("assert", "", 55, 36, -2), ("BUG-0001", "fail", 61, 42, -18), ("✓ PASS", "pass", 67, 41, -26),
    ("{ }", "", 73, 48, -12), ("TC-014", "", 79, 37, -33), ("⚠ ERROR", "err", 85, 43, -8), ("✓", "acc big", 91, 45, -20),
]


def _background_html() -> str:
    chips = "".join(f'<span class="tit-fl {kind}" style="--x:{x}%;--d:{d}s;--w:{w}s">{html.escape(text)}</span>'
                    for text, kind, x, d, w in BG_ITEMS)
    return f'<div class="tit-bg" aria-hidden="true"><div class="tit-scan"></div>{chips}</div>'


def apply_theme() -> None:
    st.markdown(CSS + _background_html(), unsafe_allow_html=True)


def sidebar_brand(project: str) -> None:
    logo = logo_data_uri(96)
    img = f'<img src="{logo}" alt="{APP_NAME}">' if logo else '<div style="font-size:2rem">🧪</div>'
    st.sidebar.markdown(f'<div class="tit-brand">{img}<div><b>{APP_NAME}</b><span>{html.escape(project)}</span></div></div>',
                        unsafe_allow_html=True)


def page_header(section: str) -> None:
    st.markdown(f'<div class="tit-hero"><div class="ico">{NAV_ICONS.get(section, "🧪")}</div>'
                f'<div><h1>{html.escape(section)}</h1><p>{html.escape(PAGE_HELP.get(section, TAGLINE))}</p></div>'
                '<div class="tit-live"><i></i>Test workspace</div></div>',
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