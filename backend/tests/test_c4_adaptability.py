"""Focused C4 adaptation regression tests using isolated copies of official packet rows."""
import copy

import numpy as np

from backend.blackout.data import load_blackout_bundle
from backend.blackout.engine import BlackoutModel


def test_missing_observations_raise_uncertainty_and_never_imply_safe():
    bundle = load_blackout_bundle()
    model = BlackoutModel(bundle)
    burnable = bundle.burnable
    pb = np.zeros((64, 64), dtype=float)
    no_observations = np.zeros((64, 64), dtype=bool)
    no_recency = np.zeros((64, 64), dtype=float)
    no_conflicts = np.zeros((64, 64), dtype=bool)
    uncertainty, breakdown = model._compute_uncertainty_grid(pb, no_observations, no_recency, no_conflicts)
    assert (uncertainty[burnable] >= 0.65).all()
    assert (uncertainty[~burnable] == 0).all()
    assert breakdown["unobserved_burnable_cells"] == int(burnable.sum())


def test_delayed_observations_are_excluded_until_available_cutoff():
    original = load_blackout_bundle()
    altered = copy.deepcopy(original)
    model_a, model_b = BlackoutModel(original), BlackoutModel(altered)
    before = model_a.build_features("BLIND01", 30)[0]
    future = altered.thermal_clean[
        (altered.thermal_clean.scenario_id == "BLIND01")
        & (altered.thermal_clean.available_step > 30)
    ].index
    altered.thermal_clean.loc[future, "value"] = 1.0 - altered.thermal_clean.loc[future, "value"]
    altered.weather_clean.loc[
        (altered.weather_clean.scenario_id == "BLIND01")
        & (altered.weather_clean.available_step > 30), "wind_ms"
    ] = 100.0
    after = model_b.build_features("BLIND01", 30)[0]
    assert np.array_equal(before, after)


def test_conflicting_same_event_observations_are_flagged_and_raise_uncertainty():
    bundle = load_blackout_bundle()
    base = bundle.thermal_clean
    seed = base[(base.scenario_id == "BLIND01") & (base.available_step <= 30)].iloc[0].copy()
    seed["source_id"] = "INDEPENDENT_FIXTURE_SOURCE"
    seed["value"] = 1.0 - float(seed["value"])
    bundle.thermal_clean = __import__("pandas").concat([base, seed.to_frame().T], ignore_index=True)
    model = BlackoutModel(bundle)
    _, meta = model.build_features("BLIND01", 30)
    idx = int(seed["cell_idx"])
    r, c = divmod(idx, 64)
    assert meta["conflict_mask_grid"][r, c]
    pb = np.zeros((64, 64), dtype=float)
    observed = np.zeros((64, 64), dtype=bool)
    observed[r, c] = True
    recency = observed.astype(float)
    conflict = np.zeros((64, 64), dtype=bool)
    conflict[r, c] = True
    uncertainty, breakdown = model._compute_uncertainty_grid(pb, observed, recency, conflict)
    assert uncertainty[r, c] >= 0.85
    assert breakdown["observed_conflicting_cells"] >= 1
