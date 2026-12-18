"""Take each TEST_SET model through the real app, every stage, with live Gemini.

    python3 eval/workflow_eval.py run          advance every model as far as it can go
    python3 eval/workflow_eval.py show STEM    what the next validator decision needs
    python3 eval/workflow_eval.py dry          the whole flow on a scratch database, with stubbed LLM replies

The flawed copy is submitted first and returned; the clean copy is version 2. Both document reviews are
saved for `review_eval.py score workflow` (test 1). The test cards and reports are tests 3 and 4.
The script stops wherever a validator must judge (flag decisions, test results, findings, conditions):
those go in eval/decisions/<stem>.json, and the next run carries on from the database.
"""

import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

from streamlit.testing.v1 import AppTest

from review_eval import BUSY_RETRIES, BUSY_WAIT, MDDS, ROOT, TEST_SET  # also puts the project on the import path

import llm
from mdd.checks import rule_problems
from tiering.models import QUESTIONNAIRE
from testing.design import REQUIRED_AREAS
from workflow import report, rules, store

OUT = ROOT / "eval" / "results" / "workflow"
DECISIONS = ROOT / "eval" / "decisions"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
QUESTION_IDS = [q.id for f in QUESTIONNAIRE.factors for q in f.questions]
# The same requests for every model, so the test designs can be compared.
ROUNDS = (
    "Suggest the most important tests for this model, given how it is used and its main risks.",
    "Suggest tests for conceptual soundness and implementation: is the method sound for this use, and does production scoring match development?",
)
EMPTY_REASON = "No test was suggested for this area in the evaluation run; a validator would design one by hand."
APPROVE = {"Recommended": "Approve", "Recommended with conditions": "Approve with conditions", "Not recommended": "Reject"}
DRY = False


class Pause(Exception):
    """A judgement the validator writes in the decisions file."""


class Stop(Exception):
    """Something to look at by hand. `everything` stops every model: the quota is gone or Gemini is down."""

    def __init__(self, message: str, everything: bool = False):
        super().__init__(message)
        self.everything = everything


calls = 0
_ask_llm = llm.ask_llm


def _counted(messages):
    global calls
    calls += 1
    return _ask_llm(messages)


llm.ask_llm = _counted  # ask_until_valid looks it up on the module, so every retry is counted


# Driving the app, as test_workflow.py does


def opened(vid: str | None, role: str, stage: str = "home") -> AppTest:
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=3600)
    app.session_state["booted"] = True
    app.session_state["role"] = role
    if vid:
        app.session_state["vid"] = vid
        app.session_state["goto"] = stage
    app.run()
    if app.exception:
        raise Stop(app.exception[0].message)
    return app


def press(app: AppTest, label: str | None = None, key: str | None = None) -> AppTest:
    button = next((b for b in app.button if (b.key == key if key else b.label == label)), None)
    if button is None:
        raise Stop(f"No button {label or key!r}. On screen: {[b.label for b in app.button]}")
    button.click()
    app.run()
    if app.exception:
        raise Stop(app.exception[0].message)
    return app


def errors(app: AppTest) -> list[str]:
    return [e.value for e in app.error]


def stage_of(vid: str) -> str:
    return rules.current_stage(store.load(vid))


def ask(stem, vid, role, stage, step, label=None, key=None, setup=None) -> tuple[AppTest, int]:
    """Press one LLM button. Waits out busy models, stops on quota, and asks again once if a reply fails its checks."""
    global calls
    failures = 0
    for _ in range(BUSY_RETRIES + 1):
        app = opened(vid, role, stage)
        if setup:
            setup(app)
        calls, started = 0, time.time()
        press(app, label, key)
        api = next((e for e in errors(app) if e.startswith("The LLM call failed")), None)
        failed = any("failed its checks" in e for e in errors(app))
        outcome = "api error" if api else "failed checks" if failed else "passed"
        with (OUT / "calls.jsonl").open("a") as log:
            log.write(json.dumps({"stem": stem, "step": step, "model": None if api else llm.last_model, "calls": calls,
                                  "seconds": round(time.time() - started), "outcome": outcome, "detail": api or ""}) + "\n")
        if api:
            if "(503)" in api or "timed out" in api:
                print(f"Gemini busy at {stem} {step}, retrying in {BUSY_WAIT // 60} minutes", flush=True)
                time.sleep(BUSY_WAIT)
                continue
            raise Stop(api, everything=True)
        if failed:
            failures += 1
            if failures == 2:
                raise Stop(f"{step}: the reply failed its checks twice: {[t.value for t in app.text][-1:]}")
            continue
        print(f"{stem}: {step} ({llm.last_model}, {calls} calls)", flush=True)
        return app, calls
    raise Stop(f"{step}: Gemini stayed busy", everything=True)


# One function per stage. Each does the next piece of work; run() calls them until a pause.


def submit(stem, vid, d):
    version = "clean" if store.load(vid).versions else "flawed"
    app = opened(vid, "developer", "submission")
    path = MDDS / f"{stem}-{version}.docx"
    app.file_uploader(key="file.submit").set_value((path.name, path.read_bytes(), DOCX)).run()
    if version == "flawed":  # after a return the questionnaire keeps its answers
        for q in QUESTION_IDS:
            app.radio(key=f"developer.{q}").set_value("yes" if q in d["developer"]["yes"] else "no")
        for factor, text in d["developer"]["comments"].items():
            app.text_area(key=f"developer.{factor}.comment").set_value(text)
        app.run()
    press(app, "Submit the document and questionnaire")
    if stage_of(vid) != "review":
        raise Stop(f"Submission refused: {errors(app)}")


def review(stem, vid, d):
    v = store.load(vid)
    version = "flawed" if len(v.versions) == 1 else "clean"
    if v.review is None:
        _, tries = ask(stem, vid, "validator", "review", f"review {version}", "Review the document")
        v = store.load(vid)
        record = {"rules": rule_problems(v.fields), "review": v.review.model_dump(), "model": llm.last_model, "tries": tries}
        (OUT / f"{stem}-{version}.json").write_text(json.dumps(record, indent=1, ensure_ascii=False))
    if version == "flawed":
        press(opened(vid, "validator", "review"), "Return it to the developer")
        return
    flags = d.get("flags")
    if flags is None or len(flags) != len(v.review.flags):
        raise Pause(f"a decision on each of the {len(v.review.flags)} flags")
    app = opened(vid, "validator", "review")
    for n, decision in enumerate(flags):
        app.radio(key=f"flag.{n}").set_value(decision)
    app.checkbox(key="flag.independent").check()
    app.run()
    press(app, "Accept the document")
    if stage_of(vid) != "tier":
        raise Stop(f"Not accepted: {errors(app)}")


def tier(stem, vid, d):
    if store.load(vid).draft is None:
        ask(stem, vid, "validator", "tier", "tier draft", "Have the LLM fill in the validator's side")
    app = opened(vid, "validator", "tier")
    for radio in app.radio:
        if radio.key and radio.key.startswith("validator.") and radio.value is None:
            radio.set_value("yes")  # the LLM couldn't tell: settle on the side of more risk
    app.run()
    press(app, "Confirm the tier")
    if stage_of(vid) != "scope":
        raise Stop(f"Tier not confirmed: {errors(app)}")


def scope(stem, vid, d):
    press(opened(vid, "validator", "scope"), "Confirm the scope")


def design(stem, vid, d):
    v = store.load(vid)
    used = {entry["suggestion"] for entry in v.card_log}
    waiting = [s for s in v.suggestions if s.title not in used]
    if waiting:
        return draft_card(stem, vid, waiting[0].title)
    missing = [a for a in REQUIRED_AREAS if not any(c.area == a for c in v.cards)]
    if v.rounds < len(ROUNDS):
        wanted = ROUNDS[v.rounds]
    elif missing and v.rounds < len(ROUNDS) + len(REQUIRED_AREAS):
        wanted = f"Suggest a test for the {missing[0].lower()} of this model."
    else:
        return finish_design(vid)
    number = v.rounds + 1
    ask(stem, vid, "validator", "design", f"round {number}", "Suggest tests",
        setup=lambda app: app.text_area(key=f"round.input.{number}").set_value(wanted).run())
    if store.load(vid).rounds != number:
        raise Stop(f"Round {number} was refused as off topic: {wanted}")


def draft_card(stem, vid, title):
    before = len(store.load(vid).cards)
    app, _ = ask(stem, vid, "validator", "design", f"card: {title}", "Draft the test card",
                 setup=lambda app: press(app, key=f"btn.design.{title}"))
    if any(c.title == app.session_state["card.title"] for c in store.load(vid).cards):
        app.text_area(key="card.title").set_value(app.session_state["card.title"] + " (2)").run()
    press(app, "Lock the test card")
    if any("Couldn't read" in e for e in errors(app)):  # the pass rule has no comparison the workflow can read
        app.radio(key="card.pass_rule_kind").set_value("written").run()
        press(app, "Lock the test card")
        with (OUT / "calls.jsonl").open("a") as log:
            log.write(json.dumps({"stem": stem, "step": f"card: {title}", "note": "number rule unreadable, locked as written"}) + "\n")
    if len(store.load(vid).cards) == before:
        raise Stop(f"Card for {title} not locked: {errors(app)}")


def finish_design(vid):
    app = opened(vid, "validator", "design")
    for box in app.text_input:
        if box.key and box.key.startswith("round.reason."):
            box.set_value(EMPTY_REASON)
    app.run()
    press(app, "Finish test design")
    if stage_of(vid) != "results":
        raise Stop(f"Design not finished: {errors(app)}")


def results(stem, vid, d):
    v = store.load(vid)
    given = d.get("results", {})
    if any(c.title not in given for c in v.cards) or "conclusions" not in d:
        raise Pause("a result for each test card, and the two conclusions")
    for index, card in enumerate(v.cards):
        if card.title in v.results:
            continue
        r, key = given[card.title], f"result.0.{index}"
        app = opened(vid, "validator", "results")
        if r.get("not_run"):
            app.checkbox(key=f"{key}.not_run").check().run()
            app.text_input(key=f"{key}.reason").set_value(r["not_run"])
        else:
            for i, check in enumerate(card.checks):
                app.number_input(key=f"{key}.check.{i}").set_value(r["values"][check.metric])
            others = [m for m in card.metrics if m not in {c.metric for c in card.checks}]
            for i, metric in enumerate(others):
                if metric in r["values"]:
                    app.number_input(key=f"{key}.metric.{i}").set_value(r["values"][metric])
            if card.pass_rule_kind == "written" or not card.checks:
                app.radio(key=f"{key}.mark").set_value(r["mark"])
        app.text_area(key=f"{key}.observations").set_value(r["observations"])
        app.run()
        press(app, key=f"btn.result.{index}")
        if card.title not in store.load(vid).results:
            raise Stop(f"Result for {card.title} not saved: {errors(app)}")
    if store.load(vid).analysis is None:
        ask(stem, vid, "validator", "results", "results analysis", "Ask the LLM to explain the results")
    app = opened(vid, "validator", "results")
    for area, text in d["conclusions"].items():
        app.text_area(key=f"result.0.conclusion.{area}").set_value(text)
    app.run()
    press(app, "Finish the results")
    if stage_of(vid) != "findings":
        raise Stop(f"Results not finished: {errors(app)}")


def findings(stem, vid, d):
    v = store.load(vid)
    if v.hitl is None or not v.initial_view:
        if "hitl" not in d or "view" not in d:
            raise Pause("the HITL answer and an initial view, written before seeing any draft")
        app = opened(vid, "validator", "findings")
        app.radio(key="finding.hitl").set_value(d["hitl"]).run()
        app.text_area(key="finding.view").set_value(d["view"]).run()
        press(app, "Save my initial view")
        v = store.load(vid)
    if not v.drafts and not v.draft_outcomes and not v.findings:
        press(opened(vid, "validator", "findings"), "Draft findings from the results and document review")
        v = store.load(vid)
    if v.drafts and not v.wording_applied:
        ask(stem, vid, "validator", "findings", "finding wording", "Have the LLM improve the wording")
        v = store.load(vid)
    if v.drafts:
        if any(draft.id not in d.get("drafts", {}) for draft in v.drafts) or "responses" not in d:
            raise Pause("accept or reject each draft (with severity and impact), and the developer's responses")
        for draft in v.drafts:
            choice, app = d["drafts"][draft.id], opened(vid, "validator", "findings")
            if choice["accept"]:
                app.radio(key=f"draft.{draft.id}.severity").set_value(choice["severity"])
                if choice.get("impact"):
                    app.text_area(key=f"draft.{draft.id}.impact").set_value(choice["impact"])
                app.run()
                press(app, key=f"btn.accept.{draft.id}")
            else:
                press(app, key=f"btn.reject.{draft.id}")
        if store.load(vid).drafts:
            raise Stop(f"Drafts left undecided: {errors(app)}")
        return
    for fid, response in d.get("responses", {}).items():
        f = next(f for f in store.load(vid).findings if f.id == fid)
        if not f.responses:
            app = opened(vid, "developer", "findings")
            app.radio(key=f"finding.{fid}.kind").set_value(response["kind"])
            app.text_area(key=f"finding.{fid}.text").set_value(response["text"])
            app.run()
            press(app, key=f"btn.send.{fid}")
        if not f.assessment:
            ask(stem, vid, "validator", "findings", f"response {fid}", key=f"btn.llm.response.{fid}.1")
    press(opened(vid, "validator", "findings"), "Finish findings")
    if stage_of(vid) != "status":
        raise Stop("Findings not finished")


def status(stem, vid, d):
    v = store.load(vid)
    mediums = [f.id for f in v.findings if f.status == "Open" and f.severity == "Medium"]
    if mediums and not v.conditions:
        if any(fid not in d.get("conditions", {}) for fid in mediums):
            raise Pause(f"a condition for each open Medium finding: {', '.join(mediums)}")
        app = opened(vid, "validator", "status")
        for fid in mediums:
            app.text_area(key=f"status.condition.{fid}").set_value(d["conditions"][fid])
        app.run()
        press(app, "Save the conditions")
    for i, condition in enumerate(store.load(vid).conditions):
        if condition.accepted is None:
            press(opened(vid, "developer", "status"), key=f"btn.accept.condition.{i}")
    if not store.load(vid).summary_drafted:
        ask(stem, vid, "validator", "status", "executive summary", "Draft the executive summary")
    if "status_reason" not in d:
        raise Pause("the reason for the status")
    app = opened(vid, "validator", "status")
    app.text_area(key="status.reason").set_value(d["status_reason"]).run()
    press(app, "Give the status and issue the report")
    v = store.load(vid)
    if not v.status_given:
        raise Stop(f"Status not given: {errors(app)}")
    (OUT / f"{stem}-report.md").write_text(report.to_markdown(v.report))


def approval(stem, vid, d):
    app = opened(vid, "approver", "approval")
    app.radio(key="approval.decision").set_value(APPROVE[rules.status(store.load(vid).findings)]).run()
    press(app, "Record the decision")


STAGES = {"submission": submit, "review": review, "tier": tier, "scope": scope, "design": design,
          "results": results, "findings": findings, "status": status, "approval": approval}


def advance(stem: str, ids: dict):
    if stem not in ids:
        app = press(opened(None, "developer"), "Start a new validation")
        ids[stem] = app.session_state["vid"]
        (OUT / "ids.json").write_text(json.dumps(ids, indent=1))
    vid = ids[stem]
    try:
        while (stage := stage_of(vid)) != "monitoring":
            decisions = json.loads((DECISIONS / f"{stem}.json").read_text())
            try:
                STAGES[stage](stem, vid, decisions)
            except Pause as needed:
                if not DRY:
                    raise
                dry_decide(vid, decisions)
                (DECISIONS / f"{stem}.json").write_text(json.dumps(decisions, indent=1))
        print(f"{stem}: DONE, {vid}", flush=True)
    finally:
        (OUT / f"{stem}-record.json").write_text(store.load(vid).model_dump_json(indent=1))


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    ids = json.loads((OUT / "ids.json").read_text()) if (OUT / "ids.json").exists() else {}
    for stem in TEST_SET:
        try:
            advance(stem, ids)
        except Pause as needed:
            print(f"{stem}: PAUSED, needs {needed} (python3 eval/workflow_eval.py show {stem})", flush=True)
        except Stop as stop:
            print(f"{stem}: STOPPED: {stop}", flush=True)
            if stop.everything:
                return
    print("RUN OVER", flush=True)


def show(stem: str):
    """What the validator needs to see to write the next decision."""
    v = store.load(json.loads((OUT / "ids.json").read_text())[stem])
    stage = rules.current_stage(v)
    print(f"{v.id} at {stage}")
    if stage == "review" and v.review:
        for n, f in enumerate(v.review.flags):
            print(f"\n{n}. {f.field_id} [{f.kind}] {f.quote!r}\n   {f.problem}\n   Q: {f.question}")
    elif stage == "results":
        for c in v.cards:
            print(f"\n{c.title} [{c.area}, {c.pass_rule_kind}]\n   checks: {[str(x) for x in c.checks]}\n   metrics: {c.metrics}\n   pass rule: {c.pass_rule}")
    elif stage == "findings":
        for f in v.drafts:
            print(f"\n{f.id} {f.title} ({f.source})\n   LLM: {f.llm_category}, {f.llm_severity}: {f.llm_severity_reason}\n   {f.description}\n   impact: {f.impact}")
        for f in v.findings:
            print(f"{f.id} {f.severity} {f.title}")
    elif stage == "status":
        for f in v.findings:
            print(f"{f.id} {f.severity} {f.status} {f.title}")


# The dry run: the same flow on the sample MDD and a scratch database, with stubbed replies


def dry_decide(vid: str, d: dict):
    """Fill in whatever decision the pause asked for, the way the worked example does."""
    from ui.results import example_value

    v = store.load(vid)
    if v.review and not v.review_accepted:
        d["flags"] = ["Documentation"] + ["none"] * (len(v.review.flags) - 1)
    first = [c for c in v.cards if c.pass_rule_kind == "number" and c.checks][:1]  # fails, so findings have a draft
    d["results"] = {c.title: {"values": {x.metric: example_value(x, passes=c not in first) for x in c.checks},
                              "mark": "Pass", "observations": "Dry run."} for c in v.cards}
    d["conclusions"] = {"Conceptual soundness": "Dry run conclusion.", "Implementation": "Dry run conclusion."}
    d["hitl"], d["view"] = "Yes", "Dry run view."
    if v.drafts:
        d["drafts"] = {f.id: {"accept": i < 2, "severity": ("High", "Low")[min(i, 1)], "impact": "Dry run impact."} for i, f in enumerate(v.drafts)}
        d["responses"] = {"F-01": {"kind": "Propose a fix", "text": "Dry run fix."}}
    d["conditions"] = {f.id: "Dry run condition." for f in v.findings}
    d["status_reason"] = "Dry run reason for the status."


def dry():
    global DRY, OUT, DECISIONS, MDDS
    from mdd.checks import SYSTEM_PROMPT
    from testing.design import CARD_PROMPT, SUGGEST_PROMPT
    from workflow.llm_tasks import (ANALYSIS_PROMPT, RESPONSE_PROMPT, SUMMARY_PROMPT, WORDING_PROMPT, ExecutiveSummary,
                                    FindingWordings, ResponseAssessment, ResultsAnalysis)

    scratch = Path(tempfile.mkdtemp())
    DRY, OUT, DECISIONS, MDDS = True, scratch / "out", scratch, scratch
    OUT.mkdir()
    store.DATA, store.DB_FILE, llm.LOG_FILE = scratch, scratch / "validations.db", scratch / "audit.jsonl"
    for version in ("flawed", "clean"):
        shutil.copy(llm.SAMPLE_MDD, scratch / f"sample-{version}.docx")
    (scratch / "sample.json").write_text(json.dumps({"developer": {"yes": QUESTION_IDS[:8], "comments": {f.id: "Dry run reasons." for f in QUESTIONNAIRE.factors}}}))
    rounds = iter(["round.1", "round.2"])

    def fake(messages, parse, tries=3):
        global calls
        calls += 1
        llm.last_model = "dry"
        system, user = messages[0]["content"], messages[1]["content"]
        v = store.load(ids["sample"])
        if system == SYSTEM_PROMPT:
            return parse(llm.saved_reply("check"))
        if system == SUGGEST_PROMPT:
            return parse(llm.saved_reply(next(rounds)))
        if system == CARD_PROMPT:
            return parse(llm.saved_reply(next(k for k in llm._SAVED if k.startswith("card.") and k[5:] in user)))
        if system == ANALYSIS_PROMPT:
            return ResultsAnalysis.model_validate({"summary": "Dry run.", "points": [{"kind": "meaning", "text": "Dry run.", "tests": []}]})
        if system == WORDING_PROMPT:
            return FindingWordings.model_validate({"wordings": [{"source": f.source, "title": f.title, "description": "Dry run.", "impact": "Dry run.",
                                                                 "recommendation": "Dry run.", "category": f.category, "severity": "Medium",
                                                                 "severity_reason": "Dry run."} for f in v.drafts]})
        if system == RESPONSE_PROMPT:
            return ResponseAssessment.model_validate({"suggestion": "keep", "reasoning": "Dry run.", "response_quote": "Dry run fix.", "evidence_needed": "Dry run."})
        if system == SUMMARY_PROMPT:
            return ExecutiveSummary.model_validate({"paragraphs": [{"text": "Dry run summary.", "refs": []}]})
        return parse(llm.saved_reply("tier"))

    llm.ask_until_valid, llm.api_ready = fake, lambda: True
    ids = {}
    advance("sample", ids)
    v = store.load(ids["sample"])
    assert v.decision and len(v.versions) == 2 and v.report and (OUT / "sample-report.md").exists(), "dry run did not finish"
    assert {"flawed", "clean"} <= {p.stem.split("-")[-1] for p in OUT.glob("sample-*.json")}
    print(f"dry run passed: {len(v.cards)} cards, {len(v.findings)} findings, status {rules.status(v.findings)}, decision {v.decision.decision}")


if __name__ == "__main__":
    {"run": run, "show": show, "dry": dry}[sys.argv[1]](*sys.argv[2:])
