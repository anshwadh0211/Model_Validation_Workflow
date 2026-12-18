"""Stage 5: the LLM suggests tests and drafts test cards; the validator edits, fixes the pass rule and locks each one."""

import streamlit as st
from pydantic import ValidationError

from testing.design import (
    AREAS,
    REQUIRED_AREAS,
    PassCheck,
    TestCard,
    about_validation,
    build_card_messages,
    build_suggestion_messages,
    coverage,
    metric_list,
    parse_card,
    parse_checks,
    parse_round,
    plan_markdown,
    real_reason,
    shortlist,
    tier_context,
)
import llm
from ui.common import commit, llm_step, stage_header, turn_note
from workflow.records import Validation

CARD_FIELDS = {
    "title": "Test name",
    "risk": "Risk being tested",
    "question": "Question to answer",
    "data_and_window": "Data and time window",
    "method": "Method",
    "metrics": "Performance metrics to calculate",
    "edge_cases": "Edge cases",
    "pass_rule": "Pass rule, in words",
    "evidence_to_keep": "Evidence to keep",
}
PASS_KINDS = {"number": "Numbers the workflow checks", "written": "A written rule you mark pass or fail"}

T = {
    "intro": "Say what you want to test; the LLM suggests about two tests at a time. Pick one, let the LLM draft its test card, then check every field and lock it. You run the tests yourself at the next stage.",
    "round_title": "Ask for test ideas",
    "input_label": "What do you want to test?",
    "input_help": "For example: fairness by age group, or whether production scoring matches development.",
    "input_needed": "Write what you want to test to get suggestions.",
    "off_topic": "This box only takes requests about testing this model. Describe a risk, the data, or a part of the model.",
    "suggest": "Suggest tests",
    "no_saved_round": "The worked example has no more saved suggestions. Design your own test below.",
    "suggestions_title": "Suggestions",
    "design": "Draft a test card for this",
    "own_test": "Write my own test card",
    "draft_card": "Draft the test card",
    "cancel": "Cancel",
    "card_title": "Check and lock the test card",
    "card_help": "This is the LLM's draft, so check every field. Once locked, the card can't change, so the pass rule is fixed before you see any result.",
    "source_label": "The data in this draft relies on field {field}:",
    "edge_help": "List the edge cases, or say in one line why none suit this test.",
    "metrics_help": "One metric per line.",
    "area_field": "Area (policy clause 6.2)",
    "pass_kind": "How the pass rule is checked",
    "checks_label": "Checks the workflow makes, one per line",
    "checks_help": "Write each as: metric, comparison, number. For example: ROC-AUC >= 0.70. Use >=, <=, >, < or =.",
    "lock": "Lock the test card",
    "error_blank": "Fill in every field and choose the area and rule type.",
    "error_checks": "A number rule needs at least one check the workflow can read. Couldn't read: {lines}",
    "locked_title": "Locked test cards",
    "metric_column": "Metric",
    "test_column": "Test",
    "coverage_title": "Coverage",
    "coverage_area": "Area",
    "coverage_tests": "Tests",
    "coverage_none": "None yet",
    "required_area": "{area} needs a test: policy clause 6.3 makes it a required review.",
    "reason_label": "Why does {area} need no test?",
    "finish": "Finish test design",
    "error_required": "Add a test for {area} first.",
    "error_reason": "Give a real reason for {area}: a sentence of at least five words, saying why it is covered elsewhere or not needed.",
    "finished": "Test design finished with {count} locked test cards. Next stage: Test results.",
    "download": "Download the test plan",
}


def start_editing(values: dict, suggestion: str | None = None):
    """Seed the card form, so the validator edits the draft rather than a blank page."""
    st.session_state["editing"] = {"draft": values, "suggestion": suggestion}
    for field in CARD_FIELDS:
        value = values.get(field, "")
        st.session_state[f"card.{field}"] = "\n".join(value) if field == "metrics" else value
    st.session_state["card.area"] = values.get("area")
    st.session_state["card.pass_rule_kind"] = values.get("pass_rule_kind")
    st.session_state["card.checks"] = "\n".join(str(PassCheck.model_validate(c)) for c in values.get("checks", []))


def card_form(v: Validation):
    st.subheader(T["card_title"])
    st.caption(T["card_help"])
    draft = st.session_state["editing"]["draft"]
    if draft:
        st.caption(T["source_label"].format(field=draft["field_id"]))
        st.text(draft["quote"])
    hints = {"edge_cases": T["edge_help"], "metrics": T["metrics_help"]}
    for field, label in CARD_FIELDS.items():
        st.text_area(label, key=f"card.{field}", help=hints.get(field), height=68)
    st.selectbox(T["area_field"], AREAS, index=None, key="card.area")
    kind = st.radio(T["pass_kind"], list(PASS_KINDS), index=None, format_func=PASS_KINDS.get, key="card.pass_rule_kind")
    if kind == "number":
        st.text_area(T["checks_label"], key="card.checks", help=T["checks_help"])
    lock, cancel = st.columns(2)
    if lock.button(T["lock"], type="primary"):
        values = {field: st.session_state[f"card.{field}"] for field in CARD_FIELDS}
        values["metrics"] = [line.strip() for line in values["metrics"].splitlines() if line.strip()]
        values["area"] = st.session_state["card.area"]
        values["pass_rule_kind"] = kind
        checks, unreadable = parse_checks(st.session_state.get("card.checks", "")) if kind == "number" else ([], [])
        if kind == "number" and (unreadable or not checks):
            st.error(T["error_checks"].format(lines="; ".join(unreadable) or "nothing entered"))
            return
        values["checks"] = checks
        try:
            card = TestCard.model_validate(values)
        except ValidationError:
            st.error(T["error_blank"])
            return
        if any(c.title == card.title for c in v.cards):
            st.error("A locked test card already has this name. Give this one a different name.")
            return
        v.cards.append(card)
        editing = st.session_state.pop("editing")
        v.card_log.append({"draft": editing["draft"], "suggestion": editing["suggestion"], "locked": card.model_dump()})
        commit(v, "test card", decision="locked", draft=editing["draft"], locked=card.model_dump())
    if cancel.button(T["cancel"]):
        del st.session_state["editing"]
        st.rerun()


def drafting(v: Validation, tier: dict):
    suggestion = st.session_state["drafting"]
    st.subheader(f"Draft a test card for: {suggestion.title}")
    document = v.document
    messages = build_card_messages(document, tier, suggestion)
    card = llm_step(v, f"card.{suggestion.title}", messages, lambda raw: parse_card(raw, document), T["draft_card"])
    if card:
        del st.session_state["drafting"]
        start_editing(card.model_dump(), suggestion.title)
        st.rerun()
    if st.button(T["cancel"]):
        del st.session_state["drafting"]
        st.rerun()


def show_suggestions(v: Validation):
    used = {log["suggestion"] for log in v.card_log}
    waiting = [s for s in v.suggestions if s.title not in used]
    if waiting:
        st.subheader(T["suggestions_title"])
    for suggestion in waiting:
        with st.container(border=True):
            st.markdown(f"**{suggestion.title}**")
            st.caption(f"Area: {suggestion.area}")
            for label, text in (
                ("Risk", suggestion.risk),
                (f"From field {suggestion.field_id}", suggestion.quote),
                ("What is tested", suggestion.test_item),
                ("Steps", "\n".join(suggestion.steps)),
                ("Data needed", suggestion.data_needed),
                ("Performance metrics", "\n".join(suggestion.metrics)),
                ("What failure looks like", suggestion.failure_looks_like),
            ):
                st.caption(label)
                st.text(text)
            if st.button(T["design"], key=f"btn.design.{suggestion.title}"):
                st.session_state["drafting"] = suggestion
                st.rerun()


def suggestion_round(v: Validation, tier: dict):
    st.subheader(T["round_title"])
    number = v.rounds + 1
    step = f"round.{number}"
    if v.source == "sample" and not llm.has_saved_reply(step):
        st.info(T["no_saved_round"])
        return
    wanted = st.text_area(T["input_label"], help=T["input_help"], key=f"round.input.{number}")
    if not wanted.strip():
        st.caption(T["input_needed"])
        return
    if not about_validation(wanted):
        st.warning(T["off_topic"])
        return
    done = [card.title for card in v.cards] + [s.title for s in v.suggestions]
    document = v.document
    messages = build_suggestion_messages(document, tier, wanted, shortlist(v.family, done), done)
    result = llm_step(v, step, messages, lambda raw: parse_round(raw, document, done), T["suggest"])
    if result and not result.on_topic:
        st.warning(T["off_topic"])
    elif result:
        v.suggestions += result.suggestions
        v.rounds = number
        commit(v)


def out_of_scope(v: Validation) -> dict[str, str]:
    """Areas outside the confirmed scope get their reason from the scope itself."""
    reason = f"Outside the scope of this {v.plan.validation_type.lower()}, confirmed at the Scope stage"
    return {area: reason for area in AREAS if area not in v.plan.areas}


def show_coverage(v: Validation, reasons: dict[str, str]):
    st.subheader(T["coverage_title"])
    st.table(
        [
            {T["coverage_area"]: area, T["coverage_tests"]: ", ".join(tests) or reasons.get(area, T["coverage_none"])}
            for area, tests in coverage(v.cards).items()
        ]
    )


def finish_section(v: Validation):
    skipped = out_of_scope(v)
    empty = [area for area, tests in coverage(v.cards).items() if not tests and area not in skipped]
    for area in empty:
        if area in REQUIRED_AREAS:
            st.warning(T["required_area"].format(area=area))
        else:
            st.text_input(T["reason_label"].format(area=area), key=f"round.reason.{area}")
    if st.button(T["finish"], type="primary"):
        reasons = {a: st.session_state.get(f"round.reason.{a}", "").strip() for a in empty if a not in REQUIRED_AREAS}
        errors = [T["error_required"].format(area=a) for a in empty if a in REQUIRED_AREAS]
        errors += [T["error_reason"].format(area=a) for a, r in reasons.items() if not real_reason(r)]
        for error in errors:
            st.error(error)
        if not errors:
            v.empty_reasons = {**skipped, **reasons}
            commit(v, "test design", decision="finished", empty_areas=v.empty_reasons)


def show_cards(v: Validation):
    if not v.cards:
        return
    st.subheader("Performance metrics to calculate")
    st.table([{T["metric_column"]: m, T["test_column"]: t} for m, t in metric_list(v.cards)])
    st.subheader(T["locked_title"])
    for card in v.cards:
        with st.expander(card.title):
            st.caption(f"Area: {card.area}")
            for field, label in CARD_FIELDS.items():
                if field != "title":
                    value = getattr(card, field)
                    st.caption(label)
                    st.text("\n".join(value) if field == "metrics" else value)
            if card.checks:
                st.caption("Checks the workflow makes")
                st.text("\n".join(map(str, card.checks)))


def design(v: Validation, role: str):
    mode = stage_header(v, "design", role)
    if mode == "locked":
        return
    tier = tier_context(v.tier_review, v.tier)
    if v.empty_reasons is not None:
        st.success(T["finished"].format(count=len(v.cards)))
        show_cards(v)
        show_coverage(v, v.empty_reasons)
        plan = plan_markdown(v.name, f"{v.tier.tier.label} ({v.tier.tier.risk_level}), score {v.tier.score}", v.cards, v.empty_reasons)
        st.download_button(T["download"], plan, file_name="test_plan.md", mime="text/markdown")
        return
    if mode == "view":
        turn_note("validator")
        show_cards(v)
        return

    st.write(T["intro"])
    if "editing" in st.session_state:
        card_form(v)
    elif "drafting" in st.session_state:
        drafting(v, tier)
    else:
        show_suggestions(v)
        suggestion_round(v, tier)
        if st.button(T["own_test"]):
            start_editing({})
            st.rerun()
    show_cards(v)
    show_coverage(v, out_of_scope(v))
    if v.cards and not {"editing", "drafting"} & set(st.session_state):
        finish_section(v)
