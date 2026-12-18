"""The validation workflow. Run from the project root: streamlit run app.py

This file only draws the sidebar and sends each stage to its screen in ui/. The rules live in workflow/,
the document checks in mdd/, tiering in tiering/, test design in testing/ and LLM calls in llm.py.
"""

import streamlit as st

from ui.approval import approval
from ui.chat import chat
from ui.common import KEEP_PREFIXES, ROLE_NAMES, current, go, open_validation
from ui.design import design
from ui.findings import findings
from ui.home import home
from ui.monitoring import monitoring
from ui.results import results
from ui.review import review
from ui.scope import scope
from ui.status import status
from ui.submission import submission
from ui.tier import tier
from ui import look
from html import escape
from workflow import rules

SCREENS = {
    "submission": submission,
    "review": review,
    "tier": tier,
    "scope": scope,
    "design": design,
    "results": results,
    "findings": findings,
    "status": status,
    "approval": approval,
    "monitoring": monitoring,
}
ROLE_HELP = {
    "developer": "Submits the model, answers questions and fixes findings.",
    "validator": "Reviews and tests the model independently.",
    "approver": "Decides whether the model may be used.",
}

st.set_page_config(page_title="Model validation", page_icon=":material/fact_check:", layout="wide", initial_sidebar_state="auto")  # open on desktop, closed on phones

look.inject()  # the design system: fonts, colours, glass surfaces (ui/look.py)

# Streamlit forgets widgets it doesn't draw. This keeps half-finished answers when the role or stage changes.
for key in list(st.session_state):
    if key.startswith(KEEP_PREFIXES):
        st.session_state[key] = st.session_state[key]

# A refresh keeps the open validation and stage, because both live in the address bar.
if "booted" not in st.session_state:
    st.session_state["booted"] = True
    if st.query_params.get("v"):
        open_validation(st.query_params["v"], st.query_params.get("stage"))

v = current()
if v is None and st.session_state.get("vid"):
    open_validation(None)  # the validation was deleted or the link was wrong
if "goto" in st.session_state:
    st.session_state["nav"] = st.session_state.pop("goto")

with st.sidebar:
    look.brand()
    look.rail_label("Working as")
    role = st.radio(
        "Working as",
        list(ROLE_NAMES),
        format_func=ROLE_NAMES.get,
        captions=[ROLE_HELP[r] for r in ROLE_NAMES],
        key="role",
        label_visibility="collapsed",
    )
    st.divider()

    options = ["home"]
    if v:
        options += [key for key, _, _ in rules.STAGES]
        if role == "validator" and v.versions:  # the chatbot is drawn only for the validator
            options.append("chat")
        look.rail_label("This validation")
        st.markdown(
            f'<div style="font:600 14px Manrope;color:var(--mv-text);line-height:1.3">{escape(v.name)}</div>'
            f'<div style="font-size:12px;color:var(--mv-muted);margin:.15rem 0 .5rem">{escape(v.id)} · {escape(v.validation_type)}</div>',
            unsafe_allow_html=True,
        )
    if st.session_state.get("nav") not in options:
        st.session_state["nav"] = rules.current_stage(v) if v else "home"

    done = rules.stage_done(v) if v else {}
    now_at = rules.current_stage(v) if v else None

    def label(key: str) -> str:
        if key == "home":
            return ":material/home: All validations"
        if key == "chat":
            return ":material/forum: Ask about this model"
        number = [k for k, _, _ in rules.STAGES].index(key) + 1
        icon = ":material/check_circle:" if done[key] else ":material/play_circle:" if key == now_at else ":material/lock:"
        mine = " · your turn" if key == now_at and rules.STAGE_OWNERS[key] == role else ""
        return f"{icon} {number}. {rules.STAGE_NAMES[key]}{mine}"

    nav = st.radio("Go to", options, format_func=label, key="nav", label_visibility="collapsed")
    if v and nav not in ("home", "chat"):
        st.toggle("Show activity panel", value=True, key="ui.panel")
    st.divider()
    look.profile(role)
    st.caption(
        "All three roles share this browser tab, so this shows how roles work rather than enforcing them. "
        "Work is saved as you go and survives a refresh."
    )

if v:
    st.query_params["v"] = v.id
    st.query_params["stage"] = nav
else:
    st.query_params.clear()

if nav == "home" or v is None:
    look.crumbs(role, ["Validations"])
    home(role)
elif nav == "chat":
    look.back_home(go)
    look.crumbs(role, ["Validations", v.name, "Ask about this model"])
    look.model_header(v, nav)
    chat(v)
else:
    look.back_home(go)
    look.crumbs(role, ["Validations", v.name, rules.STAGE_NAMES[nav]])
    look.model_header(v, nav)
    if st.session_state.get("ui.panel", True):
        # The working area takes most of the width; the activity panel sits beside it, and stacks below on small screens.
        with st.container(key="workspace"):
            main, side = st.columns([3, 1.1], gap="large")
            with main:
                SCREENS[nav](v, role)
            with side:
                look.side_panel(v)
    else:
        SCREENS[nav](v, role)
