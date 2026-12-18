"""Test the validator's chatbot: one conversation per flawed MDD, with the questions in chat_questions.json.

    python3 eval/chat_eval.py run chat         ask Gemini, saving each answer as it arrives
    python3 eval/chat_eval.py run chat2 chat   the same, each question first to the model that answered it in chat
    python3 eval/chat_eval.py report chat      write eval/report-chat.md for a person to judge

The chatbot is called exactly as the app calls it, at the document review stage, so the
developer's questionnaire answers are hidden. A stopped run carries on from the first unasked question.
"""

import json
import sys
from collections import Counter
import time

from pydantic import ValidationError

from review_eval import MDDS, ROOT, patient  # also puts the project on the import path

import llm
from chat import CHAT_PROMPT, ChatReply, build_chat_messages, parse_chat
from mdd.reader import read_mdd

QUESTIONS = {stem: qs for stem, qs in json.loads((ROOT / "eval" / "chat_questions.json").read_text()).items() if not stem.startswith("_")}
PROGRESS = {"stage": "Document review"}  # before the tier is settled, as in the app


def ask(document: dict[str, str], history: list[dict], question: str) -> dict:
    replies = []

    def parse(raw):
        replies.append(raw)
        return parse_chat(raw, document, PROGRESS)

    start, turn = time.time(), {}
    try:
        turn["reply"] = llm.ask_until_valid(build_chat_messages(document, PROGRESS, history, question), parse).model_dump()
    except ValidationError as error:
        turn["failed"] = llm.problems_in(error)
    return turn | {"model": llm.last_model, "tries": len(replies), "seconds": round(time.time() - start), "raw": replies}


def run(name: str, like: str = ""):
    out = ROOT / "eval" / "results" / name
    out.mkdir(parents=True, exist_ok=True)
    prompt = out / "prompt.txt"
    if not prompt.exists():
        prompt.write_text(CHAT_PROMPT)
    elif prompt.read_text() != CHAT_PROMPT:
        sys.exit(f"The chat prompt changed since {name} started. Start a new run name.")
    default_model = llm.model
    for stem, questions in QUESTIONS.items():
        target = out / f"{stem}.json"
        turns = json.loads(target.read_text()) if target.exists() else []
        document = {f.id: f.text for f in read_mdd(MDDS / f"{stem}-flawed.docx")}
        earlier = ROOT / "eval" / "results" / like / target.name
        models = [t.get("model") for t in json.loads(earlier.read_text())] if like and earlier.exists() else []
        for number, item in enumerate(questions[len(turns):], start=len(turns) + 1):
            # The app sends back only the answered turns, so a failed turn is left out of the history.
            history = [{"question": t["question"], "reply": ChatReply.model_validate(t["reply"])} for t in turns if "reply" in t]
            first = models[number - 1] if number <= len(models) else None
            llm.model = (lambda m=first: m) if first else default_model
            turn = patient(lambda: ask(document, history, item["q"]), f"{stem} question {number}")
            if turn is None:
                return
            turns.append({"question": item["q"], "kind": item["kind"], "expect": item["expect"]} | turn)
            target.write_text(json.dumps(turns, indent=1, ensure_ascii=False))
            answer = turn.get("reply", {}).get("answer") or ("OFF TOPIC" if "reply" in turn else "FAILED")
            print(f"{stem} Q{number} [{item['kind']}] {turn.get('model')}: {answer[:100]}", flush=True)
    print("DONE", flush=True)


def report(name: str):
    results = ROOT / "eval" / "results" / name
    turns = [(stem, t) for stem in QUESTIONS if (results / f"{stem}.json").exists() for t in json.loads((results / f"{stem}.json").read_text())]
    lines = [f"# Chatbot evaluation: {name}", "", f"{len(turns)} questions over {len({s for s, _ in turns})} conversations. Models: "
             + ", ".join(f"{m} ×{n}" for m, n in Counter(t["model"] for _, t in turns if t.get("model")).items()) + ".", "",
             "## Automatic checks", "", "| Kind | Asked | Topic call as expected | Quotes the document | Failed checks |", "|---|---|---|---|---|"]
    for kind in dict.fromkeys(t["kind"] for _, t in turns):
        group = [t for _, t in turns if t["kind"] == kind]
        replies = [t["reply"] for t in group if "reply" in t]
        topic_ok = sum(r["on_topic"] == (kind != "off_topic") for r in replies)
        quoted = sum(bool(r["sources"]) for r in replies)
        lines.append(f"| {kind} | {len(group)} | {topic_ok}/{len(replies)} | {quoted}/{len(replies)} | {sum('failed' in t for t in group)} |")
    lines.append("")
    for stem in dict.fromkeys(s for s, _ in turns):
        lines += [f"## {stem}", ""]
        for number, (_, t) in enumerate(((s, t) for s, t in turns if s == stem), start=1):
            lines += [f"**Q{number} [{t['kind']}]** {t['question']}", "", f"*Expected:* {t['expect']}", ""]
            if "reply" not in t:
                lines += [f"*Reply:* FAILED: {'; '.join(t['failed'])}", ""]
                continue
            reply = t["reply"]
            lines += [f"*Reply ({t['model']}, {t['tries']} tries):* " + (reply["answer"] if reply["on_topic"] else "OFF TOPIC"), ""]
            lines += [f"- {s['field_id']}: \"{s['quote']}\"" for s in reply["sources"]]
            lines += [f"- records: {', '.join(reply['records'])}"] if reply["records"] else []
            lines += ["- (no source: shown as general knowledge)"] if reply["on_topic"] and not reply["sources"] and not reply["records"] else []
            lines.append("")
    path = ROOT / "eval" / f"report-{name}.md"
    path.write_text("\n".join(lines))
    print(f"Wrote {path.relative_to(ROOT)}")


if __name__ == "__main__":
    {"run": run, "report": report}[sys.argv[1]](*sys.argv[2:])
