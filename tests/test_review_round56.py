"""Fixes from review round 56 (review/REVIEW_56.md): the in-range casing rule on boosters, its notes, the PAF boundary,
the report's refused-optimum sentence and the page's expired-result message."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from launch_vehicle.config_io import load_design                      # noqa: E402
from launch_vehicle.convergence import size_vehicle                   # noqa: E402
from launch_vehicle import mass_budget as mb, report, solid_inert as si  # noqa: E402

ASSUMP = os.path.join(ROOT, "config", "engineering_assumptions.yaml")


def _load(name, ov):
    return load_design(os.path.join(ROOT, "validation", name), ASSUMP, ov)


def test_ir4_a_solid_booster_on_in_range_is_sized_as_on_kibbey_nominal_and_is_told():
    ov = {"vehicle.optimise_dv_split": False}
    a = size_vehicle(_load("h2a_202.yaml", dict(ov, **{"boosters.inert_mass_method": "kibbey_medium"})), keep_history=False)
    b = size_vehicle(_load("h2a_202.yaml", dict(ov, **{"boosters.inert_mass_method": "in_range"})), keep_history=False)
    assert a.converged and b.converged
    assert abs(a.glom_kg - b.glom_kg) < 1e-6
    info = [i for i in b.issues if i.code == "CASERANGE"]
    assert info and info[0].level == "INFO" and "strap-on" in info[0].message


def test_ir1_ir5_the_in_range_note_says_the_inert_can_fall_and_the_margin_is_warned():
    r = size_vehicle(_load("epsilon.yaml", {"stages[2].motor.casing_mass_method": "in_range"}), keep_history=False)
    note = next(i for i in r.issues if i.code == "CASERANGE")
    hi = si.RELATIONS["star_motor"].valid_kg[1]
    assert "FALL" in note.message and f"{hi:,.0f} kg" in note.message
    if r.spec.stages[2].inert_margin_fraction > 0:
        assert any(i.code == "CASEMARGIN" and i.message.startswith("stage 3") for i in r.issues)


def test_ir2_the_star_fit_range_texts_come_from_the_data():
    rel = si.RELATIONS["star_motor"]
    top = max(m.m_prop_kg for m in si.MOTOR_DATASET)
    assert f"{top:,.0f} kg propellant" in rel.stats
    assert "4,590" not in rel.stats
    with open(os.path.join(ROOT, "src", "launch_vehicle", "method_register.py"), encoding="utf-8") as f:
        assert "4,590 kg of propellant" not in f.read()


def test_n2_a_payload_at_the_threshold_is_small_for_both_the_paf_and_the_avionics():
    sp = _load("epsilon.yaml", {"mission.payload_mass_kg": 1000.0})
    small = _load("epsilon.yaml", {"mission.payload_mass_kg": 999.0})
    # at the threshold both rules give their small-payload form, so the PAF moves smoothly from 999 kg
    assert abs(mb.paf_mass(sp) - mb.paf_mass(small)) < 1.0, (mb.paf_mass(sp), mb.paf_mass(small))
    assert sum(mb.avionics_mass_by_stage(sp).values()) == sum(mb.avionics_mass_by_stage(small).values())


def test_n4_the_refused_optimum_paragraph_does_not_say_the_same_thing_twice():
    why = "the optimum does not reach orbit. Your own split, which does reach orbit, was sized instead"
    p = report._optimised_note({"why": why, "applied": False})
    assert p.count("sized") == 1, p
    p = report._optimised_note({"why": "no split sizes", "applied": False})
    assert "own delta-v split" in p


def test_n1_the_pages_api_calls_say_an_expired_result_is_no_longer_kept():
    with open(os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html"), encoding="utf-8") as f:
        page = f.read()
    api = page[page.index("async function api(path, opts)"):page.index("function busy(on, msg)")]
    assert "no such run" in api and "no longer kept" in api
