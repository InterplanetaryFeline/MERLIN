"""Compare designs, the live geometry preview, and the configuration layout.

Compare: the numbers are the sized vehicles', a missing parameter is None and never 0, a design is sized once,
designs with different stage counts and with strap-ons compare, and comparisons can be saved.
Preview: it is a real sizing, so changing a diameter or a length changes the drawing the way it should.
"""
import json
import os

import pytest
from helpers import *                                        # noqa: F401,F403
from launch_vehicle import compare as C, webgui

PAGE = os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html")


def _v(name):
    return os.path.join(ROOT, "validation", f"{name}.yaml")


def _sized(name):
    from launch_vehicle.optimization import apply_optimum
    return size_vehicle(apply_optimum(load_design(_v(name), ASSUMP))[0])


_THREE = {}


def _three():
    """Three vehicles compared once for the module (a plain helper: the offline runner has no fixtures)."""
    if "r" in _THREE:
        return _THREE["r"]
    ids = ["mass.glom", "mission.payload", "propulsion.s1.isp_vac", "propulsion.s3.isp_vac", "mass.boosters",
           "breakdown.s1", "geometry.s2.d", "mission.orbit", "propulsion.s1.engine"]
    ds = [{"key": "f9", "path": _v("falcon9")}, {"key": "a64", "path": _v("ariane64")}, {"key": "vega", "path": _v("vega")}]
    _THREE["r"] = C.compare(ds, ids, ASSUMP)
    return _THREE["r"]


def _val(r, pid, key):
    return next(p for p in r["parameters"] if p["id"] == pid)["values"][key]


def test_compared_numbers_are_the_sized_vehicles():
    three = _three()
    for key, name in (("f9", "falcon9"), ("a64", "ariane64"), ("vega", "vega")):
        res = _sized(name)
        assert _val(three, "mass.glom", key) == pytest.approx(res.glom_kg, rel=1e-12)
        assert _val(three, "geometry.s2.d", key) == pytest.approx(res.spec.stages[1].diameter_m)
        assert sum(_val(three, "breakdown.s1", key).values()) == pytest.approx(sum(res.stages[0].components.values()), rel=1e-12)


def test_a_parameter_a_design_does_not_have_is_none_not_zero():
    three = _three()
    assert _val(three, "propulsion.s3.isp_vac", "f9") is None and _val(three, "propulsion.s3.isp_vac", "vega") > 0
    assert _val(three, "mass.boosters", "f9") is None and _val(three, "mass.boosters", "a64") > 0
    assert [d["n_stages"] for d in three["designs"]] == [2, 2, 4]


def test_text_parameters_come_through():
    three = _three()
    assert _val(three, "mission.orbit", "f9") in ("LEO", "SSO", "GTO", "CUSTOM")
    assert isinstance(_val(three, "propulsion.s1.engine", "vega"), str)


def test_a_design_is_sized_once_and_kept():
    import time
    ds = [{"key": "e", "path": _v("electron")}]
    C.compare(ds, ["mass.glom"], ASSUMP)
    t = time.time()
    C.compare(ds, ["mass.glom"], ASSUMP)
    assert time.time() - t < 0.5, "the second comparison should come from the cache, not a new sizing"


def test_the_trajectory_is_flown_only_when_asked_for():
    r = C.compare([{"key": "e", "path": _v("electron")}], ["traj.max_q", "traj.h_t", "aero.cd"], ASSUMP)
    q, h, cd = (next(p for p in r["parameters"] if p["id"] == i)["values"]["e"] for i in ("traj.max_q", "traj.h_t", "aero.cd"))
    assert q > 0 and len(h["x"]) == len(h["y"]) > 10 and len(cd["x"]) == len(cd["y"])
    assert next(p for p in r["parameters"] if p["id"] == "traj.h_t")["kind"] == "series"


def test_unsaved_changes_can_be_compared():
    r = C.compare([{"key": "now", "path": _v("electron"), "overrides": {"mission.payload_mass_kg": 150.0}},
                   {"key": "file", "path": _v("electron")}], ["mission.payload", "mass.glom"], ASSUMP)
    assert _val(r, "mission.payload", "now") == 150.0 and _val(r, "mission.payload", "file") == 200.0
    assert _val(r, "mass.glom", "now") < _val(r, "mass.glom", "file")


def test_a_design_that_cannot_be_sized_keeps_its_row():
    r = C.compare([{"key": "bad", "path": _v("electron"), "overrides": {"stages.0.diameter_m": -1.0}}], ["mass.glom"], ASSUMP)
    assert r["designs"][0]["ok"] is False and r["designs"][0]["error"]
    assert r["parameters"][0]["values"].get("bad") is None, "no number for a design that did not size"


def test_comparisons_can_be_saved_and_listed():
    cfg = {"designs": [{"key": "f9", "path": "validation/falcon9.yaml"}], "groups": [{"name": "Mass", "params": ["mass.glom"]}]}
    path = C.save("pytest comparison", cfg)
    try:
        assert any(s["name"] == "pytest comparison" and s["config"] == cfg for s in C.saved())
    finally:
        os.remove(path)


def test_every_catalogue_parameter_reads_without_error():
    three = _three()
    tree = C.vehicle_tree(_v("ariane64"), ASSUMP, None, ("trajectory",))
    for p in C.catalogue(4):
        p.get(tree)                                         # raises if a getter is wrong


def test_the_preview_follows_a_diameter_and_a_length():
    base = webgui.preview_geometry(_v("falcon9"), {})
    wide = webgui.preview_geometry(_v("falcon9"), {"stages[0].diameter_m": 5.0})
    assert base["ok"] and wide["ok"]
    assert {s["d_bot"] for s in wide["segments"] if s["stage"] == 1} == {5.0}
    assert wide["total_length_m"] < base["total_length_m"], "a wider first stage holds the same propellant in a shorter tank"
    longer = webgui.preview_geometry(_v("falcon9"), {"mission.payload_mass_kg": 30000.0})
    assert longer["total_length_m"] > base["total_length_m"]


def test_the_preview_draws_boosters_and_reports_a_design_it_cannot_draw():
    a = webgui.preview_geometry(_v("ariane64"), {})
    assert a["boosters"]["n"] == 4 and a["boosters"]["segments"] and a["max_span_m"] > a["max_diameter_m"]
    bad = webgui.preview_geometry(_v("falcon9"), {"stages[0].diameter_m": -1})
    assert bad["ok"] is False and bad["error"]


def test_the_preview_handles_every_stage_count():
    for name, n in (("electron", 2), ("saturn5", 3), ("vega", 4)):
        p = webgui.preview_geometry(_v(name), {})
        assert p["ok"] and len(p["stages"]) == n


def test_the_page_has_the_new_layout():
    page = open(PAGE, encoding="utf-8").read()
    for probe in ('id="wsCfg"', 'id="wsRes"', 'id="cfgtabs"', 'id="preview"', "function cfgTabOf(", "function allStagesTable(",
                  "function previewSvg(", "function requestPreview()", "function applyLock(", "function lockPaths()",
                  '["studies", "Compare designs"]', "function renderStudies(v)", "function renderTradeSweep(v)",
                  "function lineChart(", "function stackedBars(", "/api/compare_designs", "/api/comparisons"):
        assert probe in page, probe
    assert '"Trade & compare"' not in page


def test_loading_a_design_is_quick_after_the_first_time():
    import time
    webgui.list_designs()
    t = time.time()
    webgui.list_designs()
    assert time.time() - t < 1.0


def test_a_solid_stage_does_not_offer_a_liquid_propellant_combination():
    """The combination fills fuel, oxidiser and O/F; a solid stage has none of them and the loader refuses one. The
    page has no such field on a solid stage and keeps it on a liquid one."""
    peg = {i["path"] for i in webgui.design_inputs(os.path.join(ROOT, "validation", "pegasus_xl.yaml"), ASSUMP)["items"]}
    assert any(p.startswith("stages[2].") for p in peg) and not any(p.endswith(".propellant_combination") for p in peg)
    liq = {i["path"] for i in webgui.design_inputs(os.path.join(ROOT, "config", "default_design.yaml"), ASSUMP)["items"]}
    assert {"stages[0].propellant_combination", "stages[1].propellant_combination"} <= liq


def test_the_stages_are_one_tab_whose_cells_are_full_fields():
    """A tab per stage repeated what the side-by-side table already showed; the table is now the Stages tab, and each
    cell carries what the card row does: the lock, the revert, the notes and their fixes, the needs-a-value mark."""
    page = open(os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html"), encoding="utf-8").read()
    assert 'if (/^Stage \d+$/.test(section)) return "Stages";' in page
    assert "All stages side by side" not in page and '"All stages"' not in page
    assert '[el("div", {class: "ctl"}, fieldControl(it)), ...fieldNotes(it)]' in page
    assert 'needsValue(it) ? "needs" : "", isLocked(it.path) ? "locked" : ""' in page
    assert "S.reveal = path;" in page, "Go to brings a folded stage field into the table"


def test_the_preview_does_not_warn_about_a_split_search_it_switched_off_itself():
    """The preview sizes the split as entered, so it switches the split search off for its one sizing. It left the T/W
    search on, and validation then warned that the T/W search runs inside a split search "which is off" - on Electron
    with both ticked. The owner saw the warning, pressed its fix, and the field was marked changed (2026-12-17)."""
    on = {"vehicle.optimise_dv_split": True, "vehicle.optimise_thrust_to_weight": True}
    pv = webgui.preview_geometry(_v("electron"), on)
    assert pv["ok"], pv
    assert not [i for i in pv["issues"] if "split search, which is off" in i["message"]], pv["issues"]
    # the warning itself still stands where it is true: a design that really has the split search off
    from launch_vehicle.config_io import load_design
    from launch_vehicle.convergence import size_vehicle
    spec = load_design(_v("electron"), os.path.join(ROOT, "config", "engineering_assumptions.yaml"),
                       {"vehicle.optimise_dv_split": False, "vehicle.optimise_thrust_to_weight": True})
    assert any("split search, which is off" in i.message for i in size_vehicle(spec, keep_history=False).issues)
