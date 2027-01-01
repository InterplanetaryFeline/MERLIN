"""Fixes after review round 63 (review/REVIEW_63.md): the stage count gives the same vehicle whatever way it is reached,
removing a stage gives its share back to the stage below, an error with a fix is listed before one without, and a
blank on/off input is asked for rather than read as off."""
import copy
import os
import sys
import tempfile

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from launch_vehicle.config_io import load_design, ConfigError, _Loader      # noqa: E402

A = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
D = os.path.join(ROOT, "config", "default_design.yaml")


def _doc():
    with open(D, encoding="utf-8") as fh:
        return yaml.load(fh, Loader=_Loader)


def _count(doc, n):
    from launch_vehicle import stage_count as sc, webgui
    note = sc.set_count(doc, n)
    return sc.fit_added_tanks(doc, note["was"], webgui._size_draft_doc)


def _shape(doc):
    return ([round(x, 6) for x in doc["vehicle"]["dv_fractions"]["v"]],
            [((s.get("tank") or {}).get("diameter_m") or {}).get("v") for s in doc["stages"]])


def test_h1_four_stages_by_way_of_three_are_the_four_stages_reached_in_one_step():
    direct = _doc()
    _count(direct, 4)
    stepped = _doc()
    _count(stepped, 3)
    notes = _count(stepped, 4)
    assert _shape(stepped) == _shape(direct), (_shape(stepped), _shape(direct))
    assert any("stage 3's tanks narrowed" in n for n in notes), notes
    # and back down: three stages by way of four are the three reached from two
    three = _doc()
    _count(three, 3)
    _count(stepped, 3)
    assert _shape(stepped) == _shape(three)


def test_l1_removing_a_stage_gives_its_share_back():
    from launch_vehicle import stage_count as sc
    doc = _doc()
    was = list(doc["vehicle"]["dv_fractions"]["v"])
    sc.set_count(doc, 3)
    sc.set_count(doc, 2)
    assert [round(x, 6) for x in doc["vehicle"]["dv_fractions"]["v"]] == [round(x, 6) for x in was]
    assert "given back to the new top stage" in doc["vehicle"]["dv_fractions"]["s"]


def test_l2_a_blank_switch_is_asked_for_and_a_missing_one_takes_its_default():
    for path in ("vehicle.optimise_dv_split", "vehicle.optimise_thrust_to_weight",
                 "stages[0].engine.use_upper_stage_engine"):
        try:
            load_design(D, A, {path: None})
        except ConfigError as ex:
            assert "is blank" in str(ex) and ex.field == path, str(ex)
            assert {o["label"] for o in ex.options} == {"Turn it off", "Turn it on"}
        else:
            raise AssertionError(f"a blank {path} was read without a word")
    from launch_vehicle.config_io import _flag
    assert _flag({}, "optimise_dv_split", False, "vehicle.optimise_dv_split") is False


def test_m2_an_error_with_a_fix_is_listed_before_one_without():
    from launch_vehicle import webgui
    with tempfile.TemporaryDirectory() as wd:
        out = webgui.run_sizing(D, webgui.DEFAULT_ASSUMPTIONS, {"mission.payload_mass_kg": 1.0e6}, wd, "r64m2")
    errors = [i for i in out.get("issues") or [] if i.get("level") == "ERROR"]
    assert errors, out.get("error")
    assert errors[0].get("options"), [(i.get("code"), bool(i.get("options"))) for i in errors]
