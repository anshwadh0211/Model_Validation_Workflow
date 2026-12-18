"""The look of the app: design tokens, shared styles, and the pieces that frame every screen.

Nothing here changes what the workflow does. It reads the saved validation and the audit log
to show where things stand, and every piece of text from a document is escaped before it is drawn.
"""

import json
from html import escape
from pathlib import Path

import streamlit as st

import llm
from ui.common import ROLE_NAMES
from workflow import rules, store
from workflow.records import Validation

# Design tokens. The same values sit in .streamlit/config.toml for Streamlit's own widgets.
TOKENS = {
    "bg": "#071B17",
    "bg2": "#0B2520",
    "surface": "#10352B",
    "emerald": "#1C6650",
    "jade": "#258465",
    "mint": "#B7E4CB",
    "text": "#F4F7F5",
    "text2": "#A3B5AD",
    "muted": "#71877D",
    "line": "rgba(255,255,255,0.10)",
    "amber": "#E2B76A",
    "red": "#E08A7E",
    "blue": "#8DB8E0",
}

# Flowing data lines for the hero background, drawn once as an inline SVG (no image files).
_LINES = (
    "data:image/svg+xml;utf8,"
    "<svg xmlns='http://www.w3.org/2000/svg' width='1200' height='420' viewBox='0 0 1200 420'>"
    "<g fill='none' stroke='%23B7E4CB' stroke-opacity='0.10' stroke-width='1'>"
    "<path d='M0 300 C 200 240, 380 340, 600 260 S 980 170, 1200 230'/>"
    "<path d='M0 330 C 220 270, 400 370, 620 290 S 1000 200, 1200 260'/>"
    "<path d='M0 360 C 240 300, 420 400, 640 320 S 1020 230, 1200 290'/>"
    "<path d='M0 120 C 260 180, 520 60, 760 140 S 1040 220, 1200 150' stroke-opacity='0.06'/>"
    "<path d='M0 150 C 280 210, 540 90, 780 170 S 1060 250, 1200 180' stroke-opacity='0.05'/>"
    "</g><g fill='%23B7E4CB' fill-opacity='0.35'>"
    "<circle cx='600' cy='260' r='2'/><circle cx='980' cy='196' r='2'/><circle cx='380' cy='318' r='1.5'/>"
    "<circle cx='760' cy='140' r='1.5'/><circle cx='1040' cy='220' r='1.5'/></g></svg>"
)

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600&family=Manrope:wght@300;400;500;600;700&display=swap');

:root {{
  --mv-bg: {TOKENS['bg']}; --mv-bg2: {TOKENS['bg2']}; --mv-surface: {TOKENS['surface']};
  --mv-emerald: {TOKENS['emerald']}; --mv-jade: {TOKENS['jade']}; --mv-mint: {TOKENS['mint']};
  --mv-text: {TOKENS['text']}; --mv-text2: {TOKENS['text2']}; --mv-muted: {TOKENS['muted']};
  --mv-line: {TOKENS['line']}; --mv-amber: {TOKENS['amber']}; --mv-red: {TOKENS['red']}; --mv-blue: {TOKENS['blue']};
  --mv-radius: 14px; --mv-ease: cubic-bezier(.2,.7,.2,1);
}}

/* Type */
html, body, .stMarkdown, p, li, label, input, textarea, [data-testid="stWidgetLabel"], [data-baseweb] {{ font-family: 'Inter', sans-serif; }}
/* Icons keep their own font, or they show as words */
[data-testid="stIconMaterial"], span[class*="material-symbols"] {{ font-family: 'Material Symbols Rounded' !important; }}
h1, h2, h3, h4, .mv-display {{ font-family: 'Manrope', 'Inter', sans-serif !important; color: var(--mv-text); }}
h1 {{ font-size: clamp(30px, 3.2vw, 42px) !important; font-weight: 600 !important; letter-spacing: -0.025em; }}
h2 {{ font-size: clamp(22px, 2.2vw, 26px) !important; font-weight: 600 !important; letter-spacing: -0.015em; }}
h3 {{ font-size: 19px !important; font-weight: 600 !important; }}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {{ color: var(--mv-text2) !important; font-size: 13px; }}
[data-testid="stMetricValue"], .mv-num {{ font-variant-numeric: tabular-nums; }}

/* Canvas: a deep green field with a faint glow at the top */
[data-testid="stApp"], .stApp {{
  background:
    radial-gradient(1100px 500px at 75% -10%, rgba(37,132,101,0.18), transparent 60%),
    radial-gradient(800px 400px at -10% 10%, rgba(28,102,80,0.14), transparent 60%),
    var(--mv-bg);
}}
[data-testid="stHeader"] {{ background: transparent; }}
.block-container, [data-testid="stMainBlockContainer"] {{ max-width: 1240px; padding-top: 1.4rem; padding-bottom: 4rem; }}
.block-container > div {{ animation: mvRise .28s var(--mv-ease) both; }}
@keyframes mvRise {{ from {{ opacity: 0; transform: translateY(6px); }} to {{ opacity: 1; transform: none; }} }}

/* Sidebar: a slim, quiet rail */
[data-testid="stSidebar"] {{ min-width: 252px !important; max-width: 272px !important; border-right: 1px solid var(--mv-line); }}
[data-testid="stSidebar"] [data-testid="stSidebarContent"] {{ padding-top: .4rem; }}
[data-testid="stSidebar"] hr {{ border-color: var(--mv-line); margin: .9rem 0; }}
[data-testid="stSidebar"] [role="radiogroup"] label {{ padding: .28rem .45rem; border-radius: 9px; transition: background .18s; }}
[data-testid="stSidebar"] [role="radiogroup"] label:hover {{ background: rgba(255,255,255,0.04); }}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {{ background: rgba(37,132,101,0.18); }}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {{ color: var(--mv-muted) !important; font-size: 12px; }}
.mv-brand {{ display: flex; align-items: center; gap: .6rem; margin: .2rem 0 1rem; }}
.mv-brand-mark {{ width: 30px; height: 30px; border-radius: 9px; display: grid; place-items: center;
  background: linear-gradient(135deg, var(--mv-jade), var(--mv-emerald)); color: var(--mv-text); font: 700 14px 'Manrope'; box-shadow: 0 0 18px rgba(37,132,101,.35); }}
.mv-brand-name {{ font: 600 15px 'Manrope'; color: var(--mv-text); letter-spacing: -0.01em; }}
.mv-brand-sub {{ font-size: 11px; color: var(--mv-muted); }}
.mv-rail-label {{ font-size: 11px; text-transform: uppercase; letter-spacing: .08em; color: var(--mv-muted); margin: .2rem 0 .35rem; }}
.mv-profile {{ display: flex; align-items: center; gap: .6rem; padding: .55rem .6rem; border: 1px solid var(--mv-line); border-radius: 12px; background: rgba(255,255,255,0.02); }}

/* Surfaces: bordered containers become glass panels */
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) ,
div[data-testid="stVerticalBlock"][data-test-border="true"] {{ border-radius: var(--mv-radius); }}
[data-testid="stVerticalBlockBorderWrapper"] {{
  background: linear-gradient(180deg, rgba(16,53,43,0.55), rgba(11,37,32,0.45));
  border: 1px solid var(--mv-line) !important; border-radius: var(--mv-radius) !important;
  backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
  box-shadow: 0 1px 0 rgba(255,255,255,0.04) inset, 0 10px 30px rgba(0,0,0,0.18);
  transition: border-color .2s var(--mv-ease), transform .2s var(--mv-ease);
}}
[data-testid="stVerticalBlockBorderWrapper"]:hover {{ border-color: rgba(183,228,203,0.18) !important; }}
[data-testid="stExpander"] details {{ border: 1px solid var(--mv-line) !important; border-radius: 12px; background: rgba(11,37,32,0.55); }}
[data-testid="stExpander"] summary:hover {{ color: var(--mv-mint); }}
[data-testid="stMetric"] {{ background: rgba(255,255,255,0.03); border: 1px solid var(--mv-line); border-radius: 12px; padding: .7rem .9rem; }}
[data-testid="stMetricLabel"] p {{ color: var(--mv-text2) !important; font-size: 12px; text-transform: uppercase; letter-spacing: .06em; }}

/* Buttons */
.stButton > button, .stDownloadButton > button {{ border-radius: 10px; font-weight: 600; letter-spacing: .005em;
  transition: transform .18s var(--mv-ease), background .18s, border-color .18s, box-shadow .18s; }}
[data-testid="stBaseButton-primary"] {{ background: var(--mv-jade) !important; border: 1px solid rgba(183,228,203,0.25) !important; color: #F4F7F5 !important;
  box-shadow: 0 6px 20px rgba(37,132,101,0.28); }}
[data-testid="stBaseButton-primary"]:hover {{ background: #2C9874 !important; transform: translateY(-1px); box-shadow: 0 10px 26px rgba(37,132,101,0.36); }}
[data-testid="stBaseButton-secondary"] {{ background: rgba(255,255,255,0.03) !important; border: 1px solid rgba(255,255,255,0.16) !important; }}
[data-testid="stBaseButton-secondary"]:hover {{ border-color: var(--mv-mint) !important; color: var(--mv-mint) !important; transform: translateY(-1px); }}
button:focus-visible, input:focus-visible, textarea:focus-visible {{ outline: 2px solid var(--mv-mint) !important; outline-offset: 2px; }}

/* Inputs */
[data-baseweb="input"], [data-baseweb="textarea"], [data-baseweb="select"] > div, [data-testid="stNumberInputContainer"] {{
  background: var(--mv-bg2) !important; border-color: var(--mv-line) !important; border-radius: 10px !important; }}
[data-baseweb="input"]:focus-within, [data-baseweb="textarea"]:focus-within {{ border-color: var(--mv-jade) !important; box-shadow: 0 0 0 3px rgba(37,132,101,0.25); }}
[data-testid="stFileUploaderDropzone"] {{ background: rgba(11,37,32,0.6); border: 1px dashed rgba(183,228,203,0.28); border-radius: 14px; }}
[data-testid="stFileUploaderDropzone"]:hover {{ border-color: var(--mv-mint); }}

/* Tables: no grid, thin dividers */
[data-testid="stTable"] table {{ border-collapse: collapse; background: transparent; width: 100%; }}
[data-testid="stTable"] th {{ background: transparent !important; color: var(--mv-muted) !important; font-size: 11px; text-transform: uppercase; letter-spacing: .07em; font-weight: 600; border: none !important; border-bottom: 1px solid var(--mv-line) !important; }}
[data-testid="stTable"] td {{ border: none !important; border-bottom: 1px solid rgba(255,255,255,0.06) !important; color: var(--mv-text); font-size: 14px; padding: .7rem .6rem !important; }}
[data-testid="stTable"] tr:hover td {{ background: rgba(255,255,255,0.025); }}

/* Alerts: tinted, never loud */
[data-testid="stAlert"] {{ border-radius: 12px; backdrop-filter: blur(8px); }}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentSuccess"]) {{ background: rgba(183,228,203,0.08) !important; border: 1px solid rgba(183,228,203,0.22); }}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentInfo"]) {{ background: rgba(141,184,224,0.08) !important; border: 1px solid rgba(141,184,224,0.22); }}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentWarning"]) {{ background: rgba(226,183,106,0.08) !important; border: 1px solid rgba(226,183,106,0.24); }}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]) {{ background: rgba(224,138,126,0.09) !important; border: 1px solid rgba(224,138,126,0.26); }}
[data-testid="stAlertContentSuccess"], [data-testid="stAlertContentSuccess"] p {{ color: var(--mv-mint) !important; }}
[data-testid="stAlertContentInfo"], [data-testid="stAlertContentInfo"] p {{ color: #C4DAEE !important; }}
[data-testid="stAlertContentWarning"], [data-testid="stAlertContentWarning"] p {{ color: #EBCF97 !important; }}
[data-testid="stAlertContentError"], [data-testid="stAlertContentError"] p {{ color: #EDB0A6 !important; }}

/* Chips, badges and the stage stepper */
.mv-chip {{ display: inline-flex; align-items: center; gap: .35rem; padding: .22rem .6rem; border-radius: 999px; font-size: 12px; font-weight: 500;
  border: 1px solid var(--mv-line); color: var(--mv-text2); background: rgba(255,255,255,0.03); white-space: nowrap; }}
.mv-chip b {{ color: var(--mv-text); font-weight: 600; }}
.mv-dot {{ width: 7px; height: 7px; border-radius: 50%; display: inline-block; }}
.mv-ok {{ background: var(--mv-mint); box-shadow: 0 0 8px rgba(183,228,203,.5); }}
.mv-wait {{ background: var(--mv-amber); }}
.mv-bad {{ background: var(--mv-red); }}
.mv-info {{ background: var(--mv-blue); }}
.mv-off {{ background: var(--mv-muted); }}

.mv-crumbs {{ display: flex; justify-content: space-between; align-items: center; gap: 1rem; padding: .2rem 0 1.1rem; border-bottom: 1px solid var(--mv-line); margin-bottom: 1.4rem; flex-wrap: wrap; }}
.mv-crumbs .path {{ font-size: 13px; color: var(--mv-muted); }}
.mv-crumbs .path b {{ color: var(--mv-text); font-weight: 500; }}
.mv-crumbs .who {{ display: flex; align-items: center; gap: .6rem; font-size: 13px; color: var(--mv-text2); }}
.mv-avatar {{ width: 28px; height: 28px; border-radius: 50%; display: grid; place-items: center; font: 600 12px 'Manrope';
  background: linear-gradient(135deg, var(--mv-emerald), #0E3B30); color: var(--mv-mint); border: 1px solid rgba(183,228,203,0.25); }}

.mv-model {{ margin: 0 0 1rem; }}
.mv-eyebrow {{ font-size: 12px; letter-spacing: .08em; text-transform: uppercase; color: var(--mv-mint); opacity: .85; }}
.mv-model-name {{ font: 600 clamp(24px, 2.6vw, 32px)/1.15 'Manrope'; letter-spacing: -0.02em; color: var(--mv-text); margin: .25rem 0 .7rem; }}
.mv-chips {{ display: flex; flex-wrap: wrap; gap: .45rem; }}

.mv-steps {{ display: grid; grid-template-columns: repeat(10, minmax(0, 1fr)); gap: .35rem; margin: 1.1rem 0 1.6rem; }}
.mv-step {{ position: relative; padding-top: .9rem; }}
.mv-step .bar {{ position: absolute; top: 0; left: 0; right: 0; height: 3px; border-radius: 3px; background: rgba(255,255,255,0.08); overflow: hidden; }}
.mv-step.done .bar {{ background: var(--mv-jade); }}
.mv-step.now .bar {{ background: linear-gradient(90deg, var(--mv-mint), var(--mv-jade)); background-size: 200% 100%; animation: mvFlow 2.4s linear infinite; }}
@keyframes mvFlow {{ from {{ background-position: 0 0; }} to {{ background-position: -200% 0; }} }}
.mv-step .n {{ font: 600 11px 'Inter'; color: var(--mv-muted); font-variant-numeric: tabular-nums; }}
.mv-step .l {{ font-size: 12px; color: var(--mv-text2); line-height: 1.25; display: block; margin-top: .1rem; }}
.mv-step.done .l {{ color: var(--mv-text); }}
.mv-step.now .l {{ color: var(--mv-mint); font-weight: 600; }}
.mv-step.view .l {{ text-decoration: underline; text-decoration-color: rgba(183,228,203,0.5); text-underline-offset: 3px; }}

/* Side panel */
.mv-panel-title {{ font: 600 12px 'Inter'; text-transform: uppercase; letter-spacing: .08em; color: var(--mv-muted); margin: .2rem 0 .7rem; }}
.mv-event {{ display: grid; grid-template-columns: 10px 1fr; gap: .6rem; padding: .55rem 0; border-bottom: 1px solid rgba(255,255,255,0.05); }}
.mv-event .t {{ font-size: 13px; color: var(--mv-text); }}
.mv-event .s {{ font-size: 12px; color: var(--mv-muted); }}
.mv-event .mv-dot {{ margin-top: .4rem; }}
.mv-finding {{ padding: .6rem .7rem; border-radius: 10px; margin-bottom: .45rem; border: 1px solid var(--mv-line); font-size: 13px; }}
.mv-finding.High {{ background: rgba(224,138,126,0.08); border-color: rgba(224,138,126,0.22); }}
.mv-finding.Medium {{ background: rgba(226,183,106,0.07); border-color: rgba(226,183,106,0.2); }}
.mv-finding.Low {{ background: rgba(141,184,224,0.06); border-color: rgba(141,184,224,0.18); }}
.mv-finding .id {{ font-size: 11px; color: var(--mv-muted); font-variant-numeric: tabular-nums; }}

/* Hero */
.st-key-hero {{
  position: relative; overflow: hidden; border-radius: 20px; padding: clamp(28px, 4vw, 56px) clamp(22px, 4vw, 52px) clamp(26px, 3vw, 40px);
  border: 1px solid var(--mv-line);
  background:
    url("{_LINES}") center bottom / cover no-repeat,
    radial-gradient(700px 360px at 85% 20%, rgba(183,228,203,0.10), transparent 60%),
    radial-gradient(900px 500px at 10% 120%, rgba(37,132,101,0.35), transparent 60%),
    linear-gradient(160deg, #0E3229 0%, #0A251F 45%, #061611 100%);
  box-shadow: 0 30px 80px rgba(0,0,0,0.35), 0 1px 0 rgba(255,255,255,0.05) inset;
  animation: mvDrift 40s ease-in-out infinite alternate;
  margin-bottom: 2rem;
}}
@keyframes mvDrift {{ from {{ background-position: 0% 100%, 0 0, 0 0, 0 0; }} to {{ background-position: 100% 100%, 0 0, 0 0, 0 0; }} }}
.mv-hero-kicker {{ font-size: 12px; letter-spacing: .12em; text-transform: uppercase; color: var(--mv-mint); margin-bottom: 1rem; }}
.mv-hero-title {{ font: 300 clamp(34px, 3.9vw, 58px)/1.05 'Manrope'; letter-spacing: -0.035em; color: var(--mv-text); margin: 0 0 1.1rem; }}
.mv-hero-title em {{ font-style: normal; font-weight: 500; color: var(--mv-mint); }}
.mv-hero-text {{ font-size: 16px; line-height: 1.6; color: var(--mv-text2); max-width: 520px; margin-bottom: 1.4rem; }}
.mv-stat {{ display: flex; flex-direction: column; gap: .1rem; }}
.mv-stat-n {{ font: 300 34px/1 'Manrope'; color: var(--mv-text); font-variant-numeric: tabular-nums; }}
.mv-stat-l {{ font-size: 12px; color: var(--mv-text2); }}
.st-key-hero [data-testid="stVerticalBlockBorderWrapper"] {{
  background: rgba(255,255,255,0.05) !important; border-color: rgba(255,255,255,0.12) !important;
  backdrop-filter: blur(16px) saturate(140%); -webkit-backdrop-filter: blur(16px) saturate(140%);
  box-shadow: 0 20px 40px rgba(0,0,0,0.25), 0 1px 0 rgba(255,255,255,0.08) inset;
}}

/* The validations list: rows with dividers, not a stack of cards */
.st-key-vtable [data-testid="stHorizontalBlock"] {{ padding: .75rem .4rem; border-bottom: 1px solid rgba(255,255,255,0.06); align-items: center; transition: background .18s; border-radius: 10px; }}
.st-key-vtable [data-testid="stHorizontalBlock"]:hover {{ background: rgba(255,255,255,0.025); }}
/* Inside the table a pill may wrap, so a long status never spills into the next column */
.st-key-vtable .mv-chip {{ white-space: normal; line-height: 1.3; }}
.mv-row-name {{ font: 600 15px 'Manrope'; color: var(--mv-text); }}
.mv-th {{ font-size: 11px; text-transform: uppercase; letter-spacing: .07em; color: var(--mv-muted); padding: 0 .4rem .4rem; border-bottom: 1px solid var(--mv-line); }}

/* Medium screens (laptop with the sidebar open, or a narrow pane): the activity panel moves below the work */
@media (max-width: 1180px) {{
  .st-key-workspace > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] {{ flex-wrap: wrap; }}
  .st-key-workspace > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
    flex: 1 1 100% !important; width: 100% !important; min-width: 100% !important; }}
  .mv-steps {{ grid-template-columns: repeat(5, minmax(0, 1fr)); row-gap: .8rem; }}
}}

/* The way back home: a quiet text button above the breadcrumb */
.st-key-btn-home button {{ color: var(--mv-mint) !important; padding: 0 !important; min-height: 0 !important; font-size: 13px; }}
.st-key-btn-home button:hover {{ color: var(--mv-text) !important; transform: none; }}
.st-key-btn-home {{ margin-bottom: -.6rem; }}

/* Small screens: single column, no overflow */
@media (max-width: 760px) {{
  .mv-steps {{ grid-template-columns: repeat(5, minmax(0, 1fr)); row-gap: .7rem; }}
  .mv-step:not(.now) .l {{ display: none; }}
  .st-key-hero {{ border-radius: 16px; }}
  .mv-crumbs .who span.role-text {{ display: none; }}
}}
@media (prefers-reduced-motion: reduce) {{
  *, *::before, *::after {{ animation: none !important; transition: none !important; }}
}}
</style>
"""


def inject():
    st.markdown(CSS, unsafe_allow_html=True)


def brand():
    st.markdown(
        '<div class="mv-brand"><div class="mv-brand-mark">MV</div>'
        '<div><div class="mv-brand-name">Model Validation</div><div class="mv-brand-sub">Independent review workspace</div></div></div>',
        unsafe_allow_html=True,
    )


def rail_label(text: str):
    st.markdown(f'<div class="mv-rail-label">{escape(text)}</div>', unsafe_allow_html=True)


def initials(role: str) -> str:
    return ROLE_NAMES[role][:2].upper()


def profile(role: str):
    st.markdown(
        f'<div class="mv-profile"><div class="mv-avatar">{initials(role)}</div>'
        f'<div><div style="font-size:13px;color:var(--mv-text)">{ROLE_NAMES[role]}</div>'
        f'<div style="font-size:11px;color:var(--mv-muted)">Demo role · shared tab</div></div></div>',
        unsafe_allow_html=True,
    )


# What needs the person working as `role`: validations whose current stage is theirs.
def waiting_for(role: str) -> list[Validation]:
    return [v for v, _ in store.all_validations() if rules.STAGE_OWNERS[rules.current_stage(v)] == role]


def back_home(go):
    """A plain way back to the home page from any validation, as well as the sidebar link."""
    if st.button("All validations", key="btn.home", icon=":material/arrow_back:", type="tertiary"):
        go("home")
        st.rerun()


def crumbs(role: str, parts: list[str]):
    """The light top bar: where you are, and who you are working as."""
    waiting = len(waiting_for(role))
    path = " <span style='opacity:.5'>/</span> ".join(
        f"<b>{escape(p)}</b>" if i == len(parts) - 1 else escape(p) for i, p in enumerate(parts)
    )
    count = (
        f'<span class="mv-chip"><span class="mv-dot mv-wait"></span><b>{waiting}</b> waiting for you</span>'
        if waiting
        else '<span class="mv-chip"><span class="mv-dot mv-ok"></span>Nothing waiting</span>'
    )
    st.markdown(
        f'<div class="mv-crumbs"><div class="path">{path}</div>'
        f'<div class="who">{count}<span class="role-text">{ROLE_NAMES[role]}</span><div class="mv-avatar">{initials(role)}</div></div></div>',
        unsafe_allow_html=True,
    )


def status_chip(v: Validation) -> str:
    if v.decision:
        tone = {"Approve": "mv-ok", "Approve with conditions": "mv-wait", "Reject": "mv-bad"}[v.decision.decision]
        return f'<span class="mv-chip"><span class="mv-dot {tone}"></span><b>{escape(v.decision.decision)}</b></span>'
    if v.status_given:
        text = rules.status(v.findings)
        tone = {"Recommended": "mv-ok", "Recommended with conditions": "mv-wait", "Not recommended": "mv-bad"}[text]
        return f'<span class="mv-chip"><span class="mv-dot {tone}"></span><b>{escape(text)}</b></span>'
    stage = rules.current_stage(v)
    return f'<span class="mv-chip"><span class="mv-dot mv-info"></span>In progress · <b>{escape(rules.STAGE_NAMES[stage])}</b></span>'


def _first_part(text: str) -> str:
    return text.split(":")[0].split(",")[0].lstrip("@").strip()


def model_header(v: Validation, nav: str):
    """Model name, ID, version and status, then the ten stages as a progress line."""
    doc = v.document
    version = f"MDD v{len(v.versions)}" if v.versions else "No MDD yet"
    chips = [status_chip(v)]
    if v.tier:
        chips.append(f'<span class="mv-chip">Tier <b>{escape(v.tier.tier.label)}</b> · {escape(v.tier.tier.risk_level)}</span>')
    if doc.get("1.9"):
        chips.append(f'<span class="mv-chip">Developer <b>{escape(_first_part(doc["1.9"]))}</b></span>')
    if doc.get("1.8"):
        chips.append(f'<span class="mv-chip">Owner <b>{escape(_first_part(doc["1.8"]))}</b></span>')
    open_findings = sum(1 for f in v.findings if f.status == "Open")
    if v.findings:
        chips.append(f'<span class="mv-chip"><span class="mv-dot {"mv-wait" if open_findings else "mv-ok"}"></span><b>{open_findings}</b> open findings</span>')

    done = rules.stage_done(v)
    now = rules.current_stage(v)
    steps = []
    for i, (key, name, _) in enumerate(rules.STAGES, 1):
        state = "done" if done[key] else "now" if key == now else "todo"
        viewing = " view" if key == nav else ""
        steps.append(f'<div class="mv-step {state}{viewing}"><div class="bar"></div><span class="n">{i:02d}</span><span class="l">{escape(name)}</span></div>')

    st.markdown(
        f'<div class="mv-model"><div class="mv-eyebrow">{escape(v.id)} · {escape(v.validation_type)} · {version}</div>'
        f'<div class="mv-model-name">{escape(v.name)}</div><div class="mv-chips">{"".join(chips)}</div></div>'
        f'<div class="mv-steps">{"".join(steps)}</div>',
        unsafe_allow_html=True,
    )


# The audit log, read once per change of the file, kept small: only what the activity panel shows.
STEP_NAMES = {
    "check": "LLM reviewed the document",
    "tier": "LLM answered the tier questions",
    "submission": "Developer submitted the document",
    "document review": "Validator decided on the document",
    "risk tier": "Validator confirmed the tier",
    "risk tier draft": "LLM draft of the tier saved",
    "scope": "Validator confirmed the scope",
    "data request": "Data delivery updated",
    "test card": "Test card locked",
    "test design": "Test design finished",
    "test result": "Test result saved",
    "test results": "Test results updated",
    "hitl": "Human-in-the-loop answered",
    "initial view": "Validator wrote an initial view",
    "finding drafts": "Findings drafted",
    "finding": "Finding updated",
    "finding response": "Developer responded to a finding",
    "remediation plan": "Remediation plan saved",
    "findings": "Findings finished",
    "conditions": "Conditions set",
    "condition": "Developer answered a condition",
    "status": "Status given and report issued",
    "approval": "Approver decided",
    "monitoring start": "Monitoring start changed",
    "monitoring result": "Monitoring result entered",
    "breach decision": "Validator decided on a breach",
}


@st.cache_data(show_spinner=False)
def _events(path: str, modified: float) -> dict[str, list[dict]]:
    events: dict[str, list[dict]] = {}
    for line in Path(path).read_text().splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        vid = entry.get("validation")
        if not vid:
            continue
        events.setdefault(vid, []).append(
            {k: entry.get(k) for k in ("time", "step", "route", "outcome", "decision", "kind", "finding", "test")}
        )
    return events


def activity(v: Validation, limit: int = 8) -> list[dict]:
    path = Path(llm.LOG_FILE)
    if not path.exists():
        return []
    return _events(str(path), path.stat().st_mtime).get(v.id, [])[-limit:][::-1]


def _describe(event: dict) -> tuple[str, str]:
    step = event.get("step") or ""
    base = step.split(".")[0]
    if base in ("round", "card", "chat") or event.get("outcome"):
        title = {"round": "LLM suggested tests", "card": "LLM drafted a test card", "chat": "Chatbot answered"}.get(
            base, STEP_NAMES.get(step, step.replace(".", " ").capitalize())
        )
        tone = "mv-ok" if event.get("outcome") != "failed" else "mv-bad"
        if event.get("outcome") == "failed":
            title += " (failed its checks)"
        return title, tone
    title = STEP_NAMES.get(step, step.replace(".", " ").capitalize())
    detail = event.get("decision") or event.get("kind")
    if detail:
        title += f": {detail}"
    return title, "mv-info"


def side_panel(v: Validation):
    """Recent activity from the audit log, and the open findings, beside the working area."""
    events = activity(v)
    rows = []
    for event in events:
        title, tone = _describe(event)
        when = (event.get("time") or "").replace("T", " ")[:16]
        route = event.get("route")
        sub = f"{when} · {route}" if route and route not in ("saved reply",) else when
        rows.append(
            f'<div class="mv-event"><span class="mv-dot {tone}"></span>'
            f'<div><div class="t">{escape(title)}</div><div class="s">{escape(sub)}</div></div></div>'
        )
    body = "".join(rows) or '<div class="mv-event"><span class="mv-dot mv-off"></span><div class="s">No activity recorded yet.</div></div>'
    st.markdown(f'<div class="mv-panel-title">Activity</div>{body}', unsafe_allow_html=True)

    open_findings = [f for f in v.findings if f.status == "Open"]
    if open_findings:
        cards = "".join(
            f'<div class="mv-finding {escape(f.severity or "")}"><div class="id">{escape(f.id)} · {escape(f.severity or "No severity")}'
            f'{" · " + str(len(f.responses)) + " response(s)" if f.responses else ""}</div>{escape(f.title)}</div>'
            for f in open_findings
        )
        st.markdown(f'<div class="mv-panel-title" style="margin-top:1.4rem">Open findings</div>{cards}', unsafe_allow_html=True)

    now = rules.current_stage(v)
    owner = ROLE_NAMES[rules.STAGE_OWNERS[now]]
    st.markdown(
        f'<div class="mv-panel-title" style="margin-top:1.4rem">Next step</div>'
        f'<div style="font-size:13px;color:var(--mv-text2)"><b style="color:var(--mv-text)">{escape(rules.STAGE_NAMES[now])}</b>, by the {owner.lower()}.</div>',
        unsafe_allow_html=True,
    )
