"""Pieces every screen uses: the current validation, saving, the stage header and the LLM step."""

from datetime import datetime

import streamlit as st
from pydantic import ValidationError

import llm
from tiering.prompts import build_repair_message
from workflow import rules, store
from workflow.records import Validation

ROLE_NAMES = {"developer": "Developer", "validator": "Validator", "approver": "Approver"}

# Widgets whose answers survive a change of role or stage. They take no starting value, so Streamlit
# accepts having their saved value written back on every run.
KEEP_PREFIXES = ("developer.", "validator.", "flag.", "paste.", "round.", "card.")

# Widget keys that belong to one validation, cleared when another validation is opened.
WIDGET_PREFIXES = (
    "developer.", "validator.", "flag.", "paste.", "round.", "card.", "result.", "finding.",
    "draft.", "scope.", "status.", "approval.", "monitor.", "submit.", "chat",
)
# Buttons and file uploaders can't be given a value, so they use their own prefixes and are only cleared.
CLEAR_ONLY = ("btn.", "file.")
SCREEN_STATE = ("editing", "drafting", "chat_pending", "seeded", "results_gen")

LLM_TEXT = {
    "prompt_label": "See exactly what the LLM receives",
    "paste_help": "No API key is set, so this step runs by hand: open the section above, copy the text into any LLM chat, then paste its reply below.",
    "paste_label": "The LLM's reply",
    "failed": "The LLM's reply failed its checks, so nothing was saved. The problems are listed below.",
    "repair_help": "Send this back to the LLM, then paste its new reply:",
    "api_failed": "The LLM call failed: {error}",
    "running": "Waiting for the LLM. On the free tier this can take a minute or two.",
}


def current() -> Validation | None:
    vid = st.session_state.get("vid")
    return store.load(vid) if vid else None


def go(stage: str):
    """Ask the sidebar to show a stage on the next run (a widget's value can't change after it is drawn)."""
    st.session_state["goto"] = stage


def open_validation(vid: str | None, stage: str | None = None):
    for key in [k for k in st.session_state if k.startswith(WIDGET_PREFIXES + CLEAR_ONLY) or k in SCREEN_STATE]:
        del st.session_state[key]
    st.session_state["vid"] = vid
    v = store.load(vid) if vid else None
    go(stage or (rules.current_stage(v) if v else "home"))


def commit(v: Validation, step: str | None = None, **details):
    """Save, log the decision for the validation file (clause 12.1), and redraw."""
    store.save(v)
    if step:
        llm.log(validation=v.id, step=step, **details)
    st.rerun()


def stage_header(v: Validation, key: str, role: str) -> str:
    """Draw the stage title and say whose turn it is. Returns "act", "view" or "locked"."""
    number = [k for k, _, _ in rules.STAGES].index(key) + 1
    owner = rules.STAGE_OWNERS[key]
    st.caption(f"{v.name} · {v.id} · Stage {number} of {len(rules.STAGES)} · {ROLE_NAMES[owner]}'s step")
    st.title(rules.STAGE_NAMES[key])
    if not rules.stage_open(v, key):
        current = rules.STAGE_NAMES[rules.current_stage(v)]
        st.warning(f"This stage opens once the earlier ones are done. The validation is at: {current}.")
        return "locked"
    return "act" if role == owner else "view"


def turn_note(owner: str):
    st.info(f"This is the {ROLE_NAMES[owner].lower()}'s step. To work on it, choose {ROLE_NAMES[owner]} under \"Working as\" in the sidebar.")


def show_document(v: Validation, label: str = "Model document"):
    with st.expander(f"{label} (version {len(v.versions)})"):
        st.table([{"Field": f.id, "Name": f.name, "Text": f.text} for f in v.fields if f.text])


def llm_step(v: Validation, step: str, messages, parse, label: str, saved: bool = True, auto: bool = False):
    # Several LLM steps can share a page (one per finding), so the button is keyed by step.
    """Get a checked LLM reply for one step. Returns None until there is one.

    `saved` allows the sample's saved reply. `auto` calls the API without a button press.
    """
    with st.expander(LLM_TEXT["prompt_label"]):
        st.code(llm.as_text(messages), language=None, wrap_lines=True)

    sample = saved and v.source == "sample"
    by_hand = not sample and not llm.api_ready()
    if by_hand:
        st.caption(LLM_TEXT["paste_help"])
        pasted = st.text_area(LLM_TEXT["paste_label"], key=f"paste.{step}")
    if not (auto and not by_hand) and not st.button(label, type="primary", key=f"btn.llm.{step}"):
        return None

    route = "by hand" if by_hand else "saved reply" if sample else llm.model()
    prompt = llm.as_text(messages)
    try:
        if by_hand:
            result = parse(llm.json_only(pasted))
        elif sample:
            result = parse(llm.saved_reply(step))
        else:
            with st.spinner(LLM_TEXT["running"]):
                result = llm.ask_until_valid(messages, parse)
            route = llm.last_model  # the fallback list may have moved to another model
        llm.log(validation=v.id, step=step, route=route, outcome="passed", prompt=prompt, reply=result.model_dump())
        return result
    except ValidationError as error:
        problems = llm.problems_in(error)
        llm.log(validation=v.id, step=step, route=route, outcome="failed", prompt=prompt, problems=problems)
        st.error(LLM_TEXT["failed"])
        st.text("\n".join(problems))
        if by_hand:
            st.caption(LLM_TEXT["repair_help"])
            st.code(build_repair_message(problems)["content"], language=None, wrap_lines=True)
    except RuntimeError as error:
        st.error(LLM_TEXT["api_failed"].format(error=error))
    return None


def now() -> datetime:
    return datetime.now().replace(microsecond=0)
