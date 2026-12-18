# Model Validation Workflow

A Streamlit app that runs an independent model validation from start to finish, the way a bank's
model risk team does it: a developer submits a model, a validator reviews and tests it, and an
approver decides. An LLM (Google Gemini) drafts at nine points along the way. People make every
decision, and fixed Python rules work out everything that has a right answer: scores, tiers, pass or
fail, severity drops, status and deadlines.

The process follows a written [validation policy](docs/Model%20Validation%20Policy%20and%20Procedures.pdf)
and a [model documentation template](docs/Model%20Documentation%20Template.pdf), both built on public
standards: SR 26-2 (US), PRA SS1/23 (UK), OSFI E-23 (Canada), the ECB guide to internal models,
Basel CRE36, the MAS guidelines on AI risk management, NIST AI 600-1 and the IMDA starter kit for
testing LLM applications. All models and data are made up or come from public GitHub projects.

## The ten stages

| # | Stage | Who | What happens |
|---|---|---|---|
| 1 | Submission | Developer | Uploads the model document (MDD) and answers a 20-question risk questionnaire. Rules list blank required fields at once. |
| 2 | Document review | Validator | The LLM summarises the document and flags vague, unsupported, inconsistent or missing information, quoting each field. The validator accepts the document or sends it back with questions. |
| 3 | Risk tier | Validator | The LLM answers the same 20 questions from the document alone, without seeing the developer's answers. The validator settles each one, and rules give the score out of 100 and the class (A to D). |
| 4 | Scope and data | Validator | Validation type, areas in scope, cut-off date, and a data and code request list taken from the document. |
| 5 | Test design | Validator | The LLM suggests tests and drafts test cards. The validator edits and locks each card, with its pass checks (such as `ROC-AUC >= 0.70`) fixed before any result exists. |
| 6 | Test results | Validator | The validator enters values from tests run outside the app. Rules mark each check pass or fail. The LLM can explain the results. |
| 7 | Findings | Validator, developer | Failed tests and kept document flags become draft findings. The validator sets the severity; a person reviewing every output drops it one level. Developers accept, dispute or propose a fix. |
| 8 | Status and report | Validator | Rules give the status from the highest open finding. Medium findings need conditions. The report is built from the records and locked. |
| 9 | Approval | Approver | Approve, approve with conditions, or reject, with reasons when going against the recommendation. |
| 10 | Monitoring | Developer, validator | Results against the thresholds in the document; rules flag breaches and late results. |

A chatbot is open to the validator throughout. It answers questions about the model from the
document only, quotes its sources, and refuses to approve, tier or set a severity.

## How the LLM is kept in check

- **Quotes are checked.** Every statement the LLM makes about the model must carry an exact quote
  from a named field of the document. The app checks each quote before anything reaches the screen.
- **Numbers are checked.** When the LLM explains results, words findings, assesses a response or drafts
  the summary, every number it writes must already appear in the records it cites.
- **Replies have a fixed format.** Each reply must match a Pydantic schema; a reply that fails its
  checks is sent back with the reasons, up to three tries.
- **The LLM decides nothing.** Pass or fail, severity, status and approval come from rules and
  people. The LLM's suggested severity is shown next to the validator's choice and never pre-selected.
- **Tiering is blind.** The LLM gets a copy of the document with the developer's answers removed.
- **Every LLM step is logged** with its prompt and reply, and the report counts the LLM's suggestions
  that were used, edited or rejected.

| # | LLM task | Stage |
|---|---|---|
| 1 | Review the model document | Document review |
| 2 | Answer the 20 tier questions | Risk tier |
| 3 | Suggest tests | Test design |
| 4 | Draft a test card | Test design |
| 5 | Answer the validator's questions | Any stage (chatbot) |
| 6 | Explain the test results | Test results |
| 7 | Word the draft findings | Findings |
| 8 | Assess a developer's response | Findings |
| 9 | Draft the executive summary | Status and report |

## Running it

Needs Python 3.11 or later.

```bash
pip install -r requirements.txt
```

```bash
streamlit run app.py
```

**Without an API key**, open "Try the worked example" on the home page: a made-up personal loan
model with saved LLM replies for the main steps, so all ten stages run offline. Any other LLM step
(including the chatbot, the response assessment and the executive summary) then shows its prompt to
copy into an LLM chat, and a box to paste the reply into. The pasted reply gets the same checks.

**With a Gemini key** (free from Google AI Studio), put it in `.streamlit/secrets.toml`, which git
ignores:

```toml
GEMINI_API_KEY = "your key"
```

An environment variable of the same name also works. The app tries a list of Gemini Flash models in
turn when one is busy or out of free quota.

Switch between developer, validator and approver from the sidebar to play each role.

## Tests

```bash
python3 test_workflow.py
```

```bash
python3 -m tiering.test_tiering
```

34 checks cover the rules, the document reader, the reply checks, the report and a full run of all
ten stages through Streamlit's test runner. They use a temporary database and never call the API.

## Evaluation

Five test models, each written up as a model document from a public GitHub project: a credit
scorecard, an XGBoost loan default classifier, a two-stage loss model, a fraud autoencoder and a graph
neural network. Each has a clean copy, a copy with planted problems, and an answer key
(`test mdds/`). The scripts in `eval/` make live Gemini calls; the workflow script drives the real
app through every stage, pausing wherever a validator must decide. Full results and
judgements are in [testresults.md](testresults.md).

| Test | Result |
|---|---|
| Document review | Rules caught 10 of 10 planted rule breaks. The LLM found 21 of 40 planted judgement problems, and all 22 of its flags on the flawed copies were right. |
| Chatbot | 28 of 30 answers right, 2 partly right, none wrong. It found all 10 planted conflicts between fields and refused every request to approve or set a severity. |
| Test design | All 20 suggested tests relevant to their model. Not sufficient on their own: no monitoring, governance or calibration tests. |
| Reports | All 5 issued and complete enough for an approver to decide. |

The bugs this run found are fixed and listed in section 7 of
[testresults.md](testresults.md).

## Limits

- Five test models show where the approach works and where it fails; they are not a statistical result.
- The test documents and answer keys were written with the help of an AI assistant. I judged the
  chatbot, test design and reports myself.
- The LLM finds about half of the planted document problems. Its review is a first pass, not a
  replacement for reading the document.
- The free Gemini tier allows about 20 calls per model per day, and busy hours can be slow.
- The chatbot reads only the current model document, not the policy or past validations.

## Project layout

| Path | What it holds |
|---|---|
| `app.py` | The sidebar and routing |
| `ui/` | One screen per stage, plus the home page, chatbot and shared helpers |
| `workflow/` | Validation records, rules, the report, the SQLite store and LLM tasks 6 to 9 |
| `mdd/` | Reading the Word document and the document review (task 1) |
| `tiering/` | The questionnaire, scoring and the tier draft (task 2) |
| `testing/` | The test catalogue, suggestions and test cards (tasks 3 and 4) |
| `chat.py` | The chatbot (task 5) |
| `llm.py` | Gemini calls, model fallback, saved and pasted replies, the audit log |
| `docs/` | The validation policy and the model documentation template |
| `samples/` | The worked example and its saved LLM replies |
| `test mdds/` | The five test models with answer keys |
| `eval/` | Evaluation scripts, validator decisions and results |
