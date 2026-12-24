# Final machine checklist

This local checklist is not the organisers' evaluator.

| ID | Status | Requirement | Evidence / limit |
|---|---|---|---|
| F-01 | PASS | Simulation environment: 64 × 64 spatial grid. | Blackout terrain normalizes to 4096 unique cells; report data_audit.json. |
| F-02 | PASS | Spatial resolution: 100 metres per cell. | Grid and CELL_SIZE_M constants are 100; local-coordinate data inspected. |
| F-03 | PASS | Simulation interval: 10 minutes. | Blackout checkpoints convert cutoff_step × 10 to minutes. |
| F-04 | PARTIAL | Mandatory utilisation of core simulation datasets. | Main Fireline simulation is not wired to the official core datasets. |
| F-05 | PARTIAL | Core simulation must function without continuous internet connectivity. | No network-disabled end-to-end run was performed; external imagery may require connectivity. |
| F-06 | PARTIAL | Compare baseline and optimised intervention scenarios under identical initial conditions using measurable performance indicators. | This audit has not rerun the complete multi-seed A–D comparison yet. |
| F-07 | PARTIAL | Develop a predictive model capable of estimating wildfire ignition probabilities, propagation patterns and vulnerable regions under changing environmental conditions. | Blind scenario truth is not used for evaluation and no blind accuracy is claimed. |
| F-08 | PARTIAL | Simulate and coordinate multiple firefighting units while accounting for movement constraints, operational capacity and cooldown periods. | This audit did not independently simulate the full sequence of resource-state transitions against every official operational rule. |
| F-09 | PARTIAL | Core simulation must function without continuous internet connectivity. | External imagery code exists and no isolated-network test was run. |
| F-10 | PARTIAL | The system must integrate Physics-Based Simulation, Predictive AI, Multi-Agent Coordination and Resource Optimisation to identify vulnerable regions, forecast fire progression and dynamically coordinate simulated firefighting operations. | Main simulation uses synthetic fixtures; the evaluated Blackout model is a separate pipeline. |
| F-11 | PARTIAL | Participants must process the provided multi-source datasets, address data inconsistencies and develop a reliable computational environment for wildfire simulation and containment. | Core Fireline runtime still loads synthetic_grid.csv. |
| F-12 | PARTIAL | Handle missing values, duplicate records, inconsistent measurements and heterogeneous data formats. Perform necessary feature engineering and spatial-temporal integration. | Full integration of the core dataset into the main simulation is not complete. |
| F-13 | PARTIAL | Model dynamic fire propagation considering terrain elevation, slope, vegetation density, moisture, wind direction and weather conditions. | Main simulator is synthetic and full official-data coupling is not demonstrated. |
| F-14 | PARTIAL | Develop intelligent containment strategies that prioritise high-risk regions and optimise the allocation of limited firefighting resources. | Assignment flags and unique targets were checked, but a complete replay of all official operational transitions was not performed. |
| F-15 | PARTIAL | Visualise wildfire progression, predicted risk zones, firefighting unit movements and containment operations. | Deployed page was not inspectable by the available web tool; full control-by-control visual review is incomplete. |
| F-16 | PARTIAL | Accuracy and consistency of simulation logic; resource allocation and coordination efficiency; total burned area and containment time; resource consumption and unit travel distance; adaptability to changing environmental conditions; functional implementation and technical understanding. | This audit did not regenerate the entire multi-seed comparison suite or validate every official evaluation parameter. |
| F-17 | PARTIAL | Expected deliverables: functional wildfire simulation and decision-support platform; reproducible data preprocessing and predictive modelling pipeline; interactive simulation and resource management interface; quantitative comparison of baseline and optimised scenarios; source code and technical documentation explaining methodologies, assumptions and limitations. | Clean-environment and offline delivery are not completely verified; submission requirements beyond the supplied brief are unavailable. |
| F-18 | PASS | Software-based solutions only. | Inspected application is software; no physical hardware dependency found in the project. |
| B-01 | PARTIAL | Reconstruct the hidden wildfire state from incomplete and conflicting observations. | No separate hidden-state classification report is provided for blind scenarios. |
| B-02 | PARTIAL | Detect and manage unreliable multi-source data under changing environmental conditions. | No independent ground-truth reliability validation for blind cases is available. |
| B-03 | PASS | Estimate cell-level fire probabilities and forecast newly affected areas over the next 30 and 60 minutes. | 40,960 rows; required probability categories checked over all rows. |
| B-04 | PASS | Use the labelled CAL01 scenario for development; process BLIND01 and BLIND02 at the supplied checkpoints. | Output contains only BLIND01/BLIND02 and archive checkpoint set. |
| B-05 | PASS | At each checkpoint, only packets available by that simulation step may be used. The event step represents measurement time; the available step represents arrival time. | All feature/weather paths filter available_step <= cutoff; future-packet mutation regression test is present. |
| B-06 | PARTIAL | Existing firefighting units and their operational constraints remain unchanged. | The audit did not independently replay every resource-state transition against all official operational rules. |
| B-07 | PARTIAL | Core execution must function offline. | External imagery code exists and no isolated-network test was run. |
| B-08 | PASS | Synthetic benchmark only. | No blind truth in output; docs and reports label synthetic provenance. |
