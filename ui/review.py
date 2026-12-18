"""Stage 2: the LLM summarises the document and flags problems; the validator accepts it or returns it."""

import streamlit as st

from mdd.checks import build_check_messages, parse_review, rule_problems
from ui.common import commit, llm_step, show_document, stage_header, turn_note
from workflow.records import Validation

KIND_LABELS = {"vague": "Vague", "unsupported": "Unsupported", "inconsistent": "Inconsistent", "missing": "Missing"}
FLAG_DECISIONS = {"Documentation": "Documentation finding", "Specification": "Specification finding", "none": "Not an issue"}

T = {
    "intro": "The LLM reads the model document and gives you a five-line summary, missing information and discrepancies. Each claim it makes quotes the document, and the workflow checks every quote. You decide what each flag means.",
    "start": "Review the document",
    "changed": "Changed since version {old}: {fields}",
    "summary_title": "Model summary",
    "summary_source": "From field {field}",
    "missing_title": "Missing information",
    "none_missing": "Rules found nothing missing.",
    "must_return": "Required information is missing, so the document has to go back to the developer.",
    "discrepancies_title": "Discrepancies",
    "none_flagged": "The LLM flagged no discrepancies.",
    "decision": "Your decision",
    "decision_help": "A Documentation or Specification finding becomes a draft finding at the Findings stage.",
    "independence": "I had no part in building this model (policy clause 3.3).",
    "accept": "Accept the document",
    "send_back": "Return it to the developer",
    "error_undecided": "Decide on every flag first. {count} left.",
    "error_independence": "Confirm that you had no part in building the model.",
    "accepted": "You accepted version {version} of the document. Next stage: Risk tier.",
    "waiting": "The validator is reviewing the document.",
    "returned": "The document is back with the developer, with {count} points to answer.",
}


def changed_fields(v: Validation) -> list[str]:
    if len(v.versions) < 2:
        return []
    old = {f.id: f.text for f in v.versions[-2].fields}
    return [f.id for f in v.fields if old.get(f.id) != f.text]


def show_flag(number: int, flag, names: dict[str, str], decide: bool):
    with st.container(border=True):
        st.badge(KIND_LABELS[flag.kind], color="orange")
        st.markdown(f"**Field {flag.field_id}: {names.get(flag.field_id, '')}**")
        # Text from the document and the LLM goes through st.text, so it is never read as Markdown.
        parts = [("Problem", flag.problem), ("Question for the developer", flag.question)]
        if flag.quote:
            parts.insert(0, ("Quote", flag.quote))
        for label, text in parts:
            st.caption(label)
            st.text(text)
        if decide:
            st.radio(T["decision"], list(FLAG_DECISIONS), index=None, horizontal=True, format_func=FLAG_DECISIONS.get, help=T["decision_help"], key=f"flag.{number}")


def review(v: Validation, role: str):
    mode = stage_header(v, "review", role)
    if mode == "locked":
        return
    if v.review_accepted:
        st.success(T["accepted"].format(version=len(v.versions)))
        show_summary(v, decide=False)
        return
    if mode == "view":
        turn_note("validator")
        if v.awaiting_resubmission:
            st.info(T["returned"].format(count=len(v.returned_questions)))
        return

    st.write(T["intro"])
    changed = changed_fields(v)
    if changed:
        st.info(T["changed"].format(old=len(v.versions) - 1, fields=", ".join(changed)))
    show_document(v)

    if v.review is None:
        messages = build_check_messages(v.fields)
        document = v.document
        result = llm_step(v, "check", messages, lambda raw: parse_review(raw, document), T["start"])
        if result:
            v.review = result
            commit(v)
        return

    problems = show_summary(v, decide=True)
    st.checkbox(T["independence"], key="flag.independent")
    accept, send_back = st.columns(2)
    if accept.button(T["accept"], type="primary", disabled=bool(problems)):
        decisions = [st.session_state.get(f"flag.{n}") for n in range(len(v.review.flags))]
        if decisions.count(None):
            st.error(T["error_undecided"].format(count=decisions.count(None)))
        elif not st.session_state.get("flag.independent"):
            st.error(T["error_independence"])
        else:
            v.flag_decisions = decisions
            v.review_accepted = True
            commit(v, "document review", decision="accepted", decisions=decisions)
    if send_back.button(T["send_back"]):
        missing = rule_problems(v.fields)
        v.returned_questions = missing + [f"{f.field_id}: {f.question}" for f in v.review.flags]
        v.awaiting_resubmission = True
        v.review = None
        for key in [k for k in st.session_state if k.startswith("flag.")]:
            del st.session_state[key]
        commit(v, "document review", decision="returned", questions=v.returned_questions)


def show_summary(v: Validation, decide: bool) -> list[str]:
    review = v.review
    st.subheader(T["summary_title"])
    for line in review.summary:
        st.markdown(f"**{line.label}**")
        st.text(line.text)
        st.caption(T["summary_source"].format(field=line.field_id))

    names = {f.id: f.name for f in v.fields}
    numbered = list(enumerate(review.flags))
    problems = rule_problems(v.fields)
    st.subheader(T["missing_title"])
    if problems:
        st.error(T["must_return"])
        st.text("\n".join(problems))
    else:
        st.success(T["none_missing"])
    for number, flag in numbered:
        if flag.kind == "missing":
            show_flag(number, flag, names, decide)
            if not decide and v.flag_decisions:
                st.caption(f"Decision: {FLAG_DECISIONS[v.flag_decisions[number]]}")

    st.subheader(T["discrepancies_title"])
    others = [(n, f) for n, f in numbered if f.kind != "missing"]
    if not others:
        st.info(T["none_flagged"])
    for number, flag in others:
        show_flag(number, flag, names, decide)
        if not decide and v.flag_decisions:
            st.caption(f"Decision: {FLAG_DECISIONS[v.flag_decisions[number]]}")
    return problems
