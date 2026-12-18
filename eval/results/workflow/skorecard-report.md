### Cover

| Item | Value |
|---|---|
| Model | Credit Card Limit Review Scorecard (built with the skorecard package, following its scorecard tutorial) |
| Validation ID | MV-0001 |
| Model document version | 2 (Document version 1.0, 2026-12-03) |
| Validation type | New model |
| Tier | Class C (Medium), score 40 out of 100 |
| Cut-off date | 2027-05-01 |
| Report date | 2026-12-08 |
| Status | Recommended |

### Executive summary

The Credit Card Limit Review Scorecard is a Class C (Medium) model with a tier score of 40 out of 100 that uses logistic regression on nine account characteristics. It identifies accounts with a probability of default of 0.45 or above and unused limits over 1,000 for potential credit limit decreases.

The model status is Recommended, following finding F-01 regarding discriminatory power below target for accounts without arrears history. The Segmented Performance Review found an AUROC of 0.68 for this segment, which is below the 0.70 threshold.

Other findings include a missing numerical coefficient for the education variable and inconsistent PSI threshold classifications. Finding F-04 identifies that the monitoring specification omits the required actual-versus-expected default rate calibration metric.

There are no conditions for this validation.

### Summary

Status: Recommended. The status follows finding F-01 (Low): Discriminatory power below target for accounts without arrears history.

4 findings: 0 High, 0 Medium, 4 Low.

Conditions: none.

### Model overview

| Item | From the model document |
|---|---|
| Intended use | (1) Monthly limit review list: accounts with PD of 0.45 or above and unused limit above 1,000 are reviewed for a decrease. (2) Monthly PD band report to Cards Credit Risk. |
| Population | Development: 'default of credit card clients' dataset (UCI repository, loaded by skorecard.datasets.load_credit_card from OpenML), 30,000 Taiwanese credit card accounts, April to September 2005, 6,636 defaults (22.1%) (E-02, E-03). Production: Example Bank consumer credit card accounts active in the last 6 months, about 380,000 accounts. |
| Method | Each of 9 account characteristics is grouped into a few buckets, and each bucket is replaced by its weight of evidence (WoE), a measure of how strongly it separates defaulters from non-defaulters. A logistic regression on the 9 WoE values estimates the probability of default next month. Accounts with a PD of 0.45 or more are reviewed. |
| Owner | Head of Cards Credit Risk, Example Bank; accountable for the model's use and performance |

### Scope

Areas reviewed: Documentation, Conceptual soundness, Data, Implementation, Outcomes analysis, Ongoing monitoring, Use and governance.



| Data or code requested | Delivered |
|---|---|
| Development, validation and test data, as used for the results in field 5.9 | No |
| E-01: README.md (README.md) | No |
| E-02: Dataset loaders (skorecard/datasets.py) | No |
| E-03: Bundled data sample and source description (skorecard/data/UCI_Credit_Card.zip) | No |
| E-04: Bucketing tutorial (docs/tutorials/1_bucketing.ipynb) | No |
| E-05: Feature selection tutorial (docs/tutorials/2_feature_selection.ipynb) | No |
| E-06: Scorecard model tutorial (docs/tutorials/3_skorecard_model.ipynb) | No |
| E-07: Example Bank fit and evaluation report (eb-models/card-limit-scorecard/reports/eval_2026-11-26.html) | No |
| E-08: Benchmark notebook (docs/discussion/benchmarks.ipynb) | No |
| E-09: Open repository issues #89, #117, #123 (Repository issue tracker) | No |

### Tier assessment

Final tier: Class C (Medium), score 40 out of 100. The workflow calculated it from the validator's answers (clauses 4.3 and 4.4).

| ID | Question | Developer | Validator |
|---|---|---|---|
| BI1 | Is the output used for regulatory capital, provisioning, financial reporting or stress testing? | No | No |
| BI2 | Does the model cover more than 10% of the relevant portfolio or customer base? | Yes | Yes |
| BI3 | Does the output directly affect a customer's approval, price or limit? | Yes | Yes |
| BI4 | Could a wrong output cause a regulatory breach? | No | Yes |
| BI5 | Would an error be visible to customers or the public? | Yes | Yes |
| BD1 | Is the output the main input to the decision it supports? | Yes | Yes |
| BD2 | Does the decision take effect with no person reviewing it first? | No | No |
| BD3 | Do other models use this model's output? | No | No |
| BD4 | Would a key business process stop if the model were unavailable? | No | No |
| BD5 | Is the model used by more than one team or for more than one purpose? | Yes | Yes |
| CX1 | Does the model use machine learning? Logistic and linear regression do not count. | No | No |
| CX2 | Does explaining an output need a separate tool, such as SHAP or LIME, or is it not possible at all? | No | No |
| CX3 | Does the model combine several sub-models or segments? | No | No |
| CX4 | Does the model take inputs from another model? | No | No |
| CX5 | Does the model update itself in production without a manual release, or can a provider change it that way? | No | No |
| AM1 | Does expert judgement shape the model's design or output? | No | Yes |
| AM2 | Does any key assumption lack test evidence? | No | No |
| AM3 | Does the model use proxy, adjusted, alternative or synthetic data? | Yes | No |
| AM4 | Does the development data have known gaps for the population in scope? | Yes | Yes |
| AM5 | Is there no challenger or benchmark to compare the model against? | No | No |

| Factor | Validator's comment |
|---|---|
| Business impact | The model directly impacts customer credit limits and its decisions are visible to the public through notifications, as detailed in fields 2.2 and 2.8. Field 2.7 confirms it is not used for regulatory capital or financial reporting. |
| Business dependency | The model supports two different teams according to field 1.10, but field 2.8 ensures that a human analyst reviews all decisions. Field 7.7 confirms that a manual fallback process exists, reducing business dependency. |
| Complexity | The model is a standard logistic regression without segments or automated updates, as noted in fields 1.6, 4.8, and B.15. It does not require external explainability tools or inputs from other models according to fields B.11 and 7.6. |
| Ambiguity | The model uses development data that is known to be different from the target population (field 3.13) and includes some manual bucket adjustments (field 4.10). However, all key assumptions are monitored (field 6.1) and benchmark comparisons were performed (field 5.6). |

### Documentation review

The model document went through 2 version(s) before it was accepted.

| Field | Flag | Problem | Decision |
|---|---|---|---|
| 4.4 | vague | The mathematical model specification leaves the regression coefficient for variable x3 (EDUCATION) represented as an unspecified symbol rather than a numerical value. | Documentation finding |
| 3.8 | inconsistent | Field 3.8 designates a population PSI of 0.21 as Amber, whereas Field 5.9 classifies the same 0.21 PSI result as Fail against a threshold of 0.10. | Documentation finding |
| 8.6 | missing | The monitoring pack lacks an actual-versus-expected default rate calibration metric by PD band, despite recalibration criteria in Field 8.3 depending on this metric. | Specification finding |

### Required reviews

Conceptual soundness: Method is sound and features are justified, but the model ranks weakly for accounts with no arrears history and was built on non-bank data.

Implementation: Production scoring replicates exactly.

Monitoring frequency: Monthly to the model owner and Cards Credit Risk; quarterly to the Model Risk Committee.

### Testing

| Test | Area | Pass rule and result | Outcome | Notes |
|---|---|---|---|---|
| Representativeness and PSI Analysis | Data | Population Stability Index (PSI) for predicted PD <= 0.25 → 0.21 | Pass | PSI of the PD between development data and bank accounts at 2026-06-30 is 0.21, inside the 0.25 limit but above the 0.10 amber trigger. Arrears share differs (41% vs 18%), so the refit on bank data (LM-01) stays a go-live condition. |
| Segmented Performance Review | Outcomes analysis | Segment-level AUROC >= 0.7 → 0.68; review-list default rate (PD >= 0.45 → 0.47 | Fail | Lowest segment AUROC is 0.68 for accounts with no arrears history, below the 0.70 rule; other segments are 0.72 to 0.79. Review-list default rate 47%. |
| Feature Selection Method and IV Calculation Challenge | Conceptual soundness | True WoE IV calculations must confirm that no predictive features (IV > 0.02) were mistakenly omitted, or that any alternative scorecard specification including omitted features does not produce a statistically significant improvement in test set AUROC while maintaining coefficient significance (p < 0.05). | Pass | Recomputed IV on true WoE values: no omitted feature has IV above 0.02 that improves test AUROC significantly when added; all coefficients p < 0.05. |
| Production Scoring Reconciliation and Code Replication | Implementation | Maximum absolute difference in PD at 4 decimal places <= 0 → 0; percentage of identical WoE bucket mappings across all 9 features = 100 → 100; match rate for monthly limit review list = 100 → 100 | Pass | Independent rebuild matches production PDs to 4 decimals on the June 2026 run; all WoE buckets and the review list match. |

| Area with no test | Reason |
|---|---|
| Ongoing monitoring | No test was suggested for this area in the evaluation run; a validator would design one by hand. |
| Use and governance | No test was suggested for this area in the evaluation run; a validator would design one by hand. |

### Findings register

| ID | Title | Category | Severity | Evidence | Impact | Owner | Status | Deadlines |
|---|---|---|---|---|---|---|---|---|
| F-01 | Discriminatory power below target for accounts without arrears history | Methodology | Medium → Low (HITL) | Test: Segmented Performance Review | Reduced predictive accuracy on accounts with no arrears history could lead to inaccurate credit limit decreases for cardholders in this group. | Head of Cards Credit Risk | Open | Plan 2027-08-01, closure 2028-05-01 |
| F-02 | Scorecard formula missing numerical coefficient for education variable | Documentation | Low | Model document field 4.4: "β·WoE(x3)"; Model document field 4.4: "β·WoE(x3)" | Without an explicit numerical coefficient, reviewers cannot verify or independently reproduce the final scorecard equation. | Head of Cards Credit Risk | Open | Plan 2027-08-01, closure 2028-05-01 |
| F-03 | Inconsistent population PSI threshold status between document fields | Documentation | Low | Model document field 3.8: "PD PSI 0.21 (Amber); a refit on bank data is a go-live condition (LM-01)."; Model document field 3.8: "PD PSI 0.21 (Amber); a refit on bank data is a go-live condition (LM-01)." | Conflicting classifications create uncertainty regarding whether population drift meets monitoring standards or constitutes a validation failure requiring remediation. | Head of Cards Credit Risk | Open | Plan 2027-08-01, closure 2028-05-01 |
| F-04 | Monitoring specification omits required default rate calibration metric | Specification | Medium → Low (HITL) | Model document field 8.6; Model document field 8.6: "" | Omitting actual-versus-expected calibration metrics prevents the monitoring process from detecting performance breaches, which could allow a miscalibrated model to remain in production. | Head of Cards Credit Risk | Open | Plan 2027-08-01, closure 2028-05-01 |

### Developer exchanges

| Finding | Response | Text | Date |
|---|---|---|---|
| F-01 | Propose a fix | We will add a no-arrears segment flag and refit on bank data before go-live; segment AUROC will be reported monthly. | 2026-12-08 |
| F-04 | Accept | Actual versus expected default rate by PD band will be added to the monthly pack from the first run. | 2026-12-08 |

### Conditions

No conditions.

### Status and rationale

Status: Recommended.

All four findings are Low after the human-review drop: every account on the list is reviewed by an analyst before a limit cut. The model is fit for use with the refit on bank data (LM-01) remaining a go-live condition.

### AI use

The LLM drafted; the validator decided. Every LLM statement about the model carried a quote, checked by the workflow.

| Step | LLM suggestions | Used | Changed or not used |
|---|---|---|---|
| Document review flags | 3 | 3 kept as findings | 0 judged not an issue |
| Test suggestions | 4 | 4 turned into test cards | 0 not used |
| Test card drafts | 4 | 4 locked as drafted | 0 edited before locking |
| Finding drafts | 4 | 4 accepted, 0 edited | 0 rejected |
| Results explanation | 6 | shown to the validator | explains only; pass and fail come from rules |
| Severity suggestions | 4 | 4 matched the validator's severity | 0 differed |
| Response assessments | 2 | shown to the validator | the validator decided each finding |
| Executive summary | 1 | used as drafted |  |

### Sign-off

Validator's sign-off: 2026-12-08. The approver's decision is recorded separately.
