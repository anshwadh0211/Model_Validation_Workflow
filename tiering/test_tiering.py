"""Run from the project root: python3 -m tiering.test_tiering"""

import json

from pydantic import ValidationError

from tiering.models import (
    QUESTIONNAIRE,
    QuestionnaireResponse,
    ValidatorDraft,
    blind_copy,
    disagreements,
    parse_draft,
    score_response,
    tier_for,
    unexplained_changes,
)
from tiering.prompts import build_messages, build_repair_message

DOCUMENT = {
    "1.6": "Credit risk: logistic   regression SCORECARD",
    "2.7": "Used for IFRS 9 provisioning.",
    "BI1": "DEVELOPER SECRET ANSWER",
}


def side(answer="no", comment="Reasons given.", yes_count=0):
    """A complete side. The first yes_count questions are Yes, the rest take `answer`."""
    position = iter(range(20))
    return QuestionnaireResponse(
        factors={
            factor.id: {
                "answers": {
                    q.id: "yes" if next(position) < yes_count else answer for q in factor.questions
                },
                "comment": comment,
            }
            for factor in QUESTIONNAIRE.factors
        }
    )


def draft(comment="Draft comment.", **overrides):
    """A complete draft as a dict. All cant_tell, except answers given as overrides."""
    blank = {"answer": "cant_tell", "citations": [], "evidence": "", "reason": "Field is missing."}
    return {
        "factors": [
            {
                "factor_id": factor.id,
                "comment": comment,
                "answers": [
                    {"question_id": q.id, **blank, **overrides.get(q.id, {})}
                    for q in factor.questions
                ],
            }
            for factor in QUESTIONNAIRE.factors
        ]
    }


def supported(answer="yes", citations=("2.7",), evidence="ifrs 9 provisioning"):
    return {
        "answer": answer,
        "citations": list(citations),
        "evidence": evidence,
        "reason": "The field names this use.",
    }


def rejected(raw: dict) -> bool:
    try:
        parse_draft(json.dumps(raw), DOCUMENT)
    except ValidationError:
        return True
    return False


def test_tier_boundaries():
    expected = {0: "D", 29: "D", 30: "C", 59: "C", 60: "B", 84: "B", 85: "A", 100: "A"}
    for score, tier in expected.items():
        assert tier_for(score).id == tier, score


def test_scoring():
    assert score_response(side("no")).score == 0
    assert score_response(side("yes")).score == 100
    assert score_response(side("yes")).tier.label == "Class A"

    result = score_response(side("no", yes_count=7))
    assert result.score == 35
    assert result.factor_scores == {
        "business_impact": 25,
        "business_dependency": 10,
        "complexity": 0,
        "ambiguity": 0,
    }
    assert result.tier.label == "Class C"


def test_a_side_must_be_complete():
    whole = side().model_dump()
    missing_question = json.loads(json.dumps(whole))
    del missing_question["factors"]["ambiguity"]["answers"]["AM5"]
    blank_comment = json.loads(json.dumps(whole))
    blank_comment["factors"]["complexity"]["comment"] = "   "
    for broken in (missing_question, blank_comment):
        try:
            QuestionnaireResponse.model_validate(broken)
        except ValidationError:
            continue
        raise AssertionError("An incomplete side was accepted.")


def test_draft_checks():
    assert not rejected(draft())
    assert not rejected(draft(BI1=supported()))
    # Quotes are matched without regard to case or spacing.
    assert not rejected(draft(CX1=supported("no", ("1.6",), "logistic regression scorecard")))

    assert rejected(draft(BI1=supported(citations=())))  # no citation
    assert rejected(draft(BI1=supported(evidence="")))  # no quote
    assert rejected(draft(BI1=supported(citations=("8.9",))))  # field isn't in the document
    assert rejected(draft(BI1=supported(evidence="used for capital")))  # invented quote
    assert rejected(draft(BI1=supported(citations=("BI1",), evidence="secret")))  # a question ID
    assert rejected(draft(BI1={"evidence": "Used for IFRS 9"}))  # cant_tell with evidence

    missing_question = draft()
    missing_question["factors"][0]["answers"].pop()
    assert rejected(missing_question)

    repeated_question = draft()
    answers = repeated_question["factors"][0]["answers"]
    answers.append(answers[0])
    assert rejected(repeated_question)


def test_draft_is_locked():
    locked = parse_draft(json.dumps(draft()), DOCUMENT)
    try:
        locked.factors[0].answers[0].answer = "yes"
    except ValidationError:
        return
    raise AssertionError("A locked draft was changed.")


def test_llm_never_sees_developer_answers():
    assert set(blind_copy(DOCUMENT)) == {"1.6", "2.7"}
    request = json.dumps(build_messages(DOCUMENT))
    assert "DEVELOPER SECRET" not in request
    assert "Used for IFRS 9 provisioning." in request
    assert "BI1" in request  # the question itself is still sent


def test_prompts():
    system, user = build_messages(DOCUMENT)
    assert (system["role"], user["role"]) == ("system", "user")
    for question in (q for f in QUESTIONNAIRE.factors for q in f.questions):
        assert question.yes_when in user["content"]
    assert "citations" in user["content"]  # the output schema is included
    assert "BI1: evidence" in build_repair_message(["BI1: evidence is not a quote."])["content"]


def test_review_helpers():
    locked = ValidatorDraft.model_validate(draft(BI1=supported("yes")))

    # BI1 agrees with the developer's Yes. The other 19 are cant_tell, so all are flagged.
    flagged = disagreements(side("no", yes_count=1), locked)
    assert len(flagged) == 19 and "BI1" not in flagged

    # Settling a cant_tell needs no reason, but overturning the LLM's answer does.
    settled = side("no", comment="Draft comment.", yes_count=1)
    assert unexplained_changes(locked, settled) == []
    overturned = side("no", comment="Draft comment.")
    assert unexplained_changes(locked, overturned) == ["Business impact"]
    overturned.factors["business_impact"].comment = "BI1 is No, because 2.7 is out of date."
    assert unexplained_changes(locked, overturned) == []


if __name__ == "__main__":
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
        print(f"passed: {test.__name__}")
    print(f"{len(tests)} checks passed")
