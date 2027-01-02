"""Fixes after review round 65 (review/REVIEW_65.md): the engine-thrust check covers engines that publish only a sea-level
thrust, its fixes each change something, the mass relations' nesting switch reads 'false' as off, and an engine count,
a number given as True, a thousands comma and a choice in the wrong case are each refused with the right fix."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from launch_vehicle.config_io import load_design, ConfigError               # noqa: E402
from launch_vehicle.convergence import size_vehicle                          # noqa: E402

A = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
D = os.path.join(ROOT, "config", "default_design.yaml")


def _size(ov):
    return size_vehicle(load_design(D, A, ov), keep_history=False)


def _pick(stage, name):
    import measure_manual_examples as m
    return m.pick(stage, name)


def _engdbtw(ov):
    return [i for i in _size(ov).issues if i.code == "ENGDBTW"]


def test_h1_an_engine_with_only_a_sea_level_thrust_is_checked():
    err = _engdbtw(_pick(0, "F-1"))
    assert err and "sea-level" in err[0].message, [i.message for i in err]


def test_h2_every_fix_changes_something_and_clears_the_error():
    ov = {**_pick(1, "Vulcain 2"), "stages[1].engine.n_engines": 1}
    err = _engdbtw(ov)
    assert err
    labels = [o["label"] for o in err[0].options]
    assert not any(l.startswith("Use one") for l in labels), labels
    assert labels[0].startswith("Fly the Vulcain 2's own thrust"), labels
    for o in err[0].options:
        assert not _engdbtw({**ov, **(o.get("set") or {o["path"]: o["value"]})}), o["label"]


def test_m1_the_scaled_engine_is_no_longer_named_after_the_real_one():
    ov = {**_pick(0, "Rutherford"), "stages[0].engine.n_engines": 9}
    o = next(o for o in _engdbtw(ov)[0].options if "scaled engine" in o["label"])
    assert o["set"]["stages[0].engine.from_database"] is None and o["set"]["stages[0].engine.mass_method"] == "mer"
    assert not any(x["label"].startswith("Use 1") for x in _engdbtw(ov)[0].options), "167 engines offered"


def test_m2_the_nesting_switch_reads_false_as_off():
    assert load_design(D, A, {"assumptions.mer.nested_stacking": "false"}).mer["nested_stacking"] is False
    try:
        load_design(D, A, {"assumptions.mer.nested_stacking": "maybe"})
    except ConfigError as ex:
        assert ex.options[0]["label"] == "Turn it on"
    else:
        raise AssertionError("'maybe' was read")


def test_low_inputs_are_refused_with_the_right_fix():
    from launch_vehicle.validation import InputError
    cases = [({"stages[0].engine.n_engines": 9.5}, "10 engines"), ({"stages[0].engine.n_engines": True}, "Put back the design's own value, 6"),
             ({"mission.payload_mass_kg": True}, "Put back the design's own value, 10000"),
             ({"mission.payload_mass_kg": "7,000"}, "Set it to 7,000")]
    for ov, first in cases:
        try:
            load_design(D, A, ov)
        except ConfigError as ex:
            assert ex.options[0]["label"] == first, (ov, [o["label"] for o in ex.options])
        else:
            raise AssertionError(ov)
    # with the split optimiser on, as the default design has it, 'FIXED' had been replaced before the check ran
    from launch_vehicle.optimization import apply_optimum
    spec, note = apply_optimum(load_design(D, A, {"vehicle.dv_allocation_mode": "FIXED"}))
    assert note is None and spec.dv_mode == "FIXED"
    for ov, first in (({"vehicle.dv_allocation_mode": "FIXED"}, "Use 'fixed'"), ({"mission.orbit.type": "sso"}, "Use SSO")):
        try:
            _size(ov)
        except InputError as ex:
            assert next(i for i in ex.issues if i.level == "ERROR").options[0]["label"] == first
        else:
            raise AssertionError(ov)
