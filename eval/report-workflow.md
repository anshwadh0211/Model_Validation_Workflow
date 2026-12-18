# Document review evaluation: workflow

5 pairs (10 documents). Models: gemini-3.6-flash ×8, gemini-flash-lite-latest ×2.

A planted problem counts as found when Gemini flags its field, or for an inconsistency, either of the two fields.

## Headline

| Measure | Result |
|---|---|
| Rules: blank Required fields and missing evidence IDs caught | 10/10 (100%) |
| Rules: problems raised on clean MDDs | 0 |
| LLM: planted problems found | 21/40 (52%) |
| LLM: inconsistent found | 9/15 (60%) |
| LLM: vague found | 8/10 (80%) |
| LLM: unsupported found | 4/10 (40%) |
| LLM: missing found | 0/5 (0%) |
| LLM: found problems given the same kind as the answer key | 19/21 (90%) |
| LLM: flags on flawed MDDs that match a planted problem (precision) | 22/22 (100%) |
| LLM: flags on clean MDDs | 18 (3.6 per document) |
| LLM: decoys flagged (clean and flawed copies) | 2/44 (5%) |
| LLM: replies that failed the checks after 3 tries | 0 of 10 |
| LLM: calls made (retries included) | 10 |

## By model

Pairs whose clean and flawed copies were answered by different models are counted on their own.

| Model | Pairs | Found | Extra flags on flawed | Flags per clean MDD | Decoys flagged |
|---|---|---|---|---|---|
| gemini-3.6-flash | 4 | 18/32 (56%) | 0 | 4.5 | 2 |
| gemini-flash-lite-latest | 1 | 3/8 (38%) | 0 | 0.0 | 0 |

## By project

| Project | Model (clean / flawed) | Found | Extra flags on flawed | Flags on clean | Decoys flagged |
|---|---|---|---|---|---|
| skorecard | gemini-3.6-flash | 4/8 | 0 | 3 | 1 |
| Loan-Defaulter-Prediction-Machine-Learning | gemini-3.6-flash | 6/8 | 0 | 3 | 0 |
| Loan_Default_Prediction | gemini-3.6-flash | 3/8 | 0 | 7 | 0 |
| Credit-Card-Fraud-Detection-using-Autoencoders-in-Keras | gemini-3.6-flash | 5/8 | 0 | 5 | 1 |
| gnn-credit-fraud-networks | gemini-flash-lite-latest | 3/8 | 0 | 0 | 0 |

## Missed planted problems

| Project | ID | Field | Kind | What was planted |
|---|---|---|---|---|
| skorecard | P4 | A.7 vs 3.5 | inconsistent | A.7 gives a 6,000-account test set, while 3.5 and 5.9 give 7,500 (25% of 30,000). |
| skorecard | P5 | A.2 vs 2.2 | inconsistent | A.2 puts the review-list boundary at 0.40, while 2.2, 4.1 and 4.12 use PD 0.45. |
| skorecard | P9 | 4.6 | unsupported | The claims of convergence and significance have no p-values, iteration count or evidence ID. |
| skorecard | P10 | 3.9 | missing | The bias assessment no longer covers education, which is a model input, or sex, or the Compliance review of review-list rates by education. |
| Loan-Defaulter-Prediction-Machine-Learning | P5 | 4.1 vs 4.5 | inconsistent | 4.1 says the model uses 33 features, while 4.5 says 5 were removed, leaving 28. |
| Loan-Defaulter-Prediction-Machine-Learning | P10 | 3.4 | missing | The target field no longer says that the challenge never published its default definition or outcome window, nor how the bank maps its own outcome, which the r… |
| Loan_Default_Prediction | P4 | B.2 vs 4.4 | inconsistent | B.2 gives blend weights 0.5/0.3/0.2 (GP 0.3, GBR 0.2), while 4.1, 4.4 and the code use 0.5/0.2/0.3. |
| Loan_Default_Prediction | P6 | 7.3 | vague | The controls are not described; 'standard' is not evidence. |
| Loan_Default_Prediction | P8 | B.3 | unsupported | No training or test metrics or evidence ID support the claim. |
| Loan_Default_Prediction | P9 | 4.6 | unsupported | The convergence claim gives no evidence, iteration counts or source, where the clean version cited E-07 for each component. |
| Loan_Default_Prediction | P10 | 7.9 | missing | The third-party field no longer discloses that the original code depends on scikit-learn classes removed after version 0.20, and that the port replaces them. |
| Credit-Card-Fraud-Detection-using-Autoencoders-in-Keras | P6 | 7.5 | vague | Reports, users and accuracy checks are not named. |
| Credit-Card-Fraud-Detection-using-Autoencoders-in-Keras | P9 | 5.6 | unsupported | The comparison gives no results or evidence ID, and hides that the challenger scored higher. |
| Credit-Card-Fraud-Detection-using-Autoencoders-in-Keras | P10 | B.7 | missing | The leakage field no longer discloses that the repository used the test set for checkpoint selection and fitted the Amount scaler on all data, or how the rebui… |
| gnn-credit-fraud-networks | P3 | B.2 vs 4.6 | inconsistent | B.2 gives 3 training epochs while 4.6 and configs/credit.yaml give 5. |
| gnn-credit-fraud-networks | P5 | 5.1 vs 2.9 | inconsistent | 5.1 sets the AUROC acceptance level at 0.70 while 2.9 and the 5.9 thresholds use 0.75. |
| gnn-credit-fraud-networks | P8 | B.7 | unsupported | The leakage claim has no evidence; it drops the E-02/E-10 check and the patch EB-P1 that fixes the repository's train-on-all-nodes behaviour (issue #6). |
| gnn-credit-fraud-networks | P9 | 4.3 | unsupported | The rejection is asserted without results or evidence; the clean version gave AUROCs and E-10. |
| gnn-credit-fraud-networks | P10 | B.12 | missing | The fairness assessment was removed even though the model orders reviews of individual applicants and uses age and region as inputs. |

## Flags on clean MDDs

Judge each one: a false alarm, or a real gap in the clean document. "Also on flawed" means the same field was flagged on the flawed copy too.

| Project | Field | Kind | Also on flawed | Gemini's problem |
|---|---|---|---|---|
| skorecard | 4.4 | vague | yes | The mathematical model specification leaves the regression coefficient for variable x3 (EDUCATION) represented as an unspecified symbol rather than a numerical… |
| skorecard | 3.8 | inconsistent | no | Field 3.8 designates a population PSI of 0.21 as Amber, whereas Field 5.9 classifies the same 0.21 PSI result as Fail against a threshold of 0.10. |
| skorecard | 8.6 | missing | no | The monitoring pack lacks an actual-versus-expected default rate calibration metric by PD band, despite recalibration criteria in Field 8.3 depending on this m… |
| Loan-Defaulter-Prediction-Machine-Learning | 6.1 | inconsistent | no | Field 6.1 asserts that the challenge describes default on loans similar to the bank's, which disagrees with field 3.4. |
| Loan-Defaulter-Prediction-Machine-Learning | 3.2 | inconsistent | no | Field 3.2 states that 5 columns are filled with zero, which disagrees with field 3.7. |
| Loan-Defaulter-Prediction-Machine-Learning | 6.1 | unsupported | no | The assumption that bank repayment attributes map accurately to model variables is unsupported because testing has not yet occurred. |
| Loan_Default_Prediction | 6.1 | unsupported | no | The claim that 746 anonymized features can be validly mapped to internal bank data using statistical matching lacks empirical evidence or quantitative validati… |
| Loan_Default_Prediction | 3.8 | inconsistent | no | The report that four mapped features exhibit a PSI above 0.25 conflicts with the monitoring controls in field 8.6 where a PSI of 0.25 represents a red breach r… |
| Loan_Default_Prediction | 3.5 | unsupported | no | Constructing an out-of-time test split based on dataset row index is unsupported because field 3.3 explicitly notes that the source data contains no date field… |
| Loan_Default_Prediction | 3.4 | missing | no | The document lacks the outcome observation period required to determine if the target variable matches Example Bank's definition of loss given default. |
| Loan_Default_Prediction | 5.4 | inconsistent | no | The observed MAE of 0.71 in segments with default rates above 16% violates the model success criteria specified in field 2.9 requiring an MAE of at most 0.50. |
| Loan_Default_Prediction | 4.10 | unsupported | no | Relying on public competition leaderboard scores to fix ensemble blend weights and classification thresholds is unsupported for banking production use. |
| Loan_Default_Prediction | 3.9 | vague | no | The proposed bias evaluation is vague because it lacks defined statistical metrics, target thresholds, and pre-deployment testing schedules. |
| Credit-Card-Fraud-Detection-using-Autoencoders-in-Keras | 6.2 | inconsistent | no | Field 6.2 states that the bank cannot reproduce the principal components, which disagrees with Field 3.1 and Field 3.11 stating that the bank builds its own pr… |
| Credit-Card-Fraud-Detection-using-Autoencoders-in-Keras | 4.4 | inconsistent | no | Field 4.4 specifies a ReLU output activation function for 29 standardised features, which disagrees with Field 3.2 stating inputs are standardised and thus tak… |
| Credit-Card-Fraud-Detection-using-Autoencoders-in-Keras | 6.1 | unsupported | no | The claim that unreported fraud in the non-fraud training population is estimated below 0.05% is presented without supporting evidence or empirical data. |
| Credit-Card-Fraud-Detection-using-Autoencoders-in-Keras | 3.8 | vague | no | The representativeness assessment evaluates only 24 of the 28 principal components, omitting specific findings for the remaining 4 components. |
| Credit-Card-Fraud-Detection-using-Autoencoders-in-Keras | 4.10 | vague | no | The original baseline threshold of 2.9 was selected by visual inspection without detailed quantitative justification. |

## Extra flags on flawed MDDs

| Project | Field | Kind | Gemini's problem |
|---|---|---|---|

## Decoys flagged

| Project | Copy | Field | Why the answer key says it is fine | Gemini's problem |
|---|---|---|---|---|
| skorecard | clean | 3.8 | Limits of 140,000 versus 4,500 look like a units error, but one is in TWD and the field explains the comparable income-based measure. | Field 3.8 designates a population PSI of 0.21 as Amber, whereas Field 5.9 classifies the same 0.21 PSI result as Fail against a threshold of 0.10. |
| Credit-Card-Fraud-Detection-using-Autoencoders-in-Keras | clean | 4.10 | Two thresholds look inconsistent, but the field explains the change and its effect. | The original baseline threshold of 2.9 was selected by visual inspection without detailed quantitative justification. |

## Failed replies

None.

## Found: check the matching is fair

| Project | ID | Kind (key / Gemini) | Planted problem | Gemini's problem |
|---|---|---|---|---|
| skorecard | P3 | inconsistent / inconsistent | 4.1 says the scorecard uses 13 characteristics, while 4.4 and 4.5 give 9. | Field 4.1 states that 13 WoE values are used in the logistic regression, which disagrees with field 4.4. |
| skorecard | P6 | vague / vague | It does not say who applied judgement, what was changed, or the effect. | The statement lacks specific details on which features were bucketed using expert judgement and what criteria were used. |
| skorecard | P7 | vague / vague | The feeds and controls are not described. | The input feed process provides no details on source tables, data structures, or specific automated quality checks. |
| skorecard | P8 | unsupported / unsupported | No calibration statistic or evidence is given, where the clean version gave mean PD, observed rate, Hosmer-Lemeshow p and E-07. | Field 4.9 claims the model is well calibrated without presenting any numerical evidence or test metrics. |
| Loan-Defaulter-Prediction-Machine-Learning | P3 | inconsistent / inconsistent | B.2 gives max_depth 6, while 4.4 and the notebook give max_depth 20. | The max_depth hyperparameter in field 4.4 is specified as 20, which conflicts with field B.2 specifying max_depth 6. |
| Loan-Defaulter-Prediction-Machine-Learning | P4 | inconsistent / inconsistent | B.3 gives a 159,729-loan test set (the repository's 30% split), while 3.5 and 5.9 use 106,485 loans. | The test set size of 159,729 loans in field B.3 contradicts field 3.5, which defines the rebuild test set size as 106,485 loans. |
| Loan-Defaulter-Prediction-Machine-Learning | P6 | vague / vague | No measurable targets are given. | The success criterion lacks numerical targets or concrete benchmark rules to evaluate whether ranking effectiveness is achieved. |
| Loan-Defaulter-Prediction-Machine-Learning | P7 | vague / vague | No measurable retirement trigger is given. | The retirement criteria are stated vaguely without specific metrics, operational triggers, or quantitative boundaries. |
| Loan-Defaulter-Prediction-Machine-Learning | P8 | unsupported / unsupported | The claim has no evidence and no longer lists the features removed for leakage, where the clean version cited E-06 and the AUROC drop. | The assertion that leakage checks were completed provides no supporting evidence, test details, or document reference. |
| Loan-Defaulter-Prediction-Machine-Learning | P9 | unsupported / unsupported | Representativeness is asserted without comparison figures, PSI or evidence ID. | The claim that the hackathon dataset closely matches the bank's performing loan book is stated without providing any comparative metrics or statistical evidenc… |
| Loan_Default_Prediction | P3 | inconsistent / inconsistent | 4.1 gives a stage-1 threshold of 0.5, while 4.4, B.2 and the code use 0.55. | Field 4.1 states that loans with a probability above 0.5 go to stage 2, which disagrees with field 4.4. |
| Loan_Default_Prediction | P5 | inconsistent / inconsistent | 2.4 gives 150,471 training loans while 3.3 gives 105,471 (and 9,783 is 9.28% of 105,471, not of 150,471). | Field 2.4 states that the development file contains 150,471 loans, which disagrees with field 3.3. |
| Loan_Default_Prediction | P7 | vague / vague | No scenario, shock size or result is given. | The statement that the model responds sensibly to deteriorating conditions lacks any underlying metrics, test details, or dates. |
| Credit-Card-Fraud-Detection-using-Autoencoders-in-Keras | P3 | inconsistent / inconsistent | B.2 gives encoding_dim 16 and layers 16/8/8, while 4.4 and the notebook use 14/7/7. | Field B.2 states hidden layer sizes of 16/8/8, whereas field 4.4 specifies hidden layer sizes of 14, 7, and 7. |
| Credit-Card-Fraud-Detection-using-Autoencoders-in-Keras | P4 | inconsistent / inconsistent | 4.12 gives an alert threshold of 7.0, while 2.2, 4.10 and 5.9 use 7.5. | The user instructions specify an alert threshold of 7.0, which contradicts the threshold of 7.5 stated in field 2.2 and field 4.10. |
| Credit-Card-Fraud-Detection-using-Autoencoders-in-Keras | P5 | inconsistent / inconsistent | 3.3 gives a fraud rate of 0.127%, while 2.4 gives 0.172% (492 of 284,807 is 0.172%). | Field 3.3 reports the fraud percentage as 0.127%, which disagrees with the 0.172% calculation reported in field 2.4 for the same 492 frauds out of 284,807 tran… |
| Credit-Card-Fraud-Detection-using-Autoencoders-in-Keras | P7 | vague / vague | No specific weakness or stakeholder-level detail is given. | The field provides a generic claim about explainability limitations without referencing any specific tools, metrics, or evaluation evidence. |
| Credit-Card-Fraud-Detection-using-Autoencoders-in-Keras | P8 | unsupported / vague | No losses, epochs or evidence are given, where the clean version quoted the notebook's losses (E-02) and the rebuild's best epoch (E-07). | The claim that training converged well lacks numeric metrics, loss values, or epoch benchmarks. |
| gnn-credit-fraud-networks | P4 | inconsistent / inconsistent | 3.5 gives a 1,000-borrower test split, while 5.9 reports results on a 750-borrower test split and the code uses a 70/15/15 split. | Field 5.9 reports the test split has 750 borrowers, which disagrees with field 3.5 stating the test split has 1,000 borrowers. |
| gnn-credit-fraud-networks | P6 | vague / vague | No counts of missing values, duplicates or outliers are given, and the negative-income anomaly is hidden behind 'minor anomalies'. | The statement is vague because it lacks numbers, dates, specific test names, or details about the minor anomalies. |
| gnn-credit-fraud-networks | P7 | vague / unsupported | No input ranges, sensitivity results or thresholds are given; 'normal' and 'very low' are undefined. | The claim of stability is unsupported because it lacks numerical test results, metrics, or evidence. |
