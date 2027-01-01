"""Fixes after review round 62 (review/REVIEW_62.md): the mission block's group put-back no longer comes first, on/off
inputs refuse anything but on or off, the length-limit raise says when the split is optimised again, an optimum that
does not fly is stepped back towards the design's own split, and a stage added by the stage-count control sizes and
flies as drafted."""
import os
import sys
import tempfile

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from launch_vehicle.config_io import load_design, ConfigError, _Loader      # noqa: E402
from launch_vehicle.convergence import size_vehicle                          # noqa: E402

A = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
D = os.path.join(ROOT, "config", "default_design.yaml")
TRI = os.path.join(ROOT, "examples", "example_3stage_leo.yaml")


def test_g2_the_mission_blocks_group_put_back_comes_after_the_other_fixes():
    from launch_vehicle import webgui
    group = {"label": "Put back every mission input you changed (2)",
             "set": {"mission.orbit.type": "LEO", "mission.orbit.perigee_altitude_km": 400.0}}
    keep = {"label": "Set the perigee to 1,000 km", "path": "mission.orbit.perigee_altitude_km", "value": 1000.0}
    out = webgui._mission_undo_last([group, keep])
    assert out == [keep, group]
    # a stage block's group put-back stays first (review/REVIEW_31.md N2)
    stage = {"label": "Put back every stage-1 input you changed (2)", "set": {"stages[0].diameter_m": 3.0}}
    assert webgui._mission_undo_last([stage, keep]) == [stage, keep]


def test_g2_an_sso_reads_an_sso():
    try:
        size_vehicle(load_design(D, A, {"mission.orbit.type": "SSO", "mission.orbit.perigee_altitude_km": 3000.0,
                                        "mission.orbit.apogee_altitude_km": 3000.0}), keep_history=False)
    except Exception as ex:                                                  # noqa: BLE001
        assert "an SSO orbit" in str(ex), str(ex)
    else:
        raise AssertionError("a 3,000 km SSO sized")


def test_an_on_off_input_refuses_anything_but_on_or_off():
    try:
        load_design(D, A, {"vehicle.optimise_dv_split": "maybe"})
    except ConfigError as ex:
        assert ex.field == "vehicle.optimise_dv_split"
        assert {o["value"] for o in ex.options} == {True, False}
        assert ex.options[0]["value"] is False                               # the default first
    else:
        raise AssertionError("'maybe' was accepted")
    assert load_design(D, A, {"vehicle.optimise_dv_split": "TRUE"}).optimise_dv is True
    assert load_design(D, A, {"vehicle.optimise_dv_split": 0}).optimise_dv is False
    try:
        load_design(D, A, {"vehicle.optimise_thrust_to_weight": 2})
    except ConfigError as ex:
        assert ex.field == "vehicle.optimise_thrust_to_weight"
    else:
        raise AssertionError("2 was accepted as on")


def test_the_length_limit_raise_says_the_split_is_optimised_again_only_when_it_is():
    from types import SimpleNamespace
    from launch_vehicle.validation import _raise_limit
    on = _raise_limit(SimpleNamespace(optimise_dv=True, stages=[1, 2]), 54.87, "constraints.max_vehicle_length_m")
    assert on["label"].endswith("(the split is optimised again)") and "mass can change" in on["note"]
    off = _raise_limit(SimpleNamespace(optimise_dv=False, stages=[1, 2]), 54.87, "constraints.max_vehicle_length_m")
    assert "optimised" not in off["label"] and "note" not in off
    assert on["value"] == off["value"] and on["path"] == off["path"]


def test_n13_an_optimum_that_does_not_fly_is_stepped_back_to_one_that_does():
    from launch_vehicle import optimization, trajectory
    spec = load_design(TRI, A)
    s, note = optimization.apply_optimum(spec)
    assert note["applied"] is True, note.get("why")
    assert "stepped back" in note["why"] and note["result"].get("flight_stepped_back")
    r = size_vehicle(s, keep_history=False)
    assert trajectory.orbit_check(r)["reached"] is True
    own = size_vehicle(load_design(TRI, A, {"vehicle.optimise_dv_split": False}), keep_history=False)
    assert r.glom_kg < own.glom_kg


def test_m1_a_stage_added_by_the_control_sizes_and_flies_as_drafted():
    from launch_vehicle import stage_count as sc, webgui, trajectory
    with open(D, encoding="utf-8") as fh:
        doc = yaml.load(fh, Loader=_Loader)
    d0 = doc["stages"][1]["diameter_m"]["v"]
    sc.set_count(doc, 3)
    assert doc["vehicle"]["dv_fractions"]["v"] == [0.44, 0.28, 0.28]
    notes = sc.fit_added_tanks(doc, 2, webgui._size_draft_doc)
    assert notes and "stage 3" in notes[0]
    tank = doc["stages"][2]["tank"]["diameter_m"]
    assert tank["t"] == "assumed" and tank["v"] < d0
    assert doc["stages"][2]["diameter_m"]["v"] == d0                         # the envelope stays the stage below's
    assert doc["stages"][1]["tank"]["diameter_m"]["v"] is None               # a stage that was there is not touched
    fh = tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False, encoding="utf-8")
    yaml.safe_dump(doc, fh, sort_keys=False)
    fh.close()
    try:
        r = size_vehicle(load_design(fh.name, A, {"vehicle.optimise_dv_split": False}), keep_history=False)
        assert r.converged and trajectory.orbit_check(r)["reached"] is True
    finally:
        os.unlink(fh.name)


def test_m1_only_the_added_stages_tanks_are_narrowed():
    from launch_vehicle import stage_count as sc

    class Refused(Exception):
        options = [{"label": "Narrow", "set": {"stages[1].tank.diameter_m": 2.0}}]

    with open(D, encoding="utf-8") as fh:
        doc = yaml.load(fh, Loader=_Loader)

    def size(_doc):
        raise Refused("too wide")
    assert sc.fit_added_tanks(doc, 2, size) == []                            # stage 2 was there: left alone
    assert doc["stages"][1]["tank"]["diameter_m"]["v"] is None
