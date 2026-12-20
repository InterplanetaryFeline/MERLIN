"""Pressure-fed liquid stages (`engine.feed_system: pressure_fed`): the helium, its bottle, and the tank walls.

Edberg & Costa (Sec. 4.7.5, pp.254-256) describes the cycle: no pumps, the tanks push the propellant into the chamber, so they
hold more than the chamber pressure and need "more wall thickness and more massive tanks" (p.236); the pressurant,
usually helium, is stored in a bottle, often a composite-overwrapped pressure vessel (COPV), at about 350 bar (p.254).
It is used on upper stages: Delta's AJ10 and TR-201, the Falcon 1 upper stage's Kestrel (p.256).

What this module computes, and from where:

* The tank walls: the existing pressure-vessel tank method (membrane stress at the tank's own pressure), which a
  pressure-fed stage is required to use - the Table 8.6/8.7 relations are fits to pump-fed tanks at a few bar.
* The bottle: Edberg & Costa Table 8.7 (p.494), m = 115.3 kg/m^3 x the contained volume + 3 kg (COPV).
* The helium: not an Edberg & Costa relation - Edberg & Costa set the problem as Chapter 4 exercise 3 (p.268), with helium's R = 2,077
  J/kg-K and gamma = 1.66, which are used here. Derived from the ideal-gas law and the first law, as follows. The
  bottle starts at p0, T0 and expands isentropically while it feeds; it stops being able to feed when it has fallen to
  the tank pressure p_t, at T_f = T0 (p_t/p0)^((gamma-1)/gamma). The helium that left it fills the tanks' whole volume
  at their own pressures at the end of the burn, at the gas temperature T_g:
      m_out = sum(p_t,i V_i) / (R T_g)
      m_out = p0 V_b / (R T0) - p_t V_b / (R T_f)          ->  V_b = m_out R / (p0/T0 - p_t/T_f)
      helium loaded = p0 V_b / (R T0)                       (what is left in the bottle is carried too)
  T_g = T0 is an ASSUMPTION (the gas takes the temperature of tanks of storable propellant); a cold, cryogenic tank holds
  more helium per cubic metre, so this is light for one. Both T0 and the bottle pressure are inputs in the mer block.

The engine itself: there is no Edberg & Costa relation for a pressure-fed engine's mass. The pump-fed relation (Table 8.9) is kept,
and the check says so.
"""
from __future__ import annotations
import math


def is_pressure_fed(stage) -> bool:
    return (not stage.is_solid) and getattr(stage.prop_system, "feed_system", "pump") == "pressure_fed"


def _mer(mer: dict, key: str) -> float:
    v = mer.get(key)
    if v is None:
        raise ValueError(f"the assumptions' mer block has no {key}, which a pressure-fed stage needs "
                         "(config/engineering_assumptions.yaml carries it)")
    return float(v)


def pressurant(tanks, pressure_Pa: dict, mer: dict) -> dict:
    """Helium, bottle volume and bottle mass for these tanks at their pressures."""
    R = _mer(mer, "pressurant_R_J_kgK")
    gam = _mer(mer, "pressurant_gamma")
    p0 = _mer(mer, "pressurant_bottle_pressure_Pa")
    T0 = _mer(mer, "pressurant_temperature_K")
    pV = sum(float(pressure_Pa.get(t.role, 0.0)) * t.V_int * t.count for t in tanks)
    p_t = max(float(pressure_Pa.get(t.role, 0.0)) for t in tanks)
    if p_t <= 0 or pV <= 0:
        return dict(helium_kg=0.0, bottle_volume_m3=0.0, bottle_kg=0.0)
    if p_t >= p0:
        raise ValueError(f"the tank pressure ({p_t / 1e5:,.0f} bar) is not below the pressurant bottle's "
                         f"({p0 / 1e5:,.0f} bar): the bottle could not feed the tanks at all")
    m_out = pV / (R * T0)
    T_f = T0 * (p_t / p0) ** ((gam - 1.0) / gam)
    V_b = m_out * R / (p0 / T0 - p_t / T_f)
    helium = p0 * V_b / (R * T0)
    bottle = _mer(mer, "copv_kg_per_m3") * V_b + _mer(mer, "copv_fixed_kg")
    return dict(helium_kg=helium, bottle_volume_m3=V_b, bottle_kg=bottle, bottle_end_temperature_K=T_f)
