"""The last stage brought down after the mission (deorbit.py, M125)."""
import math
import os

import pytest
from helpers import *                                        # noqa: F401,F403
from launch_vehicle import deorbit, mass_properties, method_register, performance as pf, webgui
from launch_vehicle.config_io import load_design
from launch_vehicle.convergence import size_vehicle
from launch_vehicle.validation import InputError, validate_spec

ASSUMP = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
G0 = 9.80665


def sized(case, **ov):
    ov = {k.replace("__", "."): v for k, v in ov.items()}
    return size_vehicle(load_design(os.path.join(ROOT, "validation", case + ".yaml"), ASSUMP, {"vehicle.optimise_dv_split": False, **ov}),
                        keep_history=False)


def test_deorbit_burn():
    a, b = sized("falcon9"), sized("falcon9", mission__deorbit_last_stage=True)
    from launch_vehicle.units import EARTH_MODELS
    earth = EARTH_MODELS[b.spec.earth_model]                       # the design's Earth (WGS-84 by default)
    mu, R = earth.mu_m3s2, earth.radius_m
    ra, rp = R + 200e3, R + 50e3
    dv = math.sqrt(mu / ra) - math.sqrt(mu * (2 / ra - 2 / (ra + rp)))
    assert b.deorbit["dv_mps"] == pytest.approx(dv, rel=1e-6) and 40 < dv < 50
    s, st = b.stages[-1], b.spec.stages[-1]
    empty = s.m_dry_kg + b.paf_mass_kg + s.m_residual_kg - s.m_deorbit_prop_kg + s.m_margin_prop_kg
    assert G0 * st.engine.isp_vac_s * math.log(1 + s.m_deorbit_prop_kg / empty) == pytest.approx(dv, rel=1e-3)
    assert b.glom_kg > a.glom_kg and a.deorbit is None
    assert b.payload_mass_kg == a.payload_mass_kg, "the vehicle grows, the payload does not shrink"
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


def test_the_page_offers_it():
    items = {i["path"]: i for i in webgui.design_inputs("validation/electron.yaml", ASSUMP, describe=True)["items"]}
    assert items["mission.deorbit_last_stage"]["topic"] == "After the mission"
    assert items["mission.deorbit_perigee_m"]["shown_when"]["values"] == [True]
    assert "payload stays the same" in items["mission.deorbit_last_stage"]["description"]


def test_registered():
    assert "M125" in str(method_register.REGISTER)
