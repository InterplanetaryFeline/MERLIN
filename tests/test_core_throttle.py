"""The core throttled while its strap-ons burn (boosters.core_throttle_fraction / core_throttle_after_s), added 2026-12-16.

Delta IV Heavy's core runs at full thrust off the pad and throttles down partway through the strap-on burn so that it
outlasts two strap-ons of its own size. The parallel burn (Edberg & Costa Sec. 5.11, Eq. 5:66) is split at the throttle time, the
core burns at the fraction from then until the last group burns out, and the flight scales the core's thrust with it.
"""
import math
import os

import pytest

from helpers import *                                        # noqa: F401,F403
from launch_vehicle import boosters as bst, trajectory as tj, webgui
from launch_vehicle.config_io import load_design
from launch_vehicle.convergence import size_vehicle
from launch_vehicle.units import G0
from launch_vehicle.validation import validate_spec

BOOST = os.path.join(ROOT, "examples", "example_boosters.yaml")


def group(n=4, mdot=100.0, isp=265.0, mp=7500.0, mi=2300.0, tb=75.0):
    return bst.BoosterGroup("test", n, mdot, isp, mp, mi, tb, mdot * G0 * isp)


def test_no_throttle_is_the_old_sequence_exactly():
    a = bst.phase_sequence(600000.0, 1000.0, 300.0, 200000.0, [group()])
    for thr in (None, (1.0, 30.0)):
        b = bst.phase_sequence(600000.0, 1000.0, 300.0, 200000.0, [group()], thr)
        assert [(p.name, p.duration_s, p.m_start_kg, p.m_end_kg, p.dv_mps) for p in a] == \
               [(p.name, p.duration_s, p.m_start_kg, p.m_end_kg, p.dv_mps) for p in b]


def test_the_parallel_burn_splits_at_the_throttle_time_and_conserves_mass():
    g = group()
    ph = bst.phase_sequence(600000.0, 1000.0, 300.0, 200000.0, [g], (0.6, 30.0))
    powered = [p for p in ph if p.duration_s > 0]
    full, thr, core = powered
    assert (full.duration_s, thr.duration_s) == (30.0, 45.0)
    assert (full.core_fraction, thr.core_fraction, core.core_fraction) == (1.0, 0.6, 1.0)
    assert "(core at 60 %)" in thr.name and "(core at" not in full.name
    core_alongside = 1000.0 * (30.0 + 0.6 * 45.0)
    assert bst.core_propellant_alongside(1000.0, [g], (0.6, 30.0)) == pytest.approx(core_alongside, rel=1e-12)
    # the parallel phases burn the core's throttled share and the boosters' whole load, shared by time
    burned = (full.m_start_kg - full.m_end_kg) + (thr.m_start_kg - thr.m_end_kg)
    assert burned == pytest.approx(core_alongside + 4 * 7500.0, rel=1e-12)
    assert core.m_start_kg - core.m_end_kg == pytest.approx(200000.0 - core_alongside, rel=1e-12)
    for p in powered:
        assert p.dv_mps == pytest.approx(G0 * p.isp_eff_s * math.log(p.m_start_kg / p.m_end_kg), rel=1e-12)


def test_a_throttle_after_the_boosters_burn_out_changes_nothing():
    a = bst.phase_sequence(600000.0, 1000.0, 300.0, 200000.0, [group()])
    b = bst.phase_sequence(600000.0, 1000.0, 300.0, 200000.0, [group()], (0.6, 80.0))
    assert [p.m_end_kg for p in a] == [p.m_end_kg for p in b]


def test_a_sized_vehicle_flies_the_core_at_the_fraction():
    ov = {"boosters.core_throttle_fraction": 0.6, "boosters.core_throttle_after_s": 20.0}
    plain = size_vehicle(load_design(BOOST, ASSUMP), keep_history=False)
    thr = size_vehicle(load_design(BOOST, ASSUMP, ov), keep_history=False)
    names = [p.name for p in thr.stages[0].phases if p.duration_s > 0]
    assert any("(core at 60 %)" in n for n in names)
    # less core propellant is burned alongside the boosters, so the core alone carries more of the stage's delta-v
    alone = lambda r: next(p for p in r.stages[0].phases if p.name == "Core stage alone").duration_s   # noqa: E731
    assert alone(thr) > alone(plain)
    veh = tj.ascent_vehicle_from_result(thr)
    s1 = thr.stages[0]
    b_full = next(b for b in veh.burns if "Parallel burn" in b.name and "(core at" not in b.name)
    b_thr = next(b for b in veh.burns if "(core at 60 %)" in b.name)
    assert b_full.thrust_vac_N - b_thr.thrust_vac_N == pytest.approx(0.4 * s1.thrust_vac_N, rel=1e-9)


def test_a_throttle_from_lift_off_is_refused_with_a_fix():
    spec = load_design(BOOST, ASSUMP)
    spec.boosters.core_throttle_fraction, spec.boosters.core_throttle_after_s = 0.6, 0.0
    try:
        validate_spec(spec)
        issues = []
    except Exception as ex:                                 # noqa: BLE001
        issues = getattr(ex, "issues", [])
    bad = [i for i in issues if i.code == "BOOSTTHROTTLE" and i.level == "ERROR"]
    assert bad and bad[0].field == "boosters.core_throttle_after_s"
    assert any(o.get("path") == "boosters.core_throttle_after_s" and o.get("value", 0) > 0 for o in bad[0].options)


def test_the_gui_offers_both_settings_under_the_booster_burn_time():
    rows = [i["path"] for i in webgui.design_inputs(BOOST, ASSUMP)["items"]]
    at = rows.index("boosters.burn_time_s")
    assert rows[at + 1:at + 3] == ["boosters.core_throttle_fraction", "boosters.core_throttle_after_s"]
