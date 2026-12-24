# HACKATHON_SCORECARD.md — Updated Independent Judging Simulation (V2)

**Internal Review Rubric (100 Points Total — Not Official Organizer Rubric):**  
Re-scored strictly from post-fix runtime evidence, `audit_v2_verify.py`, Chromium tests, `88` backend tests, and `13` frontend tests.

---

## Overall Simulated Score: **92.5 / 100** *(Baseline `ee2ce2e9`: **76.5 / 100**)*

| Category | Max | Previous | Current | Verdict Summary |
|---|---:|---:|---:|---|
| **1. Problem Statement Compliance** | 25 | 19.0 | **23.5** | `core_reference/terrain.csv` & `weather.csv` drive CA & comparison runs; stateful capacity (`U4 -> DEPLETED`) & cooldown enforced sequentially on `[18..66]`; `"steady"` returns HTTP `200` everywhere; local `@fontsource` fonts (`0` external CDNs). (`-1.5` for checkpoint-level vs sub-step continuous BLACKOUT dispatch.) |
| **2. Technical Implementation** | 20 | 16.0 | **19.0** | Live `WS /ws/simulation` connected (`Connected` verified with `websockets-17.4`), `SimulationPage` bundle reduced `2,137 kB → 12.65 kB` (`-99.4%`), OWASP CSV formula escaping on server & client, tightened CORS, `reports/test-scratch` clean, `88+13` passing tests. (`-1.0` for print-to-PDF dialog & preserved legacy views.) |
| **3. Scientific Credibility** | 20 | 14.5 | **17.5** | Epistemic uncertainty (`1,465` silent `BLIND02` cells flagged `unknown`, `mean_uncertainty 0.477`), fold-isolated LOCO source reliability (`0` CV overlap), `-999` weather sentinels nulled (`48+129`), `Log Loss` + `10-bin ECE` + `Best-F1` thresholds explained honestly. (`-2.5` due to inherent late Step 66 wind-shift accuracy drop under linear model & 5-step `CAL01` label volume.) |
| **4. Innovation** | 15 | 12.5 | **14.5** | Upgraded Confidence Lens separates unobserved/conflicting/low-confidence cells clearly, lazy `?cell_id` Evidence Trail retrieves full causal packet histories, Data Provenance Explorer displays live dataset SHA-256 & anomalies, Reality Gap adds `MAE`/`RMSE`. (`-0.5` minor UX polish opportunity.) |
| **5. Product Design & Usability** | 10 | 8.0 | **9.0** | Plain-English UI across all views, dynamic scenario step synchronization, zero console/layout issues on `1440×900` & `390×844`. (`-1.0` for browser Print dialog vs direct `.pdf` file download.) |
| **6. Reliability & Demonstration Quality** | 10 | 6.5 | **9.0** | `0` failed requests across all 11 routes & scenario switches, WebSocket `Connected`, local SQLite persistence + Vercel live deployment. (`-1.0` due to serverless ephemeral `/tmp/fireline.db` when PostgreSQL isn't attached + pending spoken rehearsal / physical Wi-Fi-off check.) |

---

## Remaining High-Value Talking Points Before Stage Pitch
- Explain honestly why `burning_now` / `+30m` / `+60m` probabilities stay below `0.38` (`4.4%–8.3%` rare base rates) while `ECE = 0.0023–0.0283` and tuned `@0.05–0.10` thresholds surface the expanding fire perimeter cleanly (`1,108` watch cells on `BLIND02 step 30`).
- Perform one timed 5-minute laptop rehearsal with Wi-Fi off using [DEMO_SCRIPT.md](file:///d:/fireline/audit/DEMO_SCRIPT.md) and record a backup `.mp4` walkthrough.
