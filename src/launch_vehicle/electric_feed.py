"""Electrically pumped stages (`engine.feed_system: electric`): the batteries and the motors (method register M124).

Edberg & Costa (Sec. 4.7.4, pp.251-252) describe the cycle and say that the battery adds inert mass, without a relation.
The one used here is the same in two papers:

    P_e  = mdot dp (OF/rho_ox + 1/rho_fuel)/(1 + OF) / eta          electrical power, constant through the burn
    m_battery = k max(P_e / delta_bp, P_e t_burn / delta_be)        whichever runs out first, power or energy
    m_motors  = P_e / delta_ep                                      motors, pumps and their electronics

Casalino, Masseni & Pastrone, Aerospace 6(3), 36, 2019 (doi 10.3390/aerospace6030036), Eqs. 14-18, and Rachov, Tacca &
Lentini, Electric Feed Systems for Liquid Propellant Rocket Engines, 2010, Eqs. 2.6.1-2.6.5; both take k = 1.2. The
constants are the former's lithium-polymer set, the chemistry the Rutherford engine flies; its other set is heavier.

The motors are added only when the engine's mass comes from a relation: a mass you give for a real engine has its motors in
it. Batteries stay aboard to the end of the burn. Electron drops two of its second stage's three on the way, so a stage that
does that is lighter than this.
"""
from __future__ import annotations

from .engine_cycle import DEFAULTS as _CYCLE, pump_work

DEFAULTS = {"electric_efficiency": 0.53, "battery_power_W_kg": 6950.0, "battery_energy_Wh_kg": 198.5,
            "electric_motor_W_kg": 3920.0, "battery_margin": 1.2}


def is_electric(stage) -> bool:
    return (not stage.is_solid) and getattr(stage.prop_system, "feed_system", "pump") == "electric"


def constant(mer: dict, key: str) -> float:
    return float((mer or {}).get(key) or DEFAULTS[key])


def sized(stage, thrust_vac_N: float, propellant_kg: float, propellants: dict, mer: dict) -> dict:
    """Power, energy and masses for one stage. `thrust_vac_N` is the whole stage's."""
    from .units import G0
    e = stage.engine
    rho = [propellants[n].density_kg_m3 for n in (stage.oxidizer, stage.fuel)]
    w = pump_work(stage.of_ratio, e.chamber_pressure_Pa, *rho, constant(mer, "electric_efficiency"), _CYCLE["pump_pressure_ratio"])
    mdot = thrust_vac_N / (G0 * e.isp_vac_s)
    P, E = mdot * w, propellant_kg * w
    by_power, by_energy = P / constant(mer, "battery_power_W_kg"), E / (3600.0 * constant(mer, "battery_energy_Wh_kg"))
    return dict(power_W=P, energy_J=E, battery_kg=constant(mer, "battery_margin") * max(by_power, by_energy),
                limited_by="power" if by_power > by_energy else "energy",
                motors_kg=0.0 if e.mass_method == "user" else P / constant(mer, "electric_motor_W_kg"))
