# ML model research and independent holdout plan

## Decision

Do not replace the submitted model or revise the reported score based on the current evidence. The known CAL01 data have already informed and evaluated the current model; reusing those same checkpoints to search model settings and then calling the resulting number independent would create optimistic selection bias. The two BLIND scenarios must remain label-free. The supplemental air-quality, weather and geospatial datasets in the attached research brief are appropriate for software/data-path checks, not for wildfire label training or fire-forecast claims.

## Current model and observed issue

The model is a causal feature pipeline with a logistic head and a small residual histogram GBDT in `backend/blackout/engine.py`. Four outcomes are modeled. The existing report records +30m and +60m rare-target recall of 0.0100 and 0.0431 at a 0.50 cutoff. That is a low-recall operating point, not proof that a different model will improve the result. Lowering a threshold may raise recall while adding false alarms; it does not create a verified improvement by itself.

## Research-backed next experiment

1. Ask the organizers for an authorized held-out synthetic set or a written submission/evaluation schema. Keep BLIND01/BLIND02 untouched.
2. If allowed, define a pre-registered candidate comparison: current model; class-weighted logistic/boosted baseline; and a low-complexity tree ensemble. Keep features and training cutoffs causal and compare by scenario/checkpoint, not randomly split cells.
3. Fit model parameters only on training folds. Select operating thresholds and fit a probability calibrator on separate validation folds. Do not calibrate on predictions from the same examples used to fit the base model. Evaluate once on the authorized holdout.
4. Report PR-AUC, recall, precision, F1 at a declared operational threshold, Brier/log loss, calibration error, and false-alert load. Include scenario-level uncertainty intervals. Show tradeoffs and retain all prior benchmark results as a separate baseline.
5. Promote a candidate only if the organizer holdout supports the change and all causal, resource, reproducibility, and frontend evidence is rerun. A perfect checklist score still requires evidence for non-model requirements and cannot be achieved by changing the classifier alone.

Class weighting or resampling may improve minority-class recall, but changes the training distribution and can make raw probabilities poorly calibrated. Therefore calibration and threshold choice must use separate held-out predictions. The scikit-learn calibration guidance explicitly warns against fitting a calibrator on the same data as its base estimator; its time-series split guidance also warns against training on future data and testing on the past. See the linked primary documentation in the review response.

## Current score boundary

The current fixed checklist score remains 80.7%; Criterion 4 is 66.7%; official traceability is 21/26 fully passing. The measured B/D burned-area result remains a failure (+3.13% for D), and cannot honestly be switched to PASS without a new, predeclared official evaluation that satisfies the requirement. Dataset-validation rows, interface/browser rows, scientific report evidence, and the five partial official requirements are not fixed by model changes alone.

## Evidence and external dependency

The attached public-datasets brief recommends separating official competition data, public supplementary validation, and derived software fixtures, and specifically recommends requesting an organizer-authorized held-out benchmark rather than substituting a real-world fire dataset. That separation is followed here. Until the organizer provides a suitable holdout or schema, an independent claim that a replacement model improves wildfire performance remains blocked.
