"""The in_range casing method (2027-01-01): each solid relation inside the propellant range it was fitted to.

It was tried as the default and measured worse once the avionics the sizing gives a small top stage were counted
(docs/SOLID_RELATIONS_DATA.md, docs/ACCURACY.md section 6), so it is offered, not the default. These tests keep it working:
its hand-over from star_motor to kibbey_medium is continuous, which is what lets a stage near the boundary be sized at
all (Epsilon's third stage, about 4,400 kg of propellant, did not converge across a jump), and the GUI and the input
checks know it.
"""
import os
import sys
from helpers import *                                        # noqa: F401,F403

sys.path.insert(0, os.path.join(ROOT, "tools"))
from launch_vehicle import solid_inert as si, gui_meta      # noqa: E402
from launch_vehicle.config_io import load_design             # noqa: E402
from launch_vehicle.convergence import size_vehicle          # noqa: E402

ASSUMP = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
HI = si.RELATIONS["star_motor"].valid_kg[1]


def test_the_share_moves_smoothly_across_the_band():
    assert si.in_range_weight(HI / si.IN_RANGE_BAND * 0.99) == 1.0
    assert si.in_range_weight(HI) == 0.0 and si.in_range_weight(2 * HI) == 0.0
    ws = [si.in_range_weight(HI / si.IN_RANGE_BAND * (si.IN_RANGE_BAND ** (i / 20))) for i in range(21)]
    assert all(a >= b for a, b in zip(ws, ws[1:])) and abs(ws[0] - 1.0) < 1e-9 and abs(ws[-1]) < 1e-9
    assert si.resolve("in_range", 500.0) == "star_motor" and si.resolve("in_range", 50000.0) == "kibbey_medium"
    assert si.resolve("kibbey_high", 500.0) == "kibbey_high"


def test_the_stage_inert_is_continuous_at_both_ends_of_the_band():
    import measure_solid_relations as msr
    import tempfile
    import yaml
    from launch_vehicle.config_io import _Loader
    path = os.path.join(ROOT, "validation", "minotaur1.yaml")
    with open(path, encoding="utf-8") as f:
        doc = yaml.load(f, Loader=_Loader)
    doc["stages"][2]["motor"]["casing_mass_method"]["v"] = "in_range"
    # not in validation/, where a file left by a killed run would sit among the check cases (review round 56, N5)
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False, encoding="utf-8") as tf:
        yaml.safe_dump(doc, tf, sort_keys=False)
        tmp = tf.name
    try:
        for edge in (HI, HI / si.IN_RANGE_BAND):
            below, above = msr.stage_inert(tmp, 2, edge * 0.999), msr.stage_inert(tmp, 2, edge * 1.001)
            assert abs(above / below - 1.0) < 0.01, (edge, below, above)
    finally:
        os.unlink(tmp)


def test_a_stage_near_the_boundary_is_sized():
    ov = {f"stages[{k}].motor.casing_mass_method": "in_range" for k in range(3)}
    r = size_vehicle(load_design(os.path.join(ROOT, "validation", "epsilon.yaml"), ASSUMP, ov), keep_history=False)
    assert r.converged and not [i.code for i in r.issues if i.level == "ERROR"]
    assert any(i.code == "CASERANGE" for i in r.issues)


def test_the_gui_offers_it_and_the_default_stays_kibbey_medium():
    keys = [k for k, _ in gui_meta._casing_choices()]
    assert "in_range" in keys and "kibbey_medium" in keys
    with open(os.path.join(ROOT, "tools", "make_validation_cases.py"), encoding="utf-8") as f:
        gen = f.read()
    assert 'casing="in_range"' not in gen and gen.count('casing="kibbey_medium"') >= 16
