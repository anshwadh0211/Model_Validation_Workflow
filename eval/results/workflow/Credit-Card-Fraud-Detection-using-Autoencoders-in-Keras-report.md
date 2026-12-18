### Cover

| Item | Value |
|---|---|
| Model | Card Transaction Anomaly Autoencoder (from the Credit-Card-Fraud-Detection-using-Autoencoders-in-Keras project) |
| Validation ID | MV-0004 |
| Model document version | 2 (Document version 1.0, 2026-11-30) |
| Validation type | New model |
| Tier | Class C (Medium), score 45 out of 100 |
| Cut-off date | 2027-03-01 |
| Report date | 2026-12-09 |
| Status | Recommended |

### Executive summary

The Card Transaction Anomaly Autoencoder is a Class C (Medium) model with a score of 45 out of 100 that feeds an hourly post-authorisation alert queue at a 7.5 reconstruction error threshold and produces weekly anomaly reports. The validation status is Recommended, which follows finding F-01 regarding information loss caused by the ReLU output layer activation function. In testing, replacing ReLU with a linear output benchmark reduced MSE on negative standardised inputs by 38% and increased AUROC by 0.011.

The validation identified two other Low findings: F-02 addresses the lack of supporting evidence for the estimate that unreported fraud is below 0.05%, and F-03 notes that the model document's representativeness assessment omitted 4 of the 28 principal components. Testing for data representativeness showed that 4 of 28 components (14.3%) had a PSI above 0.25.

There are no conditions applied to this model validation.

### Summary

Status: Recommended. The status follows finding F-01 (Low): Output layer activation function causes information loss.

3 findings: 0 High, 0 Medium, 3 Low.

Conditions: none.

### Model overview

| Item | From the model document |
|---|---|
| Intended use | (1) Hourly post-authorisation alert queue: transactions with reconstruction error above 7.5 that did not already raise a rule alert are sent to fraud analysts. (2) Weekly anomaly report to Fraud Strategy to suggest new rules. The score never declines a transaction in real time. |
| Population | Development: public competition 'Credit Card Fraud Detection' data (ULB Machine Learning Group), 284,807 European cardholder transactions over two days in September 2013, 492 frauds (0.172%) (E-03). Production: Example Bank debit and credit card transactions, card-present and card-not-present, about 3.1 million per month. |
| Method | An autoencoder is a neural network trained to copy its input to its output through a narrow middle layer. It is trained only on normal transactions, so it learns to reconstruct them well. A fraudulent transaction usually looks different and is reconstructed badly. The reconstruction error is the anomaly score; above a threshold, the transaction is alerted. |
| Owner | Head of Card Fraud Operations, Example Bank; accountable for the model's use and performance |

### Scope

Areas reviewed: Documentation, Conceptual soundness, Data, Implementation, Outcomes analysis, Ongoing monitoring, Use and governance.



| Data or code requested | Delivered |
|---|---|
| Development, validation and test data, as used for the results in field 5.9 | No |
| E-01: README.md (blog link, library versions) (README.md) | No |
| E-02: Autoencoder notebook (fraud_detection.ipynb) | No |
| E-03: public competition data (zipped) (data/creditcardfraud.zip) | No |
| E-04: Trained model weights (model.h5) | No |
| E-05: TensorBoard training logs (logs/) | No |
| E-06: Open repository issues #1 to #5 (repository issue tracker) | No |
| E-07: Example Bank rebuild and evaluation report (eb-models/card-anomaly-ae/reports/eval_2026-11-21.html) | No |

### Tier assessment

Final tier: Class C (Medium), score 45 out of 100. The workflow calculated it from the validator's answers (clauses 4.3 and 4.4).

| ID | Question | Developer | Validator |
|---|---|---|---|
| BI1 | Is the output used for regulatory capital, provisioning, financial reporting or stress testing? | No | No |
| BI2 | Does the model cover more than 10% of the relevant portfolio or customer base? | Yes | Yes |
| BI3 | Does the output directly affect a customer's approval, price or limit? | No | No |
| BI4 | Could a wrong output cause a regulatory breach? | No | Yes |
| BI5 | Would an error be visible to customers or the public? | Yes | Yes |
| BD1 | Is the output the main input to the decision it supports? | Yes | Yes |
| BD2 | Does the decision take effect with no person reviewing it first? | No | No |
| BD3 | Do other models use this model's output? | No | No |
| BD4 | Would a key business process stop if the model were unavailable? | No | No |
| BD5 | Is the model used by more than one team or for more than one purpose? | Yes | Yes |
| CX1 | Does the model use machine learning? Logistic and linear regression do not count. | Yes | Yes |
| CX2 | Does explaining an output need a separate tool, such as SHAP or LIME, or is it not possible at all? | Yes | No |
| CX3 | Does the model combine several sub-models or segments? | No | No |
| CX4 | Does the model take inputs from another model? | No | No |
| CX5 | Does the model update itself in production without a manual release, or can a provider change it that way? | No | No |
| AM1 | Does expert judgement shape the model's design or output? | Yes | Yes |
| AM2 | Does any key assumption lack test evidence? | No | No |
| AM3 | Does the model use proxy, adjusted, alternative or synthetic data? | Yes | Yes |
| AM4 | Does the development data have known gaps for the population in scope? | Yes | Yes |
| AM5 | Is there no challenger or benchmark to compare the model against? | No | No |

| Factor | Validator's comment |
|---|---|
| Business impact | Field 2.7 explicitly states the model is not used for capital, provisioning, stress testing, or financial reporting. Field 2.2 indicates that output scores are sent to analysts rather than directly declining transactions in real time. Fields 2.4, 2.7, 2.2, and 2.3 lack specific details regarding overall portfolio coverage percentage, potential regulatory breaches, and customer visibility of errors. |
| Business dependency | Field 2.8 shows that a fraud analyst reviews every alert before any decision takes effect. Field 7.6 confirms that no other model consumes the output score, and field 7.7 outlines a rules-only fallback procedure if the model becomes unavailable. Furthermore, field 1.10 indicates the model is utilized by both Card Fraud Operations and Fraud Strategy. |
| Complexity | Field 1.6 states that the model uses a deep autoencoder machine learning algorithm. Field 4.8 specifies that the model does not use sub-models or segments, while field 7.6 confirms no upstream models feed its inputs. Field 4.11 explains that outputs are interpreted directly using reconstruction error scores and top input contributions, and field B.15 confirms the model does not auto-update in production. |
| Ambiguity | Field 4.10 demonstrates that expert judgement was used to set the production alert threshold to 7.5. Field 3.13 documents known data gaps, including reliance on only two days of 2013 development data. Additionally, field 6.1 lists monitoring metrics for all key assumptions, field 3.11 notes the use of principal components instead of raw features, and field 5.6 details evaluation against a supervised gradient boosting challenger. |

### Documentation review

The model document went through 2 version(s) before it was accepted.

| Field | Flag | Problem | Decision |
|---|---|---|---|
| 6.2 | inconsistent | Field 6.2 states that the bank cannot reproduce the principal components, which disagrees with Field 3.1 and Field 3.11 stating that the bank builds its own principal components from 28 behavioural features. | Not an issue |
| 4.4 | inconsistent | Field 4.4 specifies a ReLU output activation function for 29 standardised features, which disagrees with Field 3.2 stating inputs are standardised and thus take negative values that ReLU cannot output. | Specification finding |
| 6.1 | unsupported | The claim that unreported fraud in the non-fraud training population is estimated below 0.05% is presented without supporting evidence or empirical data. | Documentation finding |
| 3.8 | vague | The representativeness assessment evaluates only 24 of the 28 principal components, omitting specific findings for the remaining 4 components. | Documentation finding |
| 4.10 | vague | The original baseline threshold of 2.9 was selected by visual inspection without detailed quantitative justification. | Not an issue |

### Required reviews

Conceptual soundness: The approach suits unlabelled fraud, but the ReLU output layer loses information on negative inputs and should be changed at the next retraining.

Implementation: Production scoring matches development exactly.

Monitoring frequency: Weekly to Card Fraud Operations management; monthly to the model owner; quarterly to the Model Risk Committee. Weekly suits the speed of fraud pattern change.

### Testing

| Test | Area | Pass rule and result | Outcome | Notes |
|---|---|---|---|---|
| Development data representativeness assessment | Data | No > 25 → 14.3 | Fail | 4 of 28 components (14.3%) have PSI above 0.25, matching the 24 of 28 that compare closely in field 3.8. Alert rate at 7.5 is 0.62%, inside 0.4% to 0.8%. |
| Output layer activation function review | Conceptual soundness | The linear output benchmark autoencoder must reduce feature-level MSE on negative standardised inputs compared to the baseline ReLU model, and any AUROC increase from using linear activation must not exceed 0.005 while maintaining recall at or above 65% at the 0.6% alert rate threshold. | Fail | With a linear output layer, MSE on negative standardised inputs falls by 38% and AUROC rises by 0.011, above the 0.005 limit, so the ReLU output measurably loses information. Recall at 0.6% alerts stays at 72%. |
| Anomaly detection methodology soundness assessment | Conceptual soundness | Recall on unflagged frauds at threshold 7.5 must be greater than or = 0.65 → 0.71 | Fail | Recall at 7.5 is 71%, matching E-07; an isolation forest reaches 66% at the same alert rate. |
| Production scoring parity verification | Implementation | Maximum absolute score difference <= 1e-05 → 3e-06 | Pass | Scores match to 3e-6 and no alert changes side of the 7.5 threshold. |

| Area with no test | Reason |
|---|---|
| Outcomes analysis | No test was suggested for this area in the evaluation run; a validator would design one by hand. |
| Ongoing monitoring | No test was suggested for this area in the evaluation run; a validator would design one by hand. |
| Use and governance | No test was suggested for this area in the evaluation run; a validator would design one by hand. |

### Findings register

| ID | Title | Category | Severity | Evidence | Impact | Owner | Status | Deadlines |
|---|---|---|---|---|---|---|---|---|
| F-01 | Output layer activation function causes information loss | Methodology | Medium → Low (HITL) | Test: Output layer activation function review; Model document field 6.2: "The output layer uses relu, which cannot reconstruct negative standardised values (issue #1)." | Normal transactions with negative standardized values receive artificially high reconstruction errors, which can lead to false alerts and reduced model precision. | Head of Card Fraud Operations | Open | Plan 2027-06-01, closure 2028-03-01 |
| F-02 | Unreported fraud estimate lacks supporting evidence | Documentation | Low | Model document field 6.1: "Unreported fraud is rare (estimated below 0.05%)."; Model document field 6.1: "Unreported fraud is rare (estimated below 0.05%)." | If the actual rate of unreported fraud is higher than estimated, the model may learn to treat fraudulent patterns as normal, reducing its detection capability. | Head of Card Fraud Operations | Open | Plan 2027-06-01, closure 2028-03-01 |
| F-03 | Representativeness assessment omits specific component findings | Documentation | Low | Model document field 3.8: "means within 0.05 and variances within 15% for 24 of 28 components; amount median 22.00 vs 31.50 (converted)."; Model document field 3.8: "means within 0.05 and variances within 15% for 24 of 28 components" | The omission prevents a full evaluation of whether all input features are representative of the production environment, potentially hiding data drift. | Head of Card Fraud Operations | Open | Plan 2027-06-01, closure 2028-03-01 |

### Developer exchanges

| Finding | Response | Text | Date |
|---|---|---|---|
| F-01 | Propose a fix | Replace the ReLU output layer with a linear layer at the next quarterly retraining and rerun the recall test at the 7.5 threshold. | 2026-12-08 |

### Conditions

No conditions.

### Status and rationale

Status: Recommended.

All three findings are Low after the human-review drop: every flagged transaction goes to an analyst before any action. The model is fit for use; the output-layer fix (F-01) is tracked to the next quarterly retraining.

### AI use

The LLM drafted; the validator decided. Every LLM statement about the model carried a quote, checked by the workflow.

| Step | LLM suggestions | Used | Changed or not used |
|---|---|---|---|
| Document review flags | 5 | 3 kept as findings | 2 judged not an issue |
| Test suggestions | 4 | 4 turned into test cards | 0 not used |
| Test card drafts | 4 | 4 locked as drafted | 0 edited before locking |
| Finding drafts | 6 | 3 accepted, 0 edited | 3 rejected |
| Results explanation | 6 | shown to the validator | explains only; pass and fail come from rules |
| Severity suggestions | 3 | 3 matched the validator's severity | 0 differed |
| Response assessments | 1 | shown to the validator | the validator decided each finding |
| Executive summary | 1 | used as drafted |  |

### Sign-off

Validator's sign-off: 2026-12-09. The approver's decision is recorded separately.
