"""Stage 7: failed tests and document issues become draft findings. The validator decides each one; developers respond."""

from datetime import date

import streamlit as st

import llm
from ui.common import commit, llm_step, stage_header, turn_note
from ui.results import show_analysis, show_summary
from workflow import rules
from workflow.llm_tasks import ResponseAssessment, build_response_messages, build_wording_messages, parse_response, parse_wordings
from workflow.records import CATEGORIES, DraftOutcome, Finding, Response, Validation

SEVERITIES = ["High", "Medium", "Low"]
SEVERITY_COLOURS = {"High": "red", "Medium": "orange", "Low": "blue", None: "gray"}

T = {
    "intro": "Every failed test and every document flag you marked as a finding becomes a draft. You decide what stands, set the category and severity, and can add findings of your own. Severity is your judgement of the harm the issue could cause (policy clause 7.3, Appendix B).",
    "hitl_title": "Human in the loop",
    "hitl_question": "Does a qualified person review each decision before it takes effect, and can they override it?",
    "hitl_help": "If yes, every finding's severity drops one level automatically, and Low stays Low (clause 7.5). Field 2.8 says:",
    "view_title": "Your initial view",
    "view_label": "Before you see any drafts, note which findings you expect and how severe they are.",
    "view_help": "Policy Appendix B asks for this first, so the drafts don't anchor your judgement (clause 11.6).",
    "save_view": "Save my initial view",
    "analysis_title": "What the results show",
    "draft_button": "Draft findings from the results and document review",
    "drafts_title": "Drafts to decide",
    "no_drafts": "Nothing to draft: no test failed and no document flag was marked as a finding.",
    "accept": "Accept this finding",
    "reject": "Reject this draft",
    "own_title": "Add a finding of your own",
    "add": "Add this finding",
    "register_title": "Findings register",
    "none": "No findings yet.",
    "close": "Close this finding",
    "close_note": "Why can it close? Name the evidence you reviewed.",
    "reopen": "Reopen",
    "finish": "Finish findings",
    "error_drafts": "Accept or reject every draft first.",
    "error_view": "Save your initial view first.",
    "finished": "Findings finished. Next stage: Status and report.",
    "developer_intro": "These are the validator's findings. Respond to each one: accept it, dispute it with evidence, or propose a fix (Procedure 6). Your responses go into the report.",
    "respond": "Your response",
    "respond_text": "Details",
    "send": "Send response",
    "plan": "Remediation plan",
    "plan_help": "How you will close this finding. An outline is enough at this stage (clause 9.1).",
    "save_plan": "Save the plan",
}


def finding_form(prefix: str, f: Finding) -> Finding:
    """Editable fields for a draft or a new finding. Returns the edited copy."""
    title = st.text_input("Title", value=f.title, key=f"{prefix}.title")
    category = st.selectbox("Category (clause 7.2)", CATEGORIES, index=CATEGORIES.index(f.category) if f.category in CATEGORIES else 0, key=f"{prefix}.category")
    description = st.text_area("What is wrong", value=f.description, key=f"{prefix}.description")
    evidence = st.text_area("Evidence, one item per line (a test, a document field, a response)", value="\n".join(f.evidence), key=f"{prefix}.evidence")
    impact = st.text_area("Impact: what harm could it cause, and to whom?", value=f.impact, key=f"{prefix}.impact")
    severity = st.radio("Severity before the HITL drop", SEVERITIES, index=SEVERITIES.index(f.severity_before) if f.severity_before else None, horizontal=True, key=f"{prefix}.severity")
    recommendation = st.text_area("Recommendation", value=f.recommendation, key=f"{prefix}.recommendation")
    owner = st.text_input("Owner", value=f.owner, key=f"{prefix}.owner")
    return f.model_copy(
        update={
            "title": title.strip(),
            "category": category,
            "description": description.strip(),
            "evidence": [line.strip() for line in evidence.splitlines() if line.strip()],
            "impact": impact.strip(),
            "severity_before": severity,
            "recommendation": recommendation.strip(),
            "owner": owner.strip(),
        }
    )


def next_id(v: Validation) -> str:
    return f"F-{len(v.findings) + 1:02d}"


def severity_text(f: Finding) -> str:
    if f.hitl and f.severity != f.severity_before:
        return f"{f.severity} (was {f.severity_before} before the HITL drop)"
    return str(f.severity)


def show_register(v: Validation, role: str, editable: bool):
    st.subheader(T["register_title"])
    if not v.findings:
        st.info(T["none"])
        return
    due_from = v.plan.cut_off if v.plan else None
    for f in v.findings:
        with st.container(border=True):
            head, badge = st.columns([5, 1])
            head.markdown(f"**{f.id} · {f.title}**")
            badge.badge(f.severity or "No severity", color=SEVERITY_COLOURS[f.severity])
            st.caption(f"{f.category} · Severity: {severity_text(f)} · Owner: {f.owner} · {f.status} · Source: {f.source}")
            st.text(f.description)
            due = rules.deadlines(f.severity, due_from) if due_from else None
            if due and f.status == "Open":
                st.caption(f"Plan due {due[0]}, closure due {due[1]} (clause 9.1).")
            for r in f.responses:
                st.caption(f"Developer, {r.on}: {r.kind}")
                st.text(r.text)
            if f.remediation_plan:
                st.caption("Remediation plan")
                st.text(f.remediation_plan)
            if f.closure_note:
                st.caption("Closed because")
                st.text(f.closure_note)
            if role == "developer" and f.status == "Open":
                developer_response(v, f)
            if editable and role == "validator":
                if f.responses and f.status == "Open":
                    assess_response(v, f)
                with st.expander(f"Change {f.id}"):
                    changed = finding_form(f"finding.edit.{f.id}", f)
                    if st.button("Save the changes", key=f"btn.edit.{f.id}"):
                        problems = rules.finding_problems(changed)
                        for problem in problems:
                            st.error(problem)
                        if not problems:
                            v.findings[v.findings.index(f)] = changed
                            commit(v, "finding", decision="changed", finding=changed.model_dump())
                if f.status == "Open":
                    note = st.text_input(T["close_note"], key=f"finding.{f.id}.note")
                    if st.button(T["close"], key=f"btn.close.{f.id}") and note.strip():
                        f.status, f.closure_note = "Closed", note.strip()
                        commit(v, "finding", decision="closed", finding=f.id, note=f.closure_note)
                elif st.button(T["reopen"], key=f"btn.reopen.{f.id}"):
                    f.status, f.closure_note = "Open", ""
                    commit(v, "finding", decision="reopened", finding=f.id)


SUGGESTIONS = {"keep": "keep the finding as it is", "change": "change the finding", "close": "close the finding"}


def assess_response(v: Validation, f: Finding):
    """The LLM reads the developer's latest response. The validator still keeps, changes or closes the finding."""
    current = f.assessment if f.assessment and f.assessment.get("responses") == len(f.responses) else None
    if current:
        a = ResponseAssessment.model_validate({k: x for k, x in current.items() if k != "responses"})
        st.info(f"LLM suggests you {SUGGESTIONS[a.suggestion]}. {a.reasoning}")
        st.caption(f'From the response: "{a.response_quote}"')
        st.caption(f"Check before acting: {a.evidence_needed}")
        return
    snapshot = v.model_copy(deep=True)
    result = llm_step(
        v,
        f"response.{f.id}.{len(f.responses)}",
        build_response_messages(snapshot, f.id),
        lambda raw: parse_response(raw, snapshot, f.id),
        "Ask the LLM how this response affects the finding",
        saved=False,
    )
    if result:
        f.assessment = {**result.model_dump(), "responses": len(f.responses)}
        commit(v, "response assessment", finding=f.id, suggestion=result.suggestion)


def developer_response(v: Validation, f: Finding):
    kind = st.radio(T["respond"], ["Accept", "Dispute", "Propose a fix"], index=None, horizontal=True, key=f"finding.{f.id}.kind")
    text = st.text_area(T["respond_text"], key=f"finding.{f.id}.text")
    if st.button(T["send"], key=f"btn.send.{f.id}") and kind and text.strip():
        f.responses.append(Response(kind=kind, text=text.strip(), on=date.today()))
        commit(v, "finding response", finding=f.id, kind=kind, text=text.strip())
    plan = st.text_area(T["plan"], value=f.remediation_plan, help=T["plan_help"], key=f"finding.{f.id}.plan")
    if st.button(T["save_plan"], key=f"btn.plan.{f.id}") and plan.strip():
        f.remediation_plan = plan.strip()
        commit(v, "remediation plan", finding=f.id, plan=f.remediation_plan)


def improve_wording(v: Validation):
    """The LLM rewrites each draft and suggests a category and severity. It comes after the initial view on purpose."""
    st.caption("Optional. The LLM rewrites each draft so a model owner understands it at once, and suggests a category and severity. It keeps the drafts' facts: every number must come from the records and every quote must be exact.")
    snapshot = v.model_copy(deep=True)
    result = llm_step(v, "findings.wording", build_wording_messages(snapshot), lambda raw: parse_wordings(raw, snapshot), "Have the LLM improve the wording", saved=llm.has_saved_reply("findings.wording"))
    if result:
        by_source = {w.source: w for w in result.wordings}
        for draft in v.drafts:
            w = by_source[draft.source]
            draft.title, draft.description, draft.impact, draft.recommendation = w.title, w.description, w.impact, w.recommendation
            draft.llm_category, draft.llm_severity, draft.llm_severity_reason = w.category, w.severity, w.severity_reason
            if w.field_id and not any(w.quote in e for e in draft.evidence):  # the flag behind a draft often quotes it already
                draft.evidence.append(f'Model document field {w.field_id}: "{w.quote}"')
        v.wording_applied = True
        for key in [k for k in st.session_state if k.startswith("draft.")]:
            del st.session_state[key]
        commit(v, "finding wording", drafts=len(v.drafts))


def decide_drafts(v: Validation):
    st.subheader(T["drafts_title"])
    for draft in list(v.drafts):
        with st.container(border=True):
            st.caption(f"Draft {draft.id} · from {draft.source}")
            if draft.llm_severity:
                st.info(f"LLM suggests: {draft.llm_category}, {draft.llm_severity}. {draft.llm_severity_reason} You decide; nothing is pre-selected.")
            edited = finding_form(f"draft.{draft.id}", draft)
            accept, reject = st.columns(2)
            if accept.button(T["accept"], key=f"btn.accept.{draft.id}", type="primary"):
                problems = rules.finding_problems(edited)
                for problem in problems:
                    st.error(problem)
                if not problems:
                    changed = edited.model_dump(exclude={"severity_before"}) != draft.model_dump(exclude={"severity_before"})
                    v.findings.append(edited.model_copy(update={"id": next_id(v), "hitl": bool(v.hitl)}))
                    v.drafts.remove(draft)
                    matched = edited.severity_before == draft.llm_severity if draft.llm_severity else None
                    v.draft_outcomes.append(DraftOutcome(draft_id=draft.id, outcome="edited" if changed else "accepted", severity_matched_llm=matched))
                    commit(v, "finding", decision="accepted", draft=draft.id, edited=changed, finding=v.findings[-1].model_dump())
            if reject.button(T["reject"], key=f"btn.reject.{draft.id}"):
                v.drafts.remove(draft)
                v.draft_outcomes.append(DraftOutcome(draft_id=draft.id, outcome="rejected"))
                commit(v, "finding", decision="rejected", draft=draft.id)


def findings(v: Validation, role: str):
    mode = stage_header(v, "findings", role)
    if mode == "locked":
        return
    if role == "developer":
        st.write(T["developer_intro"])
        show_register(v, role, editable=False)
        return
    if v.findings_done or mode == "view":
        if v.findings_done:
            st.success(T["finished"])
        else:
            turn_note("validator")
        show_register(v, role, editable=v.findings_done and role == "validator" and v.status_given is None)
        return

    st.write(T["intro"])
    st.subheader(T["hitl_title"])
    st.caption(T["hitl_help"])
    st.text(v.document.get("2.8", "(field 2.8 is blank)"))
    answer = st.radio(T["hitl_question"], ["Yes", "No"], index=None if v.hitl is None else (0 if v.hitl else 1), horizontal=True, key="finding.hitl")
    if answer is not None and (answer == "Yes") != v.hitl:
        v.hitl = answer == "Yes"
        for f in v.findings:
            f.hitl = v.hitl
        commit(v, "hitl", hitl=v.hitl)

    st.subheader(T["view_title"])
    if not v.initial_view:
        view = st.text_area(T["view_label"], help=T["view_help"], key="finding.view")
        if st.button(T["save_view"]) and view.strip():
            v.initial_view = view.strip()
            commit(v, "initial view", view=v.initial_view)
        return
    st.text(v.initial_view)

    st.subheader(T["analysis_title"])
    show_summary(v)
    show_analysis(v, can_ask=False)
    # ponytail: tomorrow the LLM adds a written analysis here, citing test IDs and fields.
    if not v.drafts and not v.draft_outcomes and st.button(T["draft_button"], type="primary"):
        v.drafts = rules.draft_findings(v)
        if not v.drafts:
            st.info(T["no_drafts"])
        else:
            commit(v, "finding drafts", count=len(v.drafts))
    if v.drafts and not v.wording_applied:
        improve_wording(v)
    if v.drafts:
        decide_drafts(v)

    with st.expander(T["own_title"]):
        blank = Finding(id="new", title="", category="Methodology", description="", evidence=[], owner=rules.model_owner(v))
        own = finding_form("finding.new", blank)
        if st.button(T["add"]):
            problems = rules.finding_problems(own) + ([] if own.title else ["Give it a title."])
            for problem in problems:
                st.error(problem)
            if not problems:
                v.findings.append(own.model_copy(update={"id": next_id(v), "hitl": bool(v.hitl)}))
                for key in [k for k in st.session_state if k.startswith("finding.new.")]:
                    del st.session_state[key]
                commit(v, "finding", decision="added", finding=v.findings[-1].model_dump())

    show_register(v, role, editable=True)
    if st.button(T["finish"]):
        if v.drafts:
            st.error(T["error_drafts"])
        elif v.hitl is None:
            st.error("Answer the human-in-the-loop question first.")
        else:
            v.findings_done = True
            commit(v, "findings", decision="finished", count=len(v.findings))
