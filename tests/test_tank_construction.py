"""Tank construction (M112) and pressure-fed stages (M113). Asked for on 2026-12-09:

"There should be a 'structural tank' checkbox; when selected, the tank would also serve as the rocket's skin, sharing the
same diameter as the stage and bearing structural loads. Otherwise, the mass of the tank and the mass of the skin should
be calculated separately. Entering a tank diameter smaller than the stage diameter should automatically deselect this
option." And: "an option to select the engine cycle - pressure-fed versus ... turbopump-fed".

Built from Edberg & Costa's relations only: the skin is Table 8.8 line 1 (13.3 kg/m2), the pressurant bottle Table 8.7 (COPV),
the helium at Edberg & Costa's 350 bar with its R and gamma. Electric pumps are not built: their battery is not in Edberg & Costa.
A third construction, exposed, exists because several real upper stages neck in with nothing over the tank (Delta II's
second stage, Vega's AVUM), and a file that does not say keeps how it was always sized.
"""
from __future__ import annotations
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from launch_vehicle import pressure_feed                                               # noqa: E402
from launch_vehicle.config_io import load_design                                       # noqa: E402
from launch_vehicle.convergence import size_vehicle, SizingError                       # noqa: E402
from launch_vehicle.validation import InputError                                       # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
H2A = os.path.join(ROOT, "validation", "h2a_202.yaml")
DEFAULT = os.path.join(ROOT, "config", "default_design.yaml")
THREE = os.path.join(ROOT, "examples", "example_3stage_leo.yaml")


def _size(path, **ov):
    return size_vehicle(load_design(path, A, ov), keep_history=False)


def test_a_file_that_does_not_say_is_sized_as_before():
    """H-IIA's second-stage tanks (2.8 m) are narrower than the stage (4 m): exposed, no skin, nothing changes."""
    from launch_vehicle.tank_sizing import construction
    r = _size(H2A)
    assert construction(r.spec.stages[1]) == "exposed" and construction(r.spec.stages[0]) == "structural"
    assert not any("Skin" in k for s in r.stages for k in s.components)
    same = _size(H2A, **{"stages[1].tank.construction": "exposed"})
    assert same.glom_kg == r.glom_kg


def test_a_skinned_tank_carries_the_skin_over_its_length():
    r = _size(H2A, **{"stages[1].tank.construction": "skinned"})
    st, s2 = r.spec.stages[1], r.stages[1]
    k = r.spec.mer["unpressurized_kg_m2"] * st.structure_mass_factor
    L = sum(g.length for g in r.geometry.stage_segments(2) if g.kind == "tank")
    assert abs(s2.components["Skin over the tanks"] - k * math.pi * st.diameter_m * L) < 1e-6
    # the outer mold line is the skin, the tank keeps its own diameter
    tanks = [g for g in r.geometry.stage_segments(2) if g.kind == "tank"]
    assert all(g.outer_d_bot == st.diameter_m and g.d_bot < st.diameter_m for g in tanks)
    assert r.glom_kg > _size(H2A).glom_kg


def test_a_structural_tank_narrower_than_its_stage_is_refused_with_the_ways_out():
    """A structural tank IS the stage's skin, so it cannot be narrower than the stage. The refusal offers the three ways
    out as buttons: a separate skin, the stage's diameter, or exposed."""
    from launch_vehicle.validation import validate_spec
    spec = load_design(H2A, A)
    spec.stages[1].tank.construction = "structural"
    try:
        validate_spec(spec)
        ex = None
    except InputError as e:
        ex = e
    assert ex is not None and "TANKCON" in str(ex) and ex.field == "stages[1].tank.construction"
    got = {(o.get("path"), o.get("value")) for o in ex.options}
    assert {("stages[1].tank.construction", "skinned"), ("stages[1].tank.diameter_m", None),
            ("stages[1].tank.construction", "exposed")} <= got


# ---- pressure-fed -------------------------------------------------------------------------------------------------

PF = {"stages[2].engine.feed_system": "pressure_fed", "stages[2].engine.chamber_pressure_Pa": 1.0e6,
      "stages[2].tank.mass_method_fuel": "pressure_vessel", "stages[2].tank.mass_method_oxidizer": "pressure_vessel",
      "stages[2].tank.pressure_fuel_Pa": 1.5e6, "stages[2].tank.pressure_oxidizer_Pa": 1.5e6}


def test_the_helium_balance_closes_and_the_bottle_is_table_8_7():
    r = _size(THREE, **PF)
    st = r.spec.stages[2]
    tanks = r.stages[2].tanks
    mer = r.spec.mer
    h = pressure_feed.pressurant(tanks, st.tank.pressure_Pa, mer)
    R, g, p0, T0 = (mer["pressurant_R_J_kgK"], mer["pressurant_gamma"], mer["pressurant_bottle_pressure_Pa"],
                    mer["pressurant_temperature_K"])
    p_t = max(st.tank.pressure_Pa.values())
    T_f = T0 * (p_t / p0) ** ((g - 1) / g)
    out = sum(st.tank.pressure_Pa[t.role] * t.V_int for t in tanks) / (R * T0)
    left = p_t * h["bottle_volume_m3"] / (R * T_f)
    assert abs(h["helium_kg"] - out - left) < 1e-6 * h["helium_kg"]          # what left the bottle + what stayed
    assert abs(h["bottle_kg"] - (115.3 * h["bottle_volume_m3"] + 3.0)) < 1e-9
    c = r.stages[2].components
    assert c["Pressurant helium"] == h["helium_kg"] and c["Pressurant bottle (COPV)"] == h["bottle_kg"]
    assert "Pressurant system" not in c


def test_pressure_fed_is_heavier_than_pump_fed_and_says_its_engine_is_the_pump_fed_relation():
    pump = _size(THREE)
    pf = _size(THREE, **PF)
    assert pf.stages[2].m_dry_kg > 2 * pump.stages[2].m_dry_kg
    assert any(i.code == "FEEDENG" for i in pf.issues)
    from launch_vehicle import cost
    assert cost._engine_code(pf.spec.stages[2]) == "EP" and cost._engine_code(pump.spec.stages[2]) == "EL"


def test_a_pressure_fed_stage_must_use_pressure_vessel_tanks_above_the_chamber_pressure():
    for ov, words in (({"stages[2].engine.feed_system": "pressure_fed"}, "pressure-vessel method"),
                      ({**PF, "stages[2].tank.pressure_fuel_Pa": 0.9e6}, "more than the chamber pressure")):
        try:
            _size(THREE, **ov)
            msg = ""
        except (InputError, SizingError) as e:
            msg = str(e)
        assert words in msg, ov


# ---- the GUI ------------------------------------------------------------------------------------------------------

def test_the_gui_offers_both_choices_as_the_users_and_keeps_them_consistent():
    from launch_vehicle import webgui
    items = webgui.design_inputs(H2A, A, describe=True)["items"]
    by = {i["path"]: i for i in items}
    c1, f1 = by["stages[1].tank.construction"], by["stages[1].engine.feed_system"]
    assert c1["value"] == "exposed" and c1["provenance"] == "user"
    assert {o["value"] for o in c1["choices"]} == {"structural", "skinned", "exposed"}
    assert f1["value"] == "pump" and {o["value"] for o in f1["choices"]} == {"pump", "electric", "pressure_fed"}
    page = open(os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html"), encoding="utf-8").read()
    assert "function tankRules()" in page and "if (tankRules()) renderInputs();" in page
    assert 'setVal(cp, "skinned")' in page and "setVal(tp, null)" in page and 'setVal(mp, "pressure_vessel")' in page
    pv = webgui.preview_geometry(H2A, {"stages[1].tank.construction": "skinned"})
    assert pv["ok"] and any(s["skin_d"] for s in pv["segments"])


# ---- what the input panels fold away ------------------------------------------------------------------------------
# Reported 2026-12-09: "when I switch to pressure fed and fix the fuel tank pressure, I then get the error of the ox tank
# pressure; the field appears ONLY after I click go to ox tank pressure. How many more are hidden?" Measured over the 37
# shipped designs: 12 inputs that a check can refuse a design over sat in the "assumed or unused" fold - the delta-v
# split in 33 designs, the fairing diameter in 13, the tank pressures in 30. Now the brief, every choice, every input the
# current choices require, and every input a current refusal names are kept in view.

def _page():
    return open(os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html"), encoding="utf-8").read()


def test_the_brief_and_every_choice_are_never_folded():
    from launch_vehicle import webgui
    items = webgui.design_inputs(os.path.join(ROOT, "validation", "falcon9.yaml"), A, describe=True)["items"]
    by = {i["path"]: i for i in items}
    for p in ("vehicle.dv_fractions", "fairing.diameter_m", "stages[1].diameter_m", "stages[0].engine.n_engines",
              "mission.payload_mass_kg"):
        assert by[p].get("brief"), p
    page = _page()
    assert "r.brief || !!r.choices || promoted(r) || errs.has(r.path) ||" in page


def test_the_tank_pressures_come_into_view_when_the_choices_require_them():
    from launch_vehicle import webgui
    items = webgui.design_inputs(DEFAULT, A, describe=True)["items"]
    by = {i["path"]: i for i in items}
    for role in ("fuel", "oxidizer"):
        pw = by[f"stages[1].tank.pressure_{role}_Pa"]["promote_when"]
        assert {"path": f"stages[1].tank.mass_method_{role}", "values": ["pressure_vessel"]} in pw
        assert {"path": "stages[1].engine.feed_system", "values": ["pressure_fed"]} in pw
    assert any(c["path"] == "stages[0].engine.gimbal_method" for c in by["stages[0].engine.chamber_pressure_Pa"]["promote_when"])


def test_a_refusal_names_every_input_and_the_page_offers_each():
    from launch_vehicle import webgui
    pv = webgui.preview_geometry(DEFAULT, {"stages[1].engine.feed_system": "pressure_fed",
                                           "stages[1].tank.mass_method_fuel": "pressure_vessel",
                                           "stages[1].tank.mass_method_oxidizer": "pressure_vessel"})
    assert not pv["ok"]
    assert {"stages[1].tank.pressure_fuel_Pa", "stages[1].tank.pressure_oxidizer_Pa"} <= set(pv["fields"])
    page = _page()
    assert "const gotos = [...new Set([e.field, ...(e.fields || []), ...(e.options || []).flatMap(o => Object.keys(o.set || {}))]" in page
    assert "err.fields = j.fields || null;" in page and "...errorFieldSet()]" in page


def test_both_low_tanks_are_one_refusal_with_a_minimum_viable_fix():
    """Reported 2026-12-09: the two tanks' refusals read as one, so fixing the fuel seemed to uncover the oxidiser;
    and there was no button. Now one refusal names both, and one click sets both to just above the chamber pressure."""
    from launch_vehicle import webgui
    base = {"stages[0].engine.feed_system": "pressure_fed", "stages[0].tank.mass_method_fuel": "pressure_vessel",
            "stages[0].tank.mass_method_oxidizer": "pressure_vessel"}
    pv = webgui.preview_geometry(DEFAULT, base)
    assert not pv["ok"] and pv["error"].count("FEED") == 1 and "fuel and oxidiser tanks" in pv["error"]
    fix = [o for o in pv["options"] if o.get("set")]
    assert len(fix) == 1 and "minimum viable pressure, 71.0 bar" in fix[0]["label"]
    assert fix[0]["set"] == {"stages[0].tank.pressure_fuel_Pa": 7.1e6, "stages[0].tank.pressure_oxidizer_Pa": 7.1e6}
    assert "no injector or line losses" in fix[0]["note"]
    after = webgui.preview_geometry(DEFAULT, {**base, **fix[0]["set"]})
    assert after["ok"] or "FEED" not in (after.get("error") or "")
    page = _page()
    assert "function optionChanges(o)" in page and "const canApply = !!optionChanges(opt);" in page


def test_a_pump_fed_chamber_pressure_on_a_pressure_fed_stage_comes_with_a_fix():
    """At 71 bar a pressure-fed first stage's tanks are so heavy the sizing diverged; the warning offers the top of the
    pressure-fed band (engine database, M56) with the tanks just above it, and with that the vehicle closes."""
    base = {"stages[0].engine.feed_system": "pressure_fed", "stages[0].tank.mass_method_fuel": "pressure_vessel",
            "stages[0].tank.mass_method_oxidizer": "pressure_vessel", "stages[0].tank.pressure_fuel_Pa": 7.1e6,
            "stages[0].tank.pressure_oxidizer_Pa": 7.1e6}
    r = _size(DEFAULT, **base)
    w = [i for i in r.issues if i.code == "FEEDPC"]
    assert w and w[0].options and w[0].options[0]["set"] == {"stages[0].engine.chamber_pressure_Pa": 3.5e6,
                                                               "stages[0].tank.pressure_fuel_Pa": 3.51e6,
                                                               "stages[0].tank.pressure_oxidizer_Pa": 3.51e6}
    fixed = _size(DEFAULT, **{**base, **w[0].options[0]["set"]})
    assert fixed.converged and not any(i.code in ("FEED", "FEEDPC") for i in fixed.issues)


def test_the_preview_carries_each_issue_with_its_fixes():
    from launch_vehicle import webgui
    pv = webgui.preview_geometry(DEFAULT, {"stages[0].engine.feed_system": "pressure_fed",
                                           "stages[0].tank.mass_method_fuel": "pressure_vessel",
                                           "stages[0].tank.mass_method_oxidizer": "pressure_vessel",
                                           "stages[0].tank.pressure_fuel_Pa": 7.1e6, "stages[0].tank.pressure_oxidizer_Pa": 7.1e6})
    assert pv["ok"] and any(i["code"] == "FEEDPC" and i["options"] for i in pv["issues"])
    page = _page()
    assert "for (const i of pv.issues)" in page and "S.pvBaseWarn" in page


def test_the_sea_level_isp_comes_into_view_under_a_weighted_isp():
    # Reported 2026-12-11: stage 1 sized on a weighted Isp, and its sea-level Isp sat folded among the assumptions.
    from launch_vehicle import webgui
    items = webgui.design_inputs(DEFAULT, A, describe=True)["items"]
    by = {i["path"]: i for i in items}
    for i in range(2):
        p = f"stages[{i}].engine.isp_sl_s"
        if p in by:
            assert {"path": f"stages[{i}].engine.isp_effective_mode", "values": ["weighted"]} in by[p]["promote_when"], p
    assert "stages[0].engine.isp_sl_s" in by
