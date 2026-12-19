> Updated runtime: see [runtime delivery](runtime_delivery.md) and [executable API guidance](runtime.md). Phase 0/1 implementation-status claims below are historical; current executable schemas are available at /docs.

# Adaption Labs integration

Status: design and read-only verification complete; processing integration not implemented. Continue the existing Phase 1 fallback. Actual Adaption Labs participation is mandatory and distinct from runtime adaptive intelligence.

## Current status and actual evidence

Phase 0 documentation and the Phase 1 loader/validation/synthetic-fixture fallback exist. Real-data Phase 1 and Phases 2-9 are blocked or unimplemented. No executable simulator, model, adaptive controller or agent coordinator exists yet; retain those planned responsibilities.

Inspection found only README.md in backend/data/raw/. The available fixture contains 4096 invented rows with row, col, elevation_m, fuel_fraction and moisture_fraction. It lacks observed labels, timestamps and CRS. It is not suitable for real wildfire training or evidence of mandatory dataset use.

On 2026-12-19, actual configured mcp__adaption calls succeeded:
- list_datasets({}): {"datasets":[],"next_cursor":null}.
- list_training_models({}): 17 entries; Gemma, GPT-OSS, Llama, Mixtral, Nemotron and Qwen families, with model-specific method and training-type support.
- search_docs: documentation results on column selection and AutoScientist.
Exact arguments and responses are in adaption_connection_evidence.json. Earlier plugin connectivity was also verified; this check used the configured MCP namespace directly.
No imports, uploads, adaptations, augmentation, generation, training or estimates were invoked. No project remote dataset/experiment IDs or model results exist.

Regression verification: python -m pytest backend/tests -q returned 26 passed in 0.98s.

## Capabilities and suitability

| Actual exposed tools | Capability | Recommendation |
|---|---|---|
| import_dataset; create_dataset_upload; complete_dataset_upload | Import URLs or local tabular files, raw/adapt modes | After approval, upload only an eligible training subset; import can initiate processing |
| run_dataset_adaptation | Prompt/completion/context/image/chat mappings, deduplication/rephrasing recipes and output controls | Conditional pilot for suitable actual data; not a substitute for numerical/geospatial cleaning |
| augment_dataset; expand_dataset | Curated domain/general rows, generated similar rows, translation/localization | Optional separate arm with synthetic provenance, not invented observations |
| generate_dataset; list_invent_domains | Invent instruction/preference data from descriptions or taxonomy | Potential supplementary narrative scenarios or explanation examples, never ground-truth fire labels |
| recommend_autoscientist_hyperparameters; create_autoscientist_run | Instruction/alignment/decision training, model-specific LoRA/full, iterations and warm starts | Auxiliary task only if actual data justifies it; retain conventional numerical ML for primary risk |
| get_dataset/status/evaluation; download/export tools; get_autoscientist_run | Inspect and retrieve outputs | Record real IDs/results and verify downloaded artifacts after approval |

Decision-model support does not itself establish numerical wildfire suitability. Do not serialize numerical features into prose merely to force LLM use. The current documentation does not guarantee preservation of measured values or labels. No exposed general-purpose Random Forest/XGBoost training tool was identified.

Sources returned through MCP:
- https://docs.adaptionlabs.ai/adaptive-data/select-columns/
- https://docs.adaptionlabs.ai/autoscientist/overview/
- https://docs.adaptionlabs.ai/runbooks/train-with-autoscientist/

Prefer current tool schemas/documentation over older skill examples: current alignment documentation describes DPO by default with an optional SFT/DPO split.

## Proposed meaningful contribution

With only the current fixture, no scientific processing job is justified. Once mandatory real data arrives:
1. Audit features, labels, prediction-time availability, units, CRS and timestamps.
2. For numerical tables/rasters, use deterministic preprocessing and baseline/RF/XGBoost. Only pilot an Adaption transformation with a verifiable compatible output and scientific benefit. If none is suitable, report the mandatory platform requirement as unresolved instead of fabricating compliance.
3. If incident narratives or annotations exist, assess training-only text normalization or a supervised auxiliary text task. Preserve observations and labels. Any text-derived predictor needs a fixed local inference transformation using only available inputs; otherwise keep it outside the core risk pipeline.
4. Invent may propose narrative stress cases, later converted into reviewed, bounded scenario parameters. Generated scenarios cannot validate real wildfire accuracy.
5. AutoScientist is conditional on an evidenced auxiliary need and local inference feasibility; checkpoint downloads alone do not establish CPU suitability.

Adaption runs only during preparation. Accepted artifacts are downloaded, validated and consumed locally. No platform calls enter simulation steps, prediction, suppression, agent coordination or feedback.

## Provenance and validation safeguards

Preserve mandatory originals and their hashes in existing raw storage. Split before any cloud operation; never upload held-out validation/test data or labels. Export only an approved training derivative.

Future run manifests must contain source hashes, stable source row IDs, parent lineage, origin (observed/generated), transformation, units/CRS/times, split hash, exact recipes/tool arguments, actual dataset/experiment IDs, approval/budget reference, returned costs, artifact hashes, timestamps, versions and rejection counts. Exclude secrets and expiring signed URLs.

Use a companion row-level lineage manifest: the existing real/synthetic contract alone cannot describe mixed derivatives. Check protected measurements, labels, location, units and time against originals; reject unauthorized changes or untraceable rows. Never join by output row position. Record every exclusion. Keep variants in distinct files under existing data/processed/; generated observations must never be marked real.

## Quantitative original-versus-processed comparison

Define observed target, forecast horizon and spatial/event/time grouping first. Freeze an observed validation set V and final test T; record hashes. Group related events and derived rows together and apply appropriate temporal/spatial separation. V remains untouched by adaptation, augmentation, calibration and tuning; T stays sealed until final selection.

Use inner grouped/temporal folds within training R for tuning, threshold choice and calibration. Process only each inner training fold, not full R before cross-validation. After settings are fixed, construct full-R variants:
- O: original training records with necessary deterministic cleaning.
- P: accepted Adaption-processed training records.
- G, optional: P plus explicitly generated rows, including a size-matched control to isolate extra volume.

For the primary O/P comparison, hold numerical features, estimator/hyperparameters, seeds and training budget fixed. Evaluate identical V rows with the same inner-selected threshold. Do not regenerate observed labels. If text is involved, require a predeclared leakage-free common feature/inference interface; otherwise the numerical comparison remains blocked.

Primary metric: PR-AUC with prevalence. Also precision, recall, F1, ROC-AUC, Brier score, confusion matrix, latency, training time, rejection rates and actual credits. Undefined one-class metrics are null with reasons. Report seeds 1-5 individually and mean/std, paired differences and 95% event/spatial-block bootstrap intervals. Define useful improvement and acceptable calibration/runtime regressions before viewing V; thresholds depend on actual data. Report failures and negative results. Do not tune recipes repeatedly on V.

Machine-readable JSON/CSV results must include split/artifact hashes, variant, estimator/configuration, seed, provenance and metrics. Platform quality scores or AutoScientist win rate are not substitutes for held-out wildfire metrics.

Later, cross O/P risk models with existing planned A-D firefighting strategies. Keep initial states, ignition/weather schedules, budgets and indexed random inputs identical. This separates platform-data benefit from runtime-adaptation benefit. Measure area, containment censoring, resources, travel and adaptation latency.

## Module impact and implementation sequence

| Area | Planned changes |
|---|---|
| Existing config, fixture generator, audit CLI and tests | Remain unchanged |
| Existing contracts.py/audit.py | Later add companion lineage validation/protected-field checks, maintaining compatibility |
| Proposed preprocessing/adaption_io.py | Training-only export and verified local result import; no automatic paid jobs |
| Planned integrate.py/features.py | Stable-ID joins, explicit data variants and train-fitted transforms |
| Planned models/train.py, validate.py | Paired O/P experiments, shared splits, leakage checks and result exports |
| Planned models/predict.py | Local artifacts only |
| Planned evaluation/benchmark.py | Separate dataset comparison from A-D runtime ablation |
| Planned simulation, agents, adaptation modules | Retain physics, resource constraints and adaptive coordination |
| Frontend/API | No frontend changes; later backend metadata may expose artifact provenance |

Continue Phase 1 with actual data audit, suitability assessment and frozen splits. Present a concrete training-only pilot, row count, operations, protected fields, estimate and budget for approval before import or processing. Extend Phase 3 with O/P experiments, Phase 7 with crossed ablations, and Phase 9 with lineage and disconnected execution checks. Phase 2's prior approval gate remains; this task authorizes inspection/planning.

## Credits, manual inputs and blockers

No project-specific estimate is available because no eligible data, remote ID or row selection exists. The live adaptation description quotes 1 credit per 100 rows per expansion block; this is a component rate, not a full job quote. Base charges, rounding, Invent/training cost and account limits remain unknown. No credit-consuming operation was invoked.

Required inputs: official statement, mandatory datasets/data dictionary, units/CRS/time/label semantics, permission to transfer a selected training subset, and a spending cap for a concrete approved pilot. MCP configuration changes are not currently needed.

## Verification steps

Already verified: live read-only MCP responses and 26 existing tests.
Run: python -m pytest backend/tests -q

Future tests: held-out hash preservation and export exclusion, split disjointness including parent lineage, protected-value equality, stable-ID joins, rejection of missing lineage, explicit generated origin, identical O/P configurations/evaluation rows, artifact schema/hash verification and runtime with network disabled. Mock tests verify interfaces only. Completion requires an approved real run, returned IDs, downloaded artifacts and measured results; none is claimed now.

## Executed estimate update

Actual generate_dataset estimate-only call for 100 supplementary synthetic wildfire scenario proposals returned estimated_credits=10. No launch occurred. Exact request/response: adaption_invent_estimate.json. Numerical acceptance gate: backend/evaluation/scenario_schema.py. Proposed benefit: broaden locally simulated stress cases; generated cases are never observed wildfire labels. Approval is required before generation.
