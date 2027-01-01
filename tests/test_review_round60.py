"""Fixes from review round 60 (review/REVIEW_60.md): an undo of the user's payload or orbit is not the first button,
an undo that sets what is in force is not offered, the report says how far off the orbit is, whole iteration limits."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from launch_vehicle.config_io import load_design                      # noqa: E402
from launch_vehicle.convergence import size_vehicle                   # noqa: E402
from launch_vehicle import webgui, report                             # noqa: E402

A = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
D = os.path.join(ROOT, "config", "default_design.yaml")

UNDO_PAYLOAD = {"label": "Undo your change to mission: payload mass 10,000 kg (you asked for 300)",
                "set": {"mission.payload_mass_kg": 10000.0}, "note": "checked: it sizes"}
NARROW = {"label": "Make this stage no wider than 1.032 m", "path": "stages[2].diameter_m", "value": 1.032}


def test_h1_an_undo_of_the_payload_goes_after_a_fix_that_keeps_it():
    assert webgui._mission_undo_last([UNDO_PAYLOAD, NARROW]) == [NARROW, UNDO_PAYLOAD]
    # a fix already known to be refused does not push the undo down: then the undo is the way out
    refused = dict(NARROW, refused=True)
    assert webgui._mission_undo_last([UNDO_PAYLOAD, refused]) == [UNDO_PAYLOAD, refused]
    # an undo of something that is not the mission keeps its place
    other = {"label": "Undo your change to boosters: count 2", "set": {"boosters.n_total": 2}}
    assert webgui._mission_undo_last([other, NARROW]) == [other, NARROW]


def test_h1_an_undo_names_what_the_user_asked_for():
    assert webgui._asked(300.0, 10000.0) == " (now 300)"
    assert webgui._asked(20000.0, 10000.0) == " (now 20,000)"


def test_h2_an_undo_that_sets_what_is_in_force_is_not_offered():
    assert webgui._same_value(1000, 1000.0) and webgui._same_value([0.4, 0.6], [0.4, 0.6])
    assert not webgui._same_value(300.0, 10000.0)
    own = load_design(D, A, {}).payload_mass_kg
    assert webgui._undo_fixes(D, A, {"mission.payload_mass_kg": own}) == []


def test_m2_the_report_says_how_far_the_orbit_is_from_the_target():
    class T:
        insertion = {"checked": True, "verdict": "reached", "headline": "in orbit", "inertial_speed_mps": 7800.0,
                     "inertial_gamma_deg": 0.0, "eccentricity": 0.18, "perigee_alt_m": 400e3, "apogee_alt_m": 3236e3,
                     "target_perigee_alt_m": 400e3, "target_apogee_alt_m": 400e3, "tolerance_perigee_m": 10e3,
                     "tolerance_apogee_m": 10e3, "notes": []}
    row = next(r for r in report._orbit_rows(T()) if r[0] == "Orbit at the end")[1]
    assert "apogee +2,836 km from it" in row and "the apogee is outside it" in row, row
    assert "Counted as reached within" not in row


def test_an_iteration_limit_that_is_not_whole_is_refused():
    try:
        size_vehicle(load_design(D, A, {"assumptions.convergence.max_iter": 2.5}), keep_history=False)
    except Exception as ex:                                             # noqa: BLE001
        assert "CONVSET" in str(ex), ex
    else:
        raise AssertionError("2.5 was taken")
