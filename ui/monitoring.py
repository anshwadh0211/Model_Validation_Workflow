"""Stage 10: developers enter monitoring results; rules flag Amber, Red and late results; the validator decides each breach."""

from datetime import date, timedelta

import streamlit as st

from ui.common import commit, stage_header
from workflow import rules
from workflow.records import BreachDecision, MonitoringResult, Validation

FLAG_COLOURS = {"Green": "green", "Amber": "orange", "Red": "red", "Late": "violet"}

T = {
    "intro": "The metrics and triggers come from field 8.6 of the model document. Developers enter each result; the workflow compares it with the triggers and flags late results (Procedure 11). A flag acts on nothing by itself: the validator decides what each breach means.",
    "rejected": "The model was rejected, so there is nothing to monitor.",
    "no_metrics": "Field 8.6 has no rows with a metric, a frequency and numeric Amber and Red triggers, so there is nothing to compare.",
    "start": "Monitoring started on",
    "start_help": "Set by the approval date. Move it earlier to see how late results are flagged.",
    "metrics_title": "Metrics and triggers",
    "enter_title": "Enter a result",
    "metric": "Metric",
    "period": "Period ending",
    "value": "Value",
    "evidence": "Evidence (file or report name)",
    "add": "Save the result",
    "flags_title": "Flags",
    "no_flags": "No flags: every result is within its triggers and nothing is late.",
    "decide_title": "Decide on each breach",
    "decision": "Your decision",
    "reason": "Reason",
    "record": "Record the decision",
    "revalidation": "Revalidation due {due}. The workflow flags it from 90 days before (Procedure 9).",
    "revalidation_soon": "Revalidation is due on {due}, within 90 days. Start the next validation.",
}


def latest(v: Validation, metric: str) -> MonitoringResult | None:
    found = [r for r in v.monitoring if r.metric == metric]
    return max(found, key=lambda r: r.period_end, default=None)


def monitoring(v: Validation, role: str):
    mode = stage_header(v, "monitoring", role)
    if mode == "locked":
        return
    if v.decision.decision == "Reject":
        st.info(T["rejected"])
        return
    st.write(T["intro"])
    today = date.today()
    due = rules.next_revalidation(v.tier.tier.label, v.decision.on)
    (st.warning if due - today <= timedelta(days=90) else st.caption)(
        (T["revalidation_soon"] if due - today <= timedelta(days=90) else T["revalidation"]).format(due=due)
    )

    metrics = rules.monitoring_metrics(v)
    if not metrics:
        st.info(T["no_metrics"])
        return

    start = st.date_input(T["start"], value=v.monitoring_start, help=T["start_help"], disabled=role != "validator", key="monitor.start")
    if start != v.monitoring_start:
        v.monitoring_start = start
        commit(v, "monitoring start", start=str(start))

    st.subheader(T["metrics_title"])
    rows = []
    for m in metrics:
        last = latest(v, m.name)
        rows.append(
            {
                "Metric": m.name,
                "Frequency": m.frequency,
                "Amber": m.amber,
                "Red": m.red,
                "Breach when": "below the trigger" if m.higher_is_better else "above the trigger",
                "Latest": f"{last.value:g} ({last.period_end})" if last else "none yet",
                "Flag": m.flag(last.value) if last else "",
            }
        )
    st.dataframe(rows, hide_index=True)

    if role == "developer":
        st.subheader(T["enter_title"])
        names = [m.name for m in metrics]
        name = st.selectbox(T["metric"], names, key="monitor.metric")
        metric = metrics[names.index(name)]
        # Every period from the start up to the one now running, so the current period can be entered early.
        periods = metric.periods(v.monitoring_start, today + timedelta(days=31 * metric.months))
        period = st.selectbox(T["period"], periods, index=len(periods) - 1 if periods else None, key="monitor.period")
        value = st.number_input(T["value"], value=None, format="%.6g", key="monitor.value")
        evidence = st.text_input(T["evidence"], key="monitor.evidence")
        if st.button(T["add"], type="primary") and period and value is not None:
            v.monitoring = [r for r in v.monitoring if not (r.metric == name and r.period_end == period)]
            v.monitoring.append(MonitoringResult(metric=name, period_end=period, value=value, entered=today, evidence=evidence.strip()))
            commit(v, "monitoring result", metric=name, period_end=str(period), value=value, flag=metric.flag(value))

    st.subheader(T["flags_title"])
    flags = rules.monitoring_flags(v, today)
    if not flags:
        st.success(T["no_flags"])
    decided = {(d.metric, d.period_end): d for d in v.breach_decisions}
    for i, flag in enumerate(flags):
        with st.container(border=True):
            st.badge(flag.level, color=FLAG_COLOURS[flag.level])
            value = f" · value {flag.value:g}" if flag.value is not None else " · no result entered"
            st.markdown(f"**{flag.metric}** · period ending {flag.period_end}{value}")
            if (flag.metric, flag.period_end) in decided:
                d = decided[(flag.metric, flag.period_end)]
                st.caption(f"Validator's decision: {d.decision}. {d.reason}")
            elif flag.level != "Late" and role == "validator":
                choice = st.radio(T["decision"], ["No action", "OPM finding", "Persistent breach"], index=None, horizontal=True, key=f"monitor.decision.{i}")
                reason = st.text_input(T["reason"], key=f"monitor.reason.{i}")
                if st.button(T["record"], key=f"btn.record.{i}") and choice and reason.strip():
                    v.breach_decisions.append(BreachDecision(metric=flag.metric, period_end=flag.period_end, decision=choice, reason=reason.strip()))
                    commit(v, "breach decision", metric=flag.metric, period_end=str(flag.period_end), decision=choice)
