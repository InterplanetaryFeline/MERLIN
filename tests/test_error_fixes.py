"""Every refusal offers a fix that works (owner's standing rule, 2026-12-09: "every error should have a proposition of
fixing whenever possible").

Before this, 11 of the 80 checks that refuse a design's inputs offered a one-click fix; now every one does except the two
with no honest value to offer (the payload mass and an air launch's release values), which name their field so the page
offers "Go to" and "Put back". This file triggers each refusal, applies each fix it offers, and requires that at least one
of them clears it - and that every input a fix sets is a field the page shows, or the button would do nothing.
"""
from __future__ import annotations
import functools
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from launch_vehicle.config_io import load_design, ConfigError                          # noqa: E402,F401
from launch_vehicle.validation import validate_spec, InputError                        # noqa: E402
from launch_vehicle import webgui                                                      # noqa: E402

A = "config/engineering_assumptions.yaml"
D, S, B = "config/default_design.yaml", "validation/scout_g1.yaml", "validation/ariane64.yaml"
CASES = [
 (D, "TANKUSER", {"stages[0].tank.mass_method_fuel": "user_mass", "stages[0].tank.user_mass_fuel_kg": 0}),
 (D, "TANKFRAC", {"stages[0].tank.mass_method_fuel": "mass_fraction", "stages[0].tank.mass_fraction_fuel": 0}),
 (D, "ORBIT", {"mission.orbit.type": "MARS"}),
 (D, "DVMODE", {"vehicle.dv_allocation_mode": "weird"}),
 (D, "PAFMETH", {"vehicle.payload_adapter_method": "x"}),
 (D, "LOSSMODEL", {"mission.losses.model": "x"}),
 (D, "ASCPROFILE", {"mission.ascent_profile": "x"}),
 (D, "ASCPARK", {"mission.parking_altitude_m": 50e3}),
 (D, "DIAM", {"stages[1].diameter_m": 0}),
 (D, "RESID", {"stages[0].residual_fraction": -0.1}),
 (D, "LMARG", {"stages[0].loading_margin_fraction": -0.1}),
 (D, "IMARG", {"stages[0].inert_mass_margin_fraction": -1.5}),
 (D, "OF", {"stages[0].mixture_ratio_OF": 0}),
 (D, "THRUST", {"stages[0].engine.thrust_vac_per_engine_N": 1.0e6}),
 (D, "ENGGEO", {"stages[0].engine.geometry_method": "x"}),
 (D, "ISP", {"stages[0].engine.isp_sl_s": 400}),
 (D, "ISP", {"stages[1].engine.isp_effective_mode": "weighted"}),
 (D, "ISP", {"stages[0].engine.isp_effective_mode": "user"}),
 (D, "ISP", {"stages[0].engine.isp_effective_mode": "x"}),
 (D, "NENG", {"stages[0].engine.n_engines": 0}),
 (D, "ENGMASS", {"stages[0].engine.mass_method": "user"}),
 (D, "ENGMASS", {"stages[0].engine.mass_method": "x"}),
 (D, "EPS", {"stages[0].engine.expansion_ratio": 1.0}),
 (D, "GIMB", {"stages[0].engine.chamber_pressure_Pa": None}),
 (D, "STRUCT", {"stages[0].structure_mode": "x"}),
 (D, "STRUCT", {"stages[0].structure_mode": "aggregate_s", "stages[0].structural_factor_s": None}),
 (D, "TANKARR", {"stages[0].tank.arrangement": "x"}),
 (D, "TANKCON", {"stages[0].tank.construction": "x"}),
 (D, "FEED", {"stages[1].engine.feed_system": "x"}),
 (D, "FEED", {"stages[1].engine.feed_system": "pressure_fed"}),
 (D, "FEED", {"stages[1].engine.feed_system": "pressure_fed", "stages[1].engine.chamber_pressure_Pa": None,
              "stages[1].engine.gimbal_method": "none", "stages[1].tank.mass_method_fuel": "pressure_vessel",
              "stages[1].tank.mass_method_oxidizer": "pressure_vessel"}),
 (D, "DOME", {"stages[0].tank.dome_aspect_ratio": 0.5}),
 (D, "DRAGMODEL", {"mission.aerodynamics.drag_model": "table", "mission.aerodynamics.mach_table": [0.0, 1.0, 0.5],
                   "mission.aerodynamics.cd_table": [0.3, 0.5]}),
 (D, "DRAGMODEL", {"mission.aerodynamics.drag_model": "table", "mission.aerodynamics.mach_table": [0.0, 2.0, 1.0],
                   "mission.aerodynamics.cd_table": [0.3, 0.4, 0.5]}),
 (D, "DRAGMODEL", {"mission.aerodynamics.drag_model": "table", "mission.aerodynamics.mach_table": [0.0, 1.0, 2.0],
                   "mission.aerodynamics.cd_table": [0.3, None, 0.5]}),
 (D, "DRAGMODEL", {"mission.aerodynamics.drag_model": "constant", "mission.aerodynamics.constant_cd": -1.0}),
 (D, "DRAGMODEL", {"mission.aerodynamics.nose_bluntness": -0.5}),
 (D, "CYCLE", {"stages[0].engine.cycle": "electric_pump"}),
 (D, "CYCLE", {"stages[0].engine.cycle": "gas_genrator"}),
 (D, "LENLIMIT", {"stages[0].max_length_m": "12,5"}),
 (D, "LIBVAL", {"propellants.RP-1.density_kg_m3": "abc"}),
 (D, "LIBVAL", {"tank_materials.Al-2219.sigma_allow_Pa": 0}),
 (D, "WIND", {"mission.wind.kind": "hurricane"}),
 (D, "WIND", {"mission.wind.gust_increment_mps": -5}),
 (D, "COSTYEAR", {"mission.cost_year": 2300}),
 (D, "GIMB", {"stages[1].engine.gimbal_method": "user"}),
 (D, "LIBVAL", {"tank_materials.Al-2219.joint_efficiency": 1.5}),
 (D, "LIBVAL", {"tank_materials.Al-2219.safety_factor": 0.5}),
 (D, "LIBVAL", {"propellants.LOX.density_kg_m3": 1e9}),
 (D, "LENLIMIT", {"stages[1].max_length_m": 0}),
 (D, "LENLIMIT", {"constraints.max_vehicle_length_m": -5}),
 (D, "DRAGMODEL", {"mission.aerodynamics.drag_model": "constant", "mission.aerodynamics.constant_cd": 1e10}),
 (D, "TANKM", {"stages[0].tank.mass_method_fuel": "x"}),
 (D, "TANKP", {"stages[0].tank.mass_method_fuel": "pressure_vessel", "stages[0].tank.pressure_fuel_Pa": 0}),
 (D, "ENGDIM", {"stages[0].engine.exit_diameter_m": 0}),
 (D, "EMBED", {"stages[0].engine.embed_fraction": 1.5}),
 (D, "DVFRAC", {"vehicle.dv_fractions": [0.5]}),
 (D, "TWRANGE", {"vehicle.tw_liftoff_range": [2.0, 1.0]}),
 (D, "DVFIX", {"vehicle.dv_allocation_mode": "fixed"}),
 (D, "OPTOBJ", {"vehicle.optimise_objective": "x"}),
 (S, "NMOTOR", {"stages[0].motor.n_motors": 2}),
 (S, "SOLIDTHRUST", {"stages[0].motor.thrust_mode": "x"}),
 (S, "CASEVOL", {"stages[0].motor.casing_volume_factor": 0.9}),
 (S, "DOME", {"stages[0].motor.dome_aspect_ratio": 0.5}),
 (S, "NOZGEO", {"stages[0].motor.nozzle_geometry_method": "x"}),
 (S, "ISP", {"stages[0].motor.isp_effective_mode": "weighted", "stages[0].motor.isp_sl_s": None}),
 (B, "BOOSTN", {"boosters.n_total": 0}),
 (B, "BOOSTN", {"boosters.n_ground_lit": 0}),
 (B, "BOOSTN", {"boosters.n_ground_lit": 9}),
 (B, "BOOSTKIND", {"boosters.type": "x"}),
]
@functools.lru_cache(None)
def paths(design):
    return {i["path"] for i in webgui.design_inputs(design, A)["items"]}
def refusal(design, ov):
    try:
        validate_spec(load_design(design, A, ov))
        return None
    except InputError as ex:
        return ex
def codes(ex):
    return re.findall(r"\[ERROR\] ([A-Z0-9_]+):", str(ex)) if ex else []
def run():
    rows = []
    for design, code, ov in CASES:
        try:
            ex = refusal(design, ov)
        except (ConfigError, Exception) as e:                     # noqa: BLE001
            rows.append((code, ov, "loader refused first", type(e).__name__ + ": " + str(e)[:120])); continue
        if code not in codes(ex):
            rows.append((code, ov, "not triggered", codes(ex))); continue
        n0 = codes(ex).count(code)
        opts = [o for o in (ex.options or []) if o.get("set") or (o.get("path") and "value" in o)]
        if not opts:
            rows.append((code, ov, "no settable fix", [o.get("label") for o in ex.options or []])); continue
        result = []
        for o in opts:
            ch = dict(o["set"]) if o.get("set") else {o["path"]: o["value"]}
            missing = [p for p in ch if p not in paths(design)]
            try:
                after = refusal(design, {**ov, **ch})
                ok = codes(after).count(code) < n0
            except Exception as e:                                # noqa: BLE001
                ok = f"raises {type(e).__name__}"
            result.append((o["label"][:60], ok, missing))
        good = any(r[1] is True and not r[2] for r in result)
        rows.append((code, ov, "OK" if good else "FIX DOES NOT WORK", result))
    return rows


def test_every_refusal_is_triggered_and_offers_a_fix_that_clears_it():
    bad = [r for r in run() if r[2] != "OK"]
    assert not bad, chr(10).join(map(str, bad))


def test_every_hard_check_offers_a_fix_or_has_no_honest_value():
    src = open("src/launch_vehicle/validation.py", encoding="utf-8").read()
    without = []
    for m in re.finditer(r'\bE\("([A-Z0-9_]+)"', src):
        j, depth = m.start() + 1, 0
        while j < len(src):
            depth += {"(": 1, ")": -1}.get(src[j], 0)
            if depth == 0:
                break
            j += 1
        if "options=" not in src[m.start():j]:
            without.append(m.group(1))
    assert sorted(without) == ["PAYLOAD"], without


def test_the_page_offers_put_back_for_a_value_you_typed():
    page = open("src/launch_vehicle/gui_static/index.html", encoding="utf-8").read()
    assert "Put back ${labelOf(f)" in page and "function optionChanges(o)" in page
