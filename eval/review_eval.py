"""Score the document review against the TEST_SET pairs of test MDDs (one clean, one with 10 planted problems).

    python3 eval/review_eval.py run run1       ask Gemini to review each of the 10 documents
    python3 eval/review_eval.py run run2 run1  the same, each document on the model it had in run1
    python3 eval/review_eval.py score run1     compare the replies with the answer keys, write the report
    python3 eval/review_eval.py check          no API calls; proves the scoring works (writes to _check)

Each reply is saved as it arrives, so a run stopped by the daily quota picks up where it stopped.
"""

import json
import sys
import time
from pathlib import Path

from pydantic import ValidationError

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import llm  # noqa: E402
from mdd.checks import SYSTEM_PROMPT, build_check_messages, parse_review, rule_problems  # noqa: E402
from mdd.reader import read_mdd  # noqa: E402

MDDS = ROOT / "test mdds"
RULE_KINDS = ("blank", "evidence_missing")  # caught by rules, so not the LLM's job
LLM_KINDS = ("inconsistent", "vague", "unsupported", "missing")
BUSY_RETRIES, BUSY_WAIT = 6, 600  # wait up to an hour for overloaded models before giving up


# Five varied models: a WoE scorecard, an XGBoost watchlist, a two-stage loss model, an autoencoder, a graph network.
TEST_SET = ("skorecard", "Loan-Defaulter-Prediction-Machine-Learning", "Loan_Default_Prediction",
            "Credit-Card-Fraud-Detection-using-Autoencoders-in-Keras", "gnn-credit-fraud-networks")


def keys() -> list[tuple[str, dict]]:
    return [(stem, json.loads((MDDS / f"{stem}-answers.json").read_text())) for stem in TEST_SET]


def review(path: Path) -> dict:
    """The app's review step, exactly as the Review stage runs it."""
    fields = read_mdd(path)
    document = {f.id: f.text for f in fields}
    replies = []

    def parse(raw):
        replies.append(raw)  # one entry per Gemini reply, so retries are counted
        return parse_review(raw, document)

    started = time.time()
    record = {"rules": rule_problems(fields)}
    try:
        result = llm.ask_until_valid(build_check_messages(fields), parse)
        record["review"] = result.model_dump()
    except ValidationError as error:
        record["failed"] = llm.problems_in(error)
    record |= {"model": llm.last_model, "tries": len(replies), "seconds": round(time.time() - started), "raw": replies}
    return record


def patient(call, label: str):
    """Make one Gemini call, waiting out overloads. None means stop: the quota is used up, or Gemini stayed busy."""
    for attempt in range(BUSY_RETRIES + 1):
        try:
            return call()
        except RuntimeError as error:  # every model refused
            # Overloaded (503) or slow models usually recover; a quota refusal (429) lasts until the reset.
            busy = "(503)" in str(error) or "timed out" in str(error)
            if not busy or attempt == BUSY_RETRIES:
                print(f"STOPPED at {label}: {error}", flush=True)
                return None
            print(f"Gemini busy at {label}, retrying in {BUSY_WAIT // 60} minutes: {error}", flush=True)
            time.sleep(BUSY_WAIT)


def run(name: str, like: str = ""):
    """`like` names an earlier run: each document goes first to the model that reviewed it there,
    so a comparison between the two runs changes the prompt, not the model."""
    out = ROOT / "eval" / "results" / name
    out.mkdir(parents=True, exist_ok=True)
    prompt = out / "prompt.txt"
    if not prompt.exists():
        prompt.write_text(SYSTEM_PROMPT)
    elif prompt.read_text() != SYSTEM_PROMPT:
        sys.exit(f"The review prompt changed since {name} started. Start a new run name.")
    default_model = llm.model
    for stem, _ in keys():
        pair_model = None
        for version in ("clean", "flawed"):
            target = out / f"{stem}-{version}.json"
            if target.exists():
                pair_model = json.loads(target.read_text())["model"]
                continue
            earlier = ROOT / "eval" / "results" / like / target.name
            # Otherwise ask the model that reviewed the clean twin first, so a pair isn't split across models.
            first = json.loads(earlier.read_text())["model"] if like and earlier.exists() else pair_model
            llm.model = (lambda m=first: m) if first else default_model
            record = patient(lambda: review(MDDS / f"{stem}-{version}.docx"), f"{stem}-{version}")
            if record is None:
                return
            target.write_text(json.dumps(record, indent=1, ensure_ascii=False))
            pair_model = record["model"]
            flags = len(record.get("review", {}).get("flags", []))
            status = "FAILED checks" if "failed" in record else f"{flags} flags"
            print(f"{stem}-{version}: {status}, {record['model']}, {record['tries']} tries, {record['seconds']}s", flush=True)
    print("DONE", flush=True)


# Scoring


def matches(flag: dict, planted: dict) -> bool:
    """A flag finds a planted problem if it is on that field, or, for an inconsistency, on the other field."""
    return flag["field_id"] == planted["field_id"] or (planted["kind"] == "inconsistent" and flag["field_id"] == planted["other_field"])


def assign(flags: list[dict], planted: list[dict]) -> dict[str, dict]:
    """Pair problems with flags, one flag per problem at most: flags on a problem's own field first,
    then inconsistencies by their other field. Stops one flag on a shared field counting twice."""
    claimed, hits = set(), {}
    for own_field in (True, False):
        for p in planted:
            if p["id"] in hits:
                continue
            for i, flag in enumerate(flags):
                on = flag["field_id"] == p["field_id"] if own_field else (p["kind"] == "inconsistent" and flag["field_id"] == p["other_field"])
                if i not in claimed and on:
                    claimed.add(i)
                    hits[p["id"]] = flag
                    break
    return hits


def score(name: str):
    results = ROOT / "eval" / "results" / name
    rows, misses, found, extras, clean_flags, decoy_hits, failures = [], [], [], [], [], [], []
    by_kind = {kind: [0, 0] for kind in LLM_KINDS}
    totals = {"rules_caught": 0, "rules_planted": 0, "rules_on_clean": 0, "kind_agrees": 0, "flawed_flags": 0, "decoys": 0, "tries": 0, "docs": 0}
    models = {}

    for stem, key in keys():
        replies = {}
        for version in ("clean", "flawed"):
            path = results / f"{stem}-{version}.json"
            if path.exists():
                replies[version] = json.loads(path.read_text())
        if len(replies) < 2:
            continue
        for version, record in replies.items():
            totals["docs"] += 1
            totals["tries"] += record["tries"]
            models[record["model"]] = models.get(record["model"], 0) + 1
            if "failed" in record:
                failures.append((stem, version, record["failed"]))
        clean, flawed = (replies[v].get("review", {}).get("flags", []) for v in ("clean", "flawed"))

        totals["rules_on_clean"] += len(replies["clean"]["rules"])
        for planted in (p for p in key["planted"] if p["kind"] in RULE_KINDS):
            totals["rules_planted"] += 1
            totals["rules_caught"] += any(planted["field_id"] in problem for problem in replies["flawed"]["rules"])

        llm_planted = [p for p in key["planted"] if p["kind"] in LLM_KINDS]
        caught = 0
        assigned = assign(flawed, llm_planted)
        for planted in llm_planted:
            flag = assigned.get(planted["id"])
            by_kind[planted["kind"]][1] += 1
            if flag:
                caught += 1
                by_kind[planted["kind"]][0] += 1
                totals["kind_agrees"] += flag["kind"] == planted["kind"]
                found.append((stem, planted, flag))
            else:
                misses.append((stem, planted))

        # Flags on the flawed MDD that touch no planted field, the rule-caught ones included.
        unmatched = [f for f in flawed if not any(matches(f, p) for p in key["planted"])]
        extras += [(stem, f) for f in unmatched]
        totals["flawed_flags"] += len(flawed)
        clean_flags += [(stem, f, any(g["field_id"] == f["field_id"] for g in flawed)) for f in clean]

        hit_decoys = 0
        totals["decoys"] += 2 * len(key["decoys"])
        for version, flags in (("clean", clean), ("flawed", unmatched)):
            used = set()  # two decoys can share a field; one flag there counts once
            for decoy in key["decoys"]:
                hit = next((i for i, f in enumerate(flags) if i not in used and f["field_id"] == decoy["field_id"]), None)
                if hit is not None:
                    used.add(hit)
                    hit_decoys += 1
                    decoy_hits.append((stem, version, decoy, flags[hit]))
        rows.append((stem, replies["clean"]["model"], replies["flawed"]["model"], caught, len(llm_planted), len(unmatched), len(clean), hit_decoys))

    if not rows:
        sys.exit(f"No finished pairs in {results}.")
    write_report(name, rows, misses, found, extras, clean_flags, decoy_hits, failures, by_kind, totals, models)


def short(text: str, limit: int = 160) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def cell(text: str) -> str:
    return short(text).replace("|", "/")


def by_model(rows) -> list[str]:
    groups = {}
    for _, mc, mf, c, p, e, cf, d in rows:
        groups.setdefault(mc if mc == mf else "split across models", []).append((c, p, e, cf, d))
    lines = []
    for model, g in sorted(groups.items()):
        c, p, e, cf, d = (sum(col) for col in zip(*g))
        lines.append(f"| {model} | {len(g)} | {c}/{p} ({c / p:.0%}) | {e} | {cf / len(g):.1f} | {d} |")
    return lines


def write_report(name, rows, misses, found, extras, clean_flags, decoy_hits, failures, by_kind, totals, models):
    pairs = len(rows)
    planted = sum(r[4] for r in rows)
    caught = sum(r[3] for r in rows)
    matched_flags = totals["flawed_flags"] - len(extras)
    pct = lambda a, b: f"{a}/{b} ({a / b:.0%})" if b else "0/0"  # noqa: E731
    lines = [
        f"# Document review evaluation: {name}",
        "",
        f"{pairs} pairs ({totals['docs']} documents). Models: " + ", ".join(f"{m} ×{n}" for m, n in sorted(models.items())) + ".",
        "",
        "A planted problem counts as found when Gemini flags its field, or for an inconsistency, either of the two fields.",
        "",
        "## Headline",
        "",
        "| Measure | Result |",
        "|---|---|",
        f"| Rules: blank Required fields and missing evidence IDs caught | {pct(totals['rules_caught'], totals['rules_planted'])} |",
        f"| Rules: problems raised on clean MDDs | {totals['rules_on_clean']} |",
        f"| LLM: planted problems found | {pct(caught, planted)} |",
        *(f"| LLM: {kind} found | {pct(*by_kind[kind])} |" for kind in LLM_KINDS),
        f"| LLM: found problems given the same kind as the answer key | {pct(totals['kind_agrees'], caught)} |",
        f"| LLM: flags on flawed MDDs that match a planted problem (precision) | {pct(matched_flags, totals['flawed_flags'])} |",
        f"| LLM: flags on clean MDDs | {len(clean_flags)} ({len(clean_flags) / pairs:.1f} per document) |",
        f"| LLM: decoys flagged (clean and flawed copies) | {pct(len(decoy_hits), totals['decoys'])} |",
        f"| LLM: replies that failed the checks after 3 tries | {len(failures)} of {totals['docs']} |",
        f"| LLM: calls made (retries included) | {totals['tries']} |",
        "",
        "## By model",
        "",
        "Pairs whose clean and flawed copies were answered by different models are counted on their own.",
        "",
        "| Model | Pairs | Found | Extra flags on flawed | Flags per clean MDD | Decoys flagged |",
        "|---|---|---|---|---|---|",
        *by_model(rows),
        "",
        "## By project",
        "",
        "| Project | Model (clean / flawed) | Found | Extra flags on flawed | Flags on clean | Decoys flagged |",
        "|---|---|---|---|---|---|",
        *(f"| {s} | {mc}{'' if mc == mf else ' / ' + mf} | {c}/{p} | {e} | {cf} | {d} |" for s, mc, mf, c, p, e, cf, d in rows),
        "",
        "## Missed planted problems",
        "",
        "| Project | ID | Field | Kind | What was planted |",
        "|---|---|---|---|---|",
        *(f"| {s} | {p['id']} | {p['field_id']}{' vs ' + p['other_field'] if p['other_field'] else ''} | {p['kind']} | {cell(p['problem'])} |" for s, p in misses),
        "",
        "## Flags on clean MDDs",
        "",
        "Judge each one: a false alarm, or a real gap in the clean document. \"Also on flawed\" means the same field was flagged on the flawed copy too.",
        "",
        "| Project | Field | Kind | Also on flawed | Gemini's problem |",
        "|---|---|---|---|---|",
        *(f"| {s} | {f['field_id']} | {f['kind']} | {'yes' if both else 'no'} | {cell(f['problem'])} |" for s, f, both in clean_flags),
        "",
        "## Extra flags on flawed MDDs",
        "",
        "| Project | Field | Kind | Gemini's problem |",
        "|---|---|---|---|",
        *(f"| {s} | {f['field_id']} | {f['kind']} | {cell(f['problem'])} |" for s, f in extras),
        "",
        "## Decoys flagged",
        "",
        "| Project | Copy | Field | Why the answer key says it is fine | Gemini's problem |",
        "|---|---|---|---|---|",
        *(f"| {s} | {v} | {d['field_id']} | {cell(d['why_it_is_fine'])} | {cell(f['problem'])} |" for s, v, d, f in decoy_hits),
        "",
        "## Failed replies",
        "",
        *([f"- {s} ({v}): {'; '.join(p)}" for s, v, p in failures] or ["None."]),
        "",
        "## Found: check the matching is fair",
        "",
        "| Project | ID | Kind (key / Gemini) | Planted problem | Gemini's problem |",
        "|---|---|---|---|---|",
        *(f"| {s} | {p['id']} | {p['kind']} / {f['kind']} | {cell(p['problem'], )} | {cell(f['problem'])} |" for s, p, f in found),
        "",
    ]
    report = ROOT / "eval" / f"report-{name}.md"
    report.write_text("\n".join(lines))
    print(f"Wrote {report.relative_to(ROOT)}: found {caught}/{planted}, {len(clean_flags)} flags on clean, {len(decoy_hits)} decoys flagged.")


def check(name: str = "_check"):
    """No API calls: a perfect fake reviewer (flags exactly the planted fields) must score 100% with no extras."""
    # One flag on a field two inconsistencies share finds one of them, not both.
    shared = [{"id": "A", "field_id": "4.4", "kind": "inconsistent", "other_field": "B.2"},
              {"id": "B", "field_id": "B.4", "kind": "inconsistent", "other_field": "4.4"}]
    assert list(assign([{"field_id": "4.4"}], shared)) == ["A"]
    out = ROOT / "eval" / "results" / name
    if (out / "prompt.txt").exists():
        sys.exit(f"{name} holds a real run; the check only writes to a scratch folder.")
    out.mkdir(parents=True, exist_ok=True)
    for stem, key in keys():
        flawed = [{"field_id": p["field_id"], "kind": p["kind"], "problem": p["problem"]} for p in key["planted"] if p["kind"] in LLM_KINDS]
        for version, flags in (("clean", []), ("flawed", flawed)):
            rules = rule_problems(read_mdd(MDDS / f"{stem}-{version}.docx"))
            record = {"rules": rules, "review": {"flags": flags}, "model": "fake", "tries": 1}
            (out / f"{stem}-{version}.json").write_text(json.dumps(record))
    score(name)
    report = (ROOT / "eval" / f"report-{name}.md").read_text()
    n = len(TEST_SET)  # each flawed MDD plants 2 rule problems and 8 LLM problems
    for expected in (f"caught | {2 * n}/{2 * n} (100%)", f"found | {8 * n}/{8 * n} (100%)", f"(precision) | {8 * n}/{8 * n}", "flags on clean MDDs | 0", "decoys flagged (clean and flawed copies) | 0/"):
        assert expected in report, expected
    print("check passed")


if __name__ == "__main__":
    {"run": run, "score": score, "check": check}[sys.argv[1]](*sys.argv[2:])
