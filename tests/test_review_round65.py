"""Fixes after review round 64 (review/REVIEW_64.md): a database engine on a stage sized by thrust-to-weight is refused when
the ratio gives it a thrust far from its published one, every on/off input reads 'false' as off, two bad values are refused
by name, an undo of an engine or landing choice is not the first fix, the engine-database warning says what it filled, and
the command line refuses what the GUI refuses."""
import os
import sys
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from launch_vehicle.config_io import load_design, ConfigError               # noqa: E402
from launch_vehicle.convergence import size_vehicle                          # noqa: E402

A = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
D = os.path.join(ROOT, "config", "default_design.yaml")
RUTHERFORD = {"stages[0].engine.from_database": "Rutherford", "stages[0].engine.n_engines": 9,
              "stages[0].engine.mass_method": "user", "stages[0].engine.mass_user_per_engine_kg": 35.0,
              "stages[0].engine.isp_vac_s": 343.0, "stages[0].engine.isp_sl_s": 311.0}


def _size(ov):
    return size_vehicle(load_design(D, A, ov), keep_history=False)


def test_h1_an_engine_flown_far_from_its_published_thrust_is_refused_with_fixes_that_size():
    r = _size(RUTHERFORD)
    err = [i for i in r.issues if i.code == "ENGDBTW"]
    assert err and err[0].level == "ERROR", [i.code for i in r.issues]
    assert "Rutherford" in err[0].message and "26 kN" in err[0].message
    labels = [o["label"] for o in err[0].options]
    # 167 engines is not the first thing to click; a scaled engine with the mass for the thrust flown is (round 65 M3:
    # 167 is no longer offered at all)
    assert labels[0].startswith("Fly it as a scaled engine"), labels
    for o in err[0].options:
        ch = o.get("set") or {o["path"]: o["value"]}
        assert not [i for i in _size({**RUTHERFORD, **ch}).issues if i.code == "ENGDBTW"], o["label"]


def test_h1_the_engines_own_thrust_or_the_mer_is_not_refused():
    # the shipped default names no engine; the MER mass of a scaled engine is not a contradiction
    assert not [i for i in _size({}).issues if i.code == "ENGDBTW"]
    assert not [i for i in _size({**RUTHERFORD, "stages[0].engine.mass_method": "mer"}).issues if i.code == "ENGDBTW"]


def test_m1_false_typed_as_text_is_off_on_every_switch():
    s = load_design(D, A, {"mission.launch_site.include_earth_rotation": "false", "stages[0].tank.insulated_oxidizer": "false",
                           "mission.deorbit_last_stage": "false", "vehicle.tw_bind_structure": "false"})
    assert s.mission["include_earth_rotation"] is False
    assert s.stages[0].tank.insulated["oxidizer"] is False
    assert not s.mission.get("deorbit_last_stage")
    assert "structure" not in s.tw_bind
    for path in ("mission.launch_site.include_earth_rotation", "mission.deorbit_last_stage", "stages[0].frozen.enabled"):
        try:
            load_design(D, A, {path: "maybe"})
        except ConfigError as ex:
            assert ex.field == path and {o["label"] for o in ex.options} == {"Turn it off", "Turn it on"}
        else:
            raise AssertionError(path)


def test_m2_two_bad_values_are_refused_by_name_with_a_fix():
    from launch_vehicle.validation import InputError
    for ov, field in (({"stages[1].tank.arrangement": "side_by_side", "stages[1].tank.tanks_per_propellant": "two"},
                       "stages[1].tank.tanks_per_propellant"),
                      ({"mission.deorbit_last_stage": True, "mission.deorbit_perigee_m": "low"}, "mission.deorbit_perigee_m")):
        try:
            _size(ov)
        except InputError as ex:
            i = next(i for i in ex.issues if i.level == "ERROR")
            assert i.field == field and i.options, (i.field, i.options)
        else:
            raise AssertionError(ov)


def test_m3_an_undo_of_an_engine_or_landing_choice_comes_after_the_other_fixes():
    from launch_vehicle import webgui
    eng = {"label": "Undo your change to stages[0].engine", "set": {"stages[0].engine.from_database": None}}
    land = {"label": "Undo your change to stages[0].recovery", "set": {"stages[0].recovery.mode": None}}
    keep = {"label": "Give stage 1 28 % of the delta-v", "path": "vehicle.dv_fractions", "value": [0.28, 0.72]}
    assert webgui._mission_undo_last([eng, land, keep]) == [keep, eng, land]
    assert webgui._undo_words("stages[0].recovery.mode", "not set") == "no landing"


def test_l1_the_engine_database_warning_says_what_it_filled_and_what_the_design_kept():
    msg = next(i.message for i in _size({"stages[1].engine.from_database": "RD-0124"}).issues if i.code == "ENGDB")
    assert "Filled:" in msg and "the design keeps its own isp_vac_s" in msg and "mass is not used" in msg, msg


def test_l3_the_command_line_refuses_what_the_gui_refuses():
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
    for args in (["run", "--design", D, "--uncertainty", "--mc-samples", "2"], ["compare", "--designs", D]):
        p = subprocess.run([sys.executable, "-m", "launch_vehicle.main", *args, "--out", os.path.join(ROOT, "outputs", "_t65")],
                           capture_output=True, text=True, encoding="utf-8", env=env, cwd=ROOT)
        assert p.returncode == 2 and "ERROR" in p.stderr, (args, p.returncode, p.stderr[-300:])
