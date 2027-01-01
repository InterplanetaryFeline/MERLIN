"""Fixes from review round 58 (review/REVIEW_58.md): typed assumption values are checked as the design's are, an
assumption's undo names its shipped value, the wind endpoint checks before it stores, comparison names."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from launch_vehicle.config_io import load_design, ConfigError          # noqa: E402
from launch_vehicle.convergence import size_vehicle                    # noqa: E402

A = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
D = os.path.join(ROOT, "config", "default_design.yaml")


def _refused(ov):
    try:
        load_design(D, A, ov)
    except ConfigError as ex:
        return ex
    return None


def test_a1_a_typed_assumption_that_is_not_a_number_is_refused_with_the_shipped_value():
    for v in ("abc", float("nan"), float("inf"), [1, 2]):
        ex = _refused({"assumptions.mer.avionics_large_kg": v})
        assert ex is not None and ex.field == "assumptions.mer.avionics_large_kg", (v, ex)
        back = ex.options[0]
        assert back["value"] == 350 and "350 kg" in back["label"], back
        load_design(D, A, {back["path"]: back["value"]})


def test_a1_a_number_typed_as_text_is_read_as_the_number():
    a = size_vehicle(load_design(D, A, {"assumptions.mer.avionics_large_kg": "350"}), keep_history=False)
    b = size_vehicle(load_design(D, A, {}), keep_history=False)
    assert abs(a.glom_kg - b.glom_kg) < 1e-6


def test_a2_a_negative_physical_assumption_is_refused():
    for k in ("assumptions.mer.avionics_small_kg", "mer.paf_fraction_payload_threshold_kg"):
        ex = _refused({k: -1.0})
        assert ex is not None and "below zero" in str(ex), (k, ex)
        assert any(o["value"] == 0.0 for o in ex.options)


def test_a2_the_undo_of_an_assumption_names_its_shipped_value():
    from launch_vehicle import webgui
    src = open(os.path.join(ROOT, "src", "launch_vehicle", "webgui.py"), encoding="utf-8").read()
    body = src[src.index("def _undo_fixes("):]
    body = body[:body.index("\ndef ")]
    assert "load_yaml_annotated(assump_path)" in body
    assert webgui._undo_words("assumptions.mer.avionics_large_kg", "350") == "avionics large 350 kg"


def test_w1_the_wind_endpoint_runs_the_checks_size_makes_before_storing():
    src = open(os.path.join(ROOT, "src", "launch_vehicle", "webgui.py"), encoding="utf-8").read()
    h = src[src.index('if u.path == "/api/wind":'):]
    h = h[:h.index('if u.path == "/api/ksp_install":')]
    assert h.index("_check_wind_and_cost") < h.index('st["overrides"]["mission.wind." + k] = v')
    from launch_vehicle import validation as V
    spec = load_design(D, A, {})
    for wind in ({"kind": "hurricane"}, {"gust_increment_mps": -3.0}, {"gust_increment_mps": float("nan")}):
        spec.mission = dict(spec.mission, wind=wind)
        bad = []
        V._check_wind_and_cost(spec, lambda c, m, field=None, options=None: bad.append((c, m, field, options)))
        assert bad and bad[0][0] == "WIND" and bad[0][3], wind


def test_n14_a_comparison_name_with_a_path_separator_is_refused():
    from launch_vehicle import compare
    for name in ("../../evil", "a\\b"):
        try:
            compare.save(name, {})
        except ValueError as ex:
            assert "cannot contain" in str(ex)
        else:
            raise AssertionError(name)
