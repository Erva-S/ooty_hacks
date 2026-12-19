SYNTHETIC DEVELOPMENT FIXTURE ONLY

Run `python -m backend.data.fixtures.generate` from the repository root.
The generated 4096 rows form an invented 64 x 64 index grid. Geometry is 100 m per cell; there is no geographic origin, CRS, timestamp, vegetation interpretation, or wildfire label. Fuel and moisture fractions are invented test fields, not inferred provided-dataset schemas. They do not encode a validated physical fuel model.

Seed 2026 fixes the random fixture values. The loader rejects synthetic provenance unless explicitly allowed. Never use this fixture as evidence of predictive accuracy or dataset compliance. Provenance is a declared contract, not an authenticity guarantee.
