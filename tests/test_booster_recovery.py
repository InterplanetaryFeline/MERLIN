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


def test_keeping_more_than_the_load_for_the_landing_is_a_refusal_whose_fix_sizes():
    """10,000 t of descent propellant typed for a 396 t booster came back to the GUI as a Python trace, and its "land on a
    ship" button kept the same 10,000 t (review/REVIEW_26.md). It is a sizing refusal aimed at the number typed."""
    from launch_vehicle.convergence import SizingError
    ov = {"boosters.recovery.propellant_method": "user", "boosters.recovery.propellant_kg": 1.0e7}
    try:
        size_vehicle(load_design(J3, ASSUMP, ov), keep_history=False)
    except SizingError as ex:
        assert ex.field == "boosters.recovery.propellant_kg"
        fix = ex.options[0]
        assert fix["path"] == "boosters.recovery.propellant_kg" and 0 < fix["value"] < 395700.0
        res = size_vehicle(load_design(J3, ASSUMP, dict(ov, **{fix["path"]: fix["value"]})), keep_history=False)
        assert res.converged and not [i for i in res.issues if i.level == "ERROR"]
    else:
        raise AssertionError("10,000 t of descent propellant in a 396 t booster was accepted")


# ---------------------------------------------------------------------------------------------- round 26 (2026-12-27)
def test_other_hardware_heavier_than_the_booster_is_a_refusal_whose_fix_sizes():
    from launch_vehicle.convergence import SizingError
    ov = {"boosters.recovery.other_hardware_kg": 1.0e6}
    try:
        size_vehicle(load_design(J3, ASSUMP, ov), keep_history=False)
    except SizingError as ex:
        assert ex.field == "boosters.recovery.other_hardware_kg"
        fix = ex.options[0]
        res = size_vehicle(load_design(J3, ASSUMP, dict(ov, **{fix["path"]: fix["value"]})), keep_history=False)
        assert res.converged and not [i for i in res.issues if i.level == "ERROR"]
    else:
        raise AssertionError("1,000 t of recovery hardware on a 396 t booster was accepted")


def test_zero_typed_descent_propellant_is_refused_as_a_fraction_of_zero_is():
    with pytest.raises(ConfigError) as ei:
        load_design(J3, ASSUMP, {"boosters.recovery.propellant_method": "user", "boosters.recovery.propellant_kg": 0.0})
    assert "0 kg" in str(ei.value)
    assert any(o.get("value") == "simulated" for o in ei.value.options)


def test_the_landing_mode_is_read_whatever_its_case():
    spec = load_design(J3, ASSUMP, {"boosters.recovery.mode": "RTLS"})
    assert spec.boosters.recovery["mode"] == "rtls"


def test_unfreezing_a_fixed_thrust_stage_says_its_thrust_stays():
    res = size_vehicle(load_design(FH, ASSUMP), keep_history=False)
    v = next(i for i in res.issues if i.code == "ALLFROZEN")
    opt = next(o for o in v.options if o.get("path") == "stages[0].frozen.enabled")
    assert "914 kN" in opt["note"] and "may not leave the pad" in opt["note"]


def test_a_frozen_core_set_to_land_is_not_said_to_grow_and_gets_no_split_fixes():
    from launch_vehicle.convergence import SizingError
    with pytest.raises(SizingError) as ei:
        size_vehicle(load_design(J3, ASSUMP, {"stages[0].recovery.mode": "rtls"}), keep_history=False)
    assert "frozen" in str(ei.value) and "without end" not in str(ei.value)
    assert not [o for o in ei.value.options if "vehicle.dv_fractions" in (o.get("set") or {})
                or "vehicle.optimise_dv_split" in (o.get("set") or {})]


def test_a_solid_booster_too_small_for_its_domes_is_offered_a_propellant_load_that_sizes():
    from launch_vehicle.convergence import SizingError
    boosters = "examples/example_boosters.yaml"
    with pytest.raises(SizingError) as ei:
        size_vehicle(load_design(boosters, ASSUMP, {"boosters.propellant_mass_each_kg": 1.0}), keep_history=False)
    labels = [o["label"] for o in ei.value.options]
    assert not [x for x in labels if "this stage" in x]
    fix = next(o for o in ei.value.options if o.get("path") == "boosters.propellant_mass_each_kg")
    res = size_vehicle(load_design(boosters, ASSUMP, {fix["path"]: fix["value"]}), keep_history=False)
    assert res.converged


def test_the_payload_an_all_frozen_vehicle_is_offered_reaches_orbit_with_its_boosters_landing():
    """The figure was found with the landing of the payload asked for, and fell 38 m/s short (review/REVIEW_26.md C3)."""
    ov = {"boosters.recovery.mode": "rtls"}
    res = size_vehicle(load_design(FH, ASSUMP, ov), keep_history=False)
    v = next(i for i in res.issues if i.code == "ALLFROZEN")
    fix = next(o for o in v.options if o.get("path") == "mission.payload_mass_kg")
    again = size_vehicle(load_design(FH, ASSUMP, dict(ov, **{fix["path"]: fix["value"]})), keep_history=False)
    assert next(i for i in again.issues if i.code == "ALLFROZEN").level == "INFO"


# ---------------------------------------------------------------------------------------------- round 27 (2026-12-27)
SOYUZ = "validation/soyuz2_1b.yaml"


def test_a_frozen_core_refused_on_its_entry_gets_no_split_fixes():
    from launch_vehicle.convergence import SizingError
    with pytest.raises(SizingError) as ei:
        size_vehicle(load_design(J3, ASSUMP, {"stages[0].recovery.mode": "ship", "boosters.recovery.mode": "ship"}),
                     keep_history=False)
    assert not [o for o in ei.value.options if "vehicle.dv_fractions" in (o.get("set") or {})
                or "vehicle.optimise_dv_split" in (o.get("set") or {})]


def test_a_liquid_booster_too_small_for_its_domes_is_not_a_solid_motor_and_its_fix_builds():
    from launch_vehicle.convergence import SizingError
    with pytest.raises(SizingError) as ei:
        size_vehicle(load_design(SOYUZ, ASSUMP, {"boosters.propellant_mass_each_kg": 1.0}), keep_history=False)
    assert "solid motor" not in str(ei.value)
    fix = next(o for o in ei.value.options if o.get("path") == "boosters.propellant_mass_each_kg")
    res = size_vehicle(load_design(SOYUZ, ASSUMP, {fix["path"]: fix["value"]}), keep_history=False)
    assert res.converged


def test_a_smaller_load_per_booster_narrows_the_booster_when_its_domes_need_it():
    from launch_vehicle.mass_budget import booster_fits, fit_load_fix
    spec = load_design(SOYUZ, ASSUMP)
    opt = fit_load_fix(spec, {"label": "Carry 18,956 kg per booster", "path": "boosters.propellant_mass_each_kg",
                              "value": 18956.0})
    D = opt["set"]["boosters.diameter_m"]
    assert D < spec.boosters.diameter_m and booster_fits(spec, D, 18956.0)
    assert not booster_fits(spec, spec.boosters.diameter_m, 18956.0)


def test_the_usual_value_put_back_is_named():
    with pytest.raises(ConfigError) as ei:
        load_design(J3, ASSUMP, {"boosters.recovery.propellant_method": "fraction",
                                 "boosters.recovery.propellant_fraction": 0.9})
    assert ei.value.options[0]["label"] == "Put back 8.5 %, the usual value"
