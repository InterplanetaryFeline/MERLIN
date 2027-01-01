"""Fixes from review round 59 (review/REVIEW_59.md): paths past a single value, the Earth model and the iteration
settings, shares above 1, the Monte Carlo floor, library removal of a missing entry, the tank order."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from launch_vehicle.config_io import load_design, ConfigError          # noqa: E402
from launch_vehicle.convergence import size_vehicle                    # noqa: E402

A = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
D = os.path.join(ROOT, "config", "default_design.yaml")


def _refusal(ov):
    try:
        size_vehicle(load_design(D, A, ov), keep_history=False)
    except Exception as ex:                                             # noqa: BLE001
        return ex
    return None


def test_l1_a_path_past_a_single_value_is_refused_by_name():
    for ov, have in (({"earth_model.mu_m3_s2": 1.0}, "earth_model"),
                     ({"mission.payload_mass_kg.extra": 1}, "mission.payload_mass_kg")):
        ex = _refusal(ov)
        assert isinstance(ex, ConfigError) and "single value" in str(ex) and ex.field == have, (ov, ex)


def test_l2_an_unknown_earth_model_and_a_bad_iteration_setting_are_refused_with_fixes_that_size():
    for ov, code in (({"assumptions.earth_model": "flat"}, "EARTH"), ({"assumptions.convergence.max_iter": 0}, "CONVSET"),
                     ({"assumptions.convergence.max_iter": -5}, "CONVSET"), ({"assumptions.convergence.relax": 0.0}, "CONVSET"),
                     ({"assumptions.convergence.tol": 0.0}, "CONVSET")):
        ex = _refusal(ov)
        assert ex is not None and code in str(ex), (ov, ex)
        o = ex.options[0]
        assert size_vehicle(load_design(D, A, {o["path"]: o["value"]}), keep_history=False).converged


def test_l3_a_share_above_one_is_refused():
    ex = _refusal({"assumptions.mer.avionics_upper_share": 1.7})
    assert isinstance(ex, ConfigError) and "share" in str(ex) and ex.options[0]["value"] == 0.8


def test_library_values_typed_as_text_stay_with_the_validation():
    ex = _refusal({"propellants.RP-1.density_kg_m3": "abc"})
    assert ex is not None and "LIBVAL" in str(ex), ex


def test_u1_the_monte_carlo_floor_is_the_fewest_samples_a_distribution_is_reported_from():
    from launch_vehicle import uncertainty, webgui
    assert webgui.uncertainty_min() == uncertainty.MIN_CONVERGED == 3
    try:
        uncertainty.monte_carlo(D, A, n=2)
    except uncertainty.UncertaintyError as ex:
        assert "at least 3 samples" in str(ex)
    else:
        raise AssertionError("n = 2 ran")


def test_n19_a_tank_order_naming_one_propellant_twice_is_refused():
    ex = _refusal({"stages[0].tank.order_bottom_to_top": ["fuel", "fuel"]})
    assert ex is not None and "TANKORDER" in str(ex), ex
    o = ex.options[0]
    assert size_vehicle(load_design(D, A, {o["path"]: o["value"]}), keep_history=False).converged


def test_n20_removing_a_missing_library_entry_says_so():
    src = open(os.path.join(ROOT, "src", "launch_vehicle", "webgui.py"), encoding="utf-8").read()
    h = src[src.index('if u.path == "/api/library":'):]
    h = h[:h.index("_ul.add(")]
    assert "if not done:" in h and "nothing was removed" in h
