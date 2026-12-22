"""A first stage that lands (descent.py, recovery.py; M121-M123): the flight down against published numbers, the masses it
adds, that the sizing settles on what the landing burns, the refusals and their fixes, the cost and the page."""
import math
import os
from unittest import mock

import pytest
from helpers import *                                        # noqa: F401,F403
from launch_vehicle import cost, descent, mass_properties, method_register, performance as pf, recovery as rc, webgui
from launch_vehicle.config_io import load_design
from launch_vehicle.convergence import SizingError, size_vehicle
from launch_vehicle.validation import InputError

ASSUMP = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
F9 = os.path.join(ROOT, "validation", "falcon9.yaml")
R = "stages[0].recovery."
#: losses from the regression: one flight per sizing, so the tests stay quick
BASE = {"mission.payload_mass_kg": 15000.0, "vehicle.optimise_dv_split": False, "vehicle.dv_fractions": [0.36, 0.64]}
_CACHE = {}


def _sized(**ov):
    key = repr(sorted(ov.items()))
    if key not in _CACHE:
        _CACHE[key] = size_vehicle(load_design(F9, ASSUMP, {**BASE, **{R + k: v for k, v in ov.items()}}), keep_history=False)
    return _CACHE[key]


def _falcon_down(q_Pa, **kw):
    a = dict(start_mass_kg=58.4e3, mode="ship", q_limit_Pa=q_Pa, n_engines=9, thrust_vac_each_N=914e3, isp_vac_s=311,
             exit_area_each_m2=0.66, throttle_min=0.4, diameter_m=3.66, mu=3.986004e14, radius=6378137.0)
    a.update(kw)
    return descent.fly(dict(h=110e3, v=1960.0, gamma_rad=0.0, x=0.0), None, **a)


def test_descent_matches_the_published_propellant():
    # Goldyn et al. (2025), Table 5, Falcon 9: 27.16, 25.61 and 24.45 t
    for q, ref in ((60e3, 27.16), (80e3, 25.61), (100e3, 24.45)):
        r = _falcon_down(q)
        assert r["total_kg"] / 1e3 == pytest.approx(ref, rel=0.03)
        assert r["max_q_Pa"] <= 1.005 * q


def test_descent_stops_at_the_ground_and_conserves_propellant():
    r = _falcon_down(100e3)
    h = r["history"]
    assert h["h_m"][-1] < 5.0 and h["v_mps"][-1] < 5.0
    assert r["start_kg"] - r["total_kg"] == pytest.approx(r["landed_kg"], rel=1e-9)
    assert r["boostback_kg"] == 0.0 and r["entry_kg"] + r["landing_kg"] == pytest.approx(r["total_kg"])


def test_return_to_the_launch_site_lands_there_and_costs_more():
    sep = dict(h=65e3, v=1650.0, gamma_rad=math.radians(30), x=50e3)
    kw = dict(q_limit_Pa=100e3, n_engines=9, thrust_vac_each_N=914e3, isp_vac_s=311, exit_area_each_m2=0.66, throttle_min=0.4,
              diameter_m=3.66, mu=3.986004e14, radius=6378137.0)
    ship, back = (descent.fly(sep, 28e3, mode=m, **kw) for m in ("ship", "rtls"))
    assert abs(back["x_m"]) < 5e3 < ship["x_m"]
    assert back["ratio"] > 2 * ship["ratio"]


def test_the_vehicle_carries_what_its_landing_burns():
    r = _sized(mode="ship")
    q, s = r.recovery, r.stages[0]
    f = q["flight"]
    landed = s.m_dry_kg + r.spec.stages[0].residual_fraction * s.m_prop_mission_kg + s.m_margin_prop_kg
    assert q["landed_kg"] == pytest.approx(landed)
    assert s.m_recovery_prop_kg == pytest.approx(1.14 * f["ratio"] * landed, rel=0.015)
    assert s.m_residual_kg > s.m_recovery_prop_kg
    assert s.m_prop_loaded_kg == pytest.approx(s.m_prop_mission_kg + s.m_startup_kg + s.m_residual_kg + s.m_margin_prop_kg)
    assert r.glom_kg == pytest.approx(mass_properties.liftoff_total(r), rel=1e-6)
    assert r.dv_achieved_mps == pytest.approx(r.dv_required_mps, rel=1e-3)


def test_the_same_design_sizes_the_same_whatever_was_sized_before():
    ov = {**BASE, R + "mode": "ship"}
    a = size_vehicle(load_design(F9, ASSUMP, ov), keep_history=False).glom_kg
    size_vehicle(load_design(F9, ASSUMP, {**ov, "vehicle.dv_fractions": [0.40, 0.60]}), keep_history=False)
    assert size_vehicle(load_design(F9, ASSUMP, ov), keep_history=False).glom_kg == a
    assert webgui.preview_geometry("validation/falcon9.yaml", ov)["glom_kg"] == pytest.approx(a, rel=1e-6)


def test_recovery_costs_mass_and_payload():
    away, ship = _sized(), _sized(mode="ship")
    assert away.recovery is None and away.stages[0].m_recovery_prop_kg == 0.0
    assert ship.glom_kg > 1.03 * away.glom_kg
    q = ship.recovery
    assert q["payload_recovered_kg"] == pytest.approx(15000.0, rel=5e-3)
    assert 0.03 < q["payload_lost_fraction"] < 0.35


def test_fixed_share_and_given_mass():
    a = _sized(mode="ship", propellant_method="fraction")
    assert a.stages[0].m_recovery_prop_kg == pytest.approx(0.085 * a.stages[0].m_prop_mission_kg, rel=1e-6)
    b = _sized(mode="ship", propellant_method="user", propellant_kg=20000.0)
    assert b.stages[0].m_recovery_prop_kg == pytest.approx(20000.0)
    assert b.recovery["flight"] is None


def test_hardware():
    r = _sized(mode="ship", other_hardware_kg=1000.0)
    c = r.stages[0].components
    rest = sum(v for k, v in c.items() if k not in rc.HARDWARE and k != "Mass growth margin")
    assert c["Landing legs"] == pytest.approx(0.09 * rest)
    assert c["Other recovery hardware"] == 1000.0
    assert c["Grid fins"] == pytest.approx(4 * rc.fin_mass_kg(3.7))
    assert 30 < rc.fin_mass_kg(3.66) < 400
    assert "Landing legs" not in _sized().stages[0].components


def test_performance_and_ledger_see_the_landing_propellant():
    r = _sized(mode="ship")
    back = pf.payload_capability_kg(r.spec, pf.freeze(r))
    assert back == pytest.approx(15000.0, rel=5e-3), "the frozen vehicle must not burn what it keeps to land"


def test_ratio_is_read_between_its_points():
    k = rc.Ratio([(3000.0, 0.5), (2000.0, 0.3), (4000.0, 1.0)])
    assert k(2500) == pytest.approx(0.4) and k(3500) == pytest.approx(0.75)
    assert k(5000) == pytest.approx(1.5) and k(0) == pytest.approx(0.05)


def test_a_stage_too_fast_to_fly_back_is_refused_with_ways_out():
    with pytest.raises(SizingError) as e:
        size_vehicle(load_design(F9, ASSUMP, {**BASE, "vehicle.dv_fractions": [0.46, 0.54], R + "mode": "rtls"}), keep_history=False)
    labels = [o["label"] for o in e.value.options]
    assert "Make the stage expendable" in labels and any("split" in x for x in labels) and any("ship" in x for x in labels)
    for o in e.value.options:
        s = load_design(F9, ASSUMP, {**BASE, R + "mode": "rtls", **(o.get("set") or {o["path"]: o["value"]})})
        if "% of the delta-v" in o["label"]:
            assert sum(s.dv_fractions) == pytest.approx(1.0, abs=2e-3)
            assert size_vehicle(s, keep_history=False).recovery["mode"] == "rtls", "the offered split lands"


def test_refusals_name_the_input():
    for ov, field in (({R + "mode": "parachute"}, "stages[0].recovery.mode"),
                      ({R + "mode": "ship", R + "legs_fraction": -1}, "stages[0].recovery.legs_fraction"),
                      ({R + "mode": "ship", R + "propellant_method": "user"}, "stages[0].recovery.propellant_kg")):
        with pytest.raises(Exception) as e:
            load_design(F9, ASSUMP, {**BASE, **ov})
        assert e.value.field == field and e.value.options
    with pytest.raises(InputError) as e:
        size_vehicle(load_design(F9, ASSUMP, {**BASE, "stages[1].recovery.mode": "ship"}))
    assert "cannot be recovered" in str(e.value)


def test_preview_does_not_fly():
    def no(*a, **k):
        raise AssertionError("the preview flew a vehicle")
    with mock.patch.object(rc, "separation", no):
        g = webgui.preview_geometry("validation/falcon9.yaml", {**BASE, R + "mode": "ship"})
    assert g["ok"], g
    assert g["glom_kg"] > webgui.preview_geometry("validation/falcon9.yaml", dict(BASE))["glom_kg"]


def test_optimised_split_lands():
    from launch_vehicle.optimization import apply_optimum
    s, note = apply_optimum(load_design(F9, ASSUMP, {**BASE, R + "mode": "ship", "vehicle.optimise_dv_split": True}))
    assert rc.needs_flight(s), "the design that comes back is flown for its own landing, not held at the search's"
    if note["applied"]:
        assert size_vehicle(s, keep_history=False).converged


def test_cost_of_reuse():
    r = _sized(mode="ship")
    base = cost.estimate(_sized())
    ten = cost.estimate(r)
    assert base.reused_stage is None and base.refurbishment_wyr == 0.0
    assert ten.reused_stage == 1 and ten.refurbishment_wyr > 0
    assert ten.production_wyr < base.production_wyr
    m = r.recovery["landed_kg"] / 1e3
    assert ten.recovery_wyr == pytest.approx(1.5 / 6 * (7 * 6 ** 0.7 + m ** 0.83))      # Koelle p.167
    once = cost.estimate(r, inputs={"reuse_flights": 1})
    assert once.production_wyr > ten.production_wyr
    assert not any(d["key"] in cost.REUSE_INPUTS for d in cost.as_json(base)["input_defs"])
    assert any(d["key"] == "reuse_flights" for d in cost.as_json(ten)["input_defs"])


def test_the_page_has_the_inputs_and_the_tab():
    items = {i["path"]: i for i in webgui.design_inputs("validation/falcon9.yaml", ASSUMP, describe=True)["items"]}
    for k in rc.DEFAULTS:
        assert R + k in items, k
        assert items[R + k]["topic"] == "Recovery and landing"
        assert items[R + k]["label"] and items[R + k]["description"]
    assert [c["value"] if isinstance(c, dict) else c[0] for c in items[R + "mode"]["choices"]] == list(rc.MODES)
    assert items[R + "q_limit_Pa"]["shown_when"]["path"] == R + "propellant_method"
    assert R.replace("0", "1") + "mode" not in items
    page = open(os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html"), encoding="utf-8").read()
    assert "function recoveryTab" in page and '"recovery", "Recovery"' in page


def test_examples_open():
    for name in ("falcon9_recovered", "retalt1"):
        s = load_design(os.path.join(ROOT, "examples", name + ".yaml"), ASSUMP)
        assert rc.recovered(s).index == 1 and rc.needs_flight(s)


def test_registered():
    assert all(m in str(method_register.REGISTER) for m in ("M121", "M122", "M123"))


def test_retalt1_lands_on_what_it_carries_on_every_earth():
    """A landing that burned more than was on board used to be taken, and the search for the descent propellant went back
    and forth between one engine and two: RETALT1 stopped sizing on WGS-84's constants (2026-12-22). Now it sizes on each
    Earth, and its landing burns no more than it carries before the reserve."""
    for em in ("book", "wgs84"):
        r = size_vehicle(load_design(os.path.join(ROOT, "examples", "retalt1.yaml"), ASSUMP, {"assumptions.earth_model": em}),
                         keep_history=False)
        q = r.recovery
        assert q["flight"]["total_kg"] * (1 + q["reserve_fraction"]) == pytest.approx(q["descent_propellant_kg"], rel=0.02), em
