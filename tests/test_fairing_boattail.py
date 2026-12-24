"""fairing.boattail: the taper from a wider fairing down to the stage under it (method M46).

Edberg & Costa p.5 describe Atlas V's payload fairing: its trailing portion, which tapers down to the smaller diameter,
is the boattail skirt - part of the fairing, dropped with it. Until 2026-12-24 the model built that taper as a forward
adapter cone on the upper stage, which carried it to orbit; on Falcon 9 that was 0.7 t of stage-2 inert mass the real
vehicle does not carry. The default is now the fairing's boattail, and `stage` keeps the old model.
"""
import pytest
from helpers import default_spec
from launch_vehicle.config_io import ConfigError
from launch_vehicle.convergence import size_vehicle
from launch_vehicle import mass_properties as mp

WIDE = {"fairing.diameter_m": 3.5}              # the default design's upper stage is 3.0 m across


def _size(**extra):
    return size_vehicle(default_spec(dict(WIDE, **extra)), keep_history=False)


def test_by_default_the_taper_is_the_fairings_boattail():
    r = _size()
    assert r.spec.fairing.boattail == "fairing"
    assert not [s for s in r.geometry.segments if s.kind == "fwd_adapter"]
    assert "Forward adapter cone" not in r.stages[-1].components
    bt = [s for s in r.geometry.segments if s.kind == "fairing_boattail"]
    assert len(bt) == 1 and bt[0].stage == 0
    assert bt[0].d_bot == pytest.approx(3.0) and bt[0].d_top == pytest.approx(3.5)
    assert bt[0].z0 == pytest.approx(r.geometry.fairing_base_z), "it starts where the stage ends"
    assert r.geometry.paf_z0 >= bt[0].z0 - 1e-9, "the payload adapter is not below the stage top"


def test_the_two_owners_give_the_same_shape_and_move_the_mass_between_stage_and_fairing():
    f, s = _size(), _size(**{"fairing.boattail": "stage"})
    bt = next(x for x in f.geometry.segments if x.kind == "fairing_boattail")
    cone = next(x for x in s.geometry.segments if x.kind == "fwd_adapter")
    for k in ("length", "d_bot", "d_top"):                     # element by element: the shim's approx takes numbers
        assert getattr(bt, k) == pytest.approx(getattr(cone, k)), f"the same cone either way ({k})"
    # everything above the upper stage's forward skirt has the same shape (the stages below differ: the masses do)
    top = lambda r: max(x.z1 for x in r.geometry.segments if x.kind == "fwd_skirt")  # noqa: E731
    assert f.geometry.total_length - top(f) == pytest.approx(s.geometry.total_length - top(s))
    for k in ("paf_z0", "paf_z1", "payload_z0", "payload_z1"):
        assert getattr(f.geometry, k) - top(f) == pytest.approx(getattr(s.geometry, k) - top(s)), k
    # with the taper on the fairing the fairing is heavier and the upper stage lighter
    assert f.fairing_mass_kg > s.fairing_mass_kg
    assert f.stages[-1].m_inert_burnout_kg < s.stages[-1].m_inert_burnout_kg
    # and since it is dropped early instead of carried to orbit, the vehicle is lighter
    assert f.glom_kg < s.glom_kg


def test_a_fairing_the_stages_size_has_no_boattail():
    r = size_vehicle(default_spec(), keep_history=False)
    assert not [s for s in r.geometry.segments if s.kind in ("fairing_boattail", "fwd_adapter")]


def test_the_boattail_is_in_the_mass_ledger_with_the_fairing():
    r = _size()
    items = [i for i in mp.build_ledger(r) if i.group == "Fairing"]
    assert any("boattail" in i.name for i in items)
    assert sum(i.mass_kg for i in items) == pytest.approx(r.fairing_mass_kg, rel=1e-9)
    bt = next(s for s in r.geometry.segments if s.kind == "fairing_boattail")
    z = next(i.z_m for i in items if "boattail" in i.name)
    assert bt.z0 < z < bt.z1


def test_an_unknown_owner_is_refused_with_both_choices_offered():
    with pytest.raises(ConfigError, match="fairing.boattail") as e:
        default_spec(dict(WIDE, **{"fairing.boattail": "interstage"}))
    assert {o["value"] for o in e.value.options} == {"fairing", "stage"}


def test_the_warning_on_a_cone_kept_on_the_stage_offers_the_fairing_boattail():
    r = _size(**{"fairing.boattail": "stage"})
    w = next(i for i in r.issues if i.code == "FAIRDIA")
    assert w.level == "WARNING"
    assert any(o["value"] == "fairing" for o in (w.options or []))


def test_the_boattail_on_the_fairing_is_a_note_not_a_warning_so_the_fix_clears_the_warning():
    """review/REVIEW_3.md C3/C4: nothing is wrong with a wider fairing that tapers down, and the stage form's fix,
    once applied, left the same warning standing."""
    r = _size()
    assert [i.level for i in r.issues if i.code == "FAIRDIA"] == ["INFO"]


def test_a_solid_top_stage_with_a_stage_level_inert_relation_keeps_the_cone_it_carries():
    """review/REVIEW_3.md B1: a published stage-level relation (Kibbey) stopped the build-up, and the cone kept on the
    stage went with it, so `stage` came out 0.4-5.7 % LIGHTER than `fairing`. The cone is not in the relation."""
    from launch_vehicle.config_io import load_design
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    design = os.path.join(root, "validation", "pegasus_xl.yaml")
    assump = os.path.join(root, "config", "engineering_assumptions.yaml")
    d = load_design(design, assump).stages[-1].diameter_m * 1.5
    r = {bt: size_vehicle(load_design(design, assump, {"fairing.diameter_m": d, "fairing.boattail": bt,
                                                       "mission.payload_envelope_diameter_m": 0.6 * d}),
                          keep_history=False) for bt in ("fairing", "stage")}
    top = r["stage"].stages[-1].components
    assert any(k.startswith("Solid stage inert") for k in top)
    assert top["Forward adapter cone"] > 0
    assert r["stage"].glom_kg > r["fairing"].glom_kg
