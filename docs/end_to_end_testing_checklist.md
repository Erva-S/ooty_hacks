# End-to-End Testing Checklist

## Automated Verification (Executed)

- [x] Backend pytest suite: `python -m pytest backend/tests -q` (includes `/api/v1/*`, physics, A*, DP planner, edge cases, ML pipeline, stress workflow).
- [x] Frontend production build: `npm run build` (`tsc -b && vite build`, exit 0).
- [x] External dataset download & SHA256 verification: `python -m backend.preprocessing.acquire_external`.
- [x] Real ML training & registry: `python -m backend.models.train_external`.
- [x] Controlled ML optimization, explainability, A–E benchmark, ablation & PNG charts: `python -m backend.evaluation.research_experiments`.
- [x] Single-command backend evaluation summary: `python -m backend.evaluation.run_all`.

## Manual Browser Checks (Run With Both Servers Up)

1. Start FastAPI on `:8000` and Vite on `:5173`.
2. Open `http://localhost:5173/dashboard`:
   - Confirm header shows **`FASTAPI LIVE`** and **`64×64 LIVE`** (no red `BACKEND ERROR` banner).
   - Open browser DevTools → Network tab: confirm all `/api/v1/*` requests return `200 OK` with zero CORS errors.
   - Open DevTools → Console: confirm zero uncaught exceptions.
3. Click cells in **2D**, **3D**, and **Split** modes: verify cell inspector updates elevation, slope, moisture, fuel, risk, and state.
4. Toggle layers (`Satellite`, `Elevation`, `Vegetation`, `Moisture`, `Grid`, `Risk`, `Units`): verify map redraws cleanly.
5. On `/simulation`, change temperature, humidity, wind speed, wind direction, pick a new ignition cell, and click **Run**:
   - Confirm `POST /api/v1/simulations/run` returns `200 OK`.
   - Confirm Play/Pause/Step animates frames in 10-minute increments.
6. On `/analytics`, confirm Baseline vs Optimized charts and unit metrics reflect the latest run.
7. On `/datasets`, confirm UCI #547, UCI #162, synthetic `64×64` grid, and local model registry appear with real record counts.
8. Stop the backend and click **RETRY** in the banner: verify the frontend honestly displays `BACKEND ERROR` instead of silently showing dummy data.

## Known Automated Test Issue

- `frontend/tests/integration.test.tsx` currently fails under `vitest v5.1.2` with `Vitest failed to find the runner` (`beforeAll` runner registration mismatch with Vitest 5). The TypeScript + Vite production build passes cleanly.
