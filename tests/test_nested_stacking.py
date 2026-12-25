"""Parts that stand inside each other (mer.nested_stacking, M120): the geometry of each rule, that the old end-to-end
stacking is still there, and that the layout is closer to real vehicles with it."""
import os
import sys

import pytest
from helpers import *                                        # noqa: F401,F403
from launch_vehicle import geometry as geo, method_register
from launch_vehicle.config_io import load_design
from launch_vehicle.convergence import size_vehicle

ASSUMP = os.path.join(ROOT, "config", "engineering_assumptions.yaml")


def _case(name, nest, **ov):
    path = os.path.join(ROOT, "validation", name + ".yaml")
    return size_vehicle(load_design(path, ASSUMP, dict(ov, **{"mer.nested_stacking": nest})), keep_history=False)


def _len(res, stage, kind):
    return sum(s.length for s in res.geometry.segments if s.stage == stage and s.kind == kind)


def test_the_nozzle_above_uses_the_skirt_below():
    a, b = _case("falcon9", False), _case("falcon9", True)
    fwd = _len(b, 1, "fwd_skirt")
    st = b.spec.stages[0]
    need = geo.engine_protrusion(b.spec.stages[1], b.stages[1].envelope) + st.interstage_clearance_m
    assert _len(a, 1, "interstage") == pytest.approx(need)
    assert _len(b, 1, "interstage") == pytest.approx(max(st.interstage_min_length_m, need - fwd))
    g = b.geometry
    dome = max(s.z1 for s in g.segments if s.stage == 1 and s.kind == "tank")
    assert g.engine_exit_z[2] >= dome + st.interstage_clearance_m - 1e-9, "the nozzle clears the dome under it"


def test_the_adapter_stands_in_the_cone_and_the_fairing_shrinks_by_as_much():
    a, b = _case("vega", False), _case("vega", True)
    cone = _len(b, 0, "fairing_boattail")              # the fairing's own boattail by default (Edberg & Costa p.5)
    assert cone > 0 and _len(b, 4, "fwd_adapter") == 0
    inside = min(cone, b.geometry.paf_z1 - b.geometry.paf_z0)
    cone_top = next(s.z1 for s in b.geometry.segments if s.kind == "fairing_boattail")
    assert cone_top - b.geometry.paf_z0 == pytest.approx(inside)
    cyl = lambda r: sum(s.length for s in r.geometry.segments if s.kind == "fairing_cyl")       # noqa: E731
    assert cyl(a) - cyl(b) == pytest.approx(inside)
    assert b.geometry.payload_z1 + b.spec.fairing.axial_clearance_m == pytest.approx(
        next(s.z1 for s in b.geometry.segments if s.kind == "fairing_cyl")), "the payload keeps its room"


def test_bare_narrow_tanks_get_skirts_of_their_own_size_and_skinned_ones_do_not():
    b = _case("h2a_202", True)
    st = b.spec.stages[1]
    assert st.tank.diameter_m < st.diameter_m
    assert _len(b, 2, "intertank") == pytest.approx(st.intertank_over_D * st.tank.diameter_m)
    c = _case("h2a_202", True, **{"stages[1].tank.construction": "skinned"})
    assert _len(c, 2, "intertank") == pytest.approx(st.intertank_over_D * st.diameter_m)


def test_a_solid_motors_nozzle_starts_at_its_casing():
    b = _case("scout_g1", True)
    for st, r in zip(b.spec.stages, b.stages):
        env, skirt = r.envelope, st.aft_skirt_over_D * st.diameter_m
        assert env.embed_fraction == pytest.approx(max(st.motor.embed_fraction, min(1.0, skirt / env.length_m)))
        assert env.protrusion_m <= max(env.length_m - skirt, 0.0) + 1e-9


def test_segments_still_stack_without_gaps():
    for case in ("vega", "saturn5", "pegasus_xl"):
        seg = _case(case, True).geometry.segments
        for lo, up in zip(seg, seg[1:]):
            assert up.z0 == pytest.approx(lo.z1) and up.length >= 0


def test_a_tank_a_shade_too_wide_is_accepted_with_more_ullage():
    r = _case("h3_24l", True)
    t = next(t for t in r.stages[1].tanks if t.role == "oxidizer")
    assert r.converged and t.volume_check() == pytest.approx(0.0, abs=1e-9)


def test_the_layout_is_closer_to_real_vehicles():
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import validate_lengths as v
    new = v.summary(v.measure())
    ref = v.reference_tables()[0]
    old = [abs(v.layout(k, ref[k], {"mer.nested_stacking": False})[0] / ref[k]["length"][0] - 1) for k in ("vega", "h2a_202", "titan2", "m_v")]
    now = [abs(v.layout(k, ref[k])[0] / ref[k]["length"][0] - 1) for k in ("vega", "h2a_202", "titan2", "m_v")]
    assert all(n < o for n, o in zip(now, old))
    # 17 since 2026-12-24: Epsilon joined when its user's manual gave every stage's propellant. The median rose from
    # under 11 % to 11.1 % with it (Epsilon +11.6 %) and with Falcon 9's real 5.2 m fairing: sourced inputs, not the layout
    # 7 within 10 % since 2026-12-25: Pegasus XL's published length is the user guide's 16.9 m, not Wikipedia's 17.6 m,
    # so its 19.0 m went from +8 % to +13 %. A corrected reference, not a change to the layout
    assert new["n"] == 17 and new["median_abs"] < 0.115 and new["within_10"] >= 7


def test_the_method_is_registered():
    assert "M120" in str(method_register.REGISTER)
