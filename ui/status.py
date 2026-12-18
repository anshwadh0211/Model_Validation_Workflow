"""Stage 8: rules propose the status from the highest open finding; the validator sets conditions and issues the report."""

from datetime import date

import streamlit as st

import llm
from ui.common import commit, llm_step, stage_header, turn_note
from workflow import report, rules
from workflow.llm_tasks import build_summary_messages, parse_summary
from workflow.records import Condition, Validation

T = {
    "intro": "The status follows the highest-severity open finding (policy clause 8.1). For each Medium finding you set a condition and the developer accepts or refuses it. When you give the status, the report is created from the records and locked (clause 12.2).",
    "proposed": "Proposed status: **{status}**",
    "driver": "It follows {id} ({severity}): {title}.",
    "no_driver": "No open finding above Low.",
    "conditions_title": "Conditions for Medium findings",
    "condition_label": "Condition for {id}: {title}",
    "condition_help": "For example: limit use, add a safeguard, apply an overlay, or monitor more often (clause 8.6).",
    "save_conditions": "Save the conditions",
    "waiting_developer": "Waiting for the developer to accept or refuse each condition. They do this on this page as Developer.",
    "reason_label": "Your reasoning for the status",
    "reason_help": "Why this status: the finding that drives it, and anything the approver should weigh.",
    "give": "Give the status and issue the report",
    "error_reason": "Write your reasoning first.",
    "error_conditions": "Every Medium finding needs a condition the developer has answered.",
    "issued": "Status given on {day}: {status}. The report below is locked; later changes go to the findings tracker.",
    "download": "Download the report (Word)",
    "developer_intro": "Accept or refuse each condition. A refused condition goes to the approver (clause 8.6).",
    "accept": "I accept this condition",
    "refuse": "I refuse this condition",
    "note": "Note for the validator",
}


def medium_open(v: Validation):
    return [f for f in v.findings if f.status == "Open" and f.severity == "Medium"]


def developer_view(v: Validation):
    st.write(T["developer_intro"])
    if not v.conditions:
        st.info("No conditions have been set.")
    for i, c in enumerate(v.conditions):
        with st.container(border=True):
            st.markdown(f"**{c.finding_id}**")
            st.text(c.text)
            if c.accepted is not None:
                st.caption("You accepted this." if c.accepted else "You refused this.")
                continue
            note = st.text_input(T["note"], key=f"status.note.{i}")
            accept, refuse = st.columns(2)
            if accept.button(T["accept"], key=f"btn.accept.condition.{i}"):
                c.accepted, c.developer_note = True, note.strip()
                commit(v, "condition", finding=c.finding_id, accepted=True)
            if refuse.button(T["refuse"], key=f"btn.refuse.condition.{i}"):
                c.accepted, c.developer_note = False, note.strip()
                commit(v, "condition", finding=c.finding_id, accepted=False)


def executive_summary(v: Validation) -> str:
    """The LLM drafts from the report as it would stand now; the validator edits. Returns the edited text."""
    st.subheader("Executive summary")
    st.caption("Optional. The LLM drafts it from the report; you edit it, and your text goes into the report. Every finding and test it names must exist, every number must be in the report, and it must state the status exactly.")
    if not v.summary_drafted:
        preview = report.to_markdown(report.build(v, date.today()))
        snapshot = v.model_copy(deep=True)
        result = llm_step(v, "report.summary", build_summary_messages(snapshot, preview), lambda raw: parse_summary(raw, snapshot, preview), "Draft the executive summary", saved=llm.has_saved_reply("report.summary"))
        if result:
            v.summary_drafted = v.executive_summary = result.text()
            for key in [k for k in st.session_state if k == "status.summary"]:
                del st.session_state[key]
            commit(v, "executive summary", drafted=True)
    elif st.button("Draft it again", key="btn.summary.again"):
        v.summary_drafted = ""
        commit(v)
    return st.text_area("Executive summary", value=v.executive_summary, height=180, key="status.summary")


def show_report(v: Validation):
    title = f"Validation report: {v.name} ({v.id})"
    st.download_button(T["download"], report.to_docx(v.report, title), file_name=f"{v.id} validation report.docx", mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    with st.container(border=True):
        st.markdown(report.to_markdown(v.report))


def status(v: Validation, role: str):
    mode = stage_header(v, "status", role)
    if mode == "locked":
        return
    if v.status_given:
        st.success(T["issued"].format(day=v.status_given, status=rules.status(v.findings)))
        show_report(v)
        return
    if role == "developer":
        developer_view(v)
        return
    if mode == "view":
        turn_note("validator")
        return

    st.write(T["intro"])
    proposed = rules.status(v.findings)
    top = rules.highest_open(v.findings)
    st.markdown(T["proposed"].format(status=proposed))
    st.caption(T["driver"].format(id=top.id, severity=top.severity, title=top.title) if top else T["no_driver"])

    mediums = medium_open(v)
    if mediums:
        st.subheader(T["conditions_title"])
        existing = {c.finding_id: c for c in v.conditions}
        texts = {}
        for f in mediums:
            texts[f.id] = st.text_area(T["condition_label"].format(id=f.id, title=f.title), value=existing[f.id].text if f.id in existing else "", help=T["condition_help"], key=f"status.condition.{f.id}")
            if f.id in existing and existing[f.id].accepted is not None:
                st.caption(f"Developer {'accepted' if existing[f.id].accepted else 'refused'} this condition. {existing[f.id].developer_note}")
        if st.button(T["save_conditions"]):
            v.conditions = [
                existing[fid] if fid in existing and existing[fid].text == text.strip() else Condition(finding_id=fid, text=text.strip())
                for fid, text in texts.items()
                if text.strip()
            ]
            commit(v, "conditions", conditions=[c.model_dump() for c in v.conditions])
        if any(c.accepted is None for c in v.conditions):
            st.info(T["waiting_developer"])

    reason = st.text_area(T["reason_label"], value=v.status_reason, help=T["reason_help"], key="status.reason")
    summary = executive_summary(v)
    if st.button(T["give"], type="primary"):
        answered = {c.finding_id for c in v.conditions if c.accepted is not None}
        if not reason.strip():
            st.error(T["error_reason"])
        elif any(f.id not in answered for f in mediums):
            st.error(T["error_conditions"])
        else:
            v.status_reason = reason.strip()
            v.executive_summary = summary.strip()
            v.status_given = date.today()
            v.report = report.build(v, v.status_given)
            commit(v, "status", status=proposed, reason=v.status_reason)
