"""Stage 9: the approver decides on the validator's recommendation (policy clauses 8.4 and 8.5)."""

from datetime import date

import streamlit as st

from ui.common import commit, stage_header, turn_note
from ui.status import show_report
from workflow import rules
from workflow.records import Decision, Validation

DECISIONS = ["Approve", "Approve with conditions", "Reject"]

T = {
    "intro": "Read the report and decide. You may not change a finding or its severity; a decision against the recommendation needs written reasons, which go to senior management (clause 8.5).",
    "recommendation": "The validator recommends: **{status}**",
    "authority": "For {tier}, the approval authority is: {approver} (clause 4.7).",
    "name": "Your name or committee",
    "decision": "Your decision",
    "reasons": "Your reasons",
    "reasons_help": "Required when you go against the recommendation.",
    "decide": "Record the decision",
    "error_name": "Enter your name or committee.",
    "error_reasons": "This goes against the recommendation, so give your reasons.",
    "decided": "{decision} by {approver} on {day}.",
    "next": "Next revalidation due: {due}. Monitoring starts now.",
    "rejected": "The model is rejected and must not be used. A new validation cycle starts once developers have re-evaluated it.",
    "report_title": "Validation report",
}


def approval(v: Validation, role: str):
    mode = stage_header(v, "approval", role)
    if mode == "locked":
        return
    tier = v.tier.tier.label
    recommended = rules.status(v.findings)
    if v.decision:
        d = v.decision
        st.success(T["decided"].format(decision=d.decision, approver=d.approver, day=d.on))
        if d.reasons:
            st.text(d.reasons)
        if d.decision == "Reject":
            st.warning(T["rejected"])
        else:
            st.caption(T["next"].format(due=rules.next_revalidation(tier, d.on)))
        return
    if mode == "view":
        turn_note("approver")
        return

    st.write(T["intro"])
    st.markdown(T["recommendation"].format(status=recommended))
    st.caption(T["authority"].format(tier=tier, approver=rules.APPROVER[tier]))
    with st.expander(T["report_title"]):
        show_report(v)

    approver = st.text_input(T["name"], value=rules.APPROVER[tier], key="approval.name")
    decision = st.radio(T["decision"], DECISIONS, index=None, horizontal=True, key="approval.decision")
    reasons = st.text_area(T["reasons"], help=T["reasons_help"], key="approval.reasons")
    if st.button(T["decide"], type="primary"):
        if not decision:
            st.error("Choose a decision.")
        elif not approver.strip():
            st.error(T["error_name"])
        elif not rules.decision_matches(recommended, decision) and not reasons.strip():
            st.error(T["error_reasons"])
        else:
            today = date.today()
            v.decision = Decision(approver=approver.strip(), decision=decision, reasons=reasons.strip(), on=today)
            if decision != "Reject":
                v.monitoring_start = today
            commit(v, "approval", decision=decision, approver=approver.strip(), against_recommendation=not rules.decision_matches(recommended, decision))
