# Independent supplementary dataset validation

These datasets were downloaded from their named primary sources and stored under `audit/supplementary/data/`, separate from the official BLACKOUT inputs. They were inspected for archive integrity, package layout, schema and missingness. They are used only as external ingestion, provenance and visualization fixtures; none is a wildfire forecast or containment benchmark.

| Dataset | Source and license | Inspected package facts | Use / qualification |
|---|---|---|---|
| UCI Air Quality (ID 360) | [UCI repository](https://archive.ics.uci.edu/dataset/360/air%2Bquality), DOI 10.24432/C59K5F; page lists CC BY 4.0, while its descriptive text also says research use only/commercial excluded. Resolve that license ambiguity before redistribution. | ZIP includes CSV and XLSX. CSV is semicolon-delimited; naïve comma parsing produces one column. Correct delimiter produced 9,471 parsed rows, 17 columns including two trailing unnamed columns, and 20,652 parsed missing cells. Repository describes 9,358 instances/15 attributes: packaging/blank-row and column discrepancies require normalization and should be retained in provenance. | Delimiter, schema drift, missing value and source metadata checks only. |
| Beijing Multi-Site Air Quality (ID 501) | [UCI repository](https://archive.ics.uci.edu/dataset/501/beijingmultisiteairqualitydata), DOI 10.24432/C5RK5G; CC BY 4.0. | ZIP includes 12 station CSVs; aggregate observed 420,768 rows, 18 columns, 74,027 missing cells, 12 station labels. Main archive filename gives 2013-03-01..2017-02-28. | Multi-file ingestion, station/schema/missing-data checks only. |
| Natural Earth Admin 0 countries, 1:110m | [Natural Earth download](https://www.naturalearthdata.com/downloads/110m-cultural-vectors/) and [terms](https://www.naturalearthdata.com/about/terms-of-use/); public domain. Archive includes SHP/SHX/DBF/PRJ/CPG and README/version metadata. | ZIP was downloaded from `https://naciscdn.org/naturalearth/110m/cultural/ne_110m_admin_0_countries.zip`; source page identifies 5.1.1. | Local geospatial reader / provenance fixture only; not operational terrain or fire spread data. |

## Download verification

- `natural_earth_110m_admin_0_countries.zip` — 214976 bytes, SHA-256 `0f243aeac8ac6cf26f0417285b0bd33ac47f1b5bdb719fd3e0df37d03ea37110`.
- `uci_air_quality.zip` — 1543989 bytes, SHA-256 `d4a64013fb385288a8a48d9d193ca7079b2e1bbddf6f8d458feb8c08ab2b8a2a`.
- `uci_beijing_multi_site_air_quality.zip` — 8192212 bytes, SHA-256 `b04da438b2f331ac0ffd45aebdfec0d20d2367feb5f6948c4b1f7ce1191e33c4`.

Archives were opened successfully and relevant members were read. Extracted copies are under `audit/supplementary/extracted/`. The UCI Air Quality CSV needs semicolon parsing and trailing empty columns should be handled explicitly. No dataset was merged into the official benchmark.
