"""The validator's chatbot. Only the validator can open it, and it decides nothing."""

import streamlit as st

from chat import build_chat_messages, parse_chat
from testing.design import tier_context
from tiering.models import QUESTIONNAIRE, score_response
from ui.common import llm_step
from workflow import rules
from workflow.records import Validation

T = {
    "title": "Ask about this model",
    "intro": "Only validators see this. Ask about the model, its document, or model validation in general. Facts come with a quote from the document or name the validation record they rest on; answers can inform your decisions but never make them.",
    "placeholder": "Ask about this model",
    "off_topic": "I can only help with questions about this model or model validation.",
    "source_label": "From field {field}",
    "no_source": "No source: this answer quotes no part of the document or the records. If it explains a general idea, check it before relying on it.",
    "records_label": "From the validation records: {names}",
    "use_reply": "Use this reply",
    "cancel": "Cancel this question",
}


def validation_so_far(v: Validation) -> dict:
    """What has been decided so far, so the chatbot can answer questions about it."""
    progress = {"stage": rules.STAGE_NAMES[rules.current_stage(v)]}
    if v.review:
        progress["document_review"] = v.review.model_dump()
    if v.tier_review:
        progress["risk_tier"] = {
            **tier_context(v.tier_review, v.tier),
            "answers": {q: a for f in v.tier_review.factors.values() for q, a in f.answers.items()},
        }
        # Only once the tier is confirmed: before that, the validator's side must stay blind (clause 4.6).
        provisional = score_response(v.developer)
        progress["developer_side"] = {
            "provisional_tier": f"{provisional.tier.label} ({provisional.tier.risk_level})",
            "score": provisional.score,
            "answers": {q: a for f in v.developer.factors.values() for q, a in f.answers.items()},
            "comments": {f.name: v.developer.factors[f.id].comment for f in QUESTIONNAIRE.factors},
        }
    if v.cards:
        progress["test_cards"] = [card.model_dump() for card in v.cards]
    if v.results:
        progress["test_outcomes"] = rules.results_summary(v)["outcomes"]
    if v.findings:
        progress["findings"] = [f.model_dump(include={"id", "title", "category", "severity_before", "status"}) for f in v.findings]
    return progress


def show_turn(turn: dict):
    reply = turn["reply"]
    with st.chat_message("user"):
        st.text(turn["question"])
    with st.chat_message("assistant"):
        if not reply.on_topic:
            st.text(T["off_topic"])
            return
        st.text(reply.answer)
        for source in reply.sources:
            st.caption(T["source_label"].format(field=source.field_id))
            st.text(source.quote)
        if reply.records:
            st.caption(T["records_label"].format(names=", ".join(r.replace("_", " ") for r in reply.records)))
        if not reply.sources and not reply.records:
            st.caption(T["no_source"])


def chat(v: Validation):
    st.title(T["title"])
    st.caption(T["intro"])
    history = st.session_state.setdefault("chat", [])
    for turn in history:
        show_turn(turn)

    pending = st.session_state.get("chat_pending")
    if pending:
        with st.chat_message("user"):
            st.text(pending)
        document = v.document
        progress = validation_so_far(v)
        messages = build_chat_messages(document, progress, history, pending)
        reply = llm_step(v, f"chat.{len(history) + 1}", messages, lambda raw: parse_chat(raw, document, progress), T["use_reply"], saved=False, auto=True)
        if reply:
            history.append({"question": pending, "reply": reply})
            del st.session_state["chat_pending"]
            st.rerun()
        if st.button(T["cancel"]):
            del st.session_state["chat_pending"]
            st.rerun()

    asked = st.chat_input(T["placeholder"], disabled=bool(pending))
    if asked:
        # No word filter here: in testing it blocked real questions and caught nothing the LLM missed.
        st.session_state["chat_pending"] = asked
        st.rerun()
