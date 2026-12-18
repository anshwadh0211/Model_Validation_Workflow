"""Stage 6: the validator runs each test by hand and enters the results. Rules compare numbers with the locked checks."""

import streamlit as st

import llm
from ui.common import commit, llm_step, stage_header, turn_note
from workflow import rules, store
from workflow.llm_tasks import ResultsAnalysis, build_analysis_messages, parse_analysis
from workflow.records import TestResult, Validation

OUTCOME_COLOURS = {"Pass": "green", "Fail": "red", "Not run": "gray", "Not entered": "orange"}

T = {
    "intro": "Run each locked test outside this site, then enter what you found. For number rules the workflow compares your values with the checks fixed at test design; for written rules you mark pass or fail. Keep the evidence each card asks for.",
    "summary_title": "Where the results stand",
    "not_run": "This test was not run",
    "not_run_reason": "Why not?",
    "value_label": "{metric}",
    "value_help": "The value you calculated. The check is: {check}.",
    "extra_title": "Other metrics on this card (optional)",
    "mark": "Did the test pass its written rule?",
    "observations": "What you observed",
    "observations_help": "Anything a reader of the report needs: data issues, surprises, how you ran it.",
    "evidence": "Evidence files (tables, charts, notebooks)",
    "save": "Save this result",
    "reviews_title": "Required reviews (policy clause 6.3)",
    "conclusion": "Your conclusion on {area}",
    "conclusion_help": "Is it sound and fit for purpose, and why? This goes into the report.",
    "frequency": "Monitoring frequency",
    "frequency_help": "The developer proposed this in field 8.2. You may change it, taking the tier into account (clause 4.9).",
    "finish": "Finish the results",
    "finished": "Results finished. Next stage: Findings.",
    "near": "Passed, but within 5% of the threshold: {items}",
    "failed": "Failed checks: {items}",
    "no_evidence": "No evidence file attached: {items}",
}


def example_value(check, passes: bool) -> float:
    """A value that passes or fails one check, for the worked example."""
    base = check.value or 1.0
    if check.op in (">=", ">"):
        return round(base * (1.1 if passes else 0.9), 6)
    if check.op in ("<=", "<"):
        return round(base * (0.5 if passes else 1.5), 6)
    return check.value if passes else check.value + 1


def example_results(v: Validation):
    """The worked example: the first number test fails and the second written test fails, so findings have something to draft."""
    numbers = [c for c in v.cards if c.pass_rule_kind == "number" and c.checks]
    written = [c for c in v.cards if c not in numbers]
    for card in v.cards:
        failing = card is (numbers[0] if numbers else None)
        mark = "" if card in numbers else ("Fail" if written.index(card) == 1 else "Pass")
        values = {}
        for i, c in enumerate(card.checks):  # the first check on a metric sets its value
            values.setdefault(c.metric, example_value(c, passes=not (failing and i == 0)))
        v.results[card.title] = TestResult(
            values=values,
            observations="Example result entered for the worked example.",
            marked=mark,
        )
    v.conclusions = {
        "Conceptual soundness": "Example conclusion: the method suits the purpose, but the complexity gain was not confirmed on a rebuild.",
        "Implementation": "Example conclusion: production scoring matches development within tolerance.",
    }
    v.monitoring_frequency = v.document.get("8.2", "Quarterly")
    # New widget keys, so every box redraws from the saved example instead of what was typed before.
    st.session_state["results_gen"] = st.session_state.get("results_gen", 0) + 1


ANALYSIS_KINDS = {
    "meaning": "What it means",
    "mdd_comparison": "Against the model document",
    "pattern": "Across tests",
    "follow_up": "Worth testing next",
}


def show_analysis(v: Validation, can_ask: bool):
    """The LLM's reading of the results. It explains; the workflow's pass or fail stands."""
    st.subheader("The LLM's reading of the results")
    if v.analysis:
        analysis = ResultsAnalysis.model_validate(v.analysis)
        st.caption("Every test it names exists, every quote is exact, and every number comes from the results. It can't change a pass or fail.")
        st.text(analysis.summary)
        for point in analysis.points:
            with st.container(border=True):
                st.caption(f"{ANALYSIS_KINDS[point.kind]} · {', '.join(point.tests) or 'general'}")
                st.text(point.text)
                if point.quote:
                    st.caption(f"Field {point.field_id}")
                    st.text(point.quote)
        if can_ask and st.button("Ask again", key="btn.analysis.again"):
            v.analysis = None
            commit(v)
        return
    if not can_ask:
        st.caption("Not asked for.")
        return
    if rules.results_summary(v)["counts"]["Not entered"]:
        st.caption("Enter every result first, then ask the LLM to explain them.")
        return
    st.caption("Optional. The LLM explains what the results mean, compares them with the model document and suggests follow-up tests.")
    snapshot = v.model_copy(deep=True)
    result = llm_step(v, "analysis", build_analysis_messages(snapshot), lambda raw: parse_analysis(raw, snapshot), "Ask the LLM to explain the results", saved=llm.has_saved_reply("analysis"))
    if result:
        v.analysis = result.model_dump()
        commit(v, "results analysis", points=len(result.points))


def result_card(v: Validation, index: int):
    card = v.cards[index]
    saved = v.results.get(card.title, TestResult())
    outcome = rules.outcome(card, v.results.get(card.title))
    with st.expander(f"{card.title} · {outcome}", expanded=outcome == "Not entered"):
        st.badge(outcome, color=OUTCOME_COLOURS[outcome])
        st.caption(f"Area: {card.area} · Pass rule: {card.pass_rule}")
        key = f"result.{st.session_state.get('results_gen', 0)}.{index}"
        not_run = st.checkbox(T["not_run"], value=bool(saved.not_run_reason), key=f"{key}.not_run")
        values, marked, reason = {}, "", ""
        if not_run:
            reason = st.text_input(T["not_run_reason"], value=saved.not_run_reason, key=f"{key}.reason")
        else:
            for i, check in enumerate(card.checks):
                values[check.metric] = st.number_input(
                    T["value_label"].format(metric=check.metric),
                    value=saved.values.get(check.metric),
                    format="%.6g",
                    help=T["value_help"].format(check=check),
                    key=f"{key}.check.{i}",
                )
            others = [m for m in card.metrics if m not in values]
            if others:
                st.caption(T["extra_title"])
                for i, metric in enumerate(others):
                    values[metric] = st.number_input(metric, value=saved.values.get(metric), format="%.6g", key=f"{key}.metric.{i}")
            if card.pass_rule_kind == "written" or not card.checks:
                marked = st.radio(T["mark"], ["Pass", "Fail"], index=["Pass", "Fail"].index(saved.marked) if saved.marked else None, horizontal=True, key=f"{key}.mark") or ""
        observations = st.text_area(T["observations"], value=saved.observations, help=T["observations_help"], key=f"{key}.observations")
        files = st.file_uploader(T["evidence"], accept_multiple_files=True, key=f"file.result.{index}")
        if saved.evidence:
            st.caption("Saved evidence: " + ", ".join(saved.evidence))

        for c in rules.check_results(card, v.results.get(card.title)):
            icon = {True: ":material/check:", False: ":material/close:", None: ":material/remove:"}[c.passed]
            near = " (close to the threshold)" if c.near_miss else ""
            st.write(f"{icon} {c.check} → {c.value if c.value is not None else 'not entered'}{near}")

        if st.button(T["save"], key=f"btn.result.{index}"):
            folder = store.evidence_dir(v.id)
            names = list(saved.evidence)
            for file in files or []:
                (folder / file.name).write_bytes(file.getvalue())
                names.append(file.name)
            v.results[card.title] = TestResult(
                values={m: x for m, x in values.items() if x is not None},
                observations=observations.strip(),
                evidence=sorted(set(names)),
                marked=marked,
                not_run_reason=reason.strip() if not_run else "",
            )
            commit(v, "test result", test=card.title, result=v.results[card.title].model_dump(), outcome=rules.outcome(card, v.results[card.title]))


def show_summary(v: Validation):
    summary = rules.results_summary(v)
    st.subheader(T["summary_title"])
    columns = st.columns(4)
    for column, label in zip(columns, ("Pass", "Fail", "Not run", "Not entered")):
        column.metric(label, summary["counts"][label])
    if summary["failed_checks"]:
        st.error(T["failed"].format(items="; ".join(f"{t}: {c.check}, got {c.value:g}" for t, c in summary["failed_checks"])))
    if summary["near_misses"]:
        st.warning(T["near"].format(items="; ".join(f"{t}: {c.check}, got {c.value:g}" for t, c in summary["near_misses"])))
    if summary["no_evidence"]:
        st.caption(T["no_evidence"].format(items=", ".join(summary["no_evidence"])))


def results(v: Validation, role: str):
    mode = stage_header(v, "results", role)
    if mode == "locked":
        return
    if v.results_done or mode == "view":
        if mode == "view" and not v.results_done:
            turn_note("validator")
        else:
            st.success(T["finished"])
        show_summary(v)
        show_analysis(v, can_ask=False)
        return

    st.write(T["intro"])
    if v.source == "sample" and st.button("Fill in example results"):
        example_results(v)
        commit(v, "test results", decision="example results")
    show_summary(v)
    for index in range(len(v.cards)):
        result_card(v, index)
    show_analysis(v, can_ask=True)

    st.subheader(T["reviews_title"])
    for area in ("Conceptual soundness", "Implementation"):
        v.conclusions[area] = st.text_area(T["conclusion"].format(area=area.lower()), value=v.conclusions.get(area, ""), help=T["conclusion_help"], key=f"result.{st.session_state.get('results_gen', 0)}.conclusion.{area}")
    v.monitoring_frequency = st.text_input(T["frequency"], value=v.monitoring_frequency or v.document.get("8.2", ""), help=T["frequency_help"], key=f"result.{st.session_state.get('results_gen', 0)}.frequency")

    if st.button(T["finish"], type="primary"):
        problems = rules.results_problems(v)
        for problem in problems:
            st.error(problem)
        if not problems:
            v.results_done = True
            commit(v, "test results", decision="finished", conclusions=v.conclusions, monitoring_frequency=v.monitoring_frequency)
