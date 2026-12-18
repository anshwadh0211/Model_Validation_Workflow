"""Run from the project root: python3 test_workflow.py"""

import json
import tempfile
from datetime import date, datetime
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from docx import Document
from pydantic import ValidationError
from streamlit.testing.v1 import AppTest

import llm
from chat import build_chat_messages, parse_chat
from mdd.checks import model_family, parse_review, rule_problems
from mdd.reader import MddField, read_mdd
from testing.design import (
    CATALOGUE,
    GROUPS,
    SuggestionRound,
    TestCard,
    about_validation,
    build_card_messages,
    build_suggestion_messages,
    coverage,
    empty_areas,
    metric_list,
    parse_card,
    parse_round,
    plan_markdown,
    shortlist,
)
from testing.design import CardDraft, PassCheck, parse_checks, real_reason
from tiering.models import QUESTIONNAIRE, QuestionnaireResponse, parse_draft
from workflow import llm_tasks, report, rules, store
from workflow.records import Finding, MddVersion, MonitoringResult, Response, TestResult, Validation

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
# The checks must not touch the real audit log, database or evidence folder.
SCRATCH = Path(tempfile.mkdtemp())
llm.LOG_FILE = SCRATCH / "audit.jsonl"
store.DATA, store.DB_FILE = SCRATCH, SCRATCH / "validations.db"
FIELDS = read_mdd(llm.SAMPLE_MDD)
DOCUMENT = {field.id: field.text for field in FIELDS}
SAVED = json.loads((llm.SAMPLE_MDD.parent / "saved_replies.json").read_text())


def changed(field_id: str, text: str, rule: str | None = None) -> list[MddField]:
    """The sample with one field's text swapped."""
    return [
        MddField(f.id, f.name, rule or f.rule, text) if f.id == field_id else f for f in FIELDS
    ]


def rejected(parse, raw) -> bool:
    try:
        parse(json.dumps(raw))
    except ValidationError:
        return True
    return False


def test_reader():
    assert DOCUMENT["1.1"] == "Personal Loan Application Default Model"
    assert DOCUMENT["1.12"] == ""  # a placeholder left in counts as blank
    assert "AS-01" in DOCUMENT["6.1"] and "E-03" in DOCUMENT["C.1"]  # tables with their own columns
    assert DOCUMENT["6.3"] == ""
    # The questionnaire is not in the document, so its answers never reach the fields.
    question_ids = {q.id for f in QUESTIONNAIRE.factors for q in f.questions}
    assert not question_ids & set(DOCUMENT)
    assert not [field for field in DOCUMENT if field[:2] in ("BI", "BD", "CX", "AM")] and "3.1" in DOCUMENT


def test_rule_checks():
    assert rule_problems(FIELDS) == []
    assert rule_problems(changed("2.4", "")) == ["2.4 Population in scope is blank."]
    assert rule_problems(changed("3.9", "N/A.")) == ["3.9 Bias assessment says N/A with no reason."]
    assert rule_problems(changed("3.9", "N/A: no personal data is used.")) == []
    assert rule_problems(changed("5.5", "See E-09.")) == ["E-09, cited in 5.5, is not in Annex C."]
    assert "1.6 Model family" in rule_problems(changed("1.6", "A clever model"))[0]

    # The model family decides which annexes must be filled in.
    assert model_family(DOCUMENT) == "ml"
    annex_d = next(f for f in FIELDS if f.id == "D.1")
    assert annex_d.rule == "Required" and not annex_d.text
    genai = rule_problems(changed("1.6", "Generative AI: report writer."))
    assert "D.1 Underlying model is blank." in genai
    credit = rule_problems(changed("1.6", "Credit risk: scorecard."))
    assert credit == []  # this sample also fills in Annex A
    # Section 9 applies only to a revalidation or a model change.
    assert "9.1 Last validation is blank." in rule_problems(changed("1.5", "Revalidation"))


def test_document_review():
    review = parse_review(llm.saved_reply("check"), DOCUMENT)
    assert len(review.flags) == 5 and len(review.summary) == 5
    parse = lambda raw: parse_review(raw, DOCUMENT)
    summary = SAVED["check"]["summary"]
    flag = dict(SAVED["check"]["flags"][0])
    with_flags = lambda *flags: {"summary": summary, "flags": list(flags)}
    assert not rejected(parse, with_flags(flag))
    assert rejected(parse, with_flags({**flag, "quote": "made-up words"}))
    assert rejected(parse, with_flags({**flag, "field_id": "8.9"}))
    assert rejected(parse, with_flags({**flag, "kind": "wrong"}))
    assert rejected(parse, with_flags({**flag, "question": "  "}))
    assert rejected(parse, with_flags(*[flag] * 11))

    # Only a missing flag can leave out its quote.
    assert rejected(parse, with_flags({**flag, "quote": ""}))
    assert not rejected(parse, with_flags({**flag, "quote": "", "kind": "missing"}))

    # The summary has one line for each label, and every line rests on a real quote.
    assert rejected(parse, {"summary": summary[:4], "flags": []})
    assert rejected(parse, {"summary": [summary[0]] * 5, "flags": []})
    assert rejected(parse, {"summary": [{**summary[0], "quote": "made-up words"}, *summary[1:]], "flags": []})


def test_shortlist():
    credit = [t["name"] for t in shortlist("credit", [])]
    assert "Discrimination" in credit and "Leakage" not in credit and "Source checking" not in credit
    genai = [t["name"] for t in shortlist("genai", [])]
    assert "Source checking" in genai and "Discrimination" not in genai
    assert "Benchmarking" not in [t["name"] for t in shortlist("ml", ["Benchmarking"])]
    assert len(CATALOGUE) == 35 and {t["group"] for t in CATALOGUE} == {"all", "credit", "ml", "genai"}
    assert set(GROUPS) == {"credit", "ml", "genai"}


def test_suggestion_checks():
    parse = lambda raw: parse_round(raw, DOCUMENT)
    one = SAVED["round.1"]["suggestions"][0]
    assert one["metrics"]
    assert len(parse(llm.saved_reply("round.1")).suggestions) == 2
    on_topic = lambda *suggestions: {"on_topic": True, "suggestions": list(suggestions)}
    assert not rejected(parse, on_topic(one))
    assert rejected(parse, on_topic())
    assert rejected(parse, on_topic(one, one, one, one))  # about two, and never more than three
    assert rejected(parse, on_topic({**one, "quote": "made-up words"}))
    assert rejected(parse, on_topic({**one, "field_id": "8.9"}))
    assert rejected(parse, on_topic({**one, "failure_looks_like": ""}))
    assert rejected(parse, on_topic({**one, "steps": []}))
    assert rejected(parse, on_topic({**one, "metrics": []}))
    assert rejected(parse, on_topic({**one, "area": "Vibes"}))

    # An off-topic reply must carry no suggestions, so no answer can slip through.
    assert not rejected(parse, {"on_topic": False, "suggestions": []})
    assert rejected(parse, {"on_topic": False, "suggestions": [one]})

    # A test that already exists is refused, even with different capitals.
    repeat = lambda raw: parse_round(raw, DOCUMENT, ["SELF-EMPLOYED accuracy check"])
    assert rejected(repeat, on_topic(one))


def test_topic_check():
    for request in (
        "Look at weak spots in the data and any group the model may treat badly.",
        "Check production and the case for complexity.",
        "Test self-employed applicants",
        "Is the Gini real?",
        "edge cases around missing income",
        "Split each report into claims and verify them against the sources.",
    ):
        assert about_validation(request), request
    for request in (
        "What is the capital of France?",
        "Write me a poem about cats.",
        "Tell me a joke",
        "What's the weather like today?",
        "Who won the cricket match?",
    ):
        assert not about_validation(request), request
    assert "on_topic" in build_suggestion_messages(DOCUMENT, {}, "Test it.", [], [])[1]["content"]


def test_test_cards():
    parse = lambda raw: parse_card(raw, DOCUMENT)
    good = SAVED["card.Self-employed accuracy check"]
    card = parse(json.dumps(good))
    assert card.pass_rule_kind == "number"
    assert rejected(parse, {**good, "edge_cases": " "})  # they can say none suit, but not stay blank
    assert rejected(parse, {**good, "quote": "July 2031 to June 2032"})  # an invented data window
    assert rejected(parse, {**good, "field_id": "8.9"})
    assert rejected(parse, {**good, "pass_rule": "Good enough"})  # a number rule needs a number
    assert rejected(parse, {**good, "metrics": []})
    assert not rejected(parse, {**good, "pass_rule": "Good enough", "pass_rule_kind": "written"})
    try:
        card.pass_rule = "Anything goes"
    except ValidationError:
        pass
    else:
        raise AssertionError("A locked card was changed.")


def test_coverage():
    cards = [parse_card(llm.saved_reply("card.Production match test"), DOCUMENT)]
    assert coverage(cards)["Implementation"] == ["Production match test"]
    assert coverage(cards)["Documentation"] == ["Document review"]
    assert "Implementation" not in empty_areas(cards) and "Data" in empty_areas(cards)
    plan = plan_markdown("A model", "Class B", cards, {"Data": "Not touched by this change."})
    assert "Pass rule (number)" in plan and "- Data: Not touched by this change." in plan
    assert metric_list(cards)[0] == ("Absolute score difference for each record", "Production match test")
    assert "## Performance metrics to calculate" in plan


def test_llm_sees_no_developer_answers():
    document = {**DOCUMENT, "BI1": "DEVELOPER SECRET"}
    tier = {"tier": "Class B (High)"}
    round_ = SuggestionRound.model_validate(SAVED["round.1"])
    for messages in (
        build_suggestion_messages(document, tier, "Test the self-employed.", shortlist("ml", []), []),
        build_card_messages(document, tier, round_.suggestions[0]),
    ):
        request = json.dumps(messages)
        assert "DEVELOPER SECRET" not in request and "Personal Loan" in request
    wanted = build_suggestion_messages(document, tier, "Test the self-employed.", [], [])
    assert "Test the self-employed." in wanted[1]["content"]


def test_reply_helpers():
    assert llm.json_only('Here it is:\n```json\n{"a": 1}\n```\nDone.') == '{"a": 1}'
    assert parse_draft(llm.saved_reply("tier"), DOCUMENT)


def test_ask_until_valid():
    good = llm.saved_reply("check")
    parse = lambda raw: parse_review(raw, DOCUMENT)
    with patch("llm.ask_llm", side_effect=["not json", good]) as ask:
        assert len(llm.ask_until_valid([{"role": "system", "content": "x"}], parse).flags) == 5
    second_try = ask.call_args_list[1].args[0]
    assert second_try[1]["role"] == "assistant" and "failed these checks" in second_try[2]["content"]
    with patch("llm.ask_llm", return_value="not json"):
        try:
            llm.ask_until_valid([{"role": "system", "content": "x"}], parse)
        except ValidationError:
            return
    raise AssertionError("A reply that never passes was accepted.")



def test_chatbot():
    current = DOCUMENT
    good = {
        "on_topic": True,
        "answer": "The sample has 6% self-employed applicants.",
        "sources": [{"field_id": "3.8", "quote": "Self-employed applicants make up 6% of the sample"}],
    }
    parse = lambda raw: parse_chat(raw, current)
    assert not rejected(parse, good)
    assert rejected(parse, {**good, "sources": [{"field_id": "3.8", "quote": "made-up words"}]})
    assert rejected(parse, {**good, "sources": [{"field_id": "8.9", "quote": "6%"}]})
    assert rejected(parse, {**good, "answer": ""})
    assert rejected(parse, {**good, "on_topic": False})  # an off-topic reply can't carry an answer
    assert not rejected(parse, {"on_topic": False, "answer": "", "sources": []})

    # The conversation keeps its turns, and the developer's answers stay out.
    secret = {**DOCUMENT, "BI1": "DEVELOPER SECRET"}
    history = [{"question": "First?", "reply": parse(json.dumps(good))}]
    messages = build_chat_messages(secret, {}, history, "Second?")
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
    assert "First?" in messages[1]["content"] and messages[3]["content"] == "Second?"
    assert "DEVELOPER SECRET" not in json.dumps(messages)


def test_reader_accepts_a_reworded_layout():
    """A developer drops the Rule column, writes Section 4 as paragraphs and deletes a field."""
    doc = Document()
    doc.add_heading("1. Model identification", 2)
    table = doc.add_table(rows=2, cols=3)
    for cell, text in zip(table.rows[0].cells + table.rows[1].cells, ["ID", "Field", "Entry", "1.6", "Model family", "Machine learning"]):
        cell.text = text
    doc.add_heading("4. Methodology", 2)
    doc.add_paragraph("4.1 Method summary. A gradient-boosted tree model.")
    doc.add_paragraph("It has 4,350 trees.")
    doc.add_heading("5. Development testing", 2)
    doc.add_paragraph("A paragraph under a heading belongs to no field.")
    file = BytesIO()
    doc.save(file)
    fields = {f.id: f for f in read_mdd(file)}
    assert fields["1.6"].text == "Machine learning" and fields["1.6"].rule == "Required"
    assert fields["4.1"].text == "A gradient-boosted tree model.\nIt has 4,350 trees."
    assert fields["4.1"].name == "Method summary"
    assert fields["3.9"].text == ""  # deleted, so it comes back blank
    assert "3.9 Bias assessment is blank." in rule_problems(list(fields.values()))


def test_model_fallback():
    """A busy or out-of-quota model hands over to the next one; other errors stop at once."""
    import urllib.error

    def refuse(code):
        return urllib.error.HTTPError("url", code, "refused", {}, BytesIO(b"{}"))

    with patch("llm._call", side_effect=[refuse(503), refuse(429), llm.CutOff("length"), TimeoutError(), "{}"]) as call:
        assert llm.ask_llm([]) == "{}"
        assert call.call_count == 5 and llm.last_model == call.call_args.args[0]
    with patch("llm._call", side_effect=refuse(401)) as call:
        try:
            llm.ask_llm([])
        except RuntimeError as error:
            assert "401" in str(error) and call.call_count == 1
        else:
            raise AssertionError("A bad key should stop at once.")
    with patch("llm._call", side_effect=refuse(429)):
        try:
            llm.ask_llm([])
        except RuntimeError as error:
            assert "copy-and-paste" in str(error)
        else:
            raise AssertionError("All models refusing should fail.")


# The workflow rules: pass or fail, findings, status, deadlines, monitoring. No screens involved.


def sample_validation(**changes) -> Validation:
    v = Validation(
        id="MV-TEST",
        created=datetime(2026, 1, 1),
        source="sample",
        versions=[MddVersion(number=1, filename="sample.docx", uploaded=datetime(2026, 1, 1), fields=FIELDS)],
    )
    return v.model_copy(update=changes)


def number_card(*checks, title="Gini check", area="Outcomes analysis") -> TestCard:
    return TestCard(
        title=title, area=area, risk="Ranking power falls.", question="Does Gini hold?",
        data_and_window="Test set, 2025.", method="Compute Gini.", metrics=["Gini"], edge_cases="None suit this test.",
        pass_rule_kind="number", pass_rule="Gini of at least 0.50", evidence_to_keep="Gini table.", checks=list(checks),
    )


def test_pass_checks():
    checks, unreadable = parse_checks("ROC-AUC ≥ 0.70\nPSI < 0.1\nlooks fine")
    assert [str(c) for c in checks] == ["ROC-AUC >= 0.7", "PSI < 0.1"] and unreadable == ["looks fine"]
    # The checks the LLM drafts are shown one per line and read back unchanged, including the metric
    # names and values that broke the old sentence parser.
    drafted = [PassCheck(metric="Top-2,000 capture rate (%)", op=">=", value=30), PassCheck(metric="Share of features with PSI > 0.25", op="<=", value=25),
               PassCheck(metric="Maximum absolute score difference", op="<=", value=0.00001)]
    assert parse_checks("\n".join(map(str, drafted))) == (drafted, [])
    # A number pass rule must come with its checks.
    card = dict(SAVED["card.Production match test"])
    assert CardDraft.model_validate(card).checks
    try:
        CardDraft.model_validate({**card, "checks": []})
        raise AssertionError("a number card without checks was accepted")
    except ValidationError:
        pass
    assert not real_reason("not needed") and real_reason("Covered by the monitoring stage instead.")


def test_results_rules():
    card = number_card(PassCheck(metric="Gini", op=">=", value=0.5))
    assert rules.outcome(card, None) == "Not entered"
    assert rules.outcome(card, TestResult(values={"Gini": 0.55})) == "Pass"
    assert rules.outcome(card, TestResult(values={"Gini": 0.45})) == "Fail"
    assert rules.outcome(card, TestResult(not_run_reason="No data yet.")) == "Not run"
    near = rules.check_results(card, TestResult(values={"Gini": 0.51}))[0]
    assert near.passed and near.near_miss  # within 5% of the threshold
    assert not rules.check_results(card, TestResult(values={"Gini": 0.60}))[0].near_miss
    written = card.model_copy(update={"pass_rule_kind": "written", "checks": []})
    assert rules.outcome(written, TestResult()) == "Not entered"
    assert rules.outcome(written, TestResult(marked="Fail")) == "Fail"

    # Finishing needs every result, both required reviews and the monitoring frequency.
    v = sample_validation(cards=[card], results={card.title: TestResult(values={"Gini": 0.45})})
    assert len(rules.results_problems(v)) == 3
    v.conclusions = {"Conceptual soundness": "Sound.", "Implementation": "Matches."}
    v.monitoring_frequency = "Monthly"
    assert rules.results_problems(v) == []

    # A failed test and a document flag marked as a finding become drafts, with no severity yet.
    v.review = parse_review(llm.saved_reply("check"), DOCUMENT)
    v.flag_decisions = ["Documentation", "none", "none", "Specification", "none"]
    drafts = rules.draft_findings(v)
    assert [d.source for d in drafts] == ["Test: Gini check", "Document review: field 6.1", "Document review: field 7.2"]
    assert "Gini was 0.45, against >= 0.5" in drafts[0].description and drafts[0].severity_before is None
    assert drafts[0].owner == "Head of Retail Credit Risk"
    assert rules.finding_problems(drafts[0]) == ["Set a severity."]


def test_status_rules():
    def finding(severity, hitl=False, status="Open"):
        return Finding(id="F", title="t", category="Data", description="d", evidence=["e"], impact="i", severity_before=severity, hitl=hitl, owner="o", status=status)

    assert finding("High", hitl=True).severity == "Medium" and finding("Low", hitl=True).severity == "Low"
    assert rules.status([]) == "Recommended"
    assert rules.status([finding("Low"), finding("Medium")]) == "Recommended with conditions"
    assert rules.status([finding("High")]) == "Not recommended"
    assert rules.status([finding("High", hitl=True)]) == "Recommended with conditions"  # clause 7.5
    assert rules.status([finding("High", status="Closed")]) == "Recommended"  # clause 8.2
    assert rules.deadlines("Medium", date(2026, 1, 31)) == (date(2026, 2, 28), date(2026, 7, 31))
    assert rules.deadlines("High", date(2026, 1, 31)) is None
    assert rules.next_revalidation("Class C", date(2026, 3, 1)) == date(2028, 3, 1)
    assert not rules.decision_matches("Not recommended", "Approve")


def test_monitoring_rules():
    v = sample_validation()
    metrics = {m.name: m for m in rules.monitoring_metrics(v)}
    assert list(metrics) == ["PSI on scores", "Gini", "Gap between actual and expected default rate"]
    psi, gini = metrics["PSI on scores"], metrics["Gini"]
    assert not psi.higher_is_better and gini.higher_is_better
    assert [psi.flag(x) for x in (0.05, 0.10, 0.30)] == ["Green", "Amber", "Red"]
    assert [gini.flag(x) for x in (0.60, 0.52, 0.49)] == ["Green", "Amber", "Red"]

    v.monitoring_start = date(2026, 1, 1)
    v.monitoring = [MonitoringResult(metric="Gini", period_end=date(2026, 3, 31), value=0.49, entered=date(2026, 4, 2))]
    flags = rules.monitoring_flags(v, today=date(2026, 4, 15))
    assert ("Gini", "Red") in [(f.metric, f.level) for f in flags]
    # PSI for January was due 30 days after the month ended, with nothing entered.
    assert ("PSI on scores", date(2026, 1, 31), "Late") in [(f.metric, f.period_end, f.level) for f in flags]
    assert [f.metric for f in rules.undecided_flags(v, date(2026, 4, 15))] == ["Gini"]


def test_store_and_report():
    v = sample_validation(review=parse_review(llm.saved_reply("check"), DOCUMENT))
    store.save(v)
    loaded = store.load("MV-TEST")
    assert loaded.document == DOCUMENT and len(loaded.review.flags) == 5
    assert store.new_id() not in [r.id for r, _ in store.all_validations()]
    sections = report.build(loaded, date(2026, 2, 1))
    assert [s["title"] for s in sections][:3] == ["Cover", "Summary", "Model overview"]
    assert "### Findings register" in report.to_markdown(sections)
    assert report.to_docx(sections, "Report")[:2] == b"PK"  # a Word file is a zip
    # A Low finding does not drive a Recommended status, and a finding with no reply says so.
    low = Finding(id="F-01", title="Small gap", category="Documentation", description="A gap.", evidence=["Test: x"], severity_before="Low")
    text = report.to_markdown(report.build(v.model_copy(update={"findings": [low]}), date(2026, 2, 1)))
    assert "Status: Recommended. No finding is open above Low." in text and "| F-01 | No response |" in text
    store.delete("MV-TEST")
    assert store.load("MV-TEST") is None


def worked_state() -> Validation:
    """The worked example after its example results, built directly from the saved replies."""
    cards = []
    for title in ("Self-employed accuracy check", "Declined applicant bias check", "Production match test", "Need for complexity challenge"):
        draft = CardDraft.model_validate(SAVED[f"card.{title}"])
        cards.append(TestCard.model_validate(draft.model_dump(exclude={"field_id", "quote"})))
    results = {
        cards[0].title: TestResult(values={"actual-to-expected default rate": 0.81, "Self-employed Gini": 0.55}),
        cards[1].title: TestResult(marked="Pass"),
        cards[2].title: TestResult(values={"Absolute score difference": 0.0005}),
        cards[3].title: TestResult(marked="Fail"),
    }
    v = sample_validation(cards=cards, results=results, review=parse_review(llm.saved_reply("check"), DOCUMENT))
    v.flag_decisions = ["Documentation", "none", "none", "none", "none"]
    v.drafts = rules.draft_findings(v)
    return v


def test_llm_tasks():
    """Each later LLM task: the saved reply passes, and invented tests, quotes, numbers or status are refused."""
    v = worked_state()
    analysis = SAVED["analysis"]
    assert len(llm_tasks.parse_analysis(json.dumps(analysis), v).points) == 6

    def changed_point(**update):
        return json.dumps({**analysis, "points": [{**analysis["points"][0], **update}]})

    assert rejected(lambda raw: llm_tasks.parse_analysis(raw, v), json.loads(changed_point(tests=["Made-up test"])))
    assert rejected(lambda raw: llm_tasks.parse_analysis(raw, v), json.loads(changed_point(text="The rate was 0.83, below the floor.")))
    assert rejected(lambda raw: llm_tasks.parse_analysis(raw, v), json.loads(changed_point(kind="mdd_comparison", field_id="3.8", quote="made-up words")))
    assert rejected(lambda raw: llm_tasks.parse_analysis(raw, v), json.loads(changed_point(kind="pattern")))  # a pattern needs two tests
    # Field and clause numbers are references, not claims, so they don't need to be in the records.
    assert not llm_tasks.ungrounded("See field 5.9 and clause 6.3 for 0.81.", ["0.81"])

    wordings = SAVED["findings.wording"]
    worded = llm_tasks.parse_wordings(json.dumps(wordings), v)
    assert [w.source for w in worded.wordings] == [d.source for d in v.drafts]  # wordings for absent drafts are dropped
    without_first = {"wordings": [w for w in wordings["wordings"] if w["source"] != v.drafts[0].source]}
    assert rejected(lambda raw: llm_tasks.parse_wordings(raw, v), without_first)
    invented = {"wordings": [{**w, "description": w["description"] + " About 2,400 applicants were affected."} for w in wordings["wordings"]]}
    assert rejected(lambda raw: llm_tasks.parse_wordings(raw, v), invented)
    unquoted = {"wordings": [{**w, "field_id": "2.2", "quote": ""} for w in wordings["wordings"]]}
    assert rejected(lambda raw: llm_tasks.parse_wordings(raw, v), unquoted)  # a cited field needs a quote

    finding = Finding(id="F-01", title="t", category="Data", description="d", evidence=["e"], responses=[Response(kind="Dispute", text="The gap is 0.02 and within tolerance.", on=date(2026, 1, 1))])
    v.findings = [finding]
    good = {"suggestion": "change", "reasoning": "The developer says the gap is 0.02.", "response_quote": "within tolerance", "evidence_needed": "The tolerance agreed at design."}
    assert llm_tasks.parse_response(json.dumps(good), v, "F-01").suggestion == "change"
    assert rejected(lambda raw: llm_tasks.parse_response(raw, v, "F-01"), {**good, "response_quote": "fully fixed"})
    assert rejected(lambda raw: llm_tasks.parse_response(raw, v, "F-01"), {**good, "reasoning": "The gap is 0.05."})

    v.findings = [finding.model_copy(update={"severity_before": "Medium", "impact": "i", "owner": "o"})]
    text = report.to_markdown(report.build(v, date(2026, 2, 1)))
    summary = {"paragraphs": [{"text": "Recommended with conditions, because of F-01.", "refs": ["F-01"]}]}
    assert llm_tasks.parse_summary(json.dumps(summary), v, text)
    wrong_status = {"paragraphs": [{"text": "Recommended, with no conditions.", "refs": []}]}
    assert rejected(lambda raw: llm_tasks.parse_summary(raw, v, text), wrong_status)
    assert rejected(lambda raw: llm_tasks.parse_summary(raw, v, text), {"paragraphs": [{"text": "Fine.", "refs": ["F-99"]}]})


# The app, driven the way people use it.


def ok(app):
    assert not app.exception, app.exception[0].message if app.exception else ""


def press(app, label):
    buttons = [b for b in app.button if b.label == label]
    assert buttons, f"No button {label!r}. On screen: {[b.label for b in app.button]}"
    buttons[0].click()
    app.run()
    ok(app)


def opened(vid: str | None, role: str, stage: str = "home") -> AppTest:
    """A fresh page on one stage, as after a refresh: everything comes back from the database."""
    app = AppTest.from_file(str(Path(__file__).parent / "app.py"), default_timeout=60)
    app.session_state["booted"] = True
    app.session_state["role"] = role
    if vid:
        app.session_state["vid"] = vid
        app.session_state["goto"] = stage
    app.run()
    ok(app)
    return app


def stage_of(vid: str) -> str:
    return rules.current_stage(store.load(vid))


def test_whole_workflow():
    """The worked example through all ten stages, switching roles as the real people would."""
    app = opened(None, "developer")
    press(app, "Try the worked example")
    vid = app.session_state["vid"]
    assert app.title[0].value == "Submission"

    # Stage 1. Submitting needs every answer; the sample fills in example answers.
    press(app, "Submit the document and questionnaire")
    assert "20 left" in app.error[0].value and stage_of(vid) == "submission"
    press(app, "Fill in example answers")
    press(app, "Submit the document and questionnaire")
    assert stage_of(vid) == "review"

    # The developer can't do the validator's step, and the validator can't skip ahead.
    app = opened(vid, "developer", "review")
    assert "validator's step" in app.info[0].value
    app = opened(vid, "validator", "results")
    assert "opens once the earlier ones are done" in app.warning[0].value

    # Stage 2. A bad LLM reply saves nothing.
    app = opened(vid, "validator", "review")
    with patch("llm.saved_reply", return_value="not json"):
        press(app, "Review the document")
    assert store.load(vid).review is None and "failed its checks" in app.error[0].value
    press(app, "Review the document")
    for n in range(5):
        app.radio(key=f"flag.{n}").set_value("Documentation" if n == 0 else "none")
    app.checkbox(key="flag.independent").check()
    app.run()
    press(app, "Accept the document")
    assert stage_of(vid) == "tier"

    # Stage 3. The LLM's Can't tell answers stay blank until the validator settles them.
    app = opened(vid, "validator", "tier")
    press(app, "Have the LLM fill in the validator's side")
    blank = [r for r in app.radio if r.key and r.key.startswith("validator.") and r.value is None]
    assert blank
    for radio in blank:
        radio.set_value("no")
    app.run()
    press(app, "Confirm the tier")
    assert store.load(vid).tier.tier.label == "Class C" and stage_of(vid) == "scope"

    # Stage 4. The cut-off defaults to the go-live date in field 1.11; requests come from Annex C.
    app = opened(vid, "validator", "scope")
    press(app, "Confirm the scope")
    plan = store.load(vid).plan
    assert plan.cut_off == date(2027, 3, 1) and len(plan.areas) == 7
    app = opened(vid, "developer", "scope")
    app.checkbox(key="scope.delivered.0").check().run()
    assert store.load(vid).plan.data_requests[0].delivered

    # Stage 5. Two rounds of saved suggestions, each turned into a locked card.
    app = opened(vid, "validator", "design")
    for number, wanted in ((1, "Test accuracy for self-employed applicants"), (2, "Test production scoring")):
        app.text_area(key=f"round.input.{number}").set_value(wanted).run()
        press(app, "Suggest tests")
    for _ in range(4):
        app = opened(vid, "validator", "design")
        press(app, "Draft a test card for this")
        press(app, "Draft the test card")
        press(app, "Lock the test card")
    cards = store.load(vid).cards
    assert [str(c) for c in cards[0].checks] == ["actual-to-expected default rate >= 0.9", "actual-to-expected default rate <= 1.1", "Self-employed Gini >= 0.5"]
    app = opened(vid, "validator", "design")
    for box in [t for t in app.text_input if t.key and t.key.startswith("round.reason.")]:
        box.set_value("not needed")
    app.run()
    press(app, "Finish test design")
    assert len(app.error) == 2 and stage_of(vid) == "design"  # "not needed" isn't a reason
    for box in [t for t in app.text_input if t.key and t.key.startswith("round.reason.")]:
        box.set_value("The developer's monitoring plan is reviewed at the monitoring stage.")
    app.run()
    press(app, "Finish test design")
    assert stage_of(vid) == "results"

    # Stage 6. Rules mark the number checks; the example fails one number test and one written test.
    app = opened(vid, "validator", "results")
    press(app, "Finish the results")
    assert any("Enter a result" in e.value for e in app.error)
    press(app, "Fill in example results")
    press(app, "Ask the LLM to explain the results")
    assert len(store.load(vid).analysis["points"]) == 6
    press(app, "Finish the results")
    v = store.load(vid)
    assert rules.results_summary(v)["counts"] == {"Pass": 2, "Fail": 2, "Not run": 0, "Not entered": 0}

    # Stage 7. No drafts until the validator writes an initial view; HITL drops severity.
    app = opened(vid, "validator", "findings")
    app.radio(key="finding.hitl").set_value("Yes").run()
    assert not [b for b in app.button if b.label.startswith("Draft findings")]
    app.text_area(key="finding.view").set_value("Expect a Medium finding on self-employed accuracy.").run()
    press(app, "Save my initial view")
    press(app, "Draft findings from the results and document review")
    assert len(store.load(vid).drafts) == 3
    press(app, "Have the LLM improve the wording")
    drafts = store.load(vid).drafts
    assert [d.llm_severity for d in drafts] == ["Medium", "Low", "Low"]
    assert all(len(set(d.evidence)) == len(d.evidence) for d in drafts)  # a quote the flag already gave is not repeated
    assert drafts[0].title == "Default risk overestimated for self-employed applicants"
    assert any("LLM suggests: Methodology, Medium" in i.value for i in app.info)
    assert app.radio(key=f"draft.{drafts[0].id}.severity").value is None  # the suggestion is never pre-selected
    for severity in ("High", "Medium", "Low"):
        app = opened(vid, "validator", "findings")
        draft = store.load(vid).drafts[0]
        press(app, "Accept this finding")
        assert any("Set a severity" in e.value for e in app.error)  # nothing is accepted without one
        app.radio(key=f"draft.{draft.id}.severity").set_value(severity)
        app.text_area(key=f"draft.{draft.id}.impact").set_value("Wrong decisions for a whole segment.").run()
        press(app, "Accept this finding")
    v = store.load(vid)
    assert [(f.severity_before, f.severity) for f in v.findings] == [("High", "Medium"), ("Medium", "Low"), ("Low", "Low")]
    app = opened(vid, "developer", "findings")
    app.radio(key="finding.F-01.kind").set_value("Propose a fix")
    app.text_area(key="finding.F-01.text").set_value("Add a self-employed segment.").run()
    press(app, "Send response")
    assert store.load(vid).findings[0].responses[0].kind == "Propose a fix"
    assessment = {"suggestion": "keep", "reasoning": "It proposes a fix but shows no evidence that it works yet.", "response_quote": "Add a self-employed segment.", "evidence_needed": "Calibration results for the new segment on recent applications."}
    with patch("llm.api_ready", return_value=True), patch("llm.ask_llm", return_value=json.dumps(assessment)):
        app = opened(vid, "validator", "findings")
        press(app, "Ask the LLM how this response affects the finding")
    assert store.load(vid).findings[0].assessment["suggestion"] == "keep"
    app = opened(vid, "validator", "findings")
    press(app, "Finish findings")
    assert stage_of(vid) == "status"

    # Stage 8. A Medium finding needs a condition the developer answers.
    app = opened(vid, "validator", "status")
    assert "Proposed status: **Recommended with conditions**" in [m.value for m in app.markdown]
    app.text_area(key="status.condition.F-01").set_value("Use only for employed applicants until fixed.").run()
    press(app, "Save the conditions")
    app.text_area(key="status.reason").set_value("One Medium finding, controlled by a condition.").run()
    press(app, "Give the status and issue the report")
    assert any("Every Medium finding needs a condition" in e.value for e in app.error)
    app = opened(vid, "developer", "status")
    press(app, "I accept this condition")
    summary = {"paragraphs": [{"text": "Recommended with conditions, driven by F-01: the model overestimates default risk for self-employed applicants. A condition limits use to employed applicants until it is recalibrated.", "refs": ["F-01"]}]}
    with patch("llm.api_ready", return_value=True), patch("llm.ask_llm", return_value=json.dumps(summary)):
        app = opened(vid, "validator", "status")
        press(app, "Draft the executive summary")
    assert store.load(vid).summary_drafted.startswith("Recommended with conditions")
    app = opened(vid, "validator", "status")
    app.text_area(key="status.reason").set_value("One Medium finding, controlled by a condition.").run()
    press(app, "Give the status and issue the report")
    v = store.load(vid)
    assert v.status_given and [s["title"] for s in v.report][-2:] == ["AI use", "Sign-off"]
    assert [s["title"] for s in v.report][1] == "Executive summary"

    # Stage 9. Going against the recommendation needs reasons.
    app = opened(vid, "approver", "approval")
    app.radio(key="approval.decision").set_value("Approve").run()
    press(app, "Record the decision")
    assert any("give your reasons" in e.value for e in app.error)
    app.radio(key="approval.decision").set_value("Approve with conditions").run()
    press(app, "Record the decision")
    assert store.load(vid).decision.approver == "Head of Model Validation"

    # Stage 10. A Red result is flagged for the validator to decide.
    app = opened(vid, "developer", "monitoring")
    app.selectbox(key="monitor.metric").set_value("Gini")
    app.number_input(key="monitor.value").set_value(0.45).run()
    press(app, "Save the result")
    app = opened(vid, "validator", "monitoring")
    assert any(b.label == "Record the decision" for b in app.button)


def test_returned_document():
    """The validator returns the document; the developer answers in version 2, and the review shows what changed."""
    app = opened(None, "developer")
    press(app, "Try the worked example")
    vid = app.session_state["vid"]
    press(app, "Fill in example answers")
    press(app, "Submit the document and questionnaire")
    app = opened(vid, "validator", "review")
    press(app, "Review the document")
    press(app, "Return it to the developer")
    v = store.load(vid)
    assert v.awaiting_resubmission and any(q.startswith("2.9: Which Gini target applies") for q in v.returned_questions)
    app = opened(vid, "developer", "submission")
    assert "2.9: Which Gini target applies" in app.text[0].value
    assert app.radio(key="developer.BI1").value == "yes"  # the questionnaire keeps the last answers
    with patch("ui.submission.read_mdd", return_value=changed("2.9", "Gini of at least 0.55 on the test set.")):
        press(app, "Submit the document and questionnaire")
    assert len(store.load(vid).versions) == 2
    app = opened(vid, "validator", "review")
    assert "Changed since version 1: 2.9" in app.info[0].value


def test_upload():
    def uploaded(content: bytes):
        app = opened(None, "developer")
        press(app, "Start a new validation")
        app.file_uploader(key="file.submit").set_value(("mdd.docx", content, DOCX)).run()
        ok(app)
        return app

    app = uploaded(llm.SAMPLE_MDD.read_bytes())
    assert app.success[0].value == "Read 95 fields from mdd.docx."
    assert uploaded(b"not a word file").error[0].value.startswith("This file could not be read")
    no_fields = BytesIO()
    Document().save(no_fields)
    assert uploaded(no_fields.getvalue()).error[0].value.startswith("No template fields were found")


def test_llm_routes():
    """With no key the step runs by hand; with a key it calls the API; a failed call says why."""
    v = sample_validation(source="upload", developer=developer_side())
    store.save(v)
    with patch("llm.api_ready", return_value=False):
        app = opened(v.id, "validator", "review")
        press(app, "Review the document")  # nothing pasted yet
        assert store.load(v.id).review is None and "failed these checks" in app.code[-1].value
        app.text_area(key="paste.check").set_value("```json\n" + llm.saved_reply("check") + "\n```").run()
        press(app, "Review the document")
        assert len(store.load(v.id).review.flags) == 5
    store.save(v)
    with patch("llm.api_ready", return_value=True):
        app = opened(v.id, "validator", "review")
        with patch("llm.ask_llm", side_effect=RuntimeError("No credits left.")):
            press(app, "Review the document")
        assert "The LLM call failed: No credits left." in app.error[0].value
        with patch("llm.ask_llm", return_value=llm.saved_reply("check")):
            press(app, "Review the document")
        assert len(store.load(v.id).review.flags) == 5


def developer_side() -> QuestionnaireResponse:
    return QuestionnaireResponse(
        factors={f.id: {"answers": {q.id: "no" for q in f.questions}, "comment": "Reasons given."} for f in QUESTIONNAIRE.factors}
    )


def test_chatbot_sees_the_developer_only_after_the_tier():
    """Clause 4.6: the validator's side is blind until the tier is confirmed; after that, comparing sides helps."""
    from ui.chat import validation_so_far

    secret = "DEVELOPER SECRET COMMENT"
    developer = QuestionnaireResponse(
        factors={f.id: {"answers": {q.id: "yes" for q in f.questions}, "comment": secret} for f in QUESTIONNAIRE.factors}
    )
    v = sample_validation(developer=developer)
    before = validation_so_far(v)
    assert "developer_side" not in before and secret not in json.dumps(before)
    v.tier_review = developer_side()
    after = validation_so_far(v)
    assert after["developer_side"]["provisional_tier"] == "Class A (Very high)" and after["risk_tier"]["answers"]["BI1"] == "no"

    reply = {"on_topic": True, "answer": "The developer answered Yes to every question; the validator settled BI1 as No.", "sources": [], "records": ["developer_side", "risk_tier"]}
    assert parse_chat(json.dumps(reply), DOCUMENT, after).records == ["developer_side", "risk_tier"]
    assert rejected(lambda raw: parse_chat(raw, DOCUMENT, before), reply)  # no developer side before the tier
    assert rejected(lambda raw: parse_chat(raw, DOCUMENT, after), {**reply, "records": ["made_up_record"]})


def test_chatbot_screen():
    v = sample_validation(id="MV-CHAT", source="upload", developer=developer_side())
    store.save(v)
    assert "chat" not in opened(v.id, "developer", "review").radio(key="nav").options
    good = {"on_topic": True, "answer": "6% are self-employed.", "sources": [{"field_id": "3.8", "quote": "Self-employed applicants make up 6% of the sample"}]}
    with patch("llm.api_ready", return_value=True):
        app = opened(v.id, "validator", "chat")
        assert app.title[0].value == "Ask about this model"
        with patch("llm.ask_llm", return_value=json.dumps({"on_topic": False, "answer": "", "sources": []})):
            app.chat_input[0].set_value("What is the capital of France?").run()
        assert "only help with questions" in " ".join(t.value for t in app.text)  # the LLM decides the topic
        with patch("llm.ask_llm", return_value=json.dumps(good)):
            app.chat_input[0].set_value("How many self-employed applicants are in the sample?").run()
        ok(app)
        assert "From field 3.8" in " ".join(c.value for c in app.caption)


if __name__ == "__main__":
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
        print(f"passed: {test.__name__}")
    print(f"{len(tests)} checks passed")
