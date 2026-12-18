"""Everything one validation keeps, from submission to monitoring. Stored as JSON in SQLite (store.py)."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from mdd.checks import MddReview, model_family
from mdd.reader import MddField
from testing.design import Suggestion, TestCard
from tiering.models import QuestionnaireResponse, TierResult, ValidatorDraft, score_response

ValidationType = Literal["New model", "Revalidation", "Model change"]
Severity = Literal["High", "Medium", "Low"]
CATEGORIES = (
    "Data",
    "Documentation",
    "Methodology",
    "Specification",
    "Governance",
    "Implementation",
    "Ongoing performance monitoring",
)  # policy clause 7.2


class MddVersion(BaseModel):
    number: int
    filename: str
    uploaded: datetime
    fields: list[MddField]


class DataRequest(BaseModel):
    item: str
    delivered: bool = False


class Plan(BaseModel):
    """Procedure 3: the confirmed validation type, scope and cut-off date."""

    validation_type: ValidationType
    change_scope: str = ""  # a model change validates only what changed
    cut_off: date
    areas: list[str]
    data_requests: list[DataRequest] = []


class TestResult(BaseModel):
    """What the validator entered after running one test card by hand."""

    values: dict[str, float] = {}
    observations: str = ""
    evidence: list[str] = []  # file names under data/evidence/<validation id>/
    marked: Literal["", "Pass", "Fail"] = ""  # written pass rules: the validator's mark
    not_run_reason: str = ""


class Response(BaseModel):
    """A developer's answer to a finding (Procedure 6)."""

    kind: Literal["Accept", "Dispute", "Propose a fix"]
    text: str
    on: date


class Finding(BaseModel):
    """Policy clause 7.8. A draft has no severity until the validator sets one."""

    id: str
    title: str
    category: str
    description: str
    evidence: list[str]
    impact: str = ""
    severity_before: Severity | None = None
    hitl: bool = False
    recommendation: str = ""
    owner: str = ""
    source: str = "Validator"
    status: Literal["Open", "Closed"] = "Open"
    responses: list[Response] = []
    remediation_plan: str = ""
    closure_note: str = ""
    # The LLM's suggestions, shown beside the validator's own choices and never pre-selected.
    llm_category: str = ""
    llm_severity: Severity | None = None
    llm_severity_reason: str = ""
    assessment: dict | None = None  # workflow.llm_tasks.ResponseAssessment, checked when it arrived

    @property
    def severity(self) -> Severity | None:
        """Clause 7.5: a human in the loop drops severity one level. Low stays Low."""
        if self.severity_before is None or not self.hitl:
            return self.severity_before
        return {"High": "Medium", "Medium": "Low", "Low": "Low"}[self.severity_before]


class DraftOutcome(BaseModel):
    """What the validator did with one drafted finding, for the report's AI use section."""

    draft_id: str
    outcome: Literal["accepted", "edited", "rejected"]
    severity_matched_llm: bool | None = None  # None when the LLM suggested no severity


class Condition(BaseModel):
    """Clause 8.6: set by the validator for a Medium finding, accepted or refused by the developer."""

    finding_id: str
    text: str
    accepted: bool | None = None
    developer_note: str = ""


class Decision(BaseModel):
    """Clause 8.4: the approver's decision on the validator's recommendation."""

    approver: str
    decision: Literal["Approve", "Approve with conditions", "Reject"]
    reasons: str = ""
    on: date


class MonitoringResult(BaseModel):
    metric: str
    period_end: date
    value: float
    entered: date
    evidence: str = ""


class BreachDecision(BaseModel):
    """Procedure 11: the validator's call on an Amber or Red flag."""

    metric: str
    period_end: date
    decision: Literal["No action", "OPM finding", "Persistent breach"]
    reason: str


class Validation(BaseModel):
    id: str
    created: datetime
    source: Literal["sample", "upload"]
    model_name: str = ""
    validation_type: ValidationType = "New model"
    change_scope: str = ""

    # Stage 1: submission
    versions: list[MddVersion] = []
    developer: QuestionnaireResponse | None = None
    awaiting_resubmission: bool = False
    returned_questions: list[str] = []

    # Stage 2: document review
    review: MddReview | None = None
    flag_decisions: list[str] = []
    review_accepted: bool = False

    # Stage 3: risk tier
    draft: ValidatorDraft | None = None
    tier_review: QuestionnaireResponse | None = None

    # Stage 4: scope and data
    plan: Plan | None = None

    # Stage 5: test design
    suggestions: list[Suggestion] = []
    rounds: int = 0
    cards: list[TestCard] = []
    card_log: list[dict] = []  # each locked card with the LLM draft it came from
    empty_reasons: dict[str, str] | None = None

    # Stage 6: test results
    results: dict[str, TestResult] = {}  # by test card title
    conclusions: dict[str, str] = {}  # clause 6.3 required reviews
    monitoring_frequency: str = ""
    results_done: bool = False
    analysis: dict | None = None  # workflow.llm_tasks.ResultsAnalysis, checked when it arrived

    # Stage 7: findings
    initial_view: str = ""
    hitl: bool | None = None
    drafts: list[Finding] = []
    wording_applied: bool = False
    draft_outcomes: list[DraftOutcome] = []
    findings: list[Finding] = []
    findings_done: bool = False

    # Stage 8: status and report
    conditions: list[Condition] = []
    status_reason: str = ""
    executive_summary: str = ""  # the validator's edited text; the LLM only drafts it
    summary_drafted: str = ""  # the LLM's draft, kept to count edits for the AI use section
    status_given: date | None = None
    report: list[dict] = []  # the point-in-time report, locked when the status is given

    # Stage 9: approval
    decision: Decision | None = None

    # Stage 10: monitoring
    monitoring_start: date | None = None
    monitoring: list[MonitoringResult] = []
    breach_decisions: list[BreachDecision] = []

    @property
    def fields(self) -> list[MddField]:
        return self.versions[-1].fields if self.versions else []

    @property
    def document(self) -> dict[str, str]:
        return {field.id: field.text for field in self.fields}

    @property
    def family(self) -> str | None:
        return model_family(self.document)

    @property
    def tier(self) -> TierResult | None:
        return score_response(self.tier_review) if self.tier_review else None

    @property
    def name(self) -> str:
        return self.model_name or self.document.get("1.1") or "Untitled model"

    def card(self, title: str) -> TestCard:
        return next(card for card in self.cards if card.title == title)

    def finding(self, finding_id: str) -> Finding:
        return next(f for f in self.findings if f.id == finding_id)
