"""Bringing the last stage down after the mission (`mission.deorbit_last_stage`; method register M125).

Once the payload has left, one burn at apogee against the motion lowers the perigee into the atmosphere:

    dv = v_a - sqrt(mu (2/r_a - 2/(r_a + r_p')))          vis-viva, Edberg & Costa Eq. 3:4, p.156
    m  = m_empty (exp(dv/(g0 Isp)) - 1)

m_empty is everything that stays with the stage: its dry mass, the adapter and the propellant it cannot or did not use. The
propellant rides in the tanks to orbit, so it makes the stage and everything under it heavier.
"""
from __future__ import annotations

import math

from .units import EARTH_MODELS, G0

#: ASSUMED: low enough that the stage does not come round again
PERIGEE_M = 50e3
#: above this the burn costs more than most stages have, and operators raise the stage instead
DEAR_MPS = 300.0


def wanted(spec) -> bool:
    return bool(spec.mission.get("deorbit_last_stage"))


def delta_v_mps(spec) -> float:
    from . import orbit
    m = spec.mission
    earth = EARTH_MODELS[spec.earth_model]
    o = orbit.orbit_from_altitudes(earth, m["perigee_altitude_m"], m.get("apogee_altitude_m"), m.get("eccentricity"))
    rp = earth.radius_m + float(m.get("deorbit_perigee_m") or PERIGEE_M)
    if rp >= o.r_p_m:
        return 0.0
    return o.v_apogee_ms - orbit.vis_viva(o.r_a_m, 0.5 * (o.r_a_m + rp), earth.mu_m3s2)


def shares(spec, stage, above_kg: float) -> tuple:
    """(a, b, c): the propellant is a x dry + b x mission propellant + c. `above_kg` is what the stage carries."""
    if not wanted(spec) or stage.index != len(spec.stages) or stage.is_solid:
        return 0.0, 0.0, 0.0
    k = math.expm1(delta_v_mps(spec) / (G0 * stage.engine.isp_vac_s))
    return k, k * (stage.residual_fraction + stage.loading_margin_fraction), k * max(above_kg - spec.payload_mass_kg, 0.0)


def summary(res) -> dict:
    s = res.stages[-1]
    dv = delta_v_mps(res.spec)
    return {"stage": s.index, "dv_mps": dv, "propellant_kg": s.m_deorbit_prop_kg, "share": s.m_deorbit_prop_kg / s.m_prop_mission_kg,
            "perigee_m": float(res.spec.mission.get("deorbit_perigee_m") or PERIGEE_M)}
