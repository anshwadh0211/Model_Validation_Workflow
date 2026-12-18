### Cover

| Item | Value |
|---|---|
| Model | Loan Watchlist Default Model (XGBoost classifier from the Loan-Defaulter-Prediction-Machine-Learning project) |
| Validation ID | MV-0002 |
| Model document version | 2 (Document version 1.0, 2026-11-26) |
| Validation type | New model |
| Tier | Class C (Medium), score 35 out of 100 |
| Cut-off date | 2027-03-31 |
| Report date | 2026-12-08 |
| Status | Recommended with conditions |

### Executive summary

The Loan Watchlist Default Model is an XGBoost classifier used for the monthly addition of the 2,000 highest-probability performing loans to the credit watchlist, and is categorized as a Class C (Medium) model with a score of 35 out of 100.

The validation status is Recommended with conditions, driven by finding F-01 where model default predictions show sub-threshold performance on bank default definitions. The outcome definition and population alignment test yielded an AUROC of 0.83 and a top-2,000 capture of 27%, which are below the required thresholds of 0.85 and 30%.

Other material findings comprise F-02 for contradictory documentation regarding the challenge default definition and F-03 for inconsistent documentation of missing value imputation rules in the data pipeline. The condition mandates running the model in parallel for 6 months on bank loans and showing an AUROC of at least 0.85 and top-2,000 capture of at least 30% on the bank default definition before the watchlist is used without the current manual list.

### Summary

Status: Recommended with conditions. The status follows finding F-01 (Medium): Model default predictions show sub-threshold performance on bank default definitions.

3 findings: 0 High, 1 Medium, 2 Low.

Conditions: Run the model in parallel for 6 months on bank loans and show AUROC of at least 0.85 and top-2,000 capture of at least 30% on the bank default definition before the watchlist is used without the current manual list.

### Model overview

| Item | From the model document |
|---|---|
| Intended use | (1) Monthly addition of the 2,000 highest-probability performing loans to the credit watchlist. (2) The watchlist is one of several qualitative inputs that credit officers consider when moving loans to IFRS 9 Stage 2; the model output is not used in the ECL calculation. |
| Population | Development: online hackathon 'Bank Fears Loanliness' training file, 532,428 loans, 125,653 defaults (23.6%) (E-06). Production: Example Bank performing unsecured personal loans with at least 3 months on book, about 140,000 loans, 1.9 billion outstanding. |
| Method | The model is a set of up to 500 shallow-to-deep decision trees built one after another, each correcting the errors of the previous ones (gradient boosting). It uses 28 loan, borrower and repayment features. Training stops when the validation AUROC has not improved for 20 rounds. The output is the probability that the loan defaults. |
| Owner | Head of Credit Portfolio Management, Example Bank; accountable for the model's use and performance |

### Scope

Areas reviewed: Documentation, Conceptual soundness, Data, Implementation, Outcomes analysis, Ongoing monitoring, Use and governance.



| Data or code requested | Delivered |
|---|---|
| Development, validation and test data, as used for the results in field 5.9 | No |
| E-01: README.md (challenge description, data link, accuracy claim) (README.md) | No |
| E-02: Challenge notebook (Bank Fears Loanliness - Hacker Earth Machine Learning Challenge 1.ipynb) | No |
| E-03: online hackathon challenge page (hackathon problem page (link in README)) | No |
| E-04: Repository home page (no licence, no issues) (repository home page) | No |
| E-05: Feature importance output of the original model (Bank Fears Loanliness - Hacker Earth Machine Learning Challenge 1.ipynb, cell 8 output) | No |
| E-06: Example Bank rebuild and evaluation report (eb-models/loan-watchlist-xgb/reports/eval_2026-11-16.html) | No |

### Tier assessment

Final tier: Class C (Medium), score 35 out of 100. The workflow calculated it from the validator's answers (clauses 4.3 and 4.4).

| ID | Question | Developer | Validator |
|---|---|---|---|
| BI1 | Is the output used for regulatory capital, provisioning, financial reporting or stress testing? | No | Yes |
| BI2 | Does the model cover more than 10% of the relevant portfolio or customer base? | Yes | Yes |
| BI3 | Does the output directly affect a customer's approval, price or limit? | No | No |
| BI4 | Could a wrong output cause a regulatory breach? | No | Yes |
| BI5 | Would an error be visible to customers or the public? | No | No |
| BD1 | Is the output the main input to the decision it supports? | Yes | No |
| BD2 | Does the decision take effect with no person reviewing it first? | No | No |
| BD3 | Do other models use this model's output? | No | No |
| BD4 | Would a key business process stop if the model were unavailable? | No | No |
| BD5 | Is the model used by more than one team or for more than one purpose? | Yes | Yes |
| CX1 | Does the model use machine learning? Logistic and linear regression do not count. | Yes | Yes |
| CX2 | Does explaining an output need a separate tool, such as SHAP or LIME, or is it not possible at all? | Yes | Yes |
| CX3 | Does the model combine several sub-models or segments? | No | No |
| CX4 | Does the model take inputs from another model? | No | No |
| CX5 | Does the model update itself in production without a manual release, or can a provider change it that way? | No | No |
| AM1 | Does expert judgement shape the model's design or output? | No | No |
| AM2 | Does any key assumption lack test evidence? | No | No |
| AM3 | Does the model use proxy, adjusted, alternative or synthetic data? | Yes | No |
| AM4 | Does the development data have known gaps for the population in scope? | Yes | Yes |
| AM5 | Is there no challenger or benchmark to compare the model against? | No | No |

| Factor | Validator's comment |
|---|---|
| Business impact | The model supports provisioning indirectly through IFRS 9 Stage 2 watchlist inputs as stated in field 2.7, but it does not directly affect customer approvals, prices, or limits according to field 2.2. Field 2.4 lacks portfolio size details to determine coverage percentage, and outputs are used internally rather than being visible to customers. |
| Business dependency | The model output is one of several qualitative inputs reviewed by credit officers as described in field 2.2, and every addition is reviewed per field 2.8. No other models consume the output (7.6), and fallback procedures exist during downtime (7.7), but multiple teams use the model as noted in field 1.10. |
| Complexity | The model is an XGBoost gradient boosted trees machine learning classifier as stated in field 1.6, and explanations rely on SHAP values per field 4.11. It does not combine sub-models or segments (4.8), take inputs from other models (7.6), or update itself automatically in production (B.15). |
| Ambiguity | Expert judgement does not alter design or outputs per field 4.10, and all key assumptions have monitoring outlined in field 6.1. No proxy, adjusted, or synthetic data is used beyond median fills (3.11), and a logistic regression benchmark was evaluated (5.6), but development data exhibits distributional gaps compared to the production population as noted in field 3.8. |

### Documentation review

The model document went through 2 version(s) before it was accepted.

| Field | Flag | Problem | Decision |
|---|---|---|---|
| 6.1 | inconsistent | Field 6.1 asserts that the challenge describes default on loans similar to the bank's, which disagrees with field 3.4. | Documentation finding |
| 3.2 | inconsistent | Field 3.2 states that 5 columns are filled with zero, which disagrees with field 3.7. | Documentation finding |
| 6.1 | unsupported | The assumption that bank repayment attributes map accurately to model variables is unsupported because testing has not yet occurred. | Not an issue |

### Required reviews

Conceptual soundness: Model performance on the bank outcome falls short of the success criteria because the training label differs from the bank default definition.

Implementation: Scoring replicates; explanations are stable.

Monitoring frequency: Monthly to the model owner and the IFRS 9 Impairment team; quarterly to the Model Risk Committee. Monthly matches the watchlist cycle.

### Testing

| Test | Area | Pass rule and result | Outcome | Notes |
|---|---|---|---|---|
| Outcome definition and population alignment test | Data | AUROC >= 0.85 → 0.83; 000 capture rate (%) >= 30 → 27 | Fail | On bank loans with the 90+ DPD or charge-off outcome, AUROC is 0.83 and top-2,000 capture is 27%, both below rule (0.85, 30%). The challenge label does not line up fully with the bank outcome (AS-01). |
| SHAP explanation stability analysis | Conceptual soundness | Percentage of cases where the top 1 driver changes <= 10 → 6; mean rank correlation >= 0.9 → 0.93 | Pass | Top driver changes for 6% of loans across reruns; mean rank correlation 0.93. |
| Missing data imputation sensitivity analysis | Conceptual soundness | 000 overlap percentage >= 95 → 96.5 | Pass | Switching the 5 zero-filled columns to median fill keeps 96.5% of the top-2,000 list. |
| Production scoring replication test | Implementation | Maximum absolute difference <= 2e-05 → 1e-06 | Pass | Production and rebuild scores agree to 1e-6. |

| Area with no test | Reason |
|---|---|
| Outcomes analysis | No test was suggested for this area in the evaluation run; a validator would design one by hand. |
| Ongoing monitoring | No test was suggested for this area in the evaluation run; a validator would design one by hand. |
| Use and governance | No test was suggested for this area in the evaluation run; a validator would design one by hand. |

### Findings register

| ID | Title | Category | Severity | Evidence | Impact | Owner | Status | Deadlines |
|---|---|---|---|---|---|---|---|---|
| F-01 | Model default predictions show sub-threshold performance on bank default definitions | Data | High → Medium (HITL) | Test: Outcome definition and population alignment test; Model document field 3.4: "The challenge does not publish the default definition or outcome window." | The watchlist would miss more bank defaults than the 30% capture target allows, so credit officers review the wrong loans. | Head of Credit Portfolio Management | Open | Plan 2027-04-30, closure 2027-09-30 |
| F-02 | Contradictory documentation regarding challenge default definition alignment | Documentation | Low | Model document field 6.1: "The challenge describes it as default on loans similar to the bank's."; Model document field 6.1: "The challenge describes it as default on loans similar to the bank's." | Model stakeholders and reviewers may be misled regarding whether the training default outcome aligns with the bank's operational definition. | Head of Credit Portfolio Management | Open | Plan 2027-06-30, closure 2028-03-31 |
| F-03 | Inconsistent documentation of missing value imputation rules in data pipeline | Documentation | Low | Model document field 3.2: "fills 20 numeric columns with the median and 5 columns with zero"; Model document field 3.2: "fills 20 numeric columns with the median and 5 columns with zero" | Data engineers and model maintainers could implement or audit preprocessing steps incorrectly due to conflicting documentation. | Head of Credit Portfolio Management | Open | Plan 2027-06-30, closure 2028-03-31 |

### Developer exchanges

| Finding | Response | Text | Date |
|---|---|---|---|
| F-01 | Dispute | The 0.83 AUROC is within sampling error of 0.85 on 4,000 bank loans; we propose a 6-month parallel run rather than a refit. | 2026-12-08 |

### Conditions

| Finding | Condition | Accepted by developers |
|---|---|---|
| F-01 | Run the model in parallel for 6 months on bank loans and show AUROC of at least 0.85 and top-2,000 capture of at least 30% on the bank default definition before the watchlist is used without the current manual list. | Yes |

### Status and rationale

Status: Recommended with conditions.

One Medium finding remains open: performance on the bank default definition is below the success criteria. Use is allowed under the parallel-run condition, since credit officers review every watchlist loan.

### AI use

The LLM drafted; the validator decided. Every LLM statement about the model carried a quote, checked by the workflow.

| Step | LLM suggestions | Used | Changed or not used |
|---|---|---|---|
| Document review flags | 3 | 2 kept as findings | 1 judged not an issue |
| Test suggestions | 4 | 4 turned into test cards | 0 not used |
| Test card drafts | 4 | 4 locked as drafted | 0 edited before locking |
| Finding drafts | 3 | 2 accepted, 1 edited | 0 rejected |
| Results explanation | 6 | shown to the validator | explains only; pass and fail come from rules |
| Severity suggestions | 3 | 2 matched the validator's severity | 1 differed |
| Response assessments | 1 | shown to the validator | the validator decided each finding |
| Executive summary | 1 | used as drafted |  |

### Sign-off

Validator's sign-off: 2026-12-08. The approver's decision is recorded separately.
