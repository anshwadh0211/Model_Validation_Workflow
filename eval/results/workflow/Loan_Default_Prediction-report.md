### Cover

| Item | Value |
|---|---|
| Model | Two-Stage Expected Loss Challenger Model (public competition Loan Default Prediction solution, freedomljc/Loan_Default_Prediction) |
| Validation ID | MV-0003 |
| Model document version | 2 (Document version 1.0, 2026-11-28) |
| Validation type | New model |
| Tier | Class C (Medium), score 40 out of 100 |
| Cut-off date | 2027-04-30 |
| Report date | 2026-12-08 |
| Status | Recommended |

### Executive summary

The Two-Stage Expected Loss Challenger Model is a Class C (Medium) model used for quarterly segment-level comparisons and ad hoc investigations of loss estimates. Production scoring parity was confirmed with a maximum absolute difference of 2e-06 against development outputs.

The validation status is Recommended, following finding F-01 regarding high population instability in mapped features. Testing identified four features with a Population Stability Index above 0.25, with a maximum observed value of 0.31.

Other material findings include a 24% under-prediction of high-severity losses and an MAE of 0.71 in high-default segments, which exceeds the 0.50 success threshold. The validation also noted a lack of evidence for statistical matching of anonymized features and undefined criteria for annual bias reviews.

There are no conditions for this model.

### Summary

Status: Recommended. The status follows finding F-01 (Low): High population instability in mapped features.

5 findings: 0 High, 0 Medium, 5 Low.

Conditions: none.

### Model overview

| Item | From the model document |
|---|---|
| Intended use | (1) Quarterly comparison of challenger and production loss estimates by segment in the LGD model's monitoring pack. (2) Ad hoc investigation of segments where the two differ by more than 20% (relative). No financial figure, provision or customer decision uses the challenger output. |
| Population | Development: public competition 'Loan Default Prediction – Imperial College London' training file train_v2.csv, 105,471 loans, 769 anonymised features, 9,783 loans with loss above 0 (9.28%) (E-07). Production: Example Bank unsecured loan book, about 260,000 loans, for challenger comparison only. |
| Method | Stage 1: a gradient boosting classifier estimates whether each loan will have any loss. Loans with a probability above 0.55 go to stage 2; all others get a loss of 0. Stage 2: three regressors (support vector regression, Gaussian process regression and gradient boosting regression) each predict the log of the loss, and their back-transformed predictions are blended with weights 0.5, 0.2 and 0.3. Loans whose engineered feature 16 is 1 or more are set to 0 loss. |
| Owner | Head of Credit Risk Methodology, Example Bank; accountable for the model's use and performance |

### Scope

Areas reviewed: Documentation, Conceptual soundness, Data, Implementation, Outcomes analysis, Ongoing monitoring, Use and governance.



| Data or code requested | Delivered |
|---|---|
| Development, validation and test data, as used for the results in field 5.9 | No |
| E-01: README.md (method, private score, rank, memory requirement) (README.md) | No |
| E-02: Training and prediction script (predict.py) | No |
| E-03: Feature pair lists (features.py) | No |
| E-04: Licence (LICENSE) | No |
| E-05: public competition competition page (public competition data page (link in README)) | No |
| E-06: Repository home page (no issues) (repository home page) | No |
| E-07: Example Bank port and evaluation report (eb-models/el-challenger/reports/eval_2026-11-18.html) | No |

### Tier assessment

Final tier: Class C (Medium), score 40 out of 100. The workflow calculated it from the validator's answers (clauses 4.3 and 4.4).

| ID | Question | Developer | Validator |
|---|---|---|---|
| BI1 | Is the output used for regulatory capital, provisioning, financial reporting or stress testing? | No | No |
| BI2 | Does the model cover more than 10% of the relevant portfolio or customer base? | Yes | Yes |
| BI3 | Does the output directly affect a customer's approval, price or limit? | No | No |
| BI4 | Could a wrong output cause a regulatory breach? | No | No |
| BI5 | Would an error be visible to customers or the public? | No | No |
| BD1 | Is the output the main input to the decision it supports? | No | No |
| BD2 | Does the decision take effect with no person reviewing it first? | No | No |
| BD3 | Do other models use this model's output? | No | No |
| BD4 | Would a key business process stop if the model were unavailable? | No | No |
| BD5 | Is the model used by more than one team or for more than one purpose? | Yes | Yes |
| CX1 | Does the model use machine learning? Logistic and linear regression do not count. | Yes | Yes |
| CX2 | Does explaining an output need a separate tool, such as SHAP or LIME, or is it not possible at all? | Yes | Yes |
| CX3 | Does the model combine several sub-models or segments? | Yes | Yes |
| CX4 | Does the model take inputs from another model? | No | No |
| CX5 | Does the model update itself in production without a manual release, or can a provider change it that way? | No | No |
| AM1 | Does expert judgement shape the model's design or output? | Yes | Yes |
| AM2 | Does any key assumption lack test evidence? | No | No |
| AM3 | Does the model use proxy, adjusted, alternative or synthetic data? | Yes | Yes |
| AM4 | Does the development data have known gaps for the population in scope? | Yes | Yes |
| AM5 | Is there no challenger or benchmark to compare the model against? | No | No |

| Factor | Validator's comment |
|---|---|
| Business impact | The model is used strictly as a benchmark for monitoring and does not influence financial reporting, capital, or customer decisions, as stated in fields 2.2 and 2.7. |
| Business dependency | The model's output is subject to manual review before use and has a defined manual fallback process, according to fields 2.8 and 7.7. It is used by both the Credit Risk Methodology and Model Risk Management teams as noted in field 1.10. |
| Complexity | The model uses a complex ensemble of machine learning algorithms including gradient boosting, SVR, and Gaussian processes, as detailed in fields 1.6 and 4.1. Explaining its outputs requires external tools like TreeSHAP according to field B.10. |
| Ambiguity | Model design relies on expert-set weights and thresholds, and the development data contains significant gaps due to anonymization, as described in fields 4.10 and 3.13. Data adjustments such as mean imputation are also used, per field 3.11. |

### Documentation review

The model document went through 2 version(s) before it was accepted.

| Field | Flag | Problem | Decision |
|---|---|---|---|
| 6.1 | unsupported | The claim that 746 anonymized features can be validly mapped to internal bank data using statistical matching lacks empirical evidence or quantitative validation metrics. | Specification finding |
| 3.8 | inconsistent | The report that four mapped features exhibit a PSI above 0.25 conflicts with the monitoring controls in field 8.6 where a PSI of 0.25 represents a red breach requiring review. | Not an issue |
| 3.5 | unsupported | Constructing an out-of-time test split based on dataset row index is unsupported because field 3.3 explicitly notes that the source data contains no date fields. | Not an issue |
| 3.4 | missing | The document lacks the outcome observation period required to determine if the target variable matches Example Bank's definition of loss given default. | Not an issue |
| 5.4 | inconsistent | The observed MAE of 0.71 in segments with default rates above 16% violates the model success criteria specified in field 2.9 requiring an MAE of at most 0.50. | Specification finding |
| 4.10 | unsupported | Relying on public competition leaderboard scores to fix ensemble blend weights and classification thresholds is unsupported for banking production use. | Not an issue |
| 3.9 | vague | The proposed bias evaluation is vague because it lacks defined statistical metrics, target thresholds, and pre-deployment testing schedules. | Documentation finding |

### Required reviews

Conceptual soundness: Fit is weak for high-loss loans and four mapped features are unstable; use as a segment-level challenger only is appropriate.

Implementation: Production scoring matches development.

Monitoring frequency: Quarterly to the model owner and Model Risk Management, alongside the LGD model's monitoring; annually to the Model Risk Committee.

### Testing

| Test | Area | Pass rule and result | Outcome | Notes |
|---|---|---|---|---|
| Feature Mapping and Representativeness Analysis | Data | PSI for all 23 mapped features <= 0.25 → 0.31; missing value rate deviation for all columns <= 2 → 1.4 | Fail | Highest PSI among the 23 mapped features is 0.31; 4 features exceed 0.25, confirming the document. Missing-rate deviation at most 1.4 points. |
| High-Loss Severity Accuracy Review | Outcomes analysis | MAE for the 50-100% loss band <= 11.2 → 11.9; relative bias <= 0.2 → 0.24 | Fail | On the out-of-time 20%, MAE in the 50-100% loss band is 11.9 (rule 11.2) and losses are under-predicted by 24%. |
| Hurdle Model Threshold Optimality Review | Conceptual soundness | The MAE at the 0.55 threshold must be within 5% of the minimum MAE identified in the grid search. | Pass | Grid over thresholds 0.45 to 0.65 confirms 0.55 within 0.0006 MAE of the optimum. |
| Production Environment Scoring Parity Test | Implementation | Maximum Absolute Difference <= 1e-05 → 2e-06 | Pass | Dev and PROD-2 outputs agree on 5,000 loans; maximum difference 2e-6. |

| Area with no test | Reason |
|---|---|
| Ongoing monitoring | No test was suggested for this area in the evaluation run; a validator would design one by hand. |
| Use and governance | No test was suggested for this area in the evaluation run; a validator would design one by hand. |

### Findings register

| ID | Title | Category | Severity | Evidence | Impact | Owner | Status | Deadlines |
|---|---|---|---|---|---|---|---|---|
| F-01 | High population instability in mapped features | Data | Low | Test: Feature Mapping and Representativeness Analysis; Model document field 3.8: "PSI of those 23 ranges from 0.03 to 0.31, with 4 above 0.25." | Already limited by segment-level use and recorded as LM-01. | Head of Credit Risk Methodology | Open | Plan 2027-07-30, closure 2028-04-30 |
| F-02 | Under-prediction of high-severity losses | Methodology | Medium → Low (HITL) | Test: High-Loss Severity Accuracy Review; Model document field 6.2: "Large losses (above 50%) are under-predicted (A.7)." | Systematic under-prediction of severe losses reduces the model's effectiveness as a challenger benchmark in stressed credit segments. | Head of Credit Risk Methodology | Open | Plan 2027-07-30, closure 2028-04-30 |
| F-03 | Lack of evidence for statistical matching of anonymized features | Specification | Medium → Low (HITL) | Model document field 6.1: "Rationale: 23 features mapped with known meaning; the rest by statistical matching."; Model document field 6.1: "Rationale: 23 features mapped with known meaning; the rest by statistical matching." | If statistical matching is inaccurate, challenger estimates for unmapped segments could become meaningless. | Head of Credit Risk Methodology | Open | Plan 2027-07-30, closure 2028-04-30 |
| F-04 | Accuracy threshold exceeded in high-default segments | Specification | Low | Model document field 5.4: "MAE stays ≤ 0.50 when the share of defaulted loans in a segment is 4% to 16%; above 16% MAE rises to 0.71."; Model document field 5.4: "MAE stays ≤ 0.50 when the share of defaulted loans in a segment is 4% to 16%; above 16% MAE rises to 0.71." | Usage is already limited to segment comparison, and analysts review every difference. | Head of Credit Risk Methodology | Open | Plan 2027-07-30, closure 2028-04-30 |
| F-05 | Undefined criteria for annual bias review | Documentation | Low | Model document field 3.9: "a check on bank data by age band is planned at first annual review."; Model document field 3.9: "a check on bank data by age band is planned at first annual review." | Without defined fairness metrics and acceptance thresholds, the bank cannot effectively evaluate potential bias during annual reviews. | Head of Credit Risk Methodology | Open | Plan 2027-07-30, closure 2028-04-30 |

### Developer exchanges

| Finding | Response | Text | Date |
|---|---|---|---|
| F-02 | Propose a fix | Add a severity uplift for predicted losses above 50% and report band bias quarterly. | 2026-12-08 |
| F-03 | Propose a fix | Restrict inputs to the 23 mapped features for the bank refit and drop statistical matching. | 2026-12-08 |

### Conditions

No conditions.

### Status and rationale

Status: Recommended.

All five findings are Low: the model is a segment-level challenger whose output is always reviewed by an analyst and never drives a decision. Fit for that use.

### AI use

The LLM drafted; the validator decided. Every LLM statement about the model carried a quote, checked by the workflow.

| Step | LLM suggestions | Used | Changed or not used |
|---|---|---|---|
| Document review flags | 7 | 3 kept as findings | 4 judged not an issue |
| Test suggestions | 4 | 4 turned into test cards | 0 not used |
| Test card drafts | 4 | 3 locked as drafted | 1 edited before locking |
| Finding drafts | 5 | 3 accepted, 2 edited | 0 rejected |
| Results explanation | 7 | shown to the validator | explains only; pass and fail come from rules |
| Severity suggestions | 5 | 3 matched the validator's severity | 2 differed |
| Response assessments | 2 | shown to the validator | the validator decided each finding |
| Executive summary | 1 | used as drafted |  |

### Sign-off

Validator's sign-off: 2026-12-08. The approver's decision is recorded separately.
