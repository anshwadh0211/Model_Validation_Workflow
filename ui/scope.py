"""Stage 4: the validator confirms type, scope and cut-off date, and asks the developer for data and code."""

import re
from datetime import date, timedelta

import streamlit as st

from testing.design import AREAS, REQUIRED_AREAS
from ui.common import commit, stage_header
from workflow import rules
from workflow.records import DataRequest, Plan, Validation

T = {
    "intro": "Confirm what this validation covers and by when, and list what you need from the developer. The cut-off date is when developer exchanges stop and open findings carry forward (policy clause 5.1).",
    "type_label": "Validation type",
    "change_label": "What the change affects",
    "cut_off_label": "Cut-off date",
    "cut_off_help": "For a new model or a model change: the planned go-live date (field 1.11). For a revalidation: the due date.",
    "areas_label": "Areas in scope (policy clause 6.2)",
    "areas_help": "Conceptual soundness and Implementation are always in scope (clause 6.3). A model change covers only the areas it affects.",
    "requests_label": "Data and code you need, one item per line",
    "requests_help": "Pre-filled from the evidence index in Annex C. Edit it freely.",
    "save": "Confirm the scope",
    "error_requests": "List at least one item, such as the test data.",
    "saved": "Scope confirmed. Next stage: Test design.",
    "delivery_title": "Data and code requested",
    "delivered": "Delivered",
    "developer_note": "Tick each item once you have given it to the validator.",
    "go_live": "Field 1.11 says: {text}",
}


def default_cut_off(v: Validation) -> date:
    match = re.search(r"\d{4}-\d{2}-\d{2}", v.document.get("1.11", ""))
    return date.fromisoformat(match[0]) if match else date.today() + timedelta(days=90)


def default_requests(v: Validation) -> str:
    """One line per row of the evidence index (Annex C.1), plus the data itself."""
    lines = ["Development, validation and test data, as used for the results in field 5.9"]
    for row in v.document.get("C.1", "").splitlines():
        cells = dict(part.split(": ", 1) for part in row.split("; ") if ": " in part)
        if cells.get("ID") and cells.get("Title"):
            location = f" ({cells['Location']})" if cells.get("Location") else ""
            lines.append(f"{cells['ID']}: {cells['Title']}{location}")
    return "\n".join(lines)


def scope(v: Validation, role: str):
    mode = stage_header(v, "scope", role)
    if mode == "locked":
        return
    if v.plan:
        show_plan(v, role)
        return
    if mode == "view":
        st.info("The validator is setting the scope. Any data or code they need from you will appear here.")
        return

    st.write(T["intro"])
    types = ["New model", "Revalidation", "Model change"]
    validation_type = st.radio(T["type_label"], types, index=types.index(v.validation_type), horizontal=True, key="scope.type")
    change = ""
    if validation_type == "Model change":
        change = st.text_area(T["change_label"], value=v.change_scope, key="scope.change")
    st.caption(T["go_live"].format(text=v.document.get("1.11", "blank")))
    cut_off = st.date_input(T["cut_off_label"], value=default_cut_off(v), help=T["cut_off_help"], key="scope.cut_off")
    default_areas = list(AREAS) if validation_type != "Model change" else list(REQUIRED_AREAS)
    areas = st.multiselect(T["areas_label"], AREAS, default=default_areas, help=T["areas_help"], key="scope.areas")
    requests = st.text_area(T["requests_label"], value=default_requests(v), height=220, help=T["requests_help"], key="scope.requests")

    if v.tier:
        label = v.tier.tier.label
        st.caption(f"{label}: revalidation every {rules.REVALIDATION_MONTHS[label]} months; approval by {rules.APPROVER[label]}.")

    if st.button(T["save"], type="primary"):
        items = [line.strip() for line in requests.splitlines() if line.strip()]
        if not items:
            st.error(T["error_requests"])
            return
        chosen = [a for a in AREAS if a in areas or a in REQUIRED_AREAS]
        v.plan = Plan(
            validation_type=validation_type,
            change_scope=change.strip(),
            cut_off=cut_off,
            areas=chosen,
            data_requests=[DataRequest(item=item) for item in items],
        )
        v.validation_type = validation_type
        commit(v, "scope", plan=v.plan.model_dump(mode="json"))


def show_plan(v: Validation, role: str):
    plan = v.plan
    st.success(T["saved"])
    st.table(
        [
            {"Item": "Validation type", "Value": plan.validation_type},
            {"Item": "Cut-off date", "Value": str(plan.cut_off)},
            {"Item": "Areas in scope", "Value": ", ".join(plan.areas)},
            *([{"Item": "What the change affects", "Value": plan.change_scope}] if plan.change_scope else []),
        ]
    )
    st.subheader(T["delivery_title"])
    if role == "developer":
        st.caption(T["developer_note"])
    for i, request in enumerate(plan.data_requests):
        ticked = st.checkbox(request.item, value=request.delivered, disabled=role != "developer", key=f"scope.delivered.{i}")
        if ticked != request.delivered:
            request.delivered = ticked
            commit(v, "data request", item=request.item, delivered=ticked)
    done = sum(r.delivered for r in plan.data_requests)
    st.caption(f"{done} of {len(plan.data_requests)} delivered.")
