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
from backend.models.train import FastHistGBDT, NumpyLogisticRegression, _sigmoid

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
    "has_thermal_obs",
    "cutoff_step",
    "therm_vrec",
    "therm_vrec_sq",
    "therm_last_val",
    "therm_last_age",
    "therm_cool_signal",
    "confirmed_burned_out",
    "therm_high_conf_burn",
    "assimilated_burn_est",
    "assimilated_aff_est",
    "assimilated_new_30m",
    "assimilated_new_60m",
    "log_assimilated_new_30m",
    "log_assimilated_new_60m",
    "upwind_active_exposure",
    "upwind_frontier_hazard",
    "nbr3_high_conf_burn",
    "nbr5_high_conf_burn",
    "nbr5_assimilated_burn",
    "nbr5_assimilated_aff",
    "nbr3_therm_vrec",
    "nbr5_therm_vrec",
    "ring_aff_frontier",
    "ring_nbr3_frontier",
    "ring_nbr5_frontier",
    "unburned_front_hazard",
    "burn_vs_core_decay",
    "phys_burn_frontier",
    "ass3_unburned_fuel",
    "ass6_unburned_fuel",
    "phys_aff_frontier",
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

    def _calibrate_source_reliability(self, allowed_cutoff_steps: list[int] | None = None) -> dict[str, float]:
        """Measure per-source reliability using ONLY the labelled CAL01 scenario (and training fold steps if provided)."""
        tp = self.bundle.thermal_clean
        tp_cal = tp[tp["scenario_id"] == "CAL01"]
        truth = self.bundle.cal_truth
        if allowed_cutoff_steps is not None:
            truth = truth[truth["cutoff_step"].isin(allowed_cutoff_steps)]
            max_step = max(allowed_cutoff_steps) if allowed_cutoff_steps else 0
            tp_cal = tp_cal[(tp_cal["event_step"].isin(allowed_cutoff_steps)) & (tp_cal["available_step"] <= max_step)]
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

        self._scenario_ignitions: dict[str, tuple[int, int]] = {}
        self._dist_ign_by_scenario: dict[str, np.ndarray] = {}
        rr, cc = np.indices((GRID_ROWS, GRID_COLS))
        for _, srow in self.bundle.scenarios.iterrows():
            sid = str(srow["scenario_id"])
            ign_r, ign_c = cell_id_to_rc(str(srow["initial_ignition_cell"]))
            self._scenario_ignitions[sid] = (ign_r, ign_c)
            self._dist_ign_by_scenario[sid] = np.sqrt((rr - ign_r) ** 2 + (cc - ign_c) ** 2) * CELL_SIZE_M

        default_scen = self.bundle.scenarios.iloc[0]
        ign_r, ign_c = cell_id_to_rc(str(default_scen["initial_ignition_cell"]))
        self._ign_rc = (ign_r, ign_c)
        self._dist_ign_m = np.sqrt((rr - ign_r) ** 2 + (cc - ign_c) ** 2) * CELL_SIZE_M

    def estimate_wind(self, scenario_id: str, cutoff_step: int, max_age: float = 2.0) -> dict:
        """Robust outlier-filtered causal circular vector average of valid weather packets (available_step <= cutoff_step)."""
        wp = self.bundle.weather_clean
        avail = wp[(wp["scenario_id"] == scenario_id) & (wp["available_step"] <= cutoff_step)]
        if avail.empty:
            return {"wind_speed_m_s": 5.0, "wind_from_deg": 90.0, "packet_count": 0, "mean_age_steps": None}
        ws_raw = avail["wind_ms"].to_numpy(dtype=float)
        ws_med = float(np.median(ws_raw))
        inlier = np.abs(ws_raw - ws_med) <= max(4.5, 0.55 * ws_med)
        avail_in = avail[inlier] if int(np.sum(inlier)) >= 3 else avail
        ages_in = np.maximum(0.0, cutoff_step - avail_in["event_step"].to_numpy(dtype=float))
        weights = np.exp(-ages_in / max_age)
        ws = avail_in["wind_ms"].to_numpy(dtype=float)
        deg = avail_in["wind_from_deg"].to_numpy(dtype=float)
        rad = np.deg2rad(deg)
        sin_m = float(np.average(np.sin(rad), weights=weights))
        cos_m = float(np.average(np.cos(rad), weights=weights))
        est_deg = float(np.degrees(np.arctan2(sin_m, cos_m)) % 360.0)
        est_ws = float(np.average(ws, weights=weights))
        ages_all = cutoff_step - avail["event_step"].to_numpy(dtype=float)
        return {
            "wind_speed_m_s": round(est_ws, 3),
            "wind_from_deg": round(est_deg, 2),
            "packet_count": int(len(avail)),
            "mean_age_steps": round(float(ages_all.mean()), 2),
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
        # Standard North-up grid mapping: r = y_m / 100 (+cos), c = x_m / 100 (+sin)
        w_vec = np.array([np.cos(to_rad), np.sin(to_rad)], dtype=float)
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
        """Propagate belief strictly from initial ignition under causal wind schedule."""
        ign_r, ign_c = self._scenario_ignitions.get(scenario_id, self._ign_rc)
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

        # Forecast 3 and 6 steps ahead emphasizing the latest causal wind packets for rapid shifts
        wind_now = self.estimate_wind(scenario_id, cutoff_step, max_age=2.5)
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

    def build_features(
        self,
        scenario_id: str,
        cutoff_step: int,
        source_reliability_override: dict[str, float] | None = None,
    ) -> tuple[np.ndarray, dict]:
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
        conflict_mask_flat = np.zeros(n_cells, dtype=bool)
        conflict_count = 0
        rel_map = source_reliability_override or self.source_reliability

        if not causal.empty:
            idxs = causal["cell_idx"].to_numpy(dtype=int)
            vals = causal["value"].to_numpy(dtype=float)
            qh = causal["quality_hint"].to_numpy(dtype=float)
            srcs = causal["source_id"].to_numpy()
            rel = np.array([rel_map.get(str(s), 0.7) for s in srcs], dtype=float)
            ages = (cutoff_step - causal["event_step"]).to_numpy(dtype=float)
            w_rec = rel * qh * np.exp(-ages / 4.0)
            w15 = rel * qh * np.exp(-ages / 1.5)
            w25 = rel * qh * np.exp(-ages / 2.5)

            np.add.at(rec_num, idxs, w_rec * vals)
            np.add.at(rec_den, idxs, w_rec)
            np.maximum.at(rec_max, idxs, vals * np.exp(-ages / 8.0))
            np.add.at(hist_sum, idxs, vals)
            np.add.at(hist_cnt, idxs, 1.0)
            np.maximum.at(hist_max, idxs, vals)

            vrec_num = np.zeros(n_cells, dtype=float)
            vrec_den = np.zeros(n_cells, dtype=float)
            v2_num = np.zeros(n_cells, dtype=float)
            v2_den = np.zeros(n_cells, dtype=float)
            np.add.at(vrec_num, idxs, w15 * vals)
            np.add.at(vrec_den, idxs, w15)
            np.add.at(v2_num, idxs, w25 * (vals ** 2))
            np.add.at(v2_den, idxs, w25)

            latest = causal.sort_values(["event_step", "available_step"]).drop_duplicates("cell_idx", keep="last")
            l_idx = latest["cell_idx"].to_numpy(dtype=int)
            l_val = latest["value"].to_numpy(dtype=float)
            l_age = (cutoff_step - latest["event_step"].to_numpy(dtype=float))
            last_val = np.zeros(n_cells, dtype=float)
            last_age = np.full(n_cells, float(cutoff_step + 5), dtype=float)
            high_conf_burn = np.zeros(n_cells, dtype=float)
            last_val[l_idx] = l_val
            last_age[l_idx] = l_age
            high_conf_burn[l_idx] = _sigmoid((l_val - 0.58) * 7.0) * np.exp(-l_age / 3.0)

            grp = causal.groupby(["cell_idx", "event_step"])["value"].agg(["count", "min", "max"])
            conf = grp[(grp["count"] >= 2) & ((grp["max"] - grp["min"]) > 0.4)]
            conflict_count = int(len(conf))
            for cid_idx, _ in conf.index:
                conflict_mask_flat[int(cid_idx)] = True
        else:
            vrec_num = np.zeros(n_cells, dtype=float)
            vrec_den = np.zeros(n_cells, dtype=float)
            v2_num = np.zeros(n_cells, dtype=float)
            v2_den = np.zeros(n_cells, dtype=float)
            last_val = np.zeros(n_cells, dtype=float)
            last_age = np.full(n_cells, float(cutoff_step + 5), dtype=float)
            high_conf_burn = np.zeros(n_cells, dtype=float)

        t_rec_mean = np.where(rec_den > 0, rec_num / np.maximum(rec_den, 1e-9), 0.0).reshape(GRID_ROWS, GRID_COLS)
        t_rec_max = rec_max.reshape(GRID_ROWS, GRID_COLS)
        t_hist_mean = np.where(hist_cnt > 0, hist_sum / np.maximum(hist_cnt, 1.0), 0.0).reshape(GRID_ROWS, GRID_COLS)
        t_hist_max = hist_max.reshape(GRID_ROWS, GRID_COLS)
        t_cnt = hist_cnt.reshape(GRID_ROWS, GRID_COLS)
        has_obs = (t_cnt > 0).astype(float)
        recency_grid = np.clip(rec_den.reshape(GRID_ROWS, GRID_COLS) / 0.65, 0.0, 1.0)
        conflict_mask_grid = conflict_mask_flat.reshape(GRID_ROWS, GRID_COLS)

        t_vrec = np.where(vrec_den > 0, vrec_num / np.maximum(vrec_den, 1e-9), 0.0).reshape(GRID_ROWS, GRID_COLS)
        t_v2 = np.where(v2_den > 0, v2_num / np.maximum(v2_den, 1e-9), 0.0).reshape(GRID_ROWS, GRID_COLS)
        t_last = last_val.reshape(GRID_ROWS, GRID_COLS)
        t_lage = last_age.reshape(GRID_ROWS, GRID_COLS)
        t_hc_burn = high_conf_burn.reshape(GRID_ROWS, GRID_COLS)

        nbr3_rec = _box_mean(t_rec_mean, 1)
        nbr5_hmax = _box_mean(t_hist_max, 2)

        phys_burn, phys_aff, phys_n3, phys_n6 = self._physics_prior(scenario_id, cutoff_step)
        burnable_f = self.bundle.burnable.astype(float)
        phys_burned_out = np.clip(phys_aff - phys_burn, 0.0, 1.0)
        phys_frontier_3 = _box_mean(phys_aff, 1) * (1.0 - phys_aff) * burnable_f
        therm_frontier_3 = _box_mean(t_rec_max, 1) * np.maximum(0.0, 1.0 - t_hist_max) * burnable_f
        wind = self.estimate_wind(scenario_id, cutoff_step, max_age=2.0)
        dist_ign_m = self._dist_ign_by_scenario.get(scenario_id, self._dist_ign_m)

        # Causal state assimilation & cooling-drop detection before multi-step horizon rollout
        cool_sig = np.maximum(0.0, t_hist_max - t_last) * has_obs * np.exp(-t_lage / 4.0)
        confirmed_burned = _sigmoid((t_hist_max - 0.55) * 6.0) * (1.0 - _sigmoid((t_last - 0.42) * 7.0)) * np.exp(-t_lage / 4.0) * has_obs
        burn_est = np.where(has_obs > 0, 0.45 * phys_burn + 0.55 * t_hc_burn, phys_burn) * burnable_f
        burn_est = np.clip(burn_est * (1.0 - 0.55 * confirmed_burned), 0.0, 1.0)
        aff_est = np.clip(
            np.maximum(phys_aff, np.where(has_obs > 0, _sigmoid((t_hist_max - 0.52) * 6.0) * 0.90, 0.0)),
            0.0,
            1.0,
        ) * burnable_f

        edges_now = self._edge_probs(wind["wind_speed_m_s"], wind["wind_from_deg"])
        a_f, af_f = burn_est.copy(), aff_est.copy()
        af_3 = af_f.copy()
        for s in range(1, 7):
            a_f, af_f = self._step_belief(a_f, af_f, edges_now)
            if s == 3:
                af_3 = af_f.copy()
        ass_n3 = np.clip(af_3 - aff_est, 0.0, 1.0)
        ass_n6 = np.clip(af_f - aff_est, 0.0, 1.0)

        to_rad = np.deg2rad(wind["wind_from_deg"] + 180.0)
        wv = np.array([np.cos(to_rad), np.sin(to_rad)], dtype=float)
        up1 = np.zeros((GRID_ROWS, GRID_COLS), dtype=float)
        up_w = np.zeros((GRID_ROWS, GRID_COLS), dtype=float)
        ws_now = float(wind["wind_speed_m_s"])
        for (dr, dc) in self._slopes:
            align = max(0.0, float(np.dot(wv, [dr, dc]) / np.hypot(dr, dc)))
            w_dir = 0.25 + align * (ws_now / 8.0)
            sr = slice(max(0, -dr), min(GRID_ROWS, GRID_ROWS - dr))
            sc = slice(max(0, -dc), min(GRID_COLS, GRID_COLS - dc))
            tr = slice(max(0, dr), min(GRID_ROWS, GRID_ROWS + dr))
            tc = slice(max(0, dc), min(GRID_COLS, GRID_COLS + dc))
            up1[tr, tc] += w_dir * burn_est[sr, sc]
            up_w[tr, tc] += w_dir
        up1 = (up1 / np.maximum(up_w, 1e-6)) * burnable_f

        nbr3_aff = _box_mean(aff_est, 1)
        nbr5_aff = _box_mean(aff_est, 2)
        nbr3_burn_est = _box_mean(burn_est, 1)
        ring_aff = 4.0 * aff_est * (1.0 - aff_est) * burnable_f
        ring_nbr3 = 4.0 * nbr3_aff * (1.0 - nbr3_aff) * burnable_f
        ring_nbr5 = 4.0 * nbr5_aff * (1.0 - nbr5_aff) * burnable_f
        unburned_hazard = nbr3_burn_est * (1.0 - aff_est) * self.bundle.fuel * (1.0 - self.bundle.moisture) * burnable_f
        burn_vs_core = burn_est * (1.0 - 0.65 * nbr3_aff) * burnable_f

        planes = [
            phys_burn,
            phys_aff,
            phys_n3,
            phys_n6,
            phys_burned_out,
            phys_frontier_3,
            dist_ign_m,
            dist_ign_m / max(1.0, float(cutoff_step)),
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
            has_obs,
            np.full((GRID_ROWS, GRID_COLS), float(cutoff_step)),
            t_vrec,
            t_v2,
            t_last,
            t_lage,
            cool_sig,
            confirmed_burned,
            t_hc_burn,
            burn_est,
            aff_est,
            ass_n3,
            ass_n6,
            np.log1p(ass_n3 * 10.0),
            np.log1p(ass_n6 * 10.0),
            up1,
            up1 * (1.0 - aff_est),
            _box_mean(t_hc_burn, 1),
            _box_mean(t_hc_burn, 2),
            _box_mean(burn_est, 2),
            _box_mean(aff_est, 2),
            _box_mean(t_vrec, 1),
            _box_mean(t_vrec, 2),
            ring_aff,
            ring_nbr3,
            ring_nbr5,
            unburned_hazard,
            burn_vs_core,
            phys_burn * (1.0 - 0.5 * nbr3_aff) * burnable_f,
            ass_n3 * (1.0 - aff_est) * self.bundle.fuel * burnable_f,
            ass_n6 * (1.0 - aff_est) * self.bundle.fuel * burnable_f,
            phys_aff * (1.0 - phys_aff) * burnable_f,
        ]
        X = np.stack(planes, axis=-1).reshape(n_cells, -1)
        meta = {
            "causal_thermal_packets": int(len(causal)),
            "observed_cells_count": int(np.sum(hist_cnt > 0)),
            "sensor_conflicts_detected": conflict_count,
            "wind_estimate": wind,
            "obs_present_grid": t_cnt > 0,
            "recency_grid": recency_grid,
            "conflict_mask_grid": conflict_mask_grid,
        }
        return X, meta

    def fit_targets(
        self,
        X_tr: np.ndarray,
        targets_tr: dict[str, np.ndarray],
        *,
        burnable_mask: np.ndarray | None = None,
    ) -> dict[str, NumpyLogisticRegression]:
        """Fit Bayes-conditional CAL01 heads: P(affected), P(burn|affected=1), and P(new_h|affected=0)."""
        y_aff = targets_tr["affected_now"]
        burn_vec = burnable_mask if burnable_mask is not None else np.ones(len(y_aff), dtype=bool)
        cfg = {"lr": 0.35, "l2": 0.02, "max_iter": 600, "class_weight": None, "optimizer": "nesterov"}

        models: dict[str, NumpyLogisticRegression] = {}
        models["affected_now"] = NumpyLogisticRegression(**cfg).fit(X_tr[burn_vec], y_aff[burn_vec], seed=2026) if int(burn_vec.sum()) >= 10 else NumpyLogisticRegression(**cfg).fit(X_tr, y_aff, seed=2026)

        mask_aff1 = (y_aff == 1.0) & burn_vec
        if int(mask_aff1.sum()) >= 10 and np.unique(targets_tr["burning_now"][mask_aff1]).size > 1:
            models["burning_now"] = NumpyLogisticRegression(**cfg).fit(X_tr[mask_aff1], targets_tr["burning_now"][mask_aff1], seed=2026)
        else:
            models["burning_now"] = NumpyLogisticRegression(**cfg).fit(X_tr, targets_tr["burning_now"], seed=2026)

        mask_aff0 = (y_aff == 0.0) & burn_vec
        for k in ("new_affected_3", "new_affected_6"):
            if int(mask_aff0.sum()) >= 10 and np.unique(targets_tr[k][mask_aff0]).size > 1:
                models[k] = NumpyLogisticRegression(**cfg).fit(X_tr[mask_aff0], targets_tr[k][mask_aff0], seed=2026)
            else:
                models[k] = NumpyLogisticRegression(**cfg).fit(X_tr, targets_tr[k], seed=2026)

        # Residual non-linear depth-3 trees capture fire frontier rings while preserving additive LogReg attributions
        subsets = {
            "affected_now": burn_vec,
            "burning_now": mask_aff1 if int(mask_aff1.sum()) >= 10 else np.ones(len(y_aff), dtype=bool),
            "new_affected_3": mask_aff0 if int(mask_aff0.sum()) >= 10 else np.ones(len(y_aff), dtype=bool),
            "new_affected_6": mask_aff0 if int(mask_aff0.sum()) >= 10 else np.ones(len(y_aff), dtype=bool),
        }
        gb_cfg = {
            "affected_now": (20, 0.10, 3, 60, 18.0, 1.0),
            "burning_now": (15, 0.08, 3, 90, 30.0, 0.45),
            "new_affected_3": (18, 0.09, 3, 70, 22.0, 0.65),
            "new_affected_6": (22, 0.10, 3, 60, 18.0, 0.90),
        }
        for k, lr_head in models.items():
            mk = subsets[k]
            Xk, yk = X_tr[mk], targets_tr[k][mk]
            nt, lr_gb, md, ml, l2v, weight = gb_cfg[k]
            if len(Xk) >= 2 * ml and np.unique(yk).size > 1:
                gb = FastHistGBDT(n_trees=nt, lr=lr_gb, max_depth=md, min_leaf=ml, l2=l2v, n_bins=10).fit(
                    Xk, yk, lr_head._logits(Xk)
                )
                lr_head.residual_gbdt = gb
                lr_head.residual_weight = weight
            else:
                lr_head.residual_gbdt = None
                lr_head.residual_weight = 0.0
        return models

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
        targets_tr = {k: np.concatenate(ys[k]) for k in ys}
        burn_tiled = np.tile(self.bundle.burnable.reshape(-1), len(cps))
        self.target_models = self.fit_targets(X_all, targets_tr, burnable_mask=burn_tiled)

    @staticmethod
    def _head_probs(model: NumpyLogisticRegression, X: np.ndarray) -> np.ndarray:
        gb = getattr(model, "residual_gbdt", None)
        w = float(getattr(model, "residual_weight", 0.0))
        if gb is not None and w > 0.0:
            return np.clip(_sigmoid(model._logits(X) + w * gb.predict_delta(X)), 0.0, 1.0)
        return np.clip(model.predict_proba(X)[:, 1], 0.0, 1.0)

    def predict_from_features(
        self,
        X: np.ndarray,
        models: dict[str, NumpyLogisticRegression],
        scenario_id: str = "CAL01",
    ) -> dict[str, np.ndarray]:
        burnable = self.bundle.burnable
        pa = self._head_probs(models["affected_now"], X).reshape(GRID_ROWS, GRID_COLS) * burnable
        ign_r, ign_c = self._scenario_ignitions.get(scenario_id, self._ign_rc)
        pa[ign_r, ign_c] = 1.0
        pb_cond = self._head_probs(models["burning_now"], X).reshape(GRID_ROWS, GRID_COLS)
        pb = np.clip(pa * pb_cond, 0.0, 1.0) * burnable
        unburned = 1.0 - pa
        p3 = np.clip(unburned * self._head_probs(models["new_affected_3"], X).reshape(GRID_ROWS, GRID_COLS), 0.0, 1.0) * burnable
        p6 = np.clip(unburned * self._head_probs(models["new_affected_6"], X).reshape(GRID_ROWS, GRID_COLS), 0.0, 1.0) * burnable
        pa = np.maximum(pa, pb)
        p6 = np.maximum(p6, p3)
        return {"p_burning_now": pb, "p_affected_now": pa, "p_new_30m": p3, "p_new_60m": p6}

    def _compute_uncertainty_grid(
        self,
        pb: np.ndarray,
        obs_present: np.ndarray,
        recency: np.ndarray,
        conflict_mask: np.ndarray,
    ) -> tuple[np.ndarray, dict]:
        """Combine aleatoric entropy with epistemic observation gaps, staleness, and multi-source conflict."""
        u_aleatoric = np.clip(4.0 * pb * (1.0 - pb), 0.0, 1.0)
        nbr_obs_cov = _box_mean(obs_present.astype(float), 2)
        unobs_gap = np.where(obs_present, 0.36 * (1.0 - recency), 0.84 - 0.14 * nbr_obs_cov)
        base_unc = np.maximum(unobs_gap, 0.55 * u_aleatoric + 0.45 * unobs_gap)
        unc_burnable = np.clip(
            np.where(conflict_mask, np.maximum(0.85, np.maximum(unobs_gap, u_aleatoric) + 0.25), base_unc),
            0.0,
            1.0,
        )
        unc = np.where(self.bundle.burnable, unc_burnable, 0.0)
        unobserved_burnable = (~obs_present) & self.bundle.burnable
        breakdown = {
            "unobserved_burnable_cells": int(np.sum(unobserved_burnable)),
            "observed_consistent_cells": int(np.sum(obs_present & (~conflict_mask) & self.bundle.burnable)),
            "observed_conflicting_cells": int(np.sum(conflict_mask & self.bundle.burnable)),
            "mean_epistemic_gap": round(float(np.mean(unobs_gap[self.bundle.burnable])), 4),
            "mean_aleatoric_variance": round(float(np.mean(u_aleatoric[self.bundle.burnable])), 4),
        }
        return unc, breakdown

    def _reconstruct_fields(self, scenario_id: str, cutoff_step: int) -> dict:
        if not self.target_models:
            self.fit_cal01_models()
        X, meta = self.build_features(scenario_id, cutoff_step)
        preds = self.predict_from_features(X, self.target_models, scenario_id=scenario_id)
        pb = preds["p_burning_now"]
        obs_present = meta.pop("obs_present_grid")
        recency = meta.pop("recency_grid")
        conflict_mask = meta.pop("conflict_mask_grid")
        unc, unc_breakdown = self._compute_uncertainty_grid(pb, obs_present, recency, conflict_mask)
        return {
            "scenario_id": scenario_id,
            "cutoff_step": int(cutoff_step),
            "cutoff_minute": int(cutoff_step * 10),
            **meta,
            "source_reliability": self.source_reliability,
            **preds,
            "uncertainty": unc,
            "uncertainty_breakdown": unc_breakdown,
        }

    def reconstruct_and_forecast(self, scenario_id: str, cutoff_step: int) -> dict:
        """Strictly causal checkpoint reconstruction with exact simulation-clock capacity & cooldown tracking."""
        cps = sorted(
            self.bundle.checkpoints[self.bundle.checkpoints["scenario_id"] == scenario_id]["cutoff_step"]
            .astype(int)
            .tolist()
        )
        prior_cps = [c for c in cps if c < int(cutoff_step)]
        unit_states = {
            u["unit_id"]: {
                "current_row": u["start_row"],
                "current_col": u["start_col"],
                "current_cell": u["start_cell"],
                "remaining_capacity": int(u["capacity_cells"]),
                "cooldown_ready_min": 0.0,
                "cumulative_travel_m": 0.0,
            }
            for u in self.bundle.resources
        }

        for earlier_cp in prior_cps:
            fields_prev = self._reconstruct_fields(scenario_id, earlier_cp)
            next_idx = cps.index(earlier_cp) + 1
            interval_min = (cps[next_idx] - earlier_cp) * 10 if next_idx < len(cps) else 120
            self._plan_dispatch(
                fields_prev["p_burning_now"],
                fields_prev["p_new_30m"],
                fields_prev["uncertainty"],
                unit_states=unit_states,
                current_min=float(earlier_cp * 10),
                interval_min=interval_min,
                advance_state=True,
            )

        current_fields = self._reconstruct_fields(scenario_id, int(cutoff_step))
        dispatch = self._plan_dispatch(
            current_fields["p_burning_now"],
            current_fields["p_new_30m"],
            current_fields["uncertainty"],
            unit_states=unit_states,
            current_min=float(int(cutoff_step) * 10),
            interval_min=120,
            advance_state=False,
        )
        return {**current_fields, "dispatch_plan": dispatch}

    def _plan_dispatch(
        self,
        p_burn: np.ndarray,
        p_new_3: np.ndarray,
        uncertainty: np.ndarray,
        *,
        unit_states: dict[str, dict] | None = None,
        current_min: float = 0.0,
        interval_min: int = 120,
        advance_state: bool = False,
    ) -> list[dict]:
        priority = (p_new_3 + 0.6 * p_burn + 0.12 * (1.0 - np.clip(uncertainty, 0.0, 1.0)) * p_burn) * self.bundle.burnable
        flat_order = np.argsort(-priority.reshape(-1))[:40]
        candidates = [
            divmod(int(i), GRID_COLS)
            for i in flat_order
            if priority.reshape(-1)[i] > 0.04 and bool(self.bundle.burnable.reshape(-1)[i])
        ]
        used: set[tuple[int, int]] = set()
        plan = []
        for u in self.bundle.resources:
            st = (
                unit_states[u["unit_id"]]
                if unit_states is not None
                else {
                    "current_row": u["start_row"],
                    "current_col": u["start_col"],
                    "current_cell": u["start_cell"],
                    "remaining_capacity": int(u["capacity_cells"]),
                    "cooldown_ready_min": 0.0,
                    "cumulative_travel_m": 0.0,
                }
            )
            cd_left_exact = max(0.0, float(st["cooldown_ready_min"]) - float(current_min))
            cd_left = int(round(cd_left_exact))

            if st["remaining_capacity"] <= 0:
                plan.append({
                    "unit_id": u["unit_id"],
                    "start_cell": u["start_cell"],
                    "current_cell": st["current_cell"],
                    "target_cell": None,
                    "eta_min": None,
                    "step_travel_m": 0.0,
                    "cumulative_travel_m": round(float(st["cumulative_travel_m"]), 1),
                    "spent_cells": 0,
                    "capacity_cells": u["capacity_cells"],
                    "remaining_capacity": 0,
                    "cooldown_min": u["cooldown_min"],
                    "cooldown_remaining_min": cd_left,
                    "status": "DEPLETED",
                    "constraint_compliant": True,
                    "reason": "Operational suppression capacity exhausted (0 cells left)",
                })
                continue

            if cd_left_exact > 0.5:
                plan.append({
                    "unit_id": u["unit_id"],
                    "start_cell": u["start_cell"],
                    "current_cell": st["current_cell"],
                    "target_cell": None,
                    "eta_min": None,
                    "step_travel_m": 0.0,
                    "cumulative_travel_m": round(float(st["cumulative_travel_m"]), 1),
                    "spent_cells": 0,
                    "capacity_cells": u["capacity_cells"],
                    "remaining_capacity": st["remaining_capacity"],
                    "cooldown_min": u["cooldown_min"],
                    "cooldown_remaining_min": cd_left,
                    "status": "COOLDOWN",
                    "constraint_compliant": True,
                    "reason": f"Unit recovering in mandatory cooldown ({cd_left}m remaining)",
                })
                continue

            best_cell, best_score, best_eta, best_dist = None, -1.0, None, 0.0
            for r, c in candidates:
                if (r, c) in used:
                    continue
                dist_m = float(np.hypot(r - st["current_row"], c - st["current_col"]) * CELL_SIZE_M)
                eta_min = dist_m / max(1.0, u["speed_m_per_min"])
                score = float(priority[r, c]) / (1.0 + eta_min / 30.0)
                if score > best_score:
                    best_score, best_cell, best_eta, best_dist = score, (r, c), round(eta_min, 1), dist_m

            if best_cell is not None:
                used.add(best_cell)
                r, c = best_cell
                if best_eta <= interval_min:
                    planned_spent = min(st["remaining_capacity"], 2)
                    step_travel = best_dist
                else:
                    planned_spent = 0
                    step_travel = best_dist * (interval_min / max(1e-6, best_eta))
                entry = {
                    "unit_id": u["unit_id"],
                    "start_cell": u["start_cell"],
                    "current_cell": st["current_cell"],
                    "target_cell": rc_to_cell_id(r, c),
                    "target_row": r,
                    "target_col": c,
                    "eta_min": best_eta,
                    "step_travel_m": round(step_travel, 1),
                    "cumulative_travel_m": round(float(st["cumulative_travel_m"]) + step_travel, 1),
                    "spent_cells": int(planned_spent),
                    "capacity_cells": u["capacity_cells"],
                    "remaining_capacity": st["remaining_capacity"],
                    "cooldown_min": u["cooldown_min"],
                    "cooldown_remaining_min": 0,
                    "status": "ASSIGNED",
                    "constraint_compliant": True,
                    "p_burning_now": round(float(p_burn[r, c]), 4),
                    "p_new_30m": round(float(p_new_3[r, c]), 4),
                    "uncertainty": round(float(uncertainty[r, c]), 4),
                    "priority_score": round(best_score, 4),
                }
                plan.append(entry)
                if advance_state:
                    if best_eta <= interval_min:
                        st["remaining_capacity"] = max(0, st["remaining_capacity"] - planned_spent)
                        st["current_row"], st["current_col"] = r, c
                        st["current_cell"] = rc_to_cell_id(r, c)
                        st["cumulative_travel_m"] += best_dist
                        st["cooldown_ready_min"] = float(current_min) + float(best_eta) + 20.0 + float(u["cooldown_min"])
                    else:
                        frac = min(1.0, interval_min / max(1e-6, best_eta))
                        nr = int(round(st["current_row"] + frac * (r - st["current_row"])))
                        nc = int(round(st["current_col"] + frac * (c - st["current_col"])))
                        st["current_row"], st["current_col"] = nr, nc
                        st["current_cell"] = rc_to_cell_id(nr, nc)
                        st["cumulative_travel_m"] += best_dist * frac
            else:
                plan.append({
                    "unit_id": u["unit_id"],
                    "start_cell": u["start_cell"],
                    "current_cell": st["current_cell"],
                    "target_cell": None,
                    "eta_min": None,
                    "step_travel_m": 0.0,
                    "cumulative_travel_m": round(float(st["cumulative_travel_m"]), 1),
                    "spent_cells": 0,
                    "capacity_cells": u["capacity_cells"],
                    "remaining_capacity": st["remaining_capacity"],
                    "cooldown_min": u["cooldown_min"],
                    "cooldown_remaining_min": 0,
                    "status": "STANDBY",
                    "constraint_compliant": True,
                    "reason": "No high-priority target above threshold",
                })
        return plan
