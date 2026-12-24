# Final scientific limitations

- Existing CAL01 metrics were preserved and independently rerun twice. Forecast CSV SHA-256: `6eec059e9b56cf3473a93055de212d0b988eff6a39157fb9ed7a0858cc347ea1`; dispatch plan SHA-256: `cd0065f62e48c3e160c55cfb8f946a40938c0beb6d964d8a499097dc7eb93395`. No hidden evaluation labels were accessed and no benchmark-targeted tuning was performed.
- Rare +30m/+60m target recall remains 0.0100/0.0431 at threshold 0.50; F1 is 0.0197/0.0780. PR-AUC is 0.1751/0.2951. The fixed threshold misses most rare positive events.
- In the 33 matched synthetic B/D pairs, D burned 3.13% more area (2.9091 ha B, 3.0000 ha D), failing the burned-area reduction criterion. Among 32 contained pairs, containment was 6.03% faster (2175s vs 2043.75s); travel was 30.37% lower (3921.21m vs 2730.30m). One pair was uncontained for both and excluded from containment averages. These are small synthetic samples (11 scenarios, 3 seeds each), not real-world effect estimates.
- Independent air quality and Natural Earth data validate only generic ingestion/provenance/geospatial software behavior. They provide no wildfire forecasting or containment evidence.
- Generic CSV upload accepts wrong schemas, invalid coordinates, out-of-order timestamps, delayed/contradictory rows, and duplicate IDs. Duplicate source headers are silently mangled by pandas. Empty/malformed files are rejected. These are real validation gaps.
- `/api/simulation/start` constructs a Session without enabling official weather/resource baseline flags, unlike the singleton in `backend/main.py`; official baseline selection is therefore inconsistent across runtime paths.
- Full browser interactions and clean network-isolated execution were not independently run. An organizer-authorized held-out benchmark is an external dependency for stronger generalization claims.


## Criterion 4 verification update

Three isolated regression tests now verify no-observation uncertainty, causal exclusion of delayed observations, and conflict detection/uncertainty escalation. These checks improve software evidence but do not calibrate uncertainty as a probability. Frontend copy clarifies that Confidence Lens shading is heuristic. Full browser interactions remain unverified.
