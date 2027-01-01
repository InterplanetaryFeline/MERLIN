"""Fixes from review round 61 (review/REVIEW_61.md): a low orbit far above low orbits, inclinations outside 0-180 deg
and the latitude fix's label, the undo's wording, and the ascent table saying which split it flies."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from launch_vehicle.config_io import load_design                      # noqa: E402
from launch_vehicle.convergence import size_vehicle                   # noqa: E402

A = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
D = os.path.join(ROOT, "config", "default_design.yaml")


def _refusal(ov):
    try:
        size_vehicle(load_design(D, A, ov), keep_history=False)
    except Exception as ex:                                             # noqa: BLE001
        return ex
    return None


def _first_fix_sizes(ov, ex):
    o = ex.options[0]
    return size_vehicle(load_design(D, A, dict(ov, **{o["path"]: o["value"]})), keep_history=False).converged


def test_f1_a_leo_far_above_low_orbits_is_refused_with_fixes_that_size():
    ov = {"mission.orbit.perigee_altitude_km": 36000.0, "mission.orbit.apogee_altitude_km": 36000.0}
    ex = _refusal(ov)
    assert ex is not None and "ORBITALT" in str(ex) and "2,000 km" in str(ex), ex
    assert _first_fix_sizes(ov, ex)
    assert any(o.get("value") == "GTO" for o in ex.options)


def test_an_inclination_outside_0_to_180_is_refused_with_a_plane_the_site_reaches():
    for inc in (200.0, -20.0):
        ov = {"mission.orbit.inclination_deg": inc}
        ex = _refusal(ov)
        assert ex is not None and "ORBITINC" in str(ex), (inc, ex)
        assert _first_fix_sizes(ov, ex), inc


def test_f3_the_latitude_fix_says_the_latitude_it_sets():
    from launch_vehicle.orbit import launch_azimuth_deg, OrbitError
    try:
        launch_azimuth_deg(200.0, 28.5)
    except OrbitError as ex:
        o = next(o for o in ex.options if o["path"] == "mission.launch_site.latitude_deg")
        assert f"{abs(o['value']):.1f} deg" in o["label"] and "-" not in o["label"], o
    else:
        raise AssertionError("200 deg from 28.5 deg N was taken")


def test_f2_an_undo_says_the_value_now_in_force_not_that_the_user_asked_for_it():
    from launch_vehicle import webgui
    assert webgui._asked(24.15, 4.0) == " (now 24.15)"


def test_the_ascent_table_says_it_flies_each_case_on_its_own_split():
    with open(os.path.join(ROOT, "docs", "ASCENT_VALIDATION.md"), encoding="utf-8") as f:
        doc = f.read()
    with open(os.path.join(ROOT, "tools", "validate_ascent.py"), encoding="utf-8") as f:
        tool = f.read()
    for text in (doc, tool.replace('"\n          "', "")):
        assert "without the split optimiser" in text
