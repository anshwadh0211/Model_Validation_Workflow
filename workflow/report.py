"""The point-in-time validation report (clause 12.2, Appendix C), built only from stored records.

The report is a list of sections, each with paragraphs and tables, so the same content renders as
Markdown on screen and as a Word file for download.
"""

from datetime import date
from io import BytesIO

from docx import Document

from tiering.models import QUESTIONNAIRE
from workflow import rules
from workflow.records import Validation

ANSWERS = {"yes": "Yes", "no": "No", "cant_tell": "Can't tell"}


def _p(text: str) -> dict:
    return {"p": text}


def _table(header: list[str], rows: list[list[str]]) -> dict:
    return {"table": [header, *rows]}


def _section(title: str, *blocks: dict) -> dict:
    return {"title": title, "blocks": [b for b in blocks if b]}


def _ai_use(v: Validation) -> list[dict]:
    """Clause 11 asks for counts of LLM suggestions accepted, edited and rejected."""
    edited = sum(1 for log in v.card_log if log.get("draft") and _card_changed(log))
    from_llm = sum(1 for log in v.card_log if log.get("draft"))
    outcomes = [o.outcome for o in v.draft_outcomes]
    flags = len(v.review.flags) if v.review else 0
    flagged_real = sum(1 for d in v.flag_decisions if d != "none")
    rows = [
        ["Document review flags", str(flags), f"{flagged_real} kept as findings", f"{flags - flagged_real} judged not an issue"],
        ["Test suggestions", str(len(v.suggestions)), f"{from_llm} turned into test cards", f"{len(v.suggestions) - from_llm} not used"],
        ["Test card drafts", str(from_llm), f"{from_llm - edited} locked as drafted", f"{edited} edited before locking"],
        [
            "Finding drafts",
            str(len(outcomes)),
            f"{outcomes.count('accepted')} accepted, {outcomes.count('edited')} edited",
            f"{outcomes.count('rejected')} rejected",
        ],
    ]
    matched = [o.severity_matched_llm for o in v.draft_outcomes if o.severity_matched_llm is not None]
    assessments = sum(1 for f in v.findings if f.assessment)
    summary_use = "not used" if not v.summary_drafted else "used as drafted" if v.summary_drafted == v.executive_summary else "edited by the validator"
    rows += [
        ["Results explanation", str(len(v.analysis["points"])) if v.analysis else "0", "shown to the validator", "explains only; pass and fail come from rules"],
        ["Severity suggestions", str(len(matched)), f"{sum(matched)} matched the validator's severity", f"{len(matched) - sum(matched)} differed"],
        ["Response assessments", str(assessments), "shown to the validator", "the validator decided each finding"],
        ["Executive summary", "1" if v.summary_drafted else "0", summary_use, ""],
    ]
    return [
        _p("The LLM drafted; the validator decided. Every LLM statement about the model carried a quote, checked by the workflow."),
        _table(["Step", "LLM suggestions", "Used", "Changed or not used"], rows),
    ]


def _card_changed(log: dict) -> bool:
    draft, locked = log["draft"], log["locked"]
    return any(draft.get(key) != value for key, value in locked.items() if key in draft)


def build(v: Validation, today: date) -> list[dict]:
    doc = v.document
    tier = v.tier
    top = rules.highest_open(v.findings)
    status_text = rules.status(v.findings)
    plan = v.plan
    tier_name = f"{tier.tier.label} ({tier.tier.risk_level}), score {tier.score} out of 100" if tier else "Not set"

    sections = [
        _section(
            "Cover",
            _table(
                ["Item", "Value"],
                [
                    ["Model", v.name],
                    ["Validation ID", v.id],
                    ["Model document version", f"{len(v.versions)} ({doc.get('1.4', '')})"],
                    ["Validation type", plan.validation_type if plan else v.validation_type],
                    ["Tier", tier_name],
                    ["Cut-off date", str(plan.cut_off) if plan else ""],
                    ["Report date", str(today)],
                    ["Status", status_text],
                ],
            ),
        ),
        _section("Executive summary", _p(v.executive_summary)) if v.executive_summary else None,
        _section(
            "Summary",
            _p(f"Status: {status_text}." + (f" The status follows finding {top.id} ({top.severity}): {top.title}." if top and top.severity != "Low" else " No finding is open above Low.")),
            _p(f"{len(v.findings)} findings: " + ", ".join(f"{sum(1 for f in v.findings if f.severity == s)} {s}" for s in ("High", "Medium", "Low")) + "."),
            _p("Conditions: " + ("; ".join(c.text for c in v.conditions) if v.conditions else "none.")),
        ),
        _section(
            "Model overview",
            _table(
                ["Item", "From the model document"],
                [[label, doc.get(fid, "")] for fid, label in (("2.2", "Intended use"), ("2.4", "Population"), ("4.1", "Method"), ("1.8", "Owner"))],
            ),
        ),
        _section(
            "Scope",
            _p(f"Areas in scope: {', '.join(plan.areas)}." if plan else ""),
            _p(f"What changed: {plan.change_scope}" if plan and plan.change_scope else ""),
            _table(["Data or code requested", "Delivered"], [[r.item, "Yes" if r.delivered else "No"] for r in plan.data_requests]) if plan and plan.data_requests else {},
        ),
    ]

    if tier and v.developer and v.tier_review:
        rows = []
        for factor in QUESTIONNAIRE.factors:
            for q in factor.questions:
                rows.append([q.id, q.text, ANSWERS[v.developer.factors[factor.id].answers[q.id]], ANSWERS[v.tier_review.factors[factor.id].answers[q.id]]])
        comments = [[f.name, v.tier_review.factors[f.id].comment] for f in QUESTIONNAIRE.factors]
        sections.append(
            _section(
                "Tier assessment",
                _p(f"Final tier: {tier_name}. The workflow calculated it from the validator's answers (clauses 4.3 and 4.4)."),
                _table(["ID", "Question", "Developer", "Validator"], rows),
                _table(["Factor", "Validator's comment"], comments),
            )
        )

    if v.review:
        rows = [[f.field_id, f.kind, f.problem, {"none": "Not an issue"}.get(d, f"{d} finding")] for f, d in zip(v.review.flags, v.flag_decisions)]
        sections.append(
            _section(
                "Documentation review",
                _p(f"The model document went through {len(v.versions)} version(s) before it was accepted."),
                _table(["Field", "Flag", "Problem", "Decision"], rows) if rows else _p("No flags were raised."),
            )
        )

    sections.append(
        _section(
            "Required reviews",
            *(_p(f"{area}: {v.conclusions.get(area, '')}") for area in ("Conceptual soundness", "Implementation")),
            _p(f"Monitoring frequency: {v.monitoring_frequency}"),
        )
    )

    test_rows = []
    for card in v.cards:
        result = v.results.get(card.title)
        checks = "; ".join(
            f"{c.check} → {c.value:g}" if c.value is not None else str(c.check) for c in rules.check_results(card, result)
        )
        test_rows.append([card.title, card.area, checks or card.pass_rule, rules.outcome(card, result), (result.not_run_reason or result.observations) if result else ""])
    untested = [[area, reason] for area, reason in (v.empty_reasons or {}).items()]
    sections.append(
        _section(
            "Testing",
            _table(["Test", "Area", "Pass rule and result", "Outcome", "Notes"], test_rows) if test_rows else _p("No tests were run."),
            _table(["Area with no test", "Reason"], untested) if untested else {},
        )
    )

    finding_rows = []
    for f in v.findings:
        due = rules.deadlines(f.severity, plan.cut_off) if plan else None
        finding_rows.append(
            [
                f.id,
                f.title,
                f.category,
                f"{f.severity_before} → {f.severity} (HITL)" if f.hitl and f.severity != f.severity_before else str(f.severity),
                "; ".join(f.evidence),
                f.impact,
                f.owner,
                f.status,
                f"Plan {due[0]}, closure {due[1]}" if due else "Reset in the new cycle" if f.severity == "High" else "",
            ]
        )
    sections.append(
        _section(
            "Findings register",
            _table(["ID", "Title", "Category", "Severity", "Evidence", "Impact", "Owner", "Status", "Deadlines"], finding_rows)
            if finding_rows
            else _p("No findings were raised."),
        )
    )

    exchanges = []
    for f in v.findings:
        exchanges += [[f.id, r.kind, r.text, str(r.on)] for r in f.responses] or [[f.id, "No response", "", ""]]
    sections.append(
        _section(
            "Developer exchanges",
            _table(["Finding", "Response", "Text", "Date"], exchanges) if exchanges else _p("No responses were recorded."),
        )
    )
    sections.append(
        _section(
            "Conditions",
            _table(
                ["Finding", "Condition", "Accepted by developers"],
                [[c.finding_id, c.text, {True: "Yes", False: "No", None: "Not yet"}[c.accepted]] for c in v.conditions],
            )
            if v.conditions
            else _p("No conditions."),
        )
    )
    sections = [s for s in sections if s]
    sections.append(_section("Status and rationale", _p(f"Status: {status_text}."), _p(v.status_reason)))
    sections.append(_section("AI use", *_ai_use(v)))
    sections.append(_section("Sign-off", _p(f"Validator's sign-off: {today}. The approver's decision is recorded separately.")))
    return sections


def to_markdown(sections: list[dict]) -> str:
    lines = []
    for section in sections:
        lines += [f"### {section['title']}", ""]
        for block in section["blocks"]:
            if "p" in block:
                lines += [block["p"], ""]
            else:
                header, *rows = block["table"]
                clean = lambda cell: str(cell).replace("|", "/").replace("\n", " ")
                lines.append("| " + " | ".join(map(clean, header)) + " |")
                lines.append("|" + "---|" * len(header))
                lines += ["| " + " | ".join(map(clean, row)) + " |" for row in rows]
                lines.append("")
    return "\n".join(lines)


def to_docx(sections: list[dict], title: str) -> bytes:
    document = Document()
    document.add_heading(title, 0)
    for section in sections:
        document.add_heading(section["title"], 1)
        for block in section["blocks"]:
            if "p" in block:
                document.add_paragraph(block["p"])
                continue
            header, *rows = block["table"]
            table = document.add_table(rows=1, cols=len(header), style="Table Grid")
            for cell, text in zip(table.rows[0].cells, header):
                cell.text = text
                cell.paragraphs[0].runs[0].bold = True
            for row in rows:
                for cell, text in zip(table.add_row().cells, row):
                    cell.text = str(text)
    out = BytesIO()
    document.save(out)
    return out.getvalue()
