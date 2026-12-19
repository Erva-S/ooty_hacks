> Updated runtime: see [runtime delivery](runtime_delivery.md) and [executable API guidance](runtime.md). Phase 0/1 implementation-status claims below are historical; current executable schemas are available at /docs.

# Architecture

## Implemented boundary

backend/config.py fixes geometry and timestep. backend/preprocessing/contracts.py declares a strict, versionable-in-source internal CSV schema using Pydantic. audit.py reads bytes without modifying inputs, fingerprints bytes and schema, parses explicitly declared types, and reports validation issues. load_csv fails closed and requires explicit synthetic opt-in. The CLI writes a JSON audit outside input directories; no processed environmental dataset is produced. Fixture generation lives under data/fixtures, separate from raw and processed.

CSV is a deliberately limited transport for testing contracts, not an assumption about provided source formats. CRS text is recorded, not validated by a geospatial engine. Unit text is required, not automatically converted. Large dataset streaming, raster ingestion and source-specific measurement semantics are deferred until the data justifies them.

## Planned computational components

Data adapters -> validated source tables/rasters -> aligned 64 x 64 snapshots -> feature views -> forecasting -> constrained assignment -> agent execution -> synchronous fire update -> outcome feedback. API depends on these services; computational services do not depend on FastAPI.

- preprocessing/{clean,integrate,features}.py: immutable raw lineage, explicit cleaning policy, documented reprojection/resampling, no fabricated weather; train-fitted transformations separated from simulation field preparation.
- simulation/{grid,state,physics,fire_engine,weather}.py: typed snapshot and cell states, fuel/intensity/suppression/burn history; stochastic synchronous CA. Candidate hazard formulation p = 1 - exp(-rate_per_second * 600), with nonnegative rate and documented wind/slope/fuel/moisture modifiers. This is a planned physically motivated model, not validated wildfire science.
- models/{train,predict,validate,online_learning}.py: observed-label eligibility gate; baseline, Random Forest and XGBoost with group/time validation; offline serialized preprocessing and estimator. Without labels, explicitly identified physics forecasts rather than trained probabilities.
- agents/{firefighter,pathfinding,coordinator,resources}.py: FSM, terrain-weighted A*, movement budget in metres per step, safe adjacency for suppression; finite consumables/refill policy. Hungarian assignment masks infeasible pairs and allows idle dummy targets.
- adaptation/{controller,drift_detector,feedback,strategy}.py: observe/predict/optimise/execute/evaluate/adapt; isolated forecast copies and RNG streams, target hysteresis, event ledger and delayed-outcome scoring. Optional supervised incremental updates need observed labels and holdout degradation safeguards.
- evaluation/{scenarios,baseline,optimized,metrics,benchmark}.py: A-D comparisons use immutable initial snapshots and indexed shared random fields. C and D share optimiser and budgets; C freezes environmental planning inputs and does not perform adaptive reprioritisation, while both retain mandatory route/resource safety checks. D refreshes inputs and triggers reassignment. The precise ablation semantics must be tested and documented before claiming adaptive benefit.
- api/{routes,schemas,websocket}.py and main.py: serialized commands to a session service, coherent revisioned snapshots, bounded client queues. Explicit stepping initially; no implied wall-clock simulation loop.

## Decisions

Keep documentation at repository-root docs/ to avoid duplicated specifications. Create future modules only when implemented. Current runtime requires only Pydantic and standard-library CSV; numerical/ML/geospatial dependencies arrive with their phases. No frontend files are created. No external service is required for current execution.

## Adaption Labs preparation boundary

See [Adaption integration](adaption_integration.md). Actual platform integration is required separately from adaptive intelligence. Plan approval-gated training-only preparation, verified local artifacts and conventional numerical ML. No cloud dependency enters core simulation, agents or runtime adaptation. Integration is proposed, not implemented.
