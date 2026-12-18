"""Risk tiering data structures and scoring. No LLM calls live here."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, model_validator

Answer = Literal["yes", "no"]
DraftAnswerValue = Literal["yes", "no", "cant_tell"]


# The questionnaire, loaded from questionnaire.json


class Question(BaseModel):
    id: str
    text: str
    source_fields: list[str]
    yes_when: str


class Factor(BaseModel):
    id: str
    name: str
    description: str
    questions: list[Question]


class Tier(BaseModel):
    id: str
    label: str
    risk_level: str
    min_score: int


class Questionnaire(BaseModel):
    version: str
    points_per_yes: int
    tiers: list[Tier]  # highest tier first
    factors: list[Factor]

    @model_validator(mode="after")
    def _is_consistent(self):
        ids = [q.id for f in self.factors for q in f.questions]
        if len(ids) != len(set(ids)):
            raise ValueError("Question IDs must be unique.")
        if len(ids) * self.points_per_yes != 100:
            raise ValueError("The maximum score must be 100.")
        minimums = [t.min_score for t in self.tiers]
        if minimums != sorted(minimums, reverse=True) or minimums[-1] != 0:
            raise ValueError("Tiers must run from highest to lowest and end at 0.")
        return self


QUESTIONNAIRE = Questionnaire.model_validate_json(
    (Path(__file__).parent / "questionnaire.json").read_text()
)
_EXPECTED = {f.id: {q.id for q in f.questions} for f in QUESTIONNAIRE.factors}
_FACTOR_NAMES = {f.id: f.name for f in QUESTIONNAIRE.factors}


# One completed side: the developer's submission or the validator's final answers


class FactorResponse(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    answers: dict[str, Answer]
    comment: str = Field(min_length=1)


class QuestionnaireResponse(BaseModel):
    factors: dict[str, FactorResponse]

    @model_validator(mode="after")
    def _every_question_answered(self):
        answered = {factor_id: set(f.answers) for factor_id, f in self.factors.items()}
        if answered != _EXPECTED:
            raise ValueError("Every factor must answer each of its questions exactly once.")
        return self


# The LLM's reply. Frozen, because the workflow locks it before showing the developer's side.


def normalise(text: str) -> str:
    return " ".join(text.lower().split())


class DraftAnswer(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    question_id: str
    answer: DraftAnswerValue
    citations: list[str] = Field(description="Model document field IDs. Empty for cant_tell.")
    evidence: str = Field(description="Exact quote from a cited field. Empty for cant_tell.")
    reason: str = Field(
        min_length=1,
        description="One sentence linking the evidence to the answer, or saying what is missing.",
    )

    @model_validator(mode="after")
    def _is_supported_by_the_document(self, info: ValidationInfo):
        if self.answer == "cant_tell":
            if self.citations or self.evidence:
                raise ValueError(f"{self.question_id}: cant_tell takes no citations or evidence.")
            return self
        if not self.citations or not self.evidence:
            raise ValueError(f"{self.question_id}: yes or no needs citations and evidence.")

        document = (info.context or {}).get("document")
        if document is None:  # a stored draft was already checked when it arrived
            return self
        unknown = [field for field in self.citations if field not in document]
        if unknown:
            raise ValueError(f"{self.question_id}: fields not in the document: {unknown}.")
        quote = normalise(self.evidence)
        if not any(quote in normalise(document[field]) for field in self.citations):
            raise ValueError(f"{self.question_id}: evidence is not an exact quote from a cited field.")
        return self


class DraftFactor(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    factor_id: str
    answers: list[DraftAnswer]
    comment: str = Field(min_length=1, description="One to three sentences giving the main reasons.")


class ValidatorDraft(BaseModel):
    model_config = ConfigDict(frozen=True)

    factors: list[DraftFactor]

    @model_validator(mode="after")
    def _every_question_answered_once(self):
        ids = [a.question_id for f in self.factors for a in f.answers]
        answered = {f.factor_id: {a.question_id for a in f.answers} for f in self.factors}
        if len(ids) != len(set(ids)) or answered != _EXPECTED:
            raise ValueError("Every factor must answer each of its questions exactly once.")
        return self

    def answers(self) -> dict[str, DraftAnswerValue]:
        return {a.question_id: a.answer for f in self.factors for a in f.answers}


class TierResult(BaseModel):
    score: int
    factor_scores: dict[str, int]
    tier: Tier


# Rules


def tier_for(score: int) -> Tier:
    return next(t for t in QUESTIONNAIRE.tiers if score >= t.min_score)


def score_response(response: QuestionnaireResponse) -> TierResult:
    factor_scores = {
        factor_id: QUESTIONNAIRE.points_per_yes * list(f.answers.values()).count("yes")
        for factor_id, f in response.factors.items()
    }
    score = sum(factor_scores.values())
    return TierResult(score=score, factor_scores=factor_scores, tier=tier_for(score))


def blind_copy(document: dict[str, str]) -> dict[str, str]:
    """Remove any questionnaire answers, so the LLM never sees the developer's answers."""
    question_ids = set().union(*_EXPECTED.values())
    return {
        field: text
        for field, text in document.items()
        if field not in question_ids
    }


def parse_draft(raw_json: str, document: dict[str, str]) -> ValidatorDraft:
    """Check the LLM's reply against the same blind copy it was given."""
    return ValidatorDraft.model_validate_json(raw_json, context={"document": blind_copy(document)})


def disagreements(developer: QuestionnaireResponse, draft: ValidatorDraft) -> list[str]:
    """Question IDs to highlight for the validator. A cant_tell always counts."""
    developer_answers = {q: a for f in developer.factors.values() for q, a in f.answers.items()}
    return [q for q, a in draft.answers().items() if a != developer_answers[q]]


def unexplained_changes(draft: ValidatorDraft, review: QuestionnaireResponse) -> list[str]:
    """Factor names where the validator changed an answer but left the LLM's comment as it was.

    A settled cant_tell is not a change, because the LLM gave no answer to overturn.
    """
    unexplained = []
    for factor in draft.factors:
        final = review.factors[factor.factor_id]
        changed = any(
            a.answer != "cant_tell" and a.answer != final.answers[a.question_id]
            for a in factor.answers
        )
        if changed and final.comment == factor.comment:
            unexplained.append(_FACTOR_NAMES[factor.factor_id])
    return unexplained
