from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

import numpy as np

from .gis import CELL_SIZE_M, FUEL_NAMES, GRID_SIZE, TerrainData, cell_to_latlon
from .ml_model import TrainedRiskModel, predict_grid_probabilities
from .schemas import (
    Environment,
    Evaluation,
    ModelValidationMetrics,
    PredictionResult,
    PredictionZone,
    Resource,
    SimulationEvent,
    SimulationFrame,
    TimelineComparisonPoint,
    UnitEvaluationMetric,
)

# Direction vector fire is pushed TOWARD when wind blows FROM the named cardinal/intercardinal
WIND_PUSH_VECTORS: dict[str, tuple[float, float]] = {
    "N": (1.0, 0.0),
    "NE": (0.7071, -0.7071),
    "E": (0.0, -1.0),
    "SE": (-0.7071, -0.7071),
    "S": (-1.0, 0.0),
    "SW": (-0.7071, 0.7071),
    "W": (0.0, 1.0),
    "NW": (0.7071, 0.7071),
}

WIND_ROTATION_RING = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
CELL_STATES = ("UNBURNED", "BURNING", "CONTAINED", "BURNED")
FUEL_COMBUSTIBILITY = np.array([0.48, 0.88, 1.24, 1.14], dtype=np.float64)


def _step_weather(
    env: Environment, step: int, terrain: TerrainData
) -> tuple[float, float, float, str]:
    """Return effective (tempC, humidityPct, windKph, windDirection) for timestep `step`."""
    if not env.dynamicWeather:
        return env.temperatureC, env.humidityPct, env.windKph, env.windDirection

    # Use processed diurnal deltas relative to step 0 so user inputs remain the initial anchor
    sched = terrain.weather_schedule
    if sched and step < len(sched):
        base_s = sched[0]
        cur_s = sched[step]
        t_c = max(5.0, min(55.0, env.temperatureC + (cur_s["temperatureC"] - base_s["temperatureC"])))
        h_pct = max(5.0, min(95.0, env.humidityPct + (cur_s["humidityPct"] - base_s["humidityPct"])))
        w_kph = max(0.0, min(120.0, env.windKph + (cur_s["windKph"] - base_s["windKph"])))
        # Rotate wind direction by +1 sector around mid-forecast to test adaptability
        idx0 = WIND_ROTATION_RING.index(env.windDirection)
        shift = 1 if 5 <= step <= 8 else (7 if step >= 10 else 0)
        w_dir = WIND_ROTATION_RING[(idx0 + shift) % len(WIND_ROTATION_RING)]
        return round(t_c, 1), round(h_pct, 1), round(w_kph, 1), w_dir

    return env.temperatureC, env.humidityPct, env.windKph, env.windDirection


def compute_risk_grid(
    terrain: TerrainData, env: Environment, model: TrainedRiskModel | None = None
) -> np.ndarray:
    """
    Estimate 64x64 ignition & propagation risk index (0..100).
    Combines calibrated probabilities from the trained logistic model with downwind spread corridor geometry.
    """
    yy, xx = np.mgrid[0:GRID_SIZE, 0:GRID_SIZE]
    dr = yy - env.ignitionRow
    dc = xx - env.ignitionCol
    dist = np.hypot(dr, dc) + 1e-6

    w_dr, w_dc = WIND_PUSH_VECTORS.get(env.windDirection, (0.7071, 0.7071))
    wind_align = np.clip((dr * w_dr + dc * w_dc) / dist, -0.4, 1.0)
    wind_corridor = np.exp(-((dist / 26.0) ** 1.4)) * (0.55 + 0.45 * wind_align)

    if model is not None:
        ml_prob = predict_grid_probabilities(
            model=model,
            fdi=terrain.fuel_dryness_index,
            slope=terrain.slope,
            vegetation=terrain.vegetation,
            moisture=terrain.moisture,
            hist_prior=terrain.hist_prior,
            temperature_c=env.temperatureC,
            humidity_pct=env.humidityPct,
            wind_kph=env.windKph,
        )
        raw = (
            68.0 * ml_prob
            + 26.0 * wind_corridor * (0.65 + env.windKph / 45.0)
            + 8.0 * terrain.solar_exposure
        )
        return np.clip(np.rint(raw), 4, 99).astype(int)

    dryness = np.clip((100.0 - terrain.moisture) / 85.0, 0.05, 1.0)
    slope_norm = np.clip(terrain.slope / 35.0, 0.0, 1.0)
    fuel_norm = np.array([0.25, 0.58, 0.92, 0.82])[terrain.fuel_code]
    weather_stress = np.clip((env.temperatureC - 15.0) / 30.0, 0.1, 1.2) * np.clip(
        (75.0 - env.humidityPct) / 60.0, 0.25, 1.3
    )
    raw = (
        28.0 * dryness
        + 22.0 * fuel_norm
        + 18.0 * slope_norm
        + 16.0 * terrain.hist_prior
        + 22.0 * wind_corridor * (0.6 + env.windKph / 45.0)
    ) * (0.72 + 0.36 * weather_stress)
    return np.clip(np.rint(raw), 4, 99).astype(int)


def build_prediction(
    scenario_id: str,
    terrain: TerrainData,
    env: Environment,
    model: TrainedRiskModel | None = None,
) -> PredictionResult:
    """Build PredictionResult with 64x64 risk matrix, vulnerable zones, and model validation metrics."""
    risk = compute_risk_grid(terrain, env, model=model)
    flat_idx = np.argsort(risk.ravel())[::-1]

    zones: list[PredictionZone] = []
    seen_buckets: set[tuple[int, int]] = set()
    for idx in flat_idx:
        r, c = divmod(int(idx), GRID_SIZE)
        bucket = (r // 5, c // 5)
        if bucket in seen_buckets:
            continue
        seen_buckets.add(bucket)
        slope_val = float(terrain.slope[r, c])
        fuel_name = FUEL_NAMES[int(terrain.fuel_code[r, c])]
        moist_val = float(terrain.moisture[r, c])
        if slope_val > 18:
            reason = f"Steep {slope_val:.0f}° slope · {fuel_name.lower()}"
        elif moist_val < 35:
            reason = f"Low fuel moisture ({moist_val:.0f}%) · {fuel_name.lower()}"
        else:
            reason = f"Downwind propagation corridor · {fuel_name.lower()}"
        zones.append(
            PredictionZone(
                row=r,
                col=c,
                id=f"{r:02d}-{c:02d}",
                risk=int(risk[r, c]),
                fuel=fuel_name,
                elevationM=float(terrain.elevation[r, c]),
                reason=reason,
            )
        )
        if len(zones) >= 5:
            break

    val_metrics = ModelValidationMetrics(**model.validation) if model is not None else None
    model_name = model.validation["modelName"] if model is not None else "Fireline Physics-Risk Ensemble v1.0"

    return PredictionResult(
        scenarioId=scenario_id,
        generatedAt=datetime.now(timezone.utc).isoformat(),
        modelName=model_name,
        gridSize=GRID_SIZE,
        riskGrid=risk.ravel().tolist(),
        maxRisk=int(risk.max()),
        meanRisk=round(float(risk.mean()), 1),
        highRiskCellCount=int((risk >= 65).sum()),
        vulnerableZones=zones,
        validation=val_metrics,
    )


def _initial_units() -> list[dict[str, Any]]:
    return [
        {
            "id": "TANKER-01",
            "name": "Sikorsky Air Tanker 01",
            "type": "Aerial tanker",
            "domain": "air",
            "status": "READY",
            "capacityPct": 100,
            "distanceKm": 0.0,
            "row": 8,
            "col": 10,
            "cooldownMinutes": 0,
            "speedCellsPerStep": 9,
            "suppressionRadius": 3,
            "suppressionQuota": 4,
            "capacityCost": 18,
            "cellsContained": 0,
            "assignedTarget": None,
        },
        {
            "id": "ENGINE-04",
            "name": "Mountain Engine Unit 04",
            "type": "Ground engine",
            "domain": "ground",
            "status": "READY",
            "capacityPct": 100,
            "distanceKm": 0.0,
            "row": 46,
            "col": 22,
            "cooldownMinutes": 0,
            "speedCellsPerStep": 4,
            "suppressionRadius": 2,
            "suppressionQuota": 3,
            "capacityCost": 14,
            "cellsContained": 0,
            "assignedTarget": None,
        },
        {
            "id": "ENGINE-07",
            "name": "Alpine Hotshot Crew 07",
            "type": "Hotshot crew",
            "domain": "ground",
            "status": "READY",
            "capacityPct": 100,
            "distanceKm": 0.0,
            "row": 22,
            "col": 54,
            "cooldownMinutes": 0,
            "speedCellsPerStep": 4,
            "suppressionRadius": 2,
            "suppressionQuota": 3,
            "capacityCost": 12,
            "cellsContained": 0,
            "assignedTarget": None,
        },
        {
            "id": "DRONE-02",
            "name": "Thermal Recon Drone 02",
            "type": "Recon drone",
            "domain": "air",
            "status": "READY",
            "capacityPct": 100,
            "distanceKm": 0.0,
            "row": 15,
            "col": 48,
            "cooldownMinutes": 0,
            "speedCellsPerStep": 11,
            "suppressionRadius": 3,
            "suppressionQuota": 0,
            "capacityCost": 8,
            "cellsContained": 0,
            "assignedTarget": None,
        },
    ]


def _serialize_resources(units: list[dict[str, Any]]) -> list[Resource]:
    out: list[Resource] = []
    for u in units:
        lat, lon = cell_to_latlon(int(u["row"]), int(u["col"]))
        out.append(
            Resource(
                id=u["id"],
                name=u["name"],
                type=u["type"],
                status=u["status"],
                capacityPct=int(u["capacityPct"]),
                distanceKm=round(float(u["distanceKm"]), 2),
                row=int(u["row"]),
                col=int(u["col"]),
                lat=lat,
                lon=lon,
                cooldownMinutes=int(u["cooldownMinutes"]),
                speedCellsPerStep=int(u["speedCellsPerStep"]),
                assignedTarget=u["assignedTarget"],
            )
        )
    return out


def run_simulation(
    scenario_id: str,
    terrain: TerrainData,
    env: Environment,
    steps: int = 13,
    include_full_cells: bool = False,
    model: TrainedRiskModel | None = None,
) -> tuple[list[SimulationFrame], list[dict[str, Any]]]:
    """
    Simulate 10-minute wildfire propagation over the 64x64 grid.
    Includes slope, solar aspect, fuel combustibility, moisture damping, dynamic weather shifts,
    and slope-aware multi-agent containment coordination.
    """
    is_baseline = scenario_id.lower().startswith("base")
    base_risk = compute_risk_grid(terrain, env, model=model)

    state = np.zeros((GRID_SIZE, GRID_SIZE), dtype=int)
    intensity = np.zeros((GRID_SIZE, GRID_SIZE), dtype=np.float64)
    heat = np.zeros((GRID_SIZE, GRID_SIZE), dtype=np.float64)
    burn_age = np.zeros((GRID_SIZE, GRID_SIZE), dtype=int)

    ir = max(2, min(GRID_SIZE - 3, env.ignitionRow))
    ic = max(2, min(GRID_SIZE - 3, env.ignitionCol))

    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if abs(dr) + abs(dc) <= 1:
                state[ir + dr, ic + dc] = 1
                intensity[ir + dr, ic + dc] = 0.96 if (dr == 0 and dc == 0) else 0.72
                heat[ir + dr, ic + dc] = 1.2

    units = _initial_units()
    all_events: list[SimulationEvent] = [
        SimulationEvent(
            elapsedMinutes=0,
            type="IGNITION",
            message=f"Ignition confirmed at grid {ir:02d}-{ic:02d} ({FUEL_NAMES[int(terrain.fuel_code[ir, ic])]})",
            row=ir,
            col=ic,
        )
    ]

    neighbors = [
        (-1, 0, 1.0),
        (1, 0, 1.0),
        (0, -1, 1.0),
        (0, 1, 1.0),
        (-1, -1, 1.414),
        (-1, 1, 1.414),
        (1, -1, 1.414),
        (1, 1, 1.414),
    ]

    frames: list[SimulationFrame] = []
    prev_wind_dir = env.windDirection

    for step in range(steps):
        elapsed = step * 10
        cur_temp, cur_hum, cur_wind, cur_dir = _step_weather(env, step, terrain)
        w_dr, w_dc = WIND_PUSH_VECTORS.get(cur_dir, (0.7071, 0.7071))
        wind_factor = 0.45 + cur_wind / 24.0
        temp_factor = 0.78 + max(0.0, cur_temp - 18.0) * 0.025
        hum_factor = max(0.45, (100.0 - cur_hum) / 68.0)

        if cur_dir != prev_wind_dir:
            prev_wind_dir = cur_dir
            all_events.append(
                SimulationEvent(
                    elapsedMinutes=elapsed,
                    type="DISPATCH",
                    message=f"Wind shifted to {cur_dir} ({cur_wind:.0f} km/h); tactical targets re-prioritized",
                    row=ir,
                    col=ic,
                )
            )

        if step > 0:
            burning_coords = np.argwhere(state == 1)
            next_heat = heat.copy()

            for r, c in burning_coords:
                src_inten = float(intensity[r, c])
                src_elev = float(terrain.elevation[r, c])
                for dr, dc, dist in neighbors:
                    nr, nc = int(r + dr), int(c + dc)
                    if not (0 <= nr < GRID_SIZE and 0 <= nc < GRID_SIZE):
                        continue
                    if state[nr, nc] != 0:
                        continue

                    align = (dr * w_dr + dc * w_dc) / dist
                    wind_mult = max(0.32, 1.0 + wind_factor * align * 0.72)

                    slope_rise = (float(terrain.elevation[nr, nc]) - src_elev) / (CELL_SIZE_M * dist)
                    slope_mult = max(0.55, 1.0 + slope_rise * 2.1)

                    fuel_mult = float(FUEL_COMBUSTIBILITY[int(terrain.fuel_code[nr, nc])])
                    moist_damp = max(0.28, 1.08 - float(terrain.moisture[nr, nc]) / 105.0)
                    solar_mult = 0.90 + 0.20 * float(terrain.solar_exposure[nr, nc])

                    flux = (
                        0.44
                        * src_inten
                        * wind_mult
                        * slope_mult
                        * fuel_mult
                        * moist_damp
                        * solar_mult
                        * temp_factor
                        * hum_factor
                        / dist
                    )
                    next_heat[nr, nc] += flux

            for r, c in burning_coords:
                burn_age[r, c] += 1
                if burn_age[r, c] >= 4:
                    state[r, c] = 3
                    intensity[r, c] = 0.08
                else:
                    intensity[r, c] = max(0.38, float(intensity[r, c]) * 0.88)

            heat = next_heat
            newly_ignited = (state == 0) & (heat >= 0.92)
            state[newly_ignited] = 1
            intensity[newly_ignited] = np.clip(heat[newly_ignited] * 0.78, 0.52, 1.0)

            if not is_baseline:
                burning_now = np.argwhere(state == 1)
                candidate_scores: dict[tuple[int, int], float] = {}
                for br, bc in burning_now:
                    for dr, dc, _ in neighbors:
                        tr, tc = int(br + dr), int(bc + dc)
                        if 0 <= tr < GRID_SIZE and 0 <= tc < GRID_SIZE and state[tr, tc] == 0:
                            # Marginal-spread lookahead score combining predicted risk, downwind alignment, and fuel load
                            d_align = (tr - int(br)) * w_dr + (tc - int(bc)) * w_dc
                            fuel_w = float(FUEL_COMBUSTIBILITY[int(terrain.fuel_code[tr, tc])]) * 18.0
                            score = float(base_risk[tr, tc]) + max(0.0, d_align) * 24.0 + fuel_w
                            if (tr, tc) not in candidate_scores or score > candidate_scores[(tr, tc)]:
                                candidate_scores[(tr, tc)] = score

                if not candidate_scores:
                    for br, bc in burning_now:
                        candidate_scores[(int(br), int(bc))] = float(base_risk[br, bc]) + 25.0

                sorted_targets = [
                    pos for pos, _ in sorted(candidate_scores.items(), key=lambda kv: kv[1], reverse=True)
                ]
                claimed_targets: set[tuple[int, int]] = set()

                for u in units:
                    if u["status"] == "COOLDOWN":
                        u["cooldownMinutes"] = max(0, int(u["cooldownMinutes"]) - 10)
                        if u["cooldownMinutes"] == 0:
                            u["status"] = "READY"
                            u["capacityPct"] = 100
                        else:
                            continue

                    chosen: tuple[int, int] | None = None
                    best_util = -1e9
                    for idx_t, (tr, tc) in enumerate(sorted_targets[:32]):
                        if (tr, tc) in claimed_targets:
                            continue
                        dist_cells = math.hypot(tr - u["row"], tc - u["col"])
                        util = (32 - idx_t) * 2.5 - dist_cells * 0.85
                        if util > best_util:
                            best_util = util
                            chosen = (tr, tc)

                    if chosen is None:
                        u["assignedTarget"] = None
                        if u["status"] == "DEPLOYED" and len(burning_now) == 0:
                            u["status"] = "READY"
                        continue

                    claimed_targets.add(chosen)
                    tr, tc = chosen
                    u["assignedTarget"] = [tr, tc]
                    was_ready = u["status"] == "READY"
                    u["status"] = "DEPLOYED"
                    if was_ready and step == 1:
                        all_events.append(
                            SimulationEvent(
                                elapsedMinutes=elapsed,
                                type="DISPATCH",
                                message=f"{u['id']} dispatched toward sector {tr:02d}-{tc:02d}",
                                row=tr,
                                col=tc,
                                unitId=u["id"],
                            )
                        )

                    # Slope penalty for ground units traversing steep terrain (>18 deg)
                    eff_speed = float(u["speedCellsPerStep"])
                    if u["domain"] == "ground" and float(terrain.slope[int(u["row"]), int(u["col"])]) > 18.0:
                        eff_speed = max(2.0, eff_speed * 0.78)

                    d_r = tr - u["row"]
                    d_c = tc - u["col"]
                    dist_cells = math.hypot(d_r, d_c)
                    if dist_cells > 0.5:
                        move = min(dist_cells, eff_speed)
                        u["row"] = int(max(0, min(GRID_SIZE - 1, round(u["row"] + (d_r / dist_cells) * move))))
                        u["col"] = int(max(0, min(GRID_SIZE - 1, round(u["col"] + (d_c / dist_cells) * move))))
                        u["distanceKm"] += move * (CELL_SIZE_M / 1000.0)

                    dist_after = math.hypot(tr - u["row"], tc - u["col"])
                    if dist_after <= u["suppressionRadius"] + 0.6:
                        if u["suppressionQuota"] > 0:
                            contained_now = 0
                            local_candidates = []
                            for dr in range(-2, 3):
                                for dc in range(-2, 3):
                                    cr, cc = u["row"] + dr, u["col"] + dc
                                    if 0 <= cr < GRID_SIZE and 0 <= cc < GRID_SIZE:
                                        if state[cr, cc] in (0, 1):
                                            is_edge = state[cr, cc] == 1 or any(
                                                0 <= cr + adr < GRID_SIZE
                                                and 0 <= cc + adc < GRID_SIZE
                                                and state[cr + adr, cc + adc] == 1
                                                for adr, adc, _ in neighbors
                                            )
                                            if is_edge:
                                                local_candidates.append((cr, cc, int(base_risk[cr, cc])))

                            local_candidates.sort(key=lambda item: item[2], reverse=True)
                            for cr, cc, _ in local_candidates[: u["suppressionQuota"]]:
                                state[cr, cc] = 2
                                intensity[cr, cc] = 0.0
                                contained_now += 1

                            if contained_now > 0:
                                u["cellsContained"] += contained_now
                                u["capacityPct"] = max(0, int(u["capacityPct"]) - int(u["capacityCost"]))
                                if step % 2 == 1 or contained_now >= 2:
                                    all_events.append(
                                        SimulationEvent(
                                            elapsedMinutes=elapsed,
                                            type="CONTAINMENT",
                                            message=f"{u['id']} established {contained_now}-cell firebreak near {u['row']:02d}-{u['col']:02d}",
                                            row=int(u["row"]),
                                            col=int(u["col"]),
                                            unitId=u["id"],
                                        )
                                    )
                                if u["capacityPct"] <= 14:
                                    u["status"] = "COOLDOWN"
                                    u["cooldownMinutes"] = 20
                                    all_events.append(
                                        SimulationEvent(
                                            elapsedMinutes=elapsed,
                                            type="COOLDOWN",
                                            message=f"{u['id']} entered refill cooldown ({u['cooldownMinutes']} min)",
                                            row=int(u["row"]),
                                            col=int(u["col"]),
                                            unitId=u["id"],
                                        )
                                    )
                        else:
                            u["capacityPct"] = max(15, int(u["capacityPct"]) - int(u["capacityCost"]))

        active_burning = int((state == 1).sum())
        contained_cells = int((state == 2).sum())
        burned_only = int((state == 3).sum())
        burned_hectares = float(active_burning + burned_only)

        if is_baseline:
            contained_pct = 0.0
        elif active_burning == 0:
            contained_pct = 100.0
        else:
            perimeter_cells = max(1, active_burning + contained_cells)
            contained_pct = round(min(100.0, (contained_cells / perimeter_cells) * 100.0), 1)

        dynamic_risk = np.clip(
            base_risk + np.rint(intensity * 26.0) - (state == 2) * 35,
            3,
            99,
        ).astype(int)

        if not is_baseline and active_burning == 0 and step > 0:
            if not any(ev.type == "COMPLETE" for ev in all_events):
                all_events.append(
                    SimulationEvent(
                        elapsedMinutes=elapsed,
                        type="COMPLETE",
                        message=f"Active wildfire perimeter fully contained at T+{elapsed // 60:02d}:{elapsed % 60:02d}",
                        row=ir,
                        col=ic,
                    )
                )

        frames.append(
            SimulationFrame(
                index=step,
                elapsedMinutes=elapsed,
                burnedHectares=round(burned_hectares, 1),
                containedPct=contained_pct,
                activeBurningCells=active_burning,
                containedCells=contained_cells,
                burnedCells=burned_only,
                stateGrid=state.ravel().tolist(),
                riskGrid=dynamic_risk.ravel().tolist(),
                intensityGrid=[round(float(v), 3) for v in intensity.ravel()],
                resources=_serialize_resources(units),
                events=list(all_events),
                cells=[],
            )
        )

    return frames, units


def compute_evaluation(
    scenario_id: str,
    terrain: TerrainData,
    env: Environment,
    steps: int = 13,
    model: TrainedRiskModel | None = None,
) -> Evaluation:
    """Compare baseline and optimized interventions under identical initial conditions."""
    base_frames, _ = run_simulation("baseline", terrain, env, steps=steps, model=model)
    opt_frames, opt_units = run_simulation("optimized", terrain, env, steps=steps, model=model)

    timeline: list[TimelineComparisonPoint] = []
    for bf, of in zip(base_frames, opt_frames):
        timeline.append(
            TimelineComparisonPoint(
                elapsedMinutes=bf.elapsedMinutes,
                baselineBurnedHa=bf.burnedHectares,
                optimizedBurnedHa=of.burnedHectares,
                baselineContainedPct=bf.containedPct,
                optimizedContainedPct=of.containedPct,
                baselineActiveCells=bf.activeBurningCells,
                optimizedActiveCells=of.activeBurningCells,
            )
        )

    base_final = base_frames[-1]
    opt_final = opt_frames[-1]
    area_saved = round(max(0.0, base_final.burnedHectares - opt_final.burnedHectares), 1)
    reduction_pct = (
        round((area_saved / base_final.burnedHectares) * 100.0, 1)
        if base_final.burnedHectares > 0
        else 0.0
    )

    contained_frame = next(
        (f for f in opt_frames if f.containedPct >= 80.0 or f.activeBurningCells == 0),
        opt_final,
    )
    unit_metrics: list[UnitEvaluationMetric] = []
    total_travel = 0.0
    used_pcts: list[int] = []
    for u in opt_units:
        travel = round(float(u["distanceKm"]), 2)
        used = max(0, 100 - int(u["capacityPct"]))
        total_travel += travel
        used_pcts.append(used)
        unit_metrics.append(
            UnitEvaluationMetric(
                id=u["id"],
                name=u["name"],
                type=u["type"],
                travelKm=travel,
                capacityUsedPct=used,
                cellsContained=int(u["cellsContained"]),
                finalStatus=u["status"],
            )
        )

    efficiency = round(area_saved / max(0.1, total_travel), 2)

    return Evaluation(
        scenarioId=scenario_id,
        baselineBurnedHa=base_final.burnedHectares,
        optimizedBurnedHa=opt_final.burnedHectares,
        areaSavedHa=area_saved,
        reductionPct=reduction_pct,
        containmentMinutes=contained_frame.elapsedMinutes,
        baselineContainmentMinutes=None,
        resourceUsePct=round(sum(used_pcts) / max(1, len(used_pcts)), 1),
        totalTravelKm=round(total_travel, 2),
        efficiencyHaPerKm=efficiency,
        timeline=timeline,
        unitMetrics=unit_metrics,
        baselineFinalStateGrid=base_final.stateGrid,
        optimizedFinalStateGrid=opt_final.stateGrid,
    )
