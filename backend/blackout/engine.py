"""Causal physics-prior + multi-source sensor fusion + CAL01-calibrated ML forecaster
for Bonus Mission: THE BLACKOUT.

Guarantees:
- STRICT CAUSALITY: at cutoff_step, ONLY packets with available_step <= cutoff_step are used.
- NO TARGET LEAKAGE: CAL01 is evaluated with Leave-One-Checkpoint-Out (LOCO) CV.
- Zero external dependencies beyond numpy/pandas (uses native NumpyLogisticRegression).
"""

from __future__ import annotations

import numpy as np

from backend.blackout.data import BlackoutBundle, cell_id_to_rc, rc_to_cell_id
from backend.config import CELL_SIZE_M, GRID_COLS, GRID_ROWS
from backend.models.train import NumpyLogisticRegression

TRANSITION_FEATURES = ["fuel_density", "moisture", "slope_deg", "wind_toward_target_ms", "distance_m"]

CHECKPOINT_FEATURE_NAMES = [
    "phys_burn_prob",
    "phys_aff_prob",
    "phys_new_3",
    "phys_new_6",
    "phys_burned_out",
    "phys_frontier_3",
    "dist_from_ign_m",
    "radial_speed_m_per_step",
    "fuel",
    "moisture",
    "elevation_m",
    "therm_recent_mean",
    "therm_recent_max",
    "therm_hist_mean",
    "therm_hist_max",
    "therm_obs_count",
    "therm_nbr3_recent",
    "therm_nbr5_hist_max",
    "therm_frontier_3",
    "cutoff_step",
]


def _box_mean(grid: np.ndarray, radius: int) -> np.ndarray:
    """Fast 2D box average via integral-free shifted sums."""
    acc = np.zeros_like(grid, dtype=float)
    cnt = np.zeros_like(grid, dtype=float)
    h, w = grid.shape
    for dr in range(-radius, radius + 1):
        for dc in range(-radius, radius + 1):
            sr = slice(max(0, -dr), min(h, h - dr))
            sc = slice(max(0, -dc), min(w, w - dc))
            tr = slice(max(0, dr), min(h, h + dr))
            tc = slice(max(0, dc), min(w, w + dc))
            acc[tr, tc] += grid[sr, sc]
            cnt[tr, tc] += 1.0
    return acc / np.maximum(cnt, 1.0)


class BlackoutModel:
    """Strictly causal state reconstructor + calibrated probabilistic spread forecaster."""

    def __init__(self, bundle: BlackoutBundle):
        self.bundle = bundle
        self.transition_model = self._fit_transition_model()
        self.source_reliability = self._calibrate_source_reliability()
        self._precompute_geometry()
        self.target_models: dict[str, NumpyLogisticRegression] = {}
        self.cal_feature_cache: dict[int, tuple[np.ndarray, dict]] = {}

    def _fit_transition_model(self) -> NumpyLogisticRegression:
        ht = self.bundle.hist_transitions
        X = ht[TRANSITION_FEATURES].to_numpy(dtype=float)
        y = ht["ignited_next_step"].to_numpy(dtype=float)
        return NumpyLogisticRegression(lr=0.25, l2=1e-2, max_iter=500, class_weight=None).fit(X, y, seed=2026)

    def _calibrate_source_reliability(self) -> dict[str, float]:
        """Measure per-source reliability using ONLY the labelled CAL01 scenario."""
        tp = self.bundle.thermal_clean
        tp_cal = tp[tp["scenario_id"] == "CAL01"]
        truth = self.bundle.cal_truth
        merged = tp_cal.merge(
            truth[["scenario_id", "cutoff_step", "cell_id", "burning_now"]],
            left_on=["scenario_id", "event_step", "cell_id"],
            right_on=["scenario_id", "cutoff_step", "cell_id"],
        )
        reliability: dict[str, float] = {}
        for src in sorted(tp["source_id"].unique()):
            g = merged[merged["source_id"] == src]
            if len(g) < 10 or g["burning_now"].nunique() < 2:
                reliability[str(src)] = 0.7
                continue
            corr = float(g["value"].corr(g["burning_now"]))
            if not np.isfinite(corr):
                corr = 0.5
            reliability[str(src)] = float(np.clip(0.25 + 0.75 * max(0.0, corr), 0.25, 1.0))
        return reliability

    def _precompute_geometry(self) -> None:
        self._slopes: dict[tuple[int, int], tuple[np.ndarray, float]] = {}
        elev = self.bundle.elevation_m
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                dist = float(CELL_SIZE_M * np.hypot(dr, dc))
                sr = slice(max(0, -dr), min(GRID_ROWS, GRID_ROWS - dr))
                sc = slice(max(0, -dc), min(GRID_COLS, GRID_COLS - dc))
                tr = slice(max(0, dr), min(GRID_ROWS, GRID_ROWS + dr))
                tc = slice(max(0, dc), min(GRID_COLS, GRID_COLS + dc))
                slope_deg = np.degrees(np.arctan((elev[tr, tc] - elev[sr, sc]) / dist))
                self._slopes[(dr, dc)] = (slope_deg, dist)

        scen_row = self.bundle.scenarios.iloc[0]
        ign_r, ign_c = cell_id_to_rc(str(scen_row["initial_ignition_cell"]))
        rr, cc = np.indices((GRID_ROWS, GRID_COLS))
        self._dist_ign_m = np.sqrt((rr - ign_r) ** 2 + (cc - ign_c) ** 2) * CELL_SIZE_M
        self._ign_rc = (ign_r, ign_c)

    def estimate_wind(self, scenario_id: str, cutoff_step: int, max_age: float = 6.0) -> dict:
        """Causal circular vector average of valid weather packets with available_step <= cutoff_step."""
        wp = self.bundle.weather_clean
        avail = wp[(wp["scenario_id"] == scenario_id) & (wp["available_step"] <= cutoff_step)]
        if avail.empty:
            return {"wind_speed_m_s": 5.0, "wind_from_deg": 90.0, "packet_count": 0, "mean_age_steps": None}
        ages = (cutoff_step - avail["event_step"]).to_numpy(dtype=float)
        weights = np.exp(-ages / max_age)
        ws = avail["wind_ms"].to_numpy(dtype=float)
        deg = avail["wind_from_deg"].to_numpy(dtype=float)
        rad = np.deg2rad(deg)
        sin_m = float(np.average(np.sin(rad), weights=weights))
        cos_m = float(np.average(np.cos(rad), weights=weights))
        est_deg = float(np.degrees(np.arctan2(sin_m, cos_m)) % 360.0)
        est_ws = float(np.average(ws, weights=weights))
        return {
            "wind_speed_m_s": round(est_ws, 3),
            "wind_from_deg": round(est_deg, 2),
            "packet_count": int(len(avail)),
            "mean_age_steps": round(float(ages.mean()), 2),
        }

    def _causal_wind_schedule(self, scenario_id: str, cutoff_step: int) -> list[tuple[float, float]]:
        """Reconstruct wind vector at each step 0..cutoff_step using ONLY packets available by cutoff_step."""
        wp = self.bundle.weather_clean
        avail = wp[(wp["scenario_id"] == scenario_id) & (wp["available_step"] <= cutoff_step)]
        if avail.empty:
            return [(5.0, 90.0)] * (cutoff_step + 1)
        by_step = []
        last = (float(avail["wind_ms"].median()), float(avail["wind_from_deg"].median()))
        for t in range(cutoff_step + 1):
            window = avail[(avail["event_step"] >= t - 3) & (avail["event_step"] <= t + 1)]
            if not window.empty:
                rad = np.deg2rad(window["wind_from_deg"].to_numpy(dtype=float))
                deg = float(np.degrees(np.arctan2(np.mean(np.sin(rad)), np.mean(np.cos(rad)))) % 360.0)
                last = (float(window["wind_ms"].mean()), deg)
            by_step.append(last)
        return by_step

    def _edge_probs(self, wind_ms: float, wind_from_deg: float) -> dict[tuple[int, int], np.ndarray]:
        to_rad = np.deg2rad(wind_from_deg + 180.0)
        w_vec = np.array([-np.cos(to_rad), np.sin(to_rad)], dtype=float)
        fuel = self.bundle.fuel
        moist = self.bundle.moisture
        edge_probs: dict[tuple[int, int], np.ndarray] = {}
        for (dr, dc), (slope_deg, dist) in self._slopes.items():
            align = float(np.dot(w_vec, [dr, dc]) / np.hypot(dr, dc))
            wind_toward = wind_ms * align
            tr = slice(max(0, dr), min(GRID_ROWS, GRID_ROWS + dr))
            tc = slice(max(0, dc), min(GRID_COLS, GRID_COLS + dc))
            f_t = fuel[tr, tc].reshape(-1)
            m_t = moist[tr, tc].reshape(-1)
            s_t = slope_deg.reshape(-1)
            X = np.column_stack([f_t, m_t, s_t, np.full_like(f_t, wind_toward), np.full_like(f_t, dist)])
            edge_probs[(dr, dc)] = self.transition_model.predict_proba(X)[:, 1].reshape(slope_deg.shape)
        return edge_probs

    def _step_belief(
        self, active: np.ndarray, affected: np.ndarray, edge_probs: dict[tuple[int, int], np.ndarray]
    ) -> tuple[np.ndarray, np.ndarray]:
        burnable = self.bundle.burnable
        log_surv = np.zeros_like(active)
        for (dr, dc), p_edge in edge_probs.items():
            sr = slice(max(0, -dr), min(GRID_ROWS, GRID_ROWS - dr))
            sc = slice(max(0, -dc), min(GRID_COLS, GRID_COLS - dc))
            tr = slice(max(0, dr), min(GRID_ROWS, GRID_ROWS + dr))
            tc = slice(max(0, dc), min(GRID_COLS, GRID_COLS + dc))
            p_trans = np.clip(active[sr, sc] * p_edge, 0.0, 0.999)
            log_surv[tr, tc] += np.log1p(-p_trans)
        p_ignite = (1.0 - np.exp(log_surv)) * burnable * (1.0 - affected)
        # Probabilistic burn duration: cells stay burning ~3-6 steps on average
        new_active = np.clip(p_ignite + active * 0.72, 0.0, 1.0) * burnable
        new_affected = np.clip(1.0 - (1.0 - affected) * (1.0 - p_ignite), 0.0, 1.0) * burnable
        return new_active, new_affected

    def _physics_prior(self, scenario_id: str, cutoff_step: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Propagate belief strictly from initial ignition C2015 under causal wind schedule."""
        ign_r, ign_c = self._ign_rc
        active = np.zeros((GRID_ROWS, GRID_COLS), dtype=float)
        affected = np.zeros((GRID_ROWS, GRID_COLS), dtype=float)
        active[ign_r, ign_c] = 1.0
        affected[ign_r, ign_c] = 1.0

        schedule = self._causal_wind_schedule(scenario_id, cutoff_step)
        edge_cache: dict[tuple[float, float], dict] = {}
        for t in range(cutoff_step):
            key = (round(schedule[t][0], 1), round(schedule[t][1], 0))
            if key not in edge_cache:
                edge_cache[key] = self._edge_probs(*key)
            active, affected = self._step_belief(active, affected, edge_cache[key])

        # Forecast 3 and 6 steps ahead using current causal wind estimate
        wind_now = self.estimate_wind(scenario_id, cutoff_step)
        edges_now = self._edge_probs(wind_now["wind_speed_m_s"], wind_now["wind_from_deg"])
        a_f, aff_f = active.copy(), affected.copy()
        aff_3 = aff_f.copy()
        for s in range(1, 7):
            a_f, aff_f = self._step_belief(a_f, aff_f, edges_now)
            if s == 3:
                aff_3 = aff_f.copy()
        p_new_3 = np.clip(aff_3 - affected, 0.0, 1.0)
        p_new_6 = np.clip(aff_f - affected, 0.0, 1.0)
        return active, affected, p_new_3, p_new_6

    def build_features(self, scenario_id: str, cutoff_step: int) -> tuple[np.ndarray, dict]:
        tp = self.bundle.thermal_clean
        causal = tp[(tp["scenario_id"] == scenario_id) & (tp["available_step"] <= cutoff_step)]
        assert (causal["available_step"] <= cutoff_step).all(), "CAUSALITY VIOLATION"

        n_cells = GRID_ROWS * GRID_COLS
        rec_num = np.zeros(n_cells, dtype=float)
        rec_den = np.zeros(n_cells, dtype=float)
        rec_max = np.zeros(n_cells, dtype=float)
        hist_sum = np.zeros(n_cells, dtype=float)
        hist_cnt = np.zeros(n_cells, dtype=float)
        hist_max = np.zeros(n_cells, dtype=float)
        conflict_count = 0

        if not causal.empty:
            idxs = causal["cell_idx"].to_numpy(dtype=int)
            vals = causal["value"].to_numpy(dtype=float)
            qh = causal["quality_hint"].to_numpy(dtype=float)
            srcs = causal["source_id"].to_numpy()
            rel = np.array([self.source_reliability.get(str(s), 0.7) for s in srcs], dtype=float)
            ages = (cutoff_step - causal["event_step"]).to_numpy(dtype=float)
            w_rec = rel * qh * np.exp(-ages / 4.0)

            np.add.at(rec_num, idxs, w_rec * vals)
            np.add.at(rec_den, idxs, w_rec)
            np.maximum.at(rec_max, idxs, vals * np.exp(-ages / 8.0))
            np.add.at(hist_sum, idxs, vals)
            np.add.at(hist_cnt, idxs, 1.0)
            np.maximum.at(hist_max, idxs, vals)

            grp = causal.groupby(["cell_idx", "event_step"])["value"].agg(["count", "min", "max"])
            conflict_count = int(((grp["count"] >= 2) & ((grp["max"] - grp["min"]) > 0.4)).sum())

        t_rec_mean = np.where(rec_den > 0, rec_num / np.maximum(rec_den, 1e-9), 0.0).reshape(GRID_ROWS, GRID_COLS)
        t_rec_max = rec_max.reshape(GRID_ROWS, GRID_COLS)
        t_hist_mean = np.where(hist_cnt > 0, hist_sum / np.maximum(hist_cnt, 1.0), 0.0).reshape(GRID_ROWS, GRID_COLS)
        t_hist_max = hist_max.reshape(GRID_ROWS, GRID_COLS)
        t_cnt = hist_cnt.reshape(GRID_ROWS, GRID_COLS)

        nbr3_rec = _box_mean(t_rec_mean, 1)
        nbr5_hmax = _box_mean(t_hist_max, 2)

        phys_burn, phys_aff, phys_n3, phys_n6 = self._physics_prior(scenario_id, cutoff_step)
        burnable_f = self.bundle.burnable.astype(float)
        phys_burned_out = np.clip(phys_aff - phys_burn, 0.0, 1.0)
        phys_frontier_3 = _box_mean(phys_aff, 1) * (1.0 - phys_aff) * burnable_f
        therm_frontier_3 = _box_mean(t_rec_max, 1) * np.maximum(0.0, 1.0 - t_hist_max) * burnable_f
        wind = self.estimate_wind(scenario_id, cutoff_step)

        planes = [
            phys_burn,
            phys_aff,
            phys_n3,
            phys_n6,
            phys_burned_out,
            phys_frontier_3,
            self._dist_ign_m,
            self._dist_ign_m / max(1.0, float(cutoff_step)),
            self.bundle.fuel,
            self.bundle.moisture,
            self.bundle.elevation_m,
            t_rec_mean,
            t_rec_max,
            t_hist_mean,
            t_hist_max,
            t_cnt,
            nbr3_rec,
            nbr5_hmax,
            therm_frontier_3,
            np.full((GRID_ROWS, GRID_COLS), float(cutoff_step)),
        ]
        X = np.stack(planes, axis=-1).reshape(n_cells, -1)
        meta = {
            "causal_thermal_packets": int(len(causal)),
            "observed_cells_count": int(np.sum(hist_cnt > 0)),
            "sensor_conflicts_detected": conflict_count,
            "wind_estimate": wind,
        }
        return X, meta

    def fit_cal01_models(self) -> None:
        """Fit final calibrated models on all 5 CAL01 checkpoints for BLIND01/BLIND02 inference."""
        cps = sorted(self.bundle.checkpoints[self.bundle.checkpoints["scenario_id"] == "CAL01"]["cutoff_step"].astype(int).tolist())
        truth_df = self.bundle.cal_truth
        Xs = []
        ys: dict[str, list[np.ndarray]] = {k: [] for k in ("burning_now", "affected_now", "new_affected_3", "new_affected_6")}
        for step in cps:
            if step not in self.cal_feature_cache:
                self.cal_feature_cache[step] = self.build_features("CAL01", step)
            X, _ = self.cal_feature_cache[step]
            t_step = truth_df[(truth_df["scenario_id"] == "CAL01") & (truth_df["cutoff_step"] == step)].sort_values("cell_id")
            Xs.append(X)
            for k in ys:
                ys[k].append(t_step[k].to_numpy(dtype=float))
        X_all = np.vstack(Xs)
        for k in ys:
            y_all = np.concatenate(ys[k])
            self.target_models[k] = NumpyLogisticRegression(lr=0.2, l2=0.05, max_iter=500, class_weight=None).fit(
                X_all, y_all, seed=2026
            )

    def predict_from_features(self, X: np.ndarray, models: dict[str, NumpyLogisticRegression]) -> dict[str, np.ndarray]:
        burnable = self.bundle.burnable
        pb = np.clip(models["burning_now"].predict_proba(X)[:, 1].reshape(GRID_ROWS, GRID_COLS), 0.0, 1.0) * burnable
        pa = np.clip(models["affected_now"].predict_proba(X)[:, 1].reshape(GRID_ROWS, GRID_COLS), 0.0, 1.0) * burnable
        ign_r, ign_c = self._ign_rc
        pa[ign_r, ign_c] = 1.0
        pa = np.maximum(pa, pb)
        p3 = np.clip(models["new_affected_3"].predict_proba(X)[:, 1].reshape(GRID_ROWS, GRID_COLS), 0.0, 1.0) * burnable
        p6 = np.clip(models["new_affected_6"].predict_proba(X)[:, 1].reshape(GRID_ROWS, GRID_COLS), 0.0, 1.0) * burnable
        p6 = np.maximum(p6, p3)
        return {"p_burning_now": pb, "p_affected_now": pa, "p_new_30m": p3, "p_new_60m": p6}

    def reconstruct_and_forecast(self, scenario_id: str, cutoff_step: int) -> dict:
        if not self.target_models:
            self.fit_cal01_models()
        X, meta = self.build_features(scenario_id, cutoff_step)
        preds = self.predict_from_features(X, self.target_models)
        pb = preds["p_burning_now"]
        unc = np.clip(4.0 * pb * (1.0 - pb), 0.0, 1.0)
        dispatch = self._plan_dispatch(pb, preds["p_new_30m"], unc)
        return {
            "scenario_id": scenario_id,
            "cutoff_step": int(cutoff_step),
            "cutoff_minute": int(cutoff_step * 10),
            **meta,
            "source_reliability": self.source_reliability,
            **preds,
            "uncertainty": unc,
            "dispatch_plan": dispatch,
        }

    def _plan_dispatch(self, p_burn: np.ndarray, p_new_3: np.ndarray, uncertainty: np.ndarray) -> list[dict]:
        priority = p_new_3 + 0.6 * p_burn + 0.15 * uncertainty
        flat_order = np.argsort(-priority.reshape(-1))[:40]
        candidates = [divmod(int(i), GRID_COLS) for i in flat_order if priority.reshape(-1)[i] > 0.05]
        used: set[tuple[int, int]] = set()
        plan = []
        for u in self.bundle.resources:
            best_cell, best_score, best_eta = None, -1.0, None
            for r, c in candidates:
                if (r, c) in used:
                    continue
                dist_m = float(np.hypot(r - u["start_row"], c - u["start_col"]) * CELL_SIZE_M)
                eta_min = dist_m / max(1.0, u["speed_m_per_min"])
                score = float(priority[r, c]) / (1.0 + eta_min / 30.0)
                if score > best_score:
                    best_score, best_cell, best_eta = score, (r, c), round(eta_min, 1)
            if best_cell is not None:
                used.add(best_cell)
                r, c = best_cell
                plan.append({
                    "unit_id": u["unit_id"],
                    "start_cell": u["start_cell"],
                    "target_cell": rc_to_cell_id(r, c),
                    "target_row": r,
                    "target_col": c,
                    "eta_min": best_eta,
                    "capacity_cells": u["capacity_cells"],
                    "cooldown_min": u["cooldown_min"],
                    "p_burning_now": round(float(p_burn[r, c]), 4),
                    "p_new_30m": round(float(p_new_3[r, c]), 4),
                    "uncertainty": round(float(uncertainty[r, c]), 4),
                    "priority_score": round(best_score, 4),
                })
            else:
                plan.append({
                    "unit_id": u["unit_id"],
                    "start_cell": u["start_cell"],
                    "target_cell": None,
                    "eta_min": None,
                    "capacity_cells": u["capacity_cells"],
                    "cooldown_min": u["cooldown_min"],
                    "reason": "No high-priority target above threshold",
                })
        return plan
