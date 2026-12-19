> Current update: PS1_1.pdf is now present and has been read (both pages). Its constraints agree with the master prompt. References below to the missing statement describe the earlier inspection. Core datasets remain unavailable. See runtime_delivery.md for current implementation.

# Requirements and source status

Source inspected: the user-supplied ?MISSION 01 ? THE FIRELINE? implementation brief, sections 1-17. The separately referenced official competition problem statement was not supplied. This document is a provisional interpretation of the brief, not verified competition compliance. No datasets or existing repository files were present.

Mandatory constants: 64 x 64 cells, 100 m per cell, 600 seconds per simulation step. Each cell is 1 hectare / 0.01 km^2; total domain is 40.96 km^2. These constants are implemented in backend/config.py. No simulator exists yet.

Current authorization: Phase 0 plus actual-data Phase 1 if possible, otherwise only loading/validation infrastructure and labelled development fixtures. Stop before Phase 2 pending approval. No frontend work.

## Acceptance rules

- Core data must be used when supplied; supplementary historical records cannot replace it.
- Offline computational execution, reproducible seeds, limited resources and fair comparisons are compulsory.
- Training requires appropriate observed labels. Synthetic fixtures do not establish prediction skill.
- All missing data, transformations, exclusions, units, georeferencing and assumptions must be explicit.
- No performance metric is considered achieved before measurement.
- See requirements_traceability.md for planned sources, tests and measures for every substantive brief requirement.
