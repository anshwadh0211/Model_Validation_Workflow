"""Where the LLM's replies come from: saved for the sample, an API call, or pasted by hand."""

import json
import os
import ssl
import tomllib
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

import certifi
from pydantic import ValidationError

from tiering.prompts import build_repair_message

SAMPLE_MDD = Path(__file__).parent / "samples" / "personal_loan_mdd.docx"
_SAVED = json.loads((SAMPLE_MDD.parent / "saved_replies.json").read_text())

LOG_FILE = Path(__file__).parent / "logs" / "audit.jsonl"

SECRETS = Path(__file__).parent / ".streamlit" / "secrets.toml"
LLM_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
# python.org builds on macOS ship without root certificates; certifi (a Streamlit dependency) has them.
# Tried in order after GEMINI_MODEL. Each has its own free daily quota (20 requests per model).
FALLBACKS = (
    "gemini-flash-latest",
    "gemini-3.7-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-3-flash-preview",
    "gemini-flash-lite-latest",
)
last_model = None  # the model that answered the most recent call, for the audit log
TLS = ssl.create_default_context(cafile=certifi.where())


def log(**event):
    """Add one line to the audit log, which survives a page refresh (policy clause 11.5)."""
    LOG_FILE.parent.mkdir(exist_ok=True)
    line = {"time": datetime.now().isoformat(timespec="seconds"), **event}
    with LOG_FILE.open("a") as file:
        file.write(json.dumps(line, default=str, ensure_ascii=False) + "\n")


def has_saved_reply(step: str) -> bool:
    return step in _SAVED


def saved_reply(step: str) -> str:
    return json.dumps(_SAVED[step])


def as_text(messages: list[dict[str, str]]) -> str:
    """The whole request as one block of text, ready to paste into any LLM chat."""
    return "\n\n".join(message["content"] for message in messages)


def json_only(reply: str) -> str:
    """Chat LLMs often wrap JSON in words or code fences, so keep only the JSON object."""
    return reply[reply.find("{") : reply.rfind("}") + 1]


def problems_in(error: ValidationError) -> list[str]:
    return [problem["msg"] for problem in error.errors()]


def _setting(name: str, default: str = "") -> str:
    """An environment variable, else a line in .streamlit/secrets.toml, which git ignores."""
    if os.environ.get(name):
        return os.environ[name]
    if SECRETS.exists():
        return str(tomllib.loads(SECRETS.read_text()).get(name, default))
    return default


def model() -> str:
    return _setting("GEMINI_MODEL", "gemini-flash-latest")


def api_ready() -> bool:
    return bool(_setting("GEMINI_API_KEY"))


def _call(name: str, messages: list[dict[str, str]]) -> str:
    """One request to one Gemini model through its OpenAI-compatible API, with the standard library only."""
    body = {
        "model": name,
        "messages": messages,
        "temperature": 0,  # the least variation on offer; checks still catch the rest
        "response_format": {"type": "json_object"},  # JSON mode: the reply is one JSON object
        "reasoning_effort": "medium",  # caps hidden thinking, which counts against max_tokens
        "max_tokens": 32000,
    }
    request = urllib.request.Request(
        LLM_URL,
        data=json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {_setting('GEMINI_API_KEY')}",
            "Content-Type": "application/json",
            "User-Agent": "model-validation-workflow",
        },
    )
    with urllib.request.urlopen(request, timeout=300, context=TLS) as response:
        reply = json.load(response)
    choice = reply["choices"][0]
    if choice["finish_reason"] != "stop":
        raise CutOff(choice["finish_reason"])
    return choice["message"]["content"]


class CutOff(Exception):
    """The reply ended before it was finished, usually because the model thought for too long."""


def ask_llm(messages: list[dict[str, str]]) -> str:
    """Ask the chosen model, and move down the fallback list when one is busy (503), out of quota (429)
    or cut off before finishing.

    Free-tier quotas are per model, so the next model usually answers. `last_model` records which did.
    """
    global last_model
    # ponytail: one provider. Only this function and _call change if the provider does.
    names = [model(), *(name for name in FALLBACKS if name != model())]
    refused = []
    for name in names:
        try:
            reply = _call(name, messages)
        except urllib.error.HTTPError as error:
            if error.code in (429, 503):
                refused.append(f"{name} ({error.code})")
                continue
            raise RuntimeError(f"Gemini returned {error.code}: {error.read().decode(errors='replace')[:300]}") from error
        except urllib.error.URLError as error:
            if isinstance(error.reason, TimeoutError):  # urllib sometimes wraps the timeout
                refused.append(f"{name} (timed out)")
                continue
            raise RuntimeError(f"Could not reach Gemini: {error.reason}") from error
        except CutOff as error:
            refused.append(f"{name} (cut off: {error})")
            continue
        except TimeoutError:  # a reply slower than the timeout; another model may be quicker
            refused.append(f"{name} (timed out)")
            continue
        last_model = name
        return reply
    raise RuntimeError(
        "No Gemini model could answer: " + ", ".join(refused)
        + ". Free quotas reset daily; try later, or use the copy-and-paste route."
    )


def ask_until_valid(messages: list[dict[str, str]], parse, tries: int = 3):
    """Ask the LLM, and send back any failed checks. The last failure reaches the caller."""
    for attempt in range(tries):
        reply = ask_llm(messages)
        try:
            return parse(json_only(reply))
        except ValidationError as error:
            if attempt == tries - 1:
                raise
            repair = build_repair_message(problems_in(error))
            messages = [*messages, {"role": "assistant", "content": reply}, repair]
