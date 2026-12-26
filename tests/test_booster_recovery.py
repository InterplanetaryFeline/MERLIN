"""Strap-on boosters that land (boosters.recovery, recovery.py, M128). Added 2026-12-26: Falcon Heavy's side boosters fly
back, and nothing in the tool could say so."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from launch_vehicle.config_io import ConfigError, load_design            # noqa: E402
from launch_vehicle.convergence import size_vehicle                      # noqa: E402
from launch_vehicle import webgui                                        # noqa: E402

ASSUMP = "config/engineering_assumptions.yaml"
FH = "examples/falcon_heavy.yaml"
J3 = "examples/falcon_heavy_boosters_land.yaml"
FRACTION = {"boosters.recovery.mode": "rtls", "boosters.recovery.propellant_method": "fraction",
            "boosters.recovery.propellant_fraction": 0.2}


def test_the_landing_propellant_comes_out_of_the_boosters_load_not_on_top_of_it():
    """As Falcon Heavy's side boosters do: the tanks are the same, the booster burns less on the way up, for a shorter time
    at the same thrust, and drops what it kept with itself."""
    thrown = size_vehicle(load_design(FH, ASSUMP), keep_history=False).boosters
    kept = size_vehicle(load_design(FH, ASSUMP, FRACTION), keep_history=False).boosters
    load = 395700.0
    assert kept.m_recovery_prop_each_kg == pytest.approx(0.2 / 1.2 * load, rel=1e-6)       # a fifth of what it burns
    assert kept.m_prop_each_kg == pytest.approx(load - kept.m_recovery_prop_each_kg, rel=1e-9)
    assert kept.mdot_each_kgs == pytest.approx(thrown.mdot_each_kgs, rel=1e-9)            # the same engines
    assert kept.burn_time_s == pytest.approx(thrown.burn_time_s * kept.m_prop_each_kg / load, rel=1e-6)
    hw = kept.recovery_hardware_each_kg
    assert hw > 0 and "Landing legs" in kept.components and "Grid fins" in kept.components
    # what is dropped at burnout: the hardware, and the propellant kept for the landing with it
    assert kept.m_inert_each_kg == pytest.approx(thrown.m_inert_each_kg + hw + kept.m_recovery_prop_each_kg, rel=1e-6)


def test_a_solid_booster_cannot_land_and_is_offered_the_ways_out():
    try:
        load_design("examples/example_boosters.yaml", ASSUMP, {"boosters.recovery.mode": "rtls"})
    except ConfigError as ex:
        assert ex.field == "boosters.recovery.mode"
        assert {o.get("value") for o in ex.options} == {"expendable", "liquid"}
    else:
        spec = load_design("examples/example_boosters.yaml", ASSUMP)
        assert spec.boosters.kind != "solid", "a solid booster was allowed to land"


def test_the_gui_offers_booster_landing_for_liquid_boosters_only():
    items = webgui.design_inputs(FH, ASSUMP, describe=True)["items"]
    rec = {i["path"]: i for i in items if i["path"].startswith("boosters.recovery.")}
    assert rec["boosters.recovery.mode"]["value"] == "expendable"
    assert [c["value"] for c in rec["boosters.recovery.mode"]["choices"]] == ["expendable", "ship", "rtls"]
    assert {i["topic"] for i in rec.values()} == {"Recovery and landing"}
    assert {i["section"] for i in rec.values()} == {"Strap-on boosters"}
    assert rec["boosters.recovery.propellant_fraction"]["shown_when"]["path"] == "boosters.recovery.propellant_method"
    spec = load_design("examples/example_boosters.yaml", ASSUMP)
    if spec.boosters.kind == "solid":
        solid = webgui.design_inputs("examples/example_boosters.yaml", ASSUMP)["items"]
        assert not [i for i in solid if i["path"].startswith("boosters.recovery.")]


def test_jupiter_3_flies_its_side_boosters_back_to_the_launch_site():
    """The shipped example, as Falcon Heavy flew Jupiter 3: Falcon 9's stages frozen, the core throttled as SpaceX's timeline
    implies. Each booster is flown down from where the ascent drops it."""
    res = size_vehicle(load_design(J3, ASSUMP), keep_history=False)
    assert res.converged
    q = res.booster_recovery
    assert q["mode"] == "rtls" and q["method"] == "simulated"
    f = q["flight"]
    assert abs(f["x_m"]) < 3000.0, "the boosters did not come down at the launch site"
    assert f["boostback_kg"] > 0
    assert q["descent_propellant_each_kg"] == pytest.approx(res.boosters.m_recovery_prop_each_kg, rel=1e-9)
    assert res.dv_achieved_mps > res.dv_required_mps          # a standard GTO is less than the flight did
    assert not [i for i in res.issues if i.level == "ERROR"]
    out = webgui.result_json(res, "t")
    assert out["booster_recovery"]["n"] == 2


def test_a_throttled_core_that_outlasts_its_boosters_is_not_boostburn():
    """The core's burn as its phases fly it: compared at full flow, a throttled core that outlasts its boosters by 87 s was
    refused as lasting no longer than them (148 s against 148 s)."""
    off = {"boosters.recovery.mode": "expendable"}
    codes = lambda ov: {i.code for i in size_vehicle(load_design(J3, ASSUMP, ov), keep_history=False).issues}  # noqa: E731
    assert "BOOSTBURN" not in codes(off)
    assert "BOOSTBURN" in codes(dict(off, **{"boosters.core_throttle_fraction": 1.0}))


def test_the_preview_draws_legs_and_fins_on_boosters_that_land():
    pv = webgui.preview_geometry(FH, FRACTION)
    assert pv["ok"] and pv["boosters"]["legs"] and pv["boosters"]["fins"] == 4
    assert not webgui.preview_geometry(FH, {})["boosters"]["legs"]


def test_the_drawings_and_the_poster_show_legs_and_fins_on_boosters_that_land():
    """Every drawing, the Vehicle Poster's included, draws the vehicle with schematic_2d.draw_hardware: landing boosters
    had none there, though the live preview showed them."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from launch_vehicle import recovery, schematic_2d as s2
    land = size_vehicle(load_design(FH, ASSUMP, FRACTION), keep_history=False)
    thrown = size_vehicle(load_design(FH, ASSUMP), keep_history=False)
    r = recovery.drawn_boosters(land)
    assert r["legs"] and r["fins"]["n"] == 4
    assert recovery.drawn_boosters(thrown) is None

    def leg_patches(res):
        fig, ax = plt.subplots()
        s2.draw_hardware(ax, res)
        n = sum(1 for p in ax.patches if matplotlib.colors.same_color(p.get_facecolor()[:3], s2.COL["leg"]))
        plt.close(fig)
        return n
    assert leg_patches(land) > leg_patches(thrown)
    assert any("landing legs" in h.get_label() for h in s2._drawing_key(land))
