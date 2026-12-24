# DATA_DICTIONARY.md — Complete Column-Level Specification

All column names, Pandas dtypes, null counts, unique counts, and exact bounds observed directly via script across `backend/data/raw/official/extracted/` and `backend/data/fixtures/synthetic_grid.csv`. Undocumented columns are strictly omitted.

---

### 1. `core_reference/terrain.csv` (4,186 rows × 8 cols; 4,096 unique cells)
| Column | Raw Dtype | Nulls | Unique | Observed Range / Sample Values | Unit & Normalization |
|---|---|---:|---:|---|---|
| `cell_id` | `str` | 0 | 4,096 | `C0000`–`C4095` | Row-major `C{row*64+col:04d}`; 90 duplicates dropped |
| `x_m` | `int64` | 0 | 64 | `0` .. `6300` | Metres (East local coordinate, step `100 m`) |
| `y_m` | `int64` | 0 | 64 | `0` .. `6300` | Metres (North/South local coordinate, step `100 m`) |
| `elevation` | `float64` | 0 | 3,973 | `1482.14` .. `7657.1197` | Mixed: `m` (4,000 rows), `ft` (186 raw / 180 unique → `*0.3048` → `1482..2334 m`) |
| `elevation_unit` | `str` | 0 | 2 | `'m'`, `'ft'` | Unit flag |
| `fuel_density` | `float64` | 0 | 897 | `-999.0` .. `1.0` | Fraction `[0,1]`; 71 raw (`70` deduped) `-999.0` sentinels median-imputed |
| `fuel_moisture` | `float64` | 134 | 321 | `0.08` .. `0.40` | Fraction `[0,1]`; 134 NaNs median-imputed |
| `land_cover` | `str` | 0 | 4 | `'forest'`, `'grass'`, `'shrub'`, `'rock'` | Categorical (`rock` is treated as non-burnable) |

### 2. `core_reference/weather.csv` (1,571 rows × 9 cols; 35 exact dups)
| Column | Raw Dtype | Nulls | Unique | Observed Range / Samples | Unit & Normalization |
|---|---|---:|---:|---|---|
| `station_id` | `str` | 0 | 64 | `'S01'`..`'S64'` | Station identifier (8×8 subgrid) |
| `hour` | `int64` | 0 | 24 | `0` .. `23` | Hour index |
| `x_m` | `int64` | 0 | 8 | `350` .. `5950` | Local station X coordinate (`m`) |
| `y_m` | `int64` | 0 | 8 | `350` .. `5950` | Local station Y coordinate (`m`) |
| `wind_speed` | `float64` | 75 | 1,408 | `3.102` .. `34.837` | Mixed (`km/h`: 815 rows, `m/s`: 756 rows) |
| `speed_unit` | `str` | 0 | 2 | `'km/h'`, `'m/s'` | Unit flag |
| `wind_from_deg` | `float64` | 0 | 1,375 | `40.88` .. `146.65` | Azimuth degrees from which wind blows |
| `temp_c` | `float64` | 0 | 871 | `14.85` .. `29.44` | Degrees Celsius (`°C`) |
| `humidity_pct` | `float64` | 0 | 1,209 | `15.4` .. `69.87` | Relative humidity (`%`) |

### 3. `core_reference/resources.csv` (6 rows × 5 cols)
| Column | Raw Dtype | Nulls | Unique | Observed Range / Samples | Unit |
|---|---|---:|---:|---|---|
| `unit_id` | `str` | 0 | 6 | `'U1'`..`'U6'` | Resource PK |
| `start_cell` | `str` | 0 | 6 | `'C0000'`, `'C0032'`, `'C0063'`, `'C4032'`, `'C4095'` (+1) | Starting `terrain.cell_id` |
| `speed_m_per_min` | `int64` | 0 | 6 | `60` .. `100` | Travel speed (`m/min`) |
| `capacity_cells` | `int64` | 0 | 6 | `6` .. `14` | Max containment cells |
| `cooldown_min` | `int64` | 0 | 6 | `25` .. `50` | Cooldown period (`min`) |

### 4. `core_reference/historical_transitions.csv` (12,120 rows × 7 cols; 120 dups)
| Column | Raw Dtype | Nulls | Unique | Observed Range | Unit / Semantics |
|---|---|---:|---:|---|---|
| `scenario_id` | `int64` | 0 | 120 | `0` .. `119` | Historical synthetic sequence ID |
| `fuel_density` | `float64` | 0 | 951 | `0.05` .. `1.0` | Normalized fuel density `[0,1]` |
| `moisture` | `float64` | 303 | 451 | `0.05` .. `0.50` | Moisture fraction (303 NaNs imputed) |
| `slope_deg` | `float64` | 0 | 5,189 | `-30.0` .. `29.99` | Directional slope (`degrees`) |
| `wind_toward_target_ms` | `float64` | 0 | 2,387 | `-12.0` .. `12.0` | Projected wind velocity along edge (`m/s`) |
| `distance_m` | `float64` | 0 | 2 | `100.0`, `141.42` | Neighbor centre-to-centre distance (`m`) |
| `ignited_next_step` | `int64` | 0 | 2 | `0`, `1` | Binary transition target (`19.69%` positive) |

### 5. `sensor_sources.csv` (4 rows × 4 cols)
| Column | Raw Dtype | Nulls | Observed Values |
|---|---|---:|---|
| `source_id` | `str` | 0 | `'DRONE_A'`, `'DRONE_B'`, `'SAT_A'`, `'GROUND_A'` |
| `sensor_type` | `str` | 0 | `'mobile infrared'`, `'remote infrared'`, `'fixed heat nodes'` |
| `thermal_units` | `str` | 0 | `'fraction or pct'` |
| `description` | `str` | 0 | Qualitative capability & failure characteristics |

### 6. `thermal_packets.csv` (60,533 rows × 9 cols; 1,354 packet dups)
| Column | Raw Dtype | Nulls | Unique | Observed Range / Samples | Semantics & Validation Rule |
|---|---|---:|---:|---|---|
| `scenario_id` | `str` | 0 | 3 | `'CAL01'`, `'BLIND01'`, `'BLIND02'` | Scenario FK |
| `packet_id` | `str` | 0 | 59,179 | `'CAL01-T018036'`, ... | Packet ID (deduplicated) |
| `source_id` | `str` | 0 | 4 | `'DRONE_A'`, `'DRONE_B'`, `'SAT_A'`, `'GROUND_A'` | Sensor FK |
| `cell_id` | `str` | 0 | 4,031 | `'C0000'`..`'C4095'` | Observed grid cell FK (`65` cells never observed) |
| `event_step` | `int64` | 0 | 73 | `0` .. `72` | Measurement step (`t * 10 min`) |
| `available_step` | `int64` | 0 | 85 | `0` .. `84` | Arrival step (`available_step <= cutoff_step` gate) |
| `thermal_value` | `float64` | 1,977 | 27,521 | `-999.0` .. `190.0` | Drops NaNs & post-unit values `<0` or `>1` (`3,168` raw artifacts) |
| `thermal_unit` | `str` | 0 | 2 | `'fraction'`, `'pct'` | Divides `pct` by `100.0` |
| `quality_hint` | `float64` | 0 | 920 | `0.0` .. `1.0` | Clipped to `[0.05, 1.0]` |

### 7. `weather_packets.csv` (4,087 rows × 12 cols; 171 packet dups)
| Column | Raw Dtype | Nulls | Unique | Observed Range | Semantics & Validation |
|---|---|---:|---:|---|---|
| `scenario_id` | `str` | 0 | 3 | `'CAL01'`, `'BLIND01'`, `'BLIND02'` | Scenario FK |
| `packet_id` | `str` | 0 | 3,916 | `'CAL01-W00682'`, ... | Packet ID (deduplicated) |
| `station_id` | `str` | 0 | 64 | `'S01'`..`'S64'` | Station FK |
| `event_step` | `int64` | 0 | 25 | `0` .. `72` (3-step spacing) | Measurement step |
| `available_step` | `int64` | 0 | 83 | `0` .. `84` | Arrival step (`available_step <= cutoff_step`) |
| `x_m`, `y_m` | `int64` | 0 | 8 | `350` .. `5950` | Station coordinates (`m`) |
| `wind_speed` | `float64` | 189 | 3,439 | `-999.0` .. `342.0` | Converted `km/h -> m/s`; rejects `<0` or `>60 m/s` |
| `speed_unit` | `str` | 0 | 2 | `'km/h'`, `'m/s'` | Unit flag |
| `wind_from_deg` | `float64` | 166 | 3,551 | `-999.0` .. `721.0` | Drops outside `[0, 360)` (`194` raw / `186` deduped) |
| `temp_c` | `float64` | 202 | 2,951 | `-999.0` .. `33.924` | Degrees Celsius (`-999.0` & `< -60` / `> 65` nulled on `48` rows in `blackout/data.py` & API) |
| `humidity_pct` | `float64` | 164 | 3,321 | `-999.0` .. `145.0` | Humidity `%` (`-999.0` & `< 0` / `> 100` nulled on `129` rows in `blackout/data.py` & API) |

### 8. `scenario_catalog.csv` (3 rows × 5 cols)
- `scenario_id` (`CAL01`, `BLIND01`, `BLIND02`), `split` (`calibration`, `blind`), `initial_step` (`0`), `last_truth_step` (`72`), `initial_ignition_cell` (`'C2015'`).

### 9. `checkpoints.csv` (15 rows × 5 cols)
- `scenario_id` (`str`), `cutoff_step` (`18, 30, 42, 54, 66`), `cutoff_minute` (`180, 300, 420, 540, 660`), `forecast_horizon_steps_1` (`3`), `forecast_horizon_steps_2` (`6`).

### 10. `calibration_truth.csv` (20,480 rows × 8 cols; `CAL01` only)
- `scenario_id` (`'CAL01'`), `cutoff_step` (`[18,30,42,54,66]`), `cell_id` (`C0000`..`C4095`), binary indicators `burning_now`, `affected_now`, `new_affected_3`, `new_affected_6`, `burnable`.

### 11. `backend/data/fixtures/synthetic_grid.csv` (4,096 rows × 5 cols)
- `row` (`0..63`), `col` (`0..63`), `elevation_m` (`100..289`), `fuel_fraction` (`0.200..0.900`), `moisture_fraction` (`0.100..0.600`).
