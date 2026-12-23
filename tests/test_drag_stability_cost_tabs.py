"""Added 2026-12-22: the drag plot (with the strap-ons on and off), the revamped Stability tab, and countries of your own
for the cost estimate."""
import json
import os
import sys
import tempfile
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

ROOT = os.path.join(os.path.dirname(__file__), "..")
A = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
BOOSTED = os.path.join(ROOT, "examples", "example_boosters.yaml")
PLAIN = os.path.join(ROOT, "config", "default_design.yaml")


def _size(path):
    from launch_vehicle.config_io import load_design
    from launch_vehicle.convergence import size_vehicle
    return size_vehicle(load_design(path, A), keep_history=False)


def test_the_drag_table_gives_the_shape_without_strap_ons_and_a_curve_to_plot():
    from launch_vehicle import trajectory as tj
    dt = tj.fly_design(_size(BOOSTED)).drag_table
    assert dt["core_shape"] == "stage 1 and above"
    for r in dt["rows"]:
        # the strap-ons add drag on the same reference area, engines on and off
        assert r["core_total"] < r["total"] and r["core_total_power_off"] < r["total_power_off"]
        assert r["total_power_off"] > r["total"]
    c = dt["curve"]
    assert len(c) > 100 and c[0]["mach"] == 0.1 and abs(c[-1]["mach"] - 6.0) < 1e-9
    assert all(p["core_on"] < p["on"] for p in c)
    plain = tj.fly_design(_size(PLAIN)).drag_table
    assert plain["core_shape"] is None and "core_total" not in plain["rows"][0] and "core_on" not in plain["curve"][0]


def test_the_stability_tab_gets_its_checks_curves_and_budget():
    from launch_vehicle import aerodynamics, control, trajectory as tj
    from launch_vehicle.webgui import _stability_summary
    res = _size(PLAIN)
    tr = tj.fly_design(res)
    cp = aerodynamics.cp_over_trajectory(res, tr, None, every=2)
    ctl = control.assess(res, tr, cp["rows"])
    s = _stability_summary(cp, ctl, tr)
    json.dumps(s, allow_nan=False)                       # strictly valid JSON: no infinities reach the page
    assert len(s["series"]) == len(cp["rows"])
    assert len(s["checks"]) == 4 and {"rule", "limit", "value", "passed"} <= set(s["checks"][0])
    assert s["limits"] == {"controllability": control.MIN_CONTROLLABILITY_RATIO, "t_double_s": control.MIN_TIME_TO_DOUBLE_S,
                           "trim_deg": control.MAX_STEADY_GIMBAL_DEG}
    assert s["margin_min"] <= s["max_q"]["margin_cal"] <= s["margin_max"]
    assert abs(s["budget"]["rss_deg"] - ctl.budget["rss_deg"]) < 1e-12
    assert any(p["controllability"] is not None for p in s["series"])
    # without the control assessment the static part still comes through
    bare = _stability_summary(cp, None, tr)
    assert "checks" not in bare and bare["series"][0]["controllability"] is None


def test_a_country_of_your_own_sets_f8_and_travels_with_the_design():
    from launch_vehicle import cost, user_library as ul
    lib = os.path.join(tempfile.mkdtemp(), "my_library.yaml")
    ul.add("region", "Testland", {"f8": "0.9"}, "my own estimate", "assumed", path=lib)
    res = _size(PLAIN)
    usa = cost.estimate(res, inputs={"region": "USA"})
    with mock.patch.object(ul, "USER_LIBRARY_PATH", lib):
        assert cost.regions()["Testland"] == 0.9
        mine = cost.estimate(res, inputs={"region": "Testland"})
        j = cost.as_json(mine)
        assert ["Testland", "Testland (f8 = 0.90, yours)"] in j["regions"] and j["region_factors"]["Testland"] == 0.9
        assert not ul.extra_entries(None, lib)           # countries are not engineering assumptions
    assert abs(mine.development_wyr / usa.development_wyr - 0.9) < 1e-9
    # on a machine without the country, the design's own region_f8 is used and the country is listed as the design's
    carried = cost.estimate(res, inputs={"region": "Testland", "region_f8": 0.9})
    assert abs(carried.development_wyr - mine.development_wyr) < 1e-6
    assert cost.as_json(carried)["regions"][-1] == ["Testland", "Testland (f8 = 0.90, from this design)"]
    try:
        cost.estimate(res, inputs={"region": "Testland"})
    except cost.CostInputError as ex:
        assert "+ own" in str(ex)
    else:
        raise AssertionError("a country that is nowhere should be refused")


def test_a_country_may_not_take_one_of_koelles_names():
    from launch_vehicle import user_library as ul
    lib = os.path.join(tempfile.mkdtemp(), "my_library.yaml")
    try:
        ul.add("region", "Japan", {"f8": 1.0}, "x", path=lib)
    except ul.LibraryError as ex:
        assert ex.field == "entry_name" and "Koelle" in str(ex)
    else:
        raise AssertionError("Japan is one of Koelle's countries")
    try:
        ul.add("region", "Somewhere", {"f8": 50}, "x", path=lib)
    except ul.LibraryError as ex:
        assert ex.field == "f8"
    else:
        raise AssertionError("f8 = 50 is outside the accepted range")
