"""Stage 1: the developer uploads the model document and answers the risk tiering questionnaire."""

from pathlib import Path
from zipfile import BadZipFile

import streamlit as st
from docx.opc.exceptions import PackageNotFoundError

import llm
from mdd.checks import rule_problems
from mdd.reader import read_mdd
from tiering.models import QUESTIONNAIRE, QuestionnaireResponse, score_response
from ui.common import commit, now, stage_header, turn_note
from workflow import rules
from workflow.records import MddVersion, Validation

TEMPLATE_FILE = Path(__file__).parent.parent / "docs" / "Model Documentation Template.docx"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
ANSWER_LABELS = {"yes": "Yes", "no": "No", "cant_tell": "Can't tell"}

T = {
    "intro": "Fill in the Model Documentation Template, upload it, and answer the 20 risk questions. You submit both together.",
    "returned": "The validator returned your document. Answer these points in the document, upload the new version and submit again:",
    "type_title": "1. About this validation",
    "type_label": "Validation type",
    "type_help": "New model: before first use. Revalidation: when it is due or a trigger occurs. Model change: before a change goes live.",
    "change_label": "What changed?",
    "change_help": "A model change validates only the parts the change affects (policy clause 5.1), so be specific.",
    "template_title": "2. Model document",
    "download": "Download the blank template",
    "upload": "Upload your filled-in template (.docx)",
    "sample_loaded": "The worked example uses a made-up personal loan model document.",
    "unreadable": "This file could not be read. Save it as a Word .docx file and try again.",
    "not_template": "No template fields were found. Keep the template's tables and field IDs when you fill it in.",
    "loaded": "Read {count} fields from {file}.",
    "missing": "{count} problems found. You can still submit, but the validator must return the document until they are fixed:",
    "complete": "Every Required field is filled, every N/A has a reason, and every evidence ID is in Annex C.",
    "questionnaire_title": "3. Risk tiering questionnaire",
    "questionnaire_intro": "Yes always means more risk. Each Yes adds 5 points, and the score sets the tier.",
    "independence": "The LLM answers the same questions for the validator without seeing your answers. The validator then compares both sides.",
    "source_field": "Source field: {fields}",
    "comment_label": "Your reasons for the {factor} answers",
    "comment_placeholder": "For example: the output sets the interest rate for every applicant, so a wrong score directly changes what customers pay.",
    "example": "Fill in example answers",
    "submit": "Submit the document and questionnaire",
    "error_no_document": "Upload the model document first.",
    "error_change": "Describe what changed.",
    "error_unanswered": "Answer every question. {count} left: {ids}.",
    "error_comment": "Write your reasons for the {factor} answers.",
    "submitted": "Submitted version {version}. Your provisional tier is {tier} ({level}), score {score} out of 100. The validator's review sets the final tier.",
    "next": "Next: the validator reviews your document. You'll find anything they need from you on that stage's page.",
    "view_title": "Submitted versions",
}


def yes_no(label: str, key: str, **options):
    st.radio(label, ["yes", "no"], index=None, horizontal=True, format_func=ANSWER_LABELS.get, key=key, **options)


def read_side(prefix: str, errors: dict) -> QuestionnaireResponse | None:
    """Collect one side of the questionnaire from the screen, or show what's missing."""
    factors = {
        f.id: {
            "answers": {q.id: st.session_state.get(f"{prefix}.{q.id}") for q in f.questions},
            "comment": st.session_state.get(f"{prefix}.{f.id}.comment", ""),
        }
        for f in QUESTIONNAIRE.factors
    }
    unanswered = [q for f in factors.values() for q, answer in f["answers"].items() if answer is None]
    blank = [f.name for f in QUESTIONNAIRE.factors if not factors[f.id]["comment"].strip()]
    if unanswered:
        st.error(errors["error_unanswered"].format(count=len(unanswered), ids=", ".join(unanswered)))
    for name in blank:
        st.error(errors["error_comment"].format(factor=name))
    if unanswered or blank:
        return None
    return QuestionnaireResponse.model_validate({"factors": factors})


def seed_answers(v: Validation):
    """After a return, the questionnaire starts from the developer's last answers."""
    if v.developer and not st.session_state.get("seeded"):
        for f in QUESTIONNAIRE.factors:
            st.session_state[f"developer.{f.id}.comment"] = v.developer.factors[f.id].comment
            for q, answer in v.developer.factors[f.id].answers.items():
                st.session_state[f"developer.{q}"] = answer
    st.session_state["seeded"] = True


def example_answers():
    """The worked example's answers: Yes to the first 8 questions, for a provisional Class C."""
    ids = [q.id for f in QUESTIONNAIRE.factors for q in f.questions]
    for i, q in enumerate(ids):
        st.session_state[f"developer.{q}"] = "yes" if i < 8 else "no"
    for f in QUESTIONNAIRE.factors:
        st.session_state[f"developer.{f.id}.comment"] = f"Example reasons for the {f.name.lower()} answers."


def load_document(v: Validation):
    """The document waiting to be submitted: the sample, or the developer's upload."""
    if v.source == "sample":
        st.caption(T["sample_loaded"])
        return read_mdd(llm.SAMPLE_MDD), llm.SAMPLE_MDD.name
    upload = st.file_uploader(T["upload"], type="docx", key="file.submit")
    if upload is None:
        return None, None
    try:
        fields = read_mdd(upload)
    except (BadZipFile, KeyError, PackageNotFoundError, ValueError):
        st.error(T["unreadable"])
        return None, None
    if not fields:
        st.error(T["not_template"])
        return None, None
    return fields, upload.name


def submission(v: Validation, role: str):
    mode = stage_header(v, "submission", role)
    if mode != "act":
        turn_note("developer")
        if v.versions:
            show_versions(v)
        return

    st.write(T["intro"])
    if v.awaiting_resubmission:
        st.warning(T["returned"])
        st.text("\n".join(v.returned_questions))
    elif v.developer:
        result = score_response(v.developer)
        st.success(T["submitted"].format(version=len(v.versions), tier=result.tier.label, level=result.tier.risk_level, score=result.score))
        st.caption(T["next"])
        show_versions(v)
        return
    seed_answers(v)

    st.subheader(T["type_title"])
    types = ["New model", "Revalidation", "Model change"]
    validation_type = st.radio(T["type_label"], types, index=types.index(v.validation_type), horizontal=True, help=T["type_help"], key="submit.type")
    change = ""
    if validation_type == "Model change":
        change = st.text_area(T["change_label"], value=v.change_scope, help=T["change_help"], key="submit.change")

    st.subheader(T["template_title"])
    st.download_button(T["download"], TEMPLATE_FILE.read_bytes(), file_name=TEMPLATE_FILE.name, mime=DOCX)
    fields, filename = load_document(v)
    if fields:
        st.success(T["loaded"].format(count=sum(1 for f in fields if f.text), file=filename))
        problems = rule_problems(fields)
        if problems:
            st.warning(T["missing"].format(count=len(problems)))
            st.text("\n".join(problems))
        else:
            st.caption(T["complete"])

    st.subheader(T["questionnaire_title"])
    st.write(T["questionnaire_intro"])
    st.caption(T["independence"])
    if v.source == "sample" and st.button(T["example"]):
        example_answers()
        st.rerun()
    for factor in QUESTIONNAIRE.factors:
        with st.container(border=True):
            st.markdown(f"**{factor.name}**: {factor.description.lower()}")
            for q in factor.questions:
                yes_no(f"{q.id}. {q.text}", f"developer.{q.id}", help=q.yes_when)
                st.caption(T["source_field"].format(fields=", ".join(q.source_fields)))
            st.text_area(
                T["comment_label"].format(factor=factor.name),
                placeholder=T["comment_placeholder"],
                key=f"developer.{factor.id}.comment",
            )

    if st.button(T["submit"], type="primary"):
        side = read_side("developer", T)
        if not fields:
            st.error(T["error_no_document"])
        elif validation_type == "Model change" and not change.strip():
            st.error(T["error_change"])
        elif side:
            v.versions.append(MddVersion(number=len(v.versions) + 1, filename=filename, uploaded=now(), fields=fields))
            v.developer = side
            v.validation_type = validation_type
            v.change_scope = change.strip()
            v.model_name = next((f.text for f in fields if f.id == "1.1"), "") or v.model_name
            v.awaiting_resubmission = False
            commit(v, "submission", version=len(v.versions), side=side.model_dump())


def show_versions(v: Validation):
    st.subheader(T["view_title"])
    st.table(
        [
            {
                "Version": version.number,
                "File": version.filename,
                "Submitted": version.uploaded.strftime("%Y-%m-%d %H:%M"),
                "Problems found by rules": len(rule_problems(version.fields)),
            }
            for version in v.versions
        ]
    )
    if v.developer:
        result = score_response(v.developer)
        st.caption(f"Developer's provisional tier: {result.tier.label}, score {result.score} out of 100.")
