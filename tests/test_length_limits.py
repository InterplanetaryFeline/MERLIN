"""Length limits for a vehicle carried in pieces (asked 2026-12-24): a stage's and a booster's own maximum length, each
refused with a higher limit and a wider diameter that fits, sized before it is offered. The booster limit was offered
in the GUI and read by nothing until then."""
import os

from launch_vehicle import webgui
from launch_vehicle.config_io import load_design
from launch_vehicle.convergence import size_vehicle

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSUMP = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
DEFAULT = os.path.join(ROOT, "config", "default_design.yaml")
BOOSTED = os.path.join(ROOT, "examples", "example_boosters.yaml")
HEAVY = os.path.join(ROOT, "examples", "falcon_heavy.yaml")


def _issue(res, code):
    return next((i for i in res.issues if i.code == code), None)


def test_a_stage_over_its_limit_is_refused_with_a_higher_limit():
    res = size_vehicle(load_design(DEFAULT, ASSUMP, {"stages[0].max_length_m": 30.0}), keep_history=False)
    i = _issue(res, "STAGELEN")
    assert i is not None and i.level == "ERROR" and "interstage" in i.message
    assert i.field == "stages[0].max_length_m"
    (o,) = i.options
    assert o["path"] == "stages[0].max_length_m" and o["value"] >= res.stages[0].length_m
    assert o["value"] - res.stages[0].length_m < 0.1 + 1e-9


def test_a_booster_over_its_limit_is_refused_and_the_limit_is_read():
    ov = {"vehicle.optimise_dv_split": False}
    res = size_vehicle(load_design(BOOSTED, ASSUMP, dict(ov, **{"boosters.max_length_m": 10.0})), keep_history=False)
    i = _issue(res, "BOOSTLEN")
    assert i is not None and i.level == "ERROR" and i.field == "boosters.max_length_m"
    assert i.options[0]["value"] >= res.boosters.length_m
    ok = size_vehicle(load_design(BOOSTED, ASSUMP, dict(ov, **{"boosters.max_length_m": 30.0})), keep_history=False)
    assert _issue(ok, "BOOSTLEN") is None


def test_a_vehicle_over_its_limit_is_offered_a_higher_limit():
    res = size_vehicle(load_design(DEFAULT, ASSUMP, {"constraints.max_vehicle_length_m": 50.0}), keep_history=False)
    i = _issue(res, "VEHLEN")
    assert i.field == "constraints.max_vehicle_length_m"
    assert i.options[0]["value"] >= res.geometry.total_length


def test_the_wider_stage_offered_is_sized_and_fits():
    ov = {"stages[0].max_length_m": 30.0}
    res = size_vehicle(load_design(DEFAULT, ASSUMP, ov), keep_history=False)
    issues = [{"code": i.code, "field": i.field, "options": list(i.options or [])} for i in res.issues
              if i.code == "STAGELEN"]
    webgui._widen_fixes(DEFAULT, ASSUMP, ov, issues, res)
    wide = [o for o in issues[0]["options"] if o["path"] == "stages[0].diameter_m"]
    assert len(wide) == 1 and wide[0]["value"] > res.spec.stages[0].diameter_m and "checked" in wide[0]["note"]
    # sized as the GUI sizes it: with the split optimiser, which the default design uses
    from launch_vehicle.optimization import apply_optimum
    sp, _ = apply_optimum(load_design(DEFAULT, ASSUMP, dict(ov, **{"stages[0].diameter_m": wide[0]["value"]})))
    r2 = size_vehicle(sp, keep_history=False)
    assert r2.stages[0].length_m <= 30.0 and not any(i.code == "STAGELEN" for i in r2.issues)


def test_a_design_with_boosters_gets_a_booster_length_row():
    rows = {i["path"]: i for i in webgui.design_inputs(HEAVY, ASSUMP, describe=True)["items"]}
    r = rows["boosters.max_length_m"]
    assert r["value"] is None and r["units"] == "m" and "no limit" in r["source"]
