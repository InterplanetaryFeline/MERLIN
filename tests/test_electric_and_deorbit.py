"""Electrically pumped stages (electric_feed.py, M124) and the last stage brought down (deorbit.py, M125)."""
import math
import os

import pytest
from helpers import *                                        # noqa: F401,F403
from launch_vehicle import deorbit, electric_feed as ef, mass_properties, method_register, performance as pf, webgui
from launch_vehicle.config_io import load_design
from launch_vehicle.convergence import size_vehicle
from launch_vehicle.validation import InputError, validate_spec

ASSUMP = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
G0 = 9.80665


def sized(case, **ov):
    ov = {k.replace("__", "."): v for k, v in ov.items()}
    return size_vehicle(load_design(os.path.join(ROOT, "validation", case + ".yaml"), ASSUMP, {"vehicle.optimise_dv_split": False, **ov}),
                        keep_history=False)


ELECTRIC = {f"stages[{i}].engine.feed_system": "electric" for i in (0, 1)}


def test_battery_holds_the_energy_of_the_whole_burn():
    r = sized("electron", **ELECTRIC)
    for s, st in zip(r.stages, r.spec.stages):
        e = st.engine
        rho = {k: r.spec.propellants[k].density_kg_m3 for k in (st.oxidizer, st.fuel)}
        dp = 1.6 * e.chamber_pressure_Pa - 3.0e5
        J = s.m_prop_loaded_kg * dp * (st.of_ratio / rho[st.oxidizer] + 1 / rho[st.fuel]) / (1 + st.of_ratio) / 0.53
        W = J / s.m_prop_loaded_kg * s.thrust_vac_N / (G0 * e.isp_vac_s)
        assert s.components["Pump batteries"] == pytest.approx(1.2 * max(J / 3600 / 198.5, W / 6950), rel=1e-3)
        assert "Electric pump motors" not in s.components, "a given engine mass has its motors in it"
    assert r.glom_kg > sized("electron").glom_kg


def test_motors_are_added_to_a_relation_s_engine():
    r = sized("electron", **ELECTRIC, **{"stages[1].engine.mass_method": "mer"})
    x = ef.sized(r.spec.stages[1], r.stages[1].thrust_vac_N, r.stages[1].m_prop_loaded_kg, r.spec.propellants, r.spec.mer)
    assert r.stages[1].components["Electric pump motors"] == pytest.approx(x["power_W"] / 3920, rel=1e-3)


def test_electric_needs_a_chamber_pressure_and_offers_one():
    with pytest.raises(InputError) as e:
        sized("electron", **ELECTRIC, **{"stages[0].engine.chamber_pressure_Pa": None})
    i = next(i for i in e.value.issues if i.code == "FEED") if hasattr(e.value, "issues") else e.value
    assert i.field == "stages[0].engine.chamber_pressure_Pa" and i.options[0]["value"] == pytest.approx(3.5e6)


def test_an_electric_engine_on_turbopumps_is_pointed_out():
    r = sized("electron", **{"stages[0].engine.cycle": "electric_pump"})
    w = next(i for i in r.issues if i.code == "FEED" and "electric" in i.message)
    assert w.options[0]["value"] == "electric"


def test_deorbit_burn():
    a, b = sized("falcon9"), sized("falcon9", mission__deorbit_last_stage=True)
    mu, R = 9.80665 * 6378e3 ** 2, 6378e3
    ra, rp = R + 200e3, R + 50e3
    dv = math.sqrt(mu / ra) - math.sqrt(mu * (2 / ra - 2 / (ra + rp)))
    assert b.deorbit["dv_mps"] == pytest.approx(dv, rel=1e-6) and 40 < dv < 50
    s, st = b.stages[-1], b.spec.stages[-1]
    empty = s.m_dry_kg + b.paf_mass_kg + s.m_residual_kg - s.m_deorbit_prop_kg + s.m_margin_prop_kg
    assert G0 * st.engine.isp_vac_s * math.log(1 + s.m_deorbit_prop_kg / empty) == pytest.approx(dv, rel=1e-3)
    assert b.glom_kg > a.glom_kg and a.deorbit is None
    assert b.glom_kg == pytest.approx(mass_properties.liftoff_total(b), rel=1e-6)
    assert pf.payload_capability_kg(b.spec, pf.freeze(b)) == pytest.approx(b.payload_mass_kg, rel=5e-3), "not burned on the way up"


def test_deorbit_refusals_offer_a_way_out():
    with pytest.raises(InputError) as e:
        sized("pegasus_xl", mission__deorbit_last_stage=True)
    assert "solid" in str(e.value)
    high = load_design(os.path.join(ROOT, "validation", "falcon9.yaml"), ASSUMP,
                       {"mission.deorbit_last_stage": True, "mission.orbit.perigee_altitude_km": 1500.0})
    assert any(getattr(i, "code", "") == "DEORBIT" and i.options for i in validate_spec(high))


def test_lower_perigee_costs_more():
    spec = load_design(os.path.join(ROOT, "validation", "falcon9.yaml"), ASSUMP, {"mission.deorbit_last_stage": True})
    dv = []
    for h in (80e3, 50e3, 30e3):
        spec.mission["deorbit_perigee_m"] = h
        dv.append(deorbit.delta_v_mps(spec))
    assert dv == sorted(dv)


def test_the_page_has_both():
    items = {i["path"]: i for i in webgui.design_inputs("validation/electron.yaml", ASSUMP, describe=True)["items"]}
    assert items["mission.deorbit_last_stage"]["topic"] == "After the mission"
    assert items["mission.deorbit_perigee_m"]["shown_when"]["values"] == [True]
    assert "electric" in str(items["stages[0].engine.feed_system"]["choices"])
    assert "mer.battery_energy_Wh_kg" in items or any("battery_energy" in p for p in items)


def test_registered():
    assert all(m in str(method_register.REGISTER) for m in ("M124", "M125"))
