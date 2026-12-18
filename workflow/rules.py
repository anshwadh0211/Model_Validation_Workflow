"""Workflow rules: stage order, pass or fail, draft findings, status, deadlines and monitoring flags.

Clause 11.4 keeps all of these away from the LLM, so they are plain Python and give the same answer every time.
"""

import calendar
import math
import operator
import re
from dataclasses import dataclass
from datetime import date, timedelta

from testing.design import PassCheck, TestCard
from workflow.records import Finding, Severity, TestResult, Validation

# The stages, in order, with the role that acts in each.
STAGES = [
    ("submission", "Submission", "developer"),
    ("review", "Document review", "validator"),
    ("tier", "Risk tier", "validator"),
    ("scope", "Scope and data", "validator"),
    ("design", "Test design", "validator"),
    ("results", "Test results", "validator"),
    ("findings", "Findings", "validator"),
    ("status", "Status and report", "validator"),
    ("approval", "Approval", "approver"),
    ("monitoring", "Monitoring", "developer"),
]
STAGE_NAMES = {key: name for key, name, _ in STAGES}
STAGE_OWNERS = {key: owner for key, _, owner in STAGES}


def stage_done(v: Validation) -> dict[str, bool]:
    return {
        "submission": v.developer is not None and bool(v.versions) and not v.awaiting_resubmission,
        "review": v.review_accepted,
        "tier": v.tier_review is not None,
        "scope": v.plan is not None,
        "design": v.empty_reasons is not None,
        "results": v.results_done,
        "findings": v.findings_done,
        "status": v.status_given is not None,
        "approval": v.decision is not None,
        "monitoring": False,  # monitoring runs for as long as the model is in use
    }


def current_stage(v: Validation) -> str:
    done = stage_done(v)
    return next(key for key, _, _ in STAGES if not done[key])


def stage_open(v: Validation, key: str) -> bool:
    """A stage opens once every stage before it is done."""
    done = stage_done(v)
    keys = [k for k, _, _ in STAGES]
    return all(done[k] for k in keys[: keys.index(key)])


# Test results (Procedure 4): the workflow compares numbers, the validator marks written rules.

COMPARE = {
    ">=": operator.ge,
    "<=": operator.le,
    ">": operator.gt,
    "<": operator.lt,
    "=": lambda a, b: math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12),
}


@dataclass(frozen=True)
class CheckResult:
    check: PassCheck
    value: float | None

    @property
    def passed(self) -> bool | None:
        return None if self.value is None else COMPARE[self.check.op](self.value, self.check.value)

    @property
    def near_miss(self) -> bool:
        """Passed, but within 5% of the threshold, so a small change in data could flip it."""
        if not self.passed or self.check.op == "=":
            return False
        return abs(self.value - self.check.value) <= 0.05 * max(abs(self.check.value), 1e-12)


def check_results(card: TestCard, result: TestResult | None) -> list[CheckResult]:
    values = result.values if result else {}
    return [CheckResult(check, values.get(check.metric)) for check in card.checks]


def outcome(card: TestCard, result: TestResult | None) -> str:
    """Pass, Fail, Not run, or Not entered."""
    if result is None:
        return "Not entered"
    if result.not_run_reason:
        return "Not run"
    if card.pass_rule_kind == "written" or not card.checks:
        return result.marked or "Not entered"
    checks = check_results(card, result)
    if any(c.passed is None for c in checks):
        return "Not entered"
    return "Pass" if all(c.passed for c in checks) else "Fail"


def results_summary(v: Validation) -> dict:
    """The rule-based reading of the results. The LLM's written analysis will sit beside it."""
    outcomes = {card.title: outcome(card, v.results.get(card.title)) for card in v.cards}
    failed_checks, near_misses = [], []
    for card in v.cards:
        for c in check_results(card, v.results.get(card.title)):
            if c.passed is False:
                failed_checks.append((card.title, c))
            elif c.near_miss:
                near_misses.append((card.title, c))
    no_evidence = [
        title for title, o in outcomes.items() if o in ("Pass", "Fail") and not v.results[title].evidence
    ]
    return {
        "outcomes": outcomes,
        "counts": {k: list(outcomes.values()).count(k) for k in ("Pass", "Fail", "Not run", "Not entered")},
        "failed_checks": failed_checks,
        "near_misses": near_misses,
        "no_evidence": no_evidence,
    }


def results_problems(v: Validation) -> list[str]:
    """What stops the validator finishing the results stage."""
    problems = []
    for card in v.cards:
        result = v.results.get(card.title)
        if outcome(card, result) == "Not entered":
            problems.append(f"Enter a result for {card.title}, or record why it was not run.")
    for area in ("Conceptual soundness", "Implementation"):  # clause 6.3 required reviews
        if not v.conclusions.get(area, "").strip():
            problems.append(f"Write your conclusion on {area.lower()} (clause 6.3).")
    if not v.monitoring_frequency.strip():
        problems.append("Confirm or change the monitoring frequency (clause 4.9).")
    return problems


# Findings (Procedure 5): drafts from failed tests and from document flags. The validator decides.

AREA_CATEGORY = {
    "Documentation": "Documentation",
    "Conceptual soundness": "Methodology",
    "Data": "Data",
    "Implementation": "Implementation",
    "Outcomes analysis": "Methodology",
    "Ongoing monitoring": "Ongoing performance monitoring",
    "Use and governance": "Governance",
}


def model_owner(v: Validation) -> str:
    return v.document.get("1.8", "").split(",")[0].lstrip("@").strip()


# ponytail: drafts are built from records with fixed wording. Tomorrow's LLM step rewrites
# description, impact and recommendation, under the same citation checks.
def draft_findings(v: Validation) -> list[Finding]:
    drafts = []
    owner = model_owner(v)
    for card in v.cards:
        result = v.results.get(card.title)
        if outcome(card, result) != "Fail":
            continue
        failed = [c for c in check_results(card, result) if c.passed is False]
        detail = "; ".join(f"{c.check.metric} was {c.value:g}, against {c.check.op} {c.check.value:g}" for c in failed)
        description = f"The test failed its pass rule. {detail}." if detail else f"The test failed its pass rule: {card.pass_rule}"
        if result.observations:
            description += f" Validator's observations: {result.observations}"
        drafts.append(
            Finding(
                id=f"D-{len(drafts) + 1}",
                title=f"{card.title}: pass rule not met",
                category=AREA_CATEGORY[card.area],
                description=description,
                evidence=[f"Test: {card.title}", *(f"Evidence file: {name}" for name in result.evidence)],
                impact=card.risk,
                owner=owner,
                source=f"Test: {card.title}",
            )
        )
    if v.review:
        for flag, decision in zip(v.review.flags, v.flag_decisions):
            if decision == "none":
                continue
            quote = f': "{flag.quote}"' if flag.quote else ""
            drafts.append(
                Finding(
                    id=f"D-{len(drafts) + 1}",
                    title=f"Field {flag.field_id}: {flag.kind} information",
                    category=decision,
                    description=flag.problem,
                    evidence=[f"Model document field {flag.field_id}{quote}"],
                    recommendation=f"Answer in the model document: {flag.question}",
                    owner=owner,
                    source=f"Document review: field {flag.field_id}",
                )
            )
    return drafts


def finding_problems(f: Finding) -> list[str]:
    problems = []
    if f.severity_before is None:
        problems.append("Set a severity.")
    if not f.evidence:
        problems.append("Cite the evidence (clause 7.1).")
    if not f.impact.strip():
        problems.append("Explain the impact, which is the reason for the severity.")
    if not f.owner.strip():
        problems.append("Name an owner.")
    return problems


# Status (clause 8.1) and deadlines (clause 9.1).

RANK = {"High": 3, "Medium": 2, "Low": 1}
STATUS = {None: "Recommended", "Low": "Recommended", "Medium": "Recommended with conditions", "High": "Not recommended"}


def highest_open(findings: list[Finding]) -> Finding | None:
    open_findings = [f for f in findings if f.status == "Open" and f.severity]
    return max(open_findings, key=lambda f: RANK[f.severity], default=None)


def status(findings: list[Finding]) -> str:
    top = highest_open(findings)
    return STATUS[top.severity if top else None]


def add_months(start: date, months: int) -> date:
    month = start.month - 1 + months
    year, month = start.year + month // 12, month % 12 + 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


DEADLINES = {"Low": (3, 12), "Medium": (1, 6)}  # months for the plan and for closure; High resets


def deadlines(severity: Severity | None, cut_off: date) -> tuple[date, date] | None:
    if severity not in DEADLINES:
        return None
    plan, closure = DEADLINES[severity]
    return add_months(cut_off, plan), add_months(cut_off, closure)


# Tier consequences (clause 4.7).

REVALIDATION_MONTHS = {"Class A": 12, "Class B": 18, "Class C": 24, "Class D": 36}
APPROVER = {
    "Class A": "Model Risk Committee",
    "Class B": "Model Risk Committee",
    "Class C": "Head of Model Validation",
    "Class D": "Senior validator not involved in the validation",
}


def next_revalidation(tier: str, decided: date) -> date:
    return add_months(decided, REVALIDATION_MONTHS[tier])


def decision_matches(status_text: str, decision: str) -> bool:
    """Clause 8.5: going against the recommendation needs written reasons."""
    expected = {"Recommended": "Approve", "Recommended with conditions": "Approve with conditions", "Not recommended": "Reject"}
    return expected[status_text] == decision


# Monitoring (Procedure 11): triggers come from template field 8.6, and the workflow compares.

FREQUENCY_MONTHS = {"monthly": 1, "quarterly": 3, "half-yearly": 6, "semi-annually": 6, "annually": 12, "yearly": 12}
REPORTING_DAYS = 30  # a result is late this many days after its period ends (illustrative)
NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


@dataclass(frozen=True)
class MonitoringMetric:
    name: str
    frequency: str
    amber: float
    red: float

    @property
    def higher_is_better(self) -> bool:
        return self.amber > self.red

    @property
    def months(self) -> int:
        return FREQUENCY_MONTHS.get(self.frequency.lower(), 3)

    def flag(self, value: float) -> str:
        """Green, Amber or Red. Reaching a trigger counts as a breach."""
        if self.higher_is_better:
            return "Red" if value <= self.red else "Amber" if value <= self.amber else "Green"
        return "Red" if value >= self.red else "Amber" if value >= self.amber else "Green"

    def periods(self, start: date, today: date) -> list[date]:
        """Period end dates from the start of monitoring up to today."""
        ends, n = [], 1
        while (end := add_months(start, self.months * n) - timedelta(days=1)) <= today:
            ends.append(end)
            n += 1
        return ends


def _pairs(line: str) -> dict[str, str]:
    """A register row reads "Metric: X; Frequency: Monthly; ...". Values may contain "; " too."""
    parts = re.split(r"(?:^|; )([A-Z][A-Za-z ]{1,40}): ", line)
    return {parts[i].strip(): parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}


def monitoring_metrics(v: Validation) -> list[MonitoringMetric]:
    """Every row of field 8.6 that has a metric, a frequency and two numeric triggers."""
    metrics = []
    for line in v.document.get("8.6", "").splitlines():
        row = _pairs(line)
        amber, red = NUMBER.search(row.get("Amber trigger", "")), NUMBER.search(row.get("Red trigger", ""))
        if row.get("Metric") and amber and red:
            name = re.sub(r"\s*\(today [^)]*\)", "", row["Metric"])
            metrics.append(MonitoringMetric(name, row.get("Frequency", "Quarterly"), float(amber[0]), float(red[0])))
    return metrics


@dataclass(frozen=True)
class MonitoringFlag:
    metric: str
    period_end: date
    level: str  # Amber, Red or Late
    value: float | None


def monitoring_flags(v: Validation, today: date) -> list[MonitoringFlag]:
    if not v.monitoring_start:
        return []
    flags = []
    for metric in monitoring_metrics(v):
        entered = {r.period_end: r for r in v.monitoring if r.metric == metric.name}
        # A breach counts as soon as it is entered, even for a period still running.
        for end, result in entered.items():
            level = metric.flag(result.value)
            if level != "Green":
                flags.append(MonitoringFlag(metric.name, end, level, result.value))
        for end in metric.periods(v.monitoring_start, today):
            if end not in entered and today > end + timedelta(days=REPORTING_DAYS):
                flags.append(MonitoringFlag(metric.name, end, "Late", None))
    return sorted(flags, key=lambda f: (f.period_end, f.metric))


def undecided_flags(v: Validation, today: date) -> list[MonitoringFlag]:
    decided = {(d.metric, d.period_end) for d in v.breach_decisions}
    return [f for f in monitoring_flags(v, today) if f.level != "Late" and (f.metric, f.period_end) not in decided]
