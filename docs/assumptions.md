> Current update: PS1_1.pdf is now present and has been read (both pages). Its constraints agree with the master prompt. References below to the missing statement describe the earlier inspection. Core datasets remain unavailable. See runtime_delivery.md for current implementation.

> Updated runtime: see [runtime delivery](runtime_delivery.md) and [executable API guidance](runtime.md). Phase 0/1 implementation-status claims below are historical; current executable schemas are available at /docs.

# Assumptions and limitations

1. The supplied brief is the provisional source of requirements. A separate official problem statement is referenced but unavailable; compliance cannot be certified.
2. No actual datasets, metadata, labels or frontend files are available. No trained model, simulation, optimisation, API server or scientific performance results exist.
3. The internal CSV contract is an integration interface only. Real adapters and formats will be chosen after inspection.
4. Fixture row/column indices are not georeferenced. No latitude/longitude origin or CRS is invented. The fixed resolution is 100 m; grid mapping requires source georeferencing later.
5. Environmental units and bounds must be supplied explicitly; validation cannot verify whether an author's declaration is true. Timestamp offsets are required; parsed instants are UTC. No temporal resampling occurs.
6. All invalid records block loading; reports count issues without dropping or fixing records. Nullable fields remain None. Duplicate handling and imputation are intentionally deferred to data-specific policies.
7. Synthetic provenance is explicit and refused by the normal loader without opt-in. Declarations are not an authenticity mechanism. Fixture fields must not be treated as observed measurements or labelled targets.
8. Weather direction convention, fuel units and moisture definition, physical rate calibration, operational resource units/refill rules, and containment definition require later documented choices.
9. Planned containment metric: first step with no burning cells and no scheduled future ignition within the scenario horizon, otherwise censored/null. Burned area should count unique ever-burned cells, including suppressed cells that previously burned.
10. The draft API describes future behaviour only. Route names, request validation and concurrency are not implemented or tested.
11. Memory-based CSV validation is suitable for small inputs; full-scale format/size support is unresolved. No dependency installation or internet access is needed for the tested fallback.
12. Stop after current Phase 0 and limited Phase 1 work. User approval is required before Phase 2 under brief section 17.
