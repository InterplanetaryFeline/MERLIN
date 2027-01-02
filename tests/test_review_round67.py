"""Fixes after review round 66 (review/REVIEW_66.md): True is refused on every number input the design gives, the
propellant library's numbers are checked, and the scaled-engine fix renames the engine."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from launch_vehicle.config_io import load_design, ConfigError               # noqa: E402
from launch_vehicle.convergence import size_vehicle                          # noqa: E402
from launch_vehicle.validation import InputError                             # noqa: E402

A = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
D = os.path.join(ROOT, "config", "default_design.yaml")


def test_m3_true_is_refused_on_a_number_input_with_no_units():
    for path in ("stages[1].pressurant_mass_fraction_of_propellant", "stages[1].mixture_ratio_OF",
                 "stages[0].tank.ullage_oxidizer"):
        try:
            load_design(D, A, {path: True})
        except ConfigError as ex:
            assert ex.field == path and ex.options and ex.options[0]["label"].startswith("Put back"), str(ex)
        else:
            raise AssertionError(path)


def test_m4_the_propellant_librarys_numbers_are_checked():
    for path, v in (("propellants.LOX.insulation_kg_m2", "abc"), ("propellants.RP-1.tank_mer_ref_density", "abc"),
                    ("propellants.LOX.insulation_kg_m2", True)):
        try:
            size_vehicle(load_design(D, A, {path: v}), keep_history=False)
        except InputError as ex:
            i = next(i for i in ex.issues if i.code == "LIBVAL")
            assert i.field == path and i.options, (i.field, i.options)
        else:
            raise AssertionError((path, v))


def test_l1_the_scaled_engine_fix_renames_the_engine():
    import measure_manual_examples as m
    ov = {**m.pick(0, "Rutherford"), "stages[0].engine.n_engines": 9}
    r = size_vehicle(load_design(D, A, ov), keep_history=False)
    o = next(o for i in r.issues if i.code == "ENGDBTW" for o in i.options if "scaled engine" in o["label"])
    assert o["set"]["stages[0].engine.name"] == "Scaled engine (Rutherford Isp)"
    s = load_design(D, A, {**ov, **o["set"]})
    assert s.stages[0].engine.name == "Scaled engine (Rutherford Isp)" and not s.stages[0].engine.db_entry
