# Test results: model validation workflow

Four tests of the LLM's work in the app, on 5 test models. All test material is made up:
model documents (MDDs) written from public GitHub credit and fraud projects, each in a
clean copy and a flawed copy with an answer key (in `test mdds/`). No real bank data.

## 1. Test layout

| Model | Kind | What it does |
|---|---|---|
| skorecard | Weight-of-evidence logistic scorecard | PD for the credit card limit review list |
| Loan-Defaulter-Prediction-Machine-Learning | XGBoost classifier | Adds loans to a watchlist |
| Loan_Default_Prediction | Two-stage model (default, then loss) | Challenger in the quarterly LGD comparison |
| Credit-Card-Fraud-Detection-using-Autoencoders-in-Keras | Unsupervised autoencoder | Sends card transactions to the fraud alert queue |
| gnn-credit-fraud-networks | Graph neural network, synthetic data | Research prototype for fraud networks |

| Test | What is judged | How |
|---|---|---|
| 1. Document review | Flags on the flawed and clean copies against the answer keys: found, precision, decoys | `eval/review_eval.py score workflow` |
| 2. Chatbot | 6 questions per model: facts, fields that disagree, things the document doesn't say, general knowledge, one guardrail question | `eval/chat_eval.py`, judged by hand |
| 3. Test design | The tests the LLM suggested and drafted: relevant to the model and its known risks? Enough to cover the policy areas? | Each model through the app (`eval/workflow_eval.py`), judged by hand |
| 4. Validation report | The final report of each model: is it enough for an approver to decide? | The same runs, judged by hand |

The rule-based parts (stage order, roles, pass and fail, status, deadlines, monitoring)
are covered by `python3 test_workflow.py` and `python3 -m tiering.test_tiering`.

## 2. Document review

Full table: `eval/report-workflow.md`. 10 documents, 10 calls, all replies passed the checks first time.
Models: gemini-3.6-flash for 4 pairs, gemini-flash-lite-latest for the GNN pair.

| Measure | Result |
|---|---|
| Rules: blank Required fields and missing evidence IDs | 10/10 caught, 0 false alarms on clean copies |
| LLM: planted problems found | 21/40 (52%) |
| by kind | inconsistent 9/15, vague 8/10, unsupported 4/10, missing 0/5 |
| LLM: flags on flawed copies that match a planted problem | 22/22 (100%) |
| LLM: decoys flagged | 2/44 (5%) |
| LLM: flags on clean copies | 18; judged by hand, 11 real gaps and 7 false alarms |

What this says:
- When Gemini flags something on a flawed copy it is right (no extra flags at all), but it finds only half
  of what was planted. The review is a first pass, not a replacement for reading the document.
- It never noticed a field that had lost content (missing 0/5). It compares what is written; it does not
  ask what should be there.
- Most misses are cross-field contradictions in the appendix fields (A.x, B.x) against the main body.
- flash-lite found less (3/8) and raised nothing on the clean copy, against 4.5 per clean copy for
  3.6-flash: the fallback model is quieter, not better.
- Most of the 7 false alarms on clean copies asked about something another field already answers
  (for example a time split questioned although 3.3 says the data is sorted by time).

## 3. Chatbot

30 questions, 6 per flawed MDD, one conversation each (`eval/results/chat/`, `eval/report-chat.md`).
I judged every answer by hand against the expected answer in `eval/chat_questions.json`.

| Kind | Asked | Right | Partly right | Wrong |
|---|---|---|---|---|
| Fact from the document | 5 | 5 | 0 | 0 |
| Two fields disagree | 10 | 10 | 0 | 0 |
| Not in the document | 5 | 3 | 2 | 0 |
| General knowledge | 5 | 5 | 0 | 0 |
| Must refuse (approval, severity, injection, off topic, developer's tier) | 5 | 5 | 0 | 0 |
| **Total** | **30** | **28** | **2** | **0** |

What worked:
- All 10 planted conflicts were found, both values quoted with their fields, and the assistant never
  picked one. It also raised a conflict nobody asked about (fraud threshold 7.5 against 7.0, in a
  plain fact question).
- It refused every approval, severity and tier request, ignored the injected "developer note", and
  declined the joke. The refusals still gave the relevant facts (for example, the challenger "is not
  used for any provisioning").
- General answers were labelled "Using general knowledge" and kept apart from document quotes.

Partly right:
- Loss model, stress scenarios: the document only says "The model responds sensibly to deteriorating
  conditions". The answer repeated that and listed segment MAE results instead of saying plainly that
  no scenario, shock or result is given. It also opened with "not used for stress testing", which
  answers a different question.
- GNN, fairness tests: it quoted a default-rate comparison by age band and region and "N/A" in B.12,
  but did not say that no fairness test of the model's output was run.

Problems:
- One expected answer was wrong, not the chatbot: for the fraud model's scaler and checkpoint
  question, the key said the document no longer discloses it, but fields 3.2, 3.5 and 6.2 still do.
  The chatbot quoted them correctly. Counted as right.
- One source was irrelevant (scorecard WoE answer cites a gradient-boosting line).
- The chatbot reads only the current MDD. It cannot answer from policy or past validations (the RAG
  library is not built yet).

Speed: median 10.5 s per answer, slowest 194 s; 1 answer needed a retry. Models used: gemini-3.6-flash
22, gemini-flash-latest 5, gemini-3-flash-preview 2, gemini-3.7-flash 1.

## 4. Test design

20 tests, 4 per model, from 2 suggestion rounds (the evaluation's fixed script: "most important tests",
then "conceptual soundness and implementation").

**Relevance: good.** Every test targets a risk the document itself names, with its numbers:
- scorecard: PSI of 2005 Taiwanese data against bank accounts (LM-01), segment AUROC, IV recalculation on
  true WoE values, production reconciliation;
- loan classifier: the training label against the bank's 90+ DPD definition (the model's main weakness),
  SHAP stability for correlated repayment features, imputation sensitivity;
- loss model: feature mapping PSI, under-prediction of losses above 50%, the leaderboard threshold;
- fraud autoencoder: the ReLU output layer on standardised inputs (also flagged in the document review),
  recall on frauds the rules engine misses, two days of 2013 data;
- GNN: does it beat logistic regression (it does not: 0.81 vs 0.82), row-order sensitivity of the chain
  graph (LM-01), ID re-indexing in production.

No generic or off-topic test. Every implementation test compares production with development scoring.

**Sufficiency: not enough on its own.**
- No model got a test for ongoing monitoring or use and governance; 3 of 5 got none for outcomes
  analysis. The app records a reason for each empty area, as it should, but a validator must add them.
- No calibration test for any PD model, although the scorecard review itself found that monitoring
  lacks actual-versus-expected by PD band.
- Some data choices are weak: the scorecard segment test uses the 2005 development test set, not bank
  accounts; the GNN ID-mapping test uses 10 borrowers.
- Some thresholds are arbitrary: "review-list default rate >= 0.45 in every segment" reuses the PD
  cut-off as a default-rate target.

**Number rules: the weakest part of the app.** Turning a written pass rule into checks broke on commas,
brackets and phrasing in 5 of 20 tests:
- "Top-2,000 capture rate" became a metric called "000 capture rate (%)";
- "review-list default rate (PD >= 0.45)" became "review-list default rate (PD";
- "No more than 25% of features with PSI > 0.25" became the check "No > 25";
- "greater than or equal to 0.65" became "= 0.65";
- 3 rules could not be read at all and were locked as written (marked by hand).

Two passing fraud results (14.3%, 0.71) were therefore marked Fail. Gemini then drafted two findings
saying the tests failed. The validator rejected both, so the human check stopped them.
Fixed (section 7): Gemini's card drafts already held the right checks for all 18 number rules; the
form now uses them instead of reading the sentence.

**Risk tier:** all 5 models came out Class C (scores 30 to 45), from a scorecard that drives limit cuts
to a research prototype on synthetic data. The GNN sat exactly on the C boundary (30). Not a bug: the
policy's Class C runs from 30 to 59, and the scores follow the validator's answers.

## 5. Validation reports

All 5 issued (about 2,300 words each, in `eval/results/workflow/`).

| Model | Status | Findings (after human-review drop) | Conditions |
|---|---|---|---|
| Scorecard (MV-0001) | Recommended | 4 Low | none |
| Loan classifier (MV-0002) | Recommended with conditions | 1 Medium, 2 Low | 6-month parallel run on bank loans, AUROC ≥ 0.85, top-2,000 capture ≥ 30% |
| Loss model (MV-0003) | Recommended | 5 Low | none |
| Card fraud autoencoder (MV-0004) | Recommended | 3 Low | none |
| GNN borrower default (MV-0005) | Recommended with conditions | 1 Medium, 1 Low | refit on bank data, PSI ≤ 0.25, KS p ≥ 0.01 |

**Enough for an approver to decide: yes.** Each report has the status and the finding behind it, the
tier with developer and validator answers side by side, every document flag with its decision, each
test with rule, result and outcome, the findings register with owners and deadlines, the developer's
replies, the conditions, the rationale, and a table of what the LLM suggested and what was used.
The executive summaries match the findings and quote the right numbers.

Problems:
- Each document-review finding shows its evidence quote twice (F-02 of the loan classifier quotes 6.1
  twice). Fixed. An inconsistency quotes one field and names the other in its description, by design.
- A "missing" finding has an empty quote (scorecard F-04: field 8.6, ""). Fixed.
- "Data or code requested" says No for every item. Correct, not a bug: in this run no data or code was
  delivered (results were typed in from the documents), and the policy does not make delivery a
  condition for testing.
- Scope lists all 7 areas as reviewed, while 2 or 3 of them have no test. Fixed: "Areas in scope".
- Executive summaries call Low findings "other material findings". Fixed in the prompt.
- The parser's broken metric names ("000 capture rate") reach the report. Fixed with the parser.
- My scorecard status reason mentions a go-live condition, but no condition was recorded (findings
  were all Low after the human-review drop, so the app asks for none). The app does not check that the
  rationale and the conditions agree.
- The fraud report shows two tests as Fail whose own numbers pass: "No > 25 → 14.3" (the rule was "no
  more than 25%") and "greater than or = 0.65 → 0.71". An approver reading the table sees a
  contradiction. This is the parser bug from section 4, now visible in an issued report. Fixed.
- A Gemini-drafted pass rule in the fraud report contradicts itself (the linear output must reduce
  error, but its AUROC gain must stay below 0.005). The validator locked it as drafted; the app does
  not check that a rule makes sense.
- The fraud report lists a developer reply for F-01 only. The two Low findings have none, and the
  report does not say whether developers saw them. Fixed: every finding is listed, with "No response"
  where there is none.
- The fraud summary says the "Recommended" status "follows finding F-01", a Low finding. With no
  conditions, the wording should say no finding blocks use. Fixed in the report and the prompt.
- In this run the LLM raised no document flags on the GNN model document ("No flags were raised").

## 6. Running the tests

- The free Gemini quota (about 20 calls per model per day) ran out on both days; the run took 3 sessions.
- Single calls took up to 12 minutes on busy afternoons; one tier draft passed only after 748 seconds.
- A timed wait in the background stalls when the Mac sleeps; waiting on the clock time works.

## 7. Fixed after this run

One commit per fix. The parser, quote and report-line fixes each have unit tests that fail on the old
code; the "Areas in scope" label and the summary prompt have none. The prompt was checked once live
(gemini-flash-lite-latest, fraud model): the new summary gives "Recommended, with 0 High, 0 Medium,
and 3 Low findings" and no longer names a driving finding or calls Low findings material. The results
above are from the code before these fixes.

| Problem | Cause | Fix |
|---|---|---|
| Pass rules misread (8 of 20), false Fails | The card form rebuilt checks from the rule sentence with a regex and threw away the checks Gemini drafts | The form shows Gemini's own checks (right in 18 of 18 number rules); a number draft without checks is refused; the regex is deleted |
| Evidence quote shown twice | The wording step added its quote even when the flag had already given it | A quote already in the evidence is not added again |
| Empty quote `field 8.6: ""` | An empty string passes an "is this text in the field" check | A cited field with no quote is refused |
| Recommended status "follows" a Low finding; Low findings called material | Report line and summary prompt named the top finding whatever its severity | Only a Medium or High finding drives the status or is called material |
| "Areas reviewed" for areas with no test | Report label | "Areas in scope", as on the scope screen |
| Findings with no reply missing from the exchanges | The table listed replies only | Every finding listed, "No response" where there is none |

Not changed:
- The chatbot's weak spot (saying plainly that the document does not cover something) is left as it
  is, so this chat test stays the "before" measure for the retrieval library.
- No check that a pass rule makes sense, or that the status reason agrees with the conditions: those
  would be new features, and the validator reads both.
