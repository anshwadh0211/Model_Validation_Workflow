"""The start page: what the workflow does, and every validation on record."""

from html import escape

import streamlit as st

from ui.common import ROLE_NAMES, now, open_validation
from workflow import rules, store
from workflow.records import Validation

T = {
    "title": "Model validation workflow",
    "intro": (
        "A bank must check every model independently before using it. This site runs that check from start "
        "to finish: the developer submits the model document, the validator reviews it, sets the risk tier, "
        "designs and records the tests and raises findings, and an approver makes the final decision. "
        "An LLM drafts summaries, test ideas and findings, and every claim it makes must quote the model "
        "document. People make every decision, and rules calculate scores, pass or fail, and status."
    ),
    "roles": "Three people take part. Choose who you are working as in the sidebar; the site shows each person their own steps.",
    "stages_title": "The ten stages",
    "start_title": "Start",
    "new": "Start a new validation",
    "new_help": "The developer uploads their own model document.",
    "sample": "Try the worked example",
    "sample_help": "A made-up personal loan model with saved LLM replies, so it runs with no API key.",
    "list_title": "Validations",
    "none": "No validations yet. Start one above.",
    "open": "Open",
}

STAGE_HELP = {
    "submission": "Uploads the model document and answers the 20 risk questions.",
    "review": "Reads the LLM's summary and flags, then accepts the document or returns it.",
    "tier": "Settles the 20 questions after the LLM answers them blind. Rules give the tier.",
    "scope": "Confirms the validation type, scope and cut-off date, and asks for data and code.",
    "design": "Designs test cards with the LLM, each with a pass rule fixed in advance.",
    "results": "Runs the tests by hand and enters the results. Rules mark number checks pass or fail.",
    "findings": "Turns failed tests and document issues into findings and sets their severity.",
    "status": "Rules propose the status from the highest open finding, and the report is issued.",
    "approval": "Approves, approves with conditions, or rejects the model.",
    "monitoring": "Enters monitoring results. Rules flag Amber, Red and late results.",
}


def create(source: str) -> Validation:
    v = Validation(id=store.new_id(), created=now(), source=source)
    store.save(v)
    return v


HERO = {
    "developer": (
        "Developer workspace",
        "Every model has a story.<br><em>Make yours verifiable.</em>",
        "Submit model documents, answer the validator's questions and track each validation to approval.",
    ),
    "validator": (
        "Validator workspace",
        "Confidence starts<br><em>with validation.</em>",
        "Review documents, settle the risk tier, design and record tests, and raise findings that hold up.",
    ),
    "approver": (
        "Approver workspace",
        "Every decision,<br><em>on the record.</em>",
        "Read the validator's recommendation and report, then approve, approve with conditions, or reject.",
    ),
}


def stat(number: int, label: str):
    with st.container(border=True):
        st.markdown(f'<div class="mv-stat"><span class="mv-stat-n">{number}</span><span class="mv-stat-l">{label}</span></div>', unsafe_allow_html=True)


def hero(role: str, records):
    kicker, title, text = HERO[role]
    waiting = [v for v, _ in records if rules.STAGE_OWNERS[rules.current_stage(v)] == role]
    with st.container(key="hero"):
        words, stats = st.columns([1.45, 1], gap="large")
        with words:
            st.markdown(
                f'<div class="mv-hero-kicker">{kicker}</div><div class="mv-hero-title">{title}</div>'
                f'<div class="mv-hero-text">{T["intro"].split(". This site")[0]}. {text}</div>',
                unsafe_allow_html=True,
            )
            first, second = st.columns([1, 1])
            if role == "developer":
                if first.button(T["new"], key="home.new", type="primary", width="stretch"):
                    open_validation(create("upload").id, "submission")
                    st.rerun()
                if second.button(T["sample"], key="home.sample", width="stretch"):
                    open_validation(create("sample").id, "submission")
                    st.rerun()
            else:
                label = "Open my next validation" if waiting else "Nothing waiting for you"
                if first.button(label, key="home.next", type="primary", disabled=not waiting, width="stretch"):
                    open_validation(waiting[0].id)
                    st.rerun()
                if second.button(T["sample"], key="home.sample", width="stretch"):
                    open_validation(create("sample").id, "submission")
                    st.rerun()
        with stats:
            open_findings = sum(1 for v, _ in records for f in v.findings if f.status == "Open")
            approved = sum(1 for v, _ in records if v.decision and v.decision.decision != "Reject")
            top, bottom = st.columns(2), st.columns(2)
            with top[0]:
                stat(len(records), "Validations on record")
            with top[1]:
                stat(len(waiting), f"Waiting for the {ROLE_NAMES[role].lower()}")
            with bottom[0]:
                stat(open_findings, "Open findings")
            with bottom[1]:
                stat(approved, "Approved for use")


def status_text(v: Validation) -> str:
    if v.decision:
        return v.decision.decision
    if v.status_given:
        return rules.status(v.findings)
    return "In progress"


TONE = {"Approve": "mv-ok", "Recommended": "mv-ok", "Approve with conditions": "mv-wait", "Recommended with conditions": "mv-wait",
        "Reject": "mv-bad", "Not recommended": "mv-bad", "In progress": "mv-info"}


def home(role: str):
    records = store.all_validations()
    hero(role, records)

    waiting = [(v, u) for v, u in records if rules.STAGE_OWNERS[rules.current_stage(v)] == role]
    table, side = st.columns([2.3, 1], gap="large")
    with side:
        st.markdown(f'<div class="mv-panel-title">Waiting for you · {ROLE_NAMES[role]}</div>', unsafe_allow_html=True)
        if not waiting:
            st.caption("Nothing is waiting for you. Switch role in the sidebar to see other people's steps.")
        for v, _ in waiting[:6]:
            with st.container(border=True):
                stage = rules.current_stage(v)
                st.markdown(
                    f'<div style="font:600 14px Manrope;color:var(--mv-text)">{escape(v.name)}</div>'
                    f'<div style="font-size:12px;color:var(--mv-text2);margin:.15rem 0 .5rem">{escape(v.id)} · {escape(rules.STAGE_NAMES[stage])}</div>',
                    unsafe_allow_html=True,
                )
                if st.button("Continue", key=f"home.attn.{v.id}", width="stretch"):
                    open_validation(v.id)
                    st.rerun()
        st.markdown('<div class="mv-panel-title" style="margin-top:1.6rem">Start</div>', unsafe_allow_html=True)
        st.caption(f"{T['new_help']} {T['sample_help']}")

    with table:
        head, search = st.columns([1, 1])
        head.subheader(T["list_title"])
        query = search.text_input("Search validations", placeholder="Search by model name or ID", label_visibility="collapsed", key="home.search")
        shown = [(v, u) for v, u in records if not query or query.lower() in f"{v.name} {v.id}".lower()]
        if not records:
            st.info(T["none"])
        elif not shown:
            st.caption(f"No validation matches \"{query}\".")
        else:
            with st.container(key="vtable"):
                cols = st.columns([3, 1.9, 2.3, 0.9])
                for col, label in zip(cols, ("Model", "Stage", "Status", "")):
                    col.markdown(f'<div class="mv-th">{label}</div>', unsafe_allow_html=True)
                for v, updated in shown:
                    stage = rules.current_stage(v)
                    name, where, state, action = st.columns([3, 1.9, 2.3, 0.9])
                    name.markdown(
                        f'<div class="mv-row-name">{escape(v.name)}</div>'
                        f'<div style="font-size:12px;color:var(--mv-muted)">{escape(v.id)} · {escape(v.validation_type)} · '
                        f'{"worked example" if v.source == "sample" else "uploaded"} · updated {escape(updated[:16].replace("T", " "))}</div>',
                        unsafe_allow_html=True,
                    )
                    number = [k for k, _, _ in rules.STAGES].index(stage) + 1
                    tier = f" · {v.tier.tier.label}" if v.tier else ""
                    where.markdown(
                        f'<div style="font-size:14px;color:var(--mv-text)">{number:02d} · {escape(rules.STAGE_NAMES[stage])}</div>'
                        f'<div style="font-size:12px;color:var(--mv-muted)">{ROLE_NAMES[rules.STAGE_OWNERS[stage]]}{escape(tier)}</div>',
                        unsafe_allow_html=True,
                    )
                    text = status_text(v)
                    state.markdown(f'<span class="mv-chip"><span class="mv-dot {TONE[text]}"></span>{escape(text)}</span>', unsafe_allow_html=True)
                    if action.button(T["open"], key=f"home.open.{v.id}", width="stretch"):
                        open_validation(v.id)
                        st.rerun()

    st.subheader(T["stages_title"])
    st.caption(T["roles"])
    st.table(
        [
            {"Stage": f"{i:02d} · {name}", "Who": ROLE_NAMES[owner], "What happens": STAGE_HELP[key]}
            for i, (key, name, owner) in enumerate(rules.STAGES, 1)
        ]
    )
