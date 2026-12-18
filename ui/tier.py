"""Stage 3: the LLM answers the 20 questions blind, then the validator settles each one. Rules give the tier."""

import streamlit as st

from tiering.models import QUESTIONNAIRE, disagreements, parse_draft, score_response, unexplained_changes
from tiering.prompts import build_messages
from ui.common import commit, llm_step, show_document, stage_header, turn_note
from ui.submission import ANSWER_LABELS, read_side, yes_no
from workflow import rules
from workflow.records import Validation

T = {
    "blind": "The LLM reads only the model document, never the developer's answers, so its side is independent. Its answers lock before you see the developer's side.",
    "start": "Have the LLM fill in the validator's side",
    "intro": "For each question you see the developer's answer and the LLM's, with the LLM's evidence. Settle each one as Yes or No; your answers set the score.",
    "summary": "{disagreements} questions need a look: the sides disagree, or the LLM couldn't tell ({cant_tell} of them).",
    "flag_disagreement": "Sides disagree",
    "flag_cant_tell": "LLM can't tell",
    "evidence_label": "Evidence from field {fields}",
    "reason_label": "LLM's reason",
    "column_developer": "Developer",
    "column_llm": "LLM",
    "column_decision": "Your answer",
    "developer_comment_label": "Developer's reasons for {factor}",
    "validator_comment_label": "Your reasons for {factor}",
    "validator_comment_help": "This starts as the LLM's draft. If you change an answer, explain why here.",
    "confirm": "Confirm the tier",
    "error_unanswered": "Settle every question as Yes or No. {count} left: {ids}.",
    "error_comment": "Write your reasons for {factor}.",
    "error_unexplained": "You changed an answer under {factor}. Explain why in your reasons.",
    "final": "Final tier: {tier} ({level}). Score: {score} out of 100.",
    "factor_score": "{factor}: {score} of 25",
    "provisional": "The developer's provisional tier was {tier}, score {score}.",
    "consequences": "This tier means revalidation every {months} months, and approval by: {approver}.",
}


def seed_from_draft(v: Validation):
    """The review starts from the LLM's comments and its Yes and No answers. Can't tell stays blank."""
    if st.session_state.get("validator.seeded") == v.id:
        return
    for factor in v.draft.factors:
        st.session_state[f"validator.{factor.factor_id}.comment"] = factor.comment
        for answer in factor.answers:
            if answer.answer != "cant_tell":
                st.session_state[f"validator.{answer.question_id}"] = answer.answer
    st.session_state["validator.seeded"] = v.id


def tier(v: Validation, role: str):
    mode = stage_header(v, "tier", role)
    if mode == "locked":
        return
    if v.tier_review:
        show_result(v)
        return
    if mode == "view":
        turn_note("validator")
        return

    if v.draft is None:
        st.write(T["blind"])
        show_document(v)
        document = v.document
        draft = llm_step(v, "tier", build_messages(document), lambda raw: parse_draft(raw, document), T["start"])
        if draft:
            v.draft = draft
            commit(v, "risk tier draft")
        return

    seed_from_draft(v)
    developer, draft = v.developer, v.draft
    answers = {a.question_id: a for f in draft.factors for a in f.answers}
    flagged = disagreements(developer, draft)
    cant_tell = sum(a.answer == "cant_tell" for a in answers.values())
    st.write(T["intro"])
    st.info(T["summary"].format(disagreements=len(flagged), cant_tell=cant_tell))
    show_document(v)
    for factor in QUESTIONNAIRE.factors:
        given = developer.factors[factor.id]
        st.subheader(factor.name)
        st.caption(factor.description)
        for q in factor.questions:
            answer = answers[q.id]
            with st.container(border=True):
                question, sides, decision = st.columns([5, 2, 2])
                with question:
                    st.markdown(f"**{q.id}.** {q.text}", help=q.yes_when)
                    if answer.answer == "cant_tell":
                        st.badge(T["flag_cant_tell"], color="orange")
                    elif q.id in flagged:
                        st.badge(T["flag_disagreement"], color="red")
                    if answer.evidence:
                        st.caption(T["evidence_label"].format(fields=", ".join(answer.citations)))
                        st.text(answer.evidence)
                    st.caption(T["reason_label"])
                    st.text(answer.reason)
                with sides:
                    st.caption(T["column_developer"])
                    st.write(ANSWER_LABELS[given.answers[q.id]])
                    st.caption(T["column_llm"])
                    st.write(ANSWER_LABELS[answer.answer])
                with decision:
                    yes_no(T["column_decision"], f"validator.{q.id}")
        st.caption(T["developer_comment_label"].format(factor=factor.name))
        st.text(given.comment)
        st.text_area(T["validator_comment_label"].format(factor=factor.name), help=T["validator_comment_help"], key=f"validator.{factor.id}.comment")
    if st.button(T["confirm"], type="primary"):
        final = read_side("validator", T)
        if final:
            unexplained = unexplained_changes(draft, final)
            for name in unexplained:
                st.error(T["error_unexplained"].format(factor=name))
            if not unexplained:
                v.tier_review = final
                commit(v, "risk tier", decision="confirmed", final=final.model_dump())


def show_result(v: Validation):
    final, provisional = v.tier, score_response(v.developer)
    st.success(T["final"].format(tier=final.tier.label, level=final.tier.risk_level, score=final.score))
    columns = st.columns(len(QUESTIONNAIRE.factors))
    for column, factor in zip(columns, QUESTIONNAIRE.factors):
        column.metric(factor.name, f"{final.factor_scores[factor.id]} / 25")
    st.caption(T["provisional"].format(tier=provisional.tier.label, score=provisional.score))
    label = final.tier.label
    st.caption(T["consequences"].format(months=rules.REVALIDATION_MONTHS[label], approver=rules.APPROVER[label]))
