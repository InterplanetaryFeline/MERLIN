"""Fixes from review round 57 (review/REVIEW_57.md): the inert mass margin's range, numbers that are not finite, the
tank volume lines beside a diverged sizing, the in-range margin warning, undo labels, whole stage counts, and 0/0."""
import os
import sys
import tempfile
import warnings

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from launch_vehicle.config_io import load_design, ConfigError          # noqa: E402
from launch_vehicle.convergence import size_vehicle                    # noqa: E402

A = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
D = os.path.join(ROOT, "config", "default_design.yaml")


def _refusal(ov, path=D):
    try:
        size_vehicle(load_design(path, A, ov), keep_history=False)
    except Exception as ex:                                             # noqa: BLE001
        return ex
    return None


def test_m1_a_negative_or_whole_inert_margin_is_refused_with_a_fix_that_sizes():
    for bad in (-1.5, -0.2, 1.0):
        ex = _refusal({"stages[0].inert_mass_margin_fraction": bad})
        assert ex is not None and "IMARG" in str(ex), (bad, ex)
        opt = next(o for o in ex.options if o.get("path") == "stages[0].inert_mass_margin_fraction")
        assert opt["value"] == 0.0
    assert size_vehicle(load_design(D, A, {"stages[0].inert_mass_margin_fraction": 0.0}), keep_history=False).converged


def test_m1_the_booster_margin_is_checked_too():
    ex = _refusal({"boosters.inert_mass_margin_fraction": -0.5}, os.path.join(ROOT, "examples", "example_boosters.yaml"))
    assert ex is not None and "IMARG" in str(ex) and "strap-on" in str(ex), ex


def test_m2_a_number_that_is_not_finite_is_refused_where_the_design_is_loaded():
    for ov, field in (({"mission.payload_mass_kg": float("nan")}, "mission.payload_mass_kg"),
                      ({"mission.payload_mass_kg": "inf"}, "mission.payload_mass_kg"),
                      ({"stages[0].engine.isp_vac_s": float("inf")}, "stages[0].engine.isp_vac_s"),
                      ({"vehicle.dv_fractions": [float("nan"), 0.5]}, "vehicle.dv_fractions")):
        try:
            load_design(D, A, ov)
        except ConfigError as ex:
            assert ex.field == field and "finite number" in str(ex), (ov, ex)
            back = ex.options[0]
            assert back["path"] == field
            load_design(D, A, {back["path"]: back["value"]})          # the offered value loads
        else:
            raise AssertionError(f"{ov} was taken")


def test_m3_a_diverged_sizing_has_no_bare_tank_volume_lines_and_its_undo_reads_plainly():
    from launch_vehicle import webgui
    out = webgui.run_sizing(os.path.join(ROOT, "examples", "example_design.yaml"), A, {"mission.payload_mass_kg": 5.0},
                            tempfile.mkdtemp(), "r57")
    codes = [i.get("code") for i in out["issues"]]
    assert "CONV" in codes and "TANKVOL" not in codes
    conv = next(i for i in out["issues"] if i.get("code") == "CONV")
    assert any("payload mass 10,000 kg" in o["label"] for o in conv["options"]), conv["options"]


def test_m4_the_in_range_margin_warning_is_conditional_on_the_size():
    r = size_vehicle(load_design(os.path.join(ROOT, "validation", "epsilon.yaml"), A,
                                 {"stages[2].motor.casing_mass_method": "in_range"}), keep_history=False)
    w = next(i for i in r.issues if i.code == "CASEMARGIN" and i.message.startswith("stage 3"))
    assert w.message.split(":", 1)[1].strip().startswith("if the stage sizes above") and "STAR fit" in w.message


def test_n10_a_stage_count_that_is_not_whole_is_refused():
    from launch_vehicle import stage_count as sc
    for bad in (2.5, True, "3.7"):
        try:
            sc.set_count({"stages": []}, bad)
        except sc.StageCountError as ex:
            assert "whole number" in str(ex), (bad, ex)
        else:
            raise AssertionError(bad)


def test_n12_a_massless_shell_has_no_zero_over_zero():
    from launch_vehicle import inertia
    z, r = np.array([0.0, 1.0, 2.0]), np.array([1.0, 1.0, 1.0])
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        zc, jr, jp = inertia.shell_of_revolution(0.0, z, r)
    assert (jr, jp) == (0.0, 0.0) and np.isfinite(zc)
