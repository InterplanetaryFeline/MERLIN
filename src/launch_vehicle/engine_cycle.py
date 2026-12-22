"""What a liquid engine's power cycle, nozzle and size add to the CEA estimate (method register M117-M119).

`cea_engine` gives the ideal Isp of the propellants at one mixture ratio. This module answers the questions beside it,
for the estimate dialog only; sizing itself never calls it, and a published figure always beats it. The idea is from
the engine-sizing scripts of janstruzinski (github.com/janstruzinski); the code is written from the sources below.

Gas-generator cycle (M117). A few per cent of the propellant is burned fuel-rich to drive the turbine and then leaves
through its own small nozzle. So the chamber runs at a higher O/F than the tanks supply, and the engine's Isp is the
flow-weighted mean of the two streams:

    P_pump = mdot dp / (rho eta_p)                      (Sutton & Biblarz, 9th ed., Eq. 10-16)
    P_turb = eta_t mdot_t cp T1 [1 - (p2/p1)^((k-1)/k)] (Eq. 10-18, p.389)
    Isp    = (F_chamber + F_exhaust) / (g0 mdot_total)  (Eqs. 11-1 to 11-5, pp.402-403)

The turbine gas is NOT taken from CEA where a table exists. CEA assumes equilibrium, which a fuel-rich kerosene gas
generator is far from: against the design table printed by de Iaco Veris (Springer 2021, pp.291-292, from NASA SP-125) equilibrium gives
about two to three times the turbine work for LOX/RP-1, and the right work for LOX/LH2 (docs/CEA.md).

Nozzle separation (M118). Schmucker, NASA TM-77396, Eq. 11 (p.38): a nozzle separates where the wall pressure falls to
p_a (1.88 M - 1)^-0.64. CEA's one-dimensional exit pressure is below the wall pressure of a bell, so the criterion alone
condemns engines that fly; see FLOWN_MARGIN.

Chamber and nozzle size (M119). Throat from mdot c* / Pc, chamber from L* and a contraction ratio, the bell's length
from Edberg & Costa Eq. 8:30 (p.509).
"""
from __future__ import annotations

import functools
import math

from . import cea_engine as ce
from .cea_engine import P0_PA, CeaError
from .units import G0

#: used when the assumptions file does not carry mer.cea_chamber_efficiency
DEFAULT_CHAMBER_EFFICIENCY = 0.95
#: the same against the frozen-at-the-throat ideal (mer.cea_chamber_efficiency_frozen)
DEFAULT_CHAMBER_EFFICIENCY_FROZEN = 0.99

#: fuel-rich turbine gas: (T1 [K], cp [J/(kg K)], k, O/F). de Iaco Veris, Fundamental Concepts of Liquid-Propellant Rocket
#: Engines (Springer, 2021), table on pp.291-292. Its printed gas constant is not used: cp and k give it.
_RP1 = ((866.5, 2659, 1.097, 0.303), (894.3, 2675, 1.100, 0.320), (922.0, 2692, 1.106, 0.337), (949.8, 2705, 1.111, 0.354),
        (977.6, 2713, 1.115, 0.372), (1005.0, 2726, 1.119, 0.390), (1033.0, 2734, 1.124, 0.408), (1061.0, 2742, 1.128, 0.425),
        (1089.0, 2751, 1.132, 0.443), (1116.0, 2759, 1.137, 0.460), (1144.0, 2763, 1.140, 0.478), (1172.0, 2767, 1.144, 0.497),
        (1200.0, 2772, 1.148, 0.516))
_UDMH = ((1033.0, 1591, 1.420, 0.110), (1089.0, 1666, 1.420, 0.165), (1144.0, 1742, 1.420, 0.220), (1200.0, 1817, 1.420, 0.274),
         (1255.0, 1892, 1.420, 0.328), (1311.0, 1968, 1.420, 0.382))
_LH2 = ((810.9, 8583, 1.374, 0.785), (922.0, 8122, 1.364, 0.903), (1033.0, 7787, 1.354, 1.025), (1144.0, 7536, 1.343, 1.143),
        (1255.0, 7243, 1.333, 1.273), (1366.0, 7076, 1.322, 1.410))
TURBINE_GAS = {("LOX", "RP-1"): _RP1, ("LOX", "LH2"): _LH2, ("N2O4", "UDMH"): _UDMH}
#: no table of their own: the nearest one, which the answer says
NEAREST = {("N2O4", "A-50"): ("N2O4", "UDMH"), ("N2O4", "MMH"): ("N2O4", "UDMH"), ("N2O4", "N2H4"): ("N2O4", "UDMH")}

#: where the turbine gas comes from: the published table where there is one (falling back on CEA where there is none),
#: or CEA's equilibrium chamber for every propellant, with the frozen ratio of specific heats
TURBINE_GAS_SOURCES = ("table", "cea")
TURBINE_T_K = 1000.0            # Sutton & Biblarz p.221: typically 900 to 1350 K
TURBINE_EXHAUST_PA = 2.0e5      # 2.55 bar in Sutton & Biblarz's Ch. 10 problem 5; 1.86 bar in de Iaco Veris, p.293
TURBINE_PR_MAX = 20.0           # a one- or two-stage impulse turbine: 24 in the same example
PUMP_INLET_PA = 3.0e5
_GAS_PRESSURE_PA = 7.0e6        # where CEA is asked for a turbine gas that has no table; the pressure hardly changes it
#: what the dialog starts from; every one can be changed there
DEFAULTS = {"turbine_efficiency": 0.60,     # 0.58 in both examples above
            "pump_efficiency": 0.70,        # Sutton & Biblarz Table 10-1, p.370: 0.68 to 0.78 (SSME, LE-7)
            "pump_pressure_ratio": 1.6,     # discharge over chamber pressure; Table 6-6, p.220: 1.35 to 1.80
            "bell_fraction": 0.80}          # Edberg & Costa Eq. 8:30
#: characteristic chamber length L* [m]: the middle of the ranges NASA SP-125 gives, as printed by de Iaco Veris, p.84
L_STAR = {("LOX", "RP-1"): (1.15, "1.0 to 1.3"), ("LOX", "LH2"): (0.64, "0.56 to 0.71, gaseous hydrogen injection"),
          ("HTP-90", "RP-1"): (1.7, "1.6 to 1.8"), ("HTP-98", "RP-1"): (1.7, "1.6 to 1.8"),
          ("N2O4", "UDMH"): (0.83, "0.76 to 0.90"), ("N2O4", "MMH"): (0.83, "0.76 to 0.90"),
          ("N2O4", "N2H4"): (0.83, "0.76 to 0.90"), ("N2O4", "A-50"): (0.83, "0.76 to 0.90")}
CONTRACTION = {"pressure_fed": 3.5, None: 1.9}     # the middle of 2 to 5 and 1.3 to 2.5, same source, p.85
CONVERGENT_HALF_ANGLE_DEG = 30.0                   # Edberg & Costa Eq. 8:33, p.509

#: ratio of specific heats Schmucker computes the Mach number with (TM-77396, Table 2, p.30), by fuel or oxidizer
_SEP_GAMMA = {"LH2": 1.26, "HTP-90": 1.20, "HTP-98": 1.20, "LOX": 1.24, "N2O4": 1.23}
_SEP_MACH_MAX = 5.0                                # his data end there, and he says not to go past it (p.39)
#: exit pressure over the criterion's, below which no engine of the database that fires at sea level runs: Vulcain 2 is
#: the lowest at 0.62, then the LE-7A, the Atlas sustainer, the Vulcain and the SSME (tools/validate_cea.py)
FLOWN_MARGIN = 0.60

LIMITS = {"turbine_temperature_K": (500.0, 1400.0, "turbine gas temperature", " K"),
          "turbine_efficiency": (0.2, 0.95, "turbine efficiency", ""), "pump_efficiency": (0.2, 0.95, "pump efficiency", ""),
          "pump_pressure_ratio": (1.05, 4.0, "pump pressure over chamber pressure", ""),
          "thrust_vac_N": (10.0, 5.0e7, "vacuum thrust per engine", " N"),
          "contraction_ratio": (1.2, 12.0, "chamber contraction ratio", ""), "lstar_m": (0.3, 5.0, "characteristic length L*", " m"),
          "bell_fraction": (0.6, 1.0, "bell length fraction", "")}


def _num(body: dict, key: str, default):
    v = body.get(key)
    if v in (None, ""):
        return default
    lo, hi, name, unit = LIMITS[key]
    try:
        x = float(v)
    except (TypeError, ValueError):
        x = math.nan
    if not (math.isfinite(x) and lo <= x <= hi):
        raise CeaError(f"The {name} must be between {lo:g} and {hi:g}{unit}, not {v}", key)
    return x


# ---------------------------------------------------------------------------------------------- M117, the power cycle
@functools.lru_cache(maxsize=256)
def turbine_gas(oxidizer: str, fuel: str, T1_K: float | None, source: str = "table") -> dict:
    """Temperature, cp, k and O/F of the gas that drives the turbine, and where they come from. `source` "cea" takes
    CEA's equilibrium for every propellant, even where a published table exists (basis "cea")."""
    if source not in TURBINE_GAS_SOURCES:
        raise CeaError(f"The turbine gas comes from the table or from CEA, not '{source}'", "turbine_gas_source")
    key = (oxidizer, fuel)
    tab = None if source == "cea" else (TURBINE_GAS.get(key) or TURBINE_GAS.get(NEAREST.get(key)))
    if tab:
        lo, hi = tab[0][0], tab[-1][0]
        T = max(TURBINE_T_K, lo) if T1_K is None else T1_K
        if not lo <= T <= hi:
            raise CeaError(f"The turbine gas data for {oxidizer}/{fuel} run from {math.ceil(lo)} to {math.floor(hi)} K, "
                           f"not {T:g} K", "turbine_temperature_K")
        for a, b in zip(tab, tab[1:]):
            if T <= b[0]:
                x = (T - a[0]) / (b[0] - a[0])
                cp, k, of = (p + (q - p) * x for p, q in zip(a[1:], b[1:]))
                break
        return {"T_K": T, "cp": cp, "k": k, "of": of, "basis": "table" if key in TURBINE_GAS else "nearest"}
    # no design table: CEA's equilibrium, at the fuel-rich mixture ratio that gives this temperature
    T = TURBINE_T_K if T1_K is None else T1_K
    top, found = 0.5 * ce.stoichiometric_of(oxidizer, fuel), []
    for i in range(25):                                 # very fuel-rich points often do not solve: leave them out
        of = max(ce.LIMITS["of_ratio"][0], top * (i + 1) / 25)
        try:
            found.append((of, ce.ideal(oxidizer, fuel, of, _GAS_PRESSURE_PA, 2.0)))
        except CeaError:
            continue
    step = next(((a, b) for a, b in zip(found, found[1:]) if a[1]["Tc_K"] <= T <= b[1]["Tc_K"]), None)
    if step is None:
        raise CeaError(f"No fuel-rich {oxidizer}/{fuel} gas at {T:g} K was found to drive the turbine. Try another turbine "
                       f"gas temperature, or leave the power cycle unstated", "turbine_temperature_K")
    (of0, g0), (of1, g1) = step
    x = (T - g0["Tc_K"]) / max(1e-9, g1["Tc_K"] - g0["Tc_K"])
    hi, g = of0 + (of1 - of0) * x, {k: g0[k] + (g1[k] - g0[k]) * x for k in ("mw_kg_kmol", "cp_frozen")}
    R = 8314.46 / g["mw_kg_kmol"]
    return {"T_K": T, "cp": g["cp_frozen"], "k": g["cp_frozen"] / (g["cp_frozen"] - R), "of": hi,
            "basis": "cea" if source == "cea" else "equilibrium"}


def chamber_of(of_total: float, turbine_share: float, of_turbine: float) -> float:
    """The chamber's O/F, from what the tanks supply less what the turbine takes (Sutton & Biblarz Eq. 11-5, p.403)."""
    ox = of_total / (1 + of_total) - turbine_share * of_turbine / (1 + of_turbine)
    fu = 1 / (1 + of_total) - turbine_share / (1 + of_turbine)
    return ox / fu if fu > 0 and ox > 0 else math.nan


def pump_work(of_ratio, chamber_pressure_Pa, rho_ox, rho_fuel, pump_efficiency, pump_pressure_ratio) -> float:
    """Shaft work of both pumps per kilogram of propellant [J/kg]: dp / (rho eta) on each stream (Eq. 10-16)."""
    dp = max(0.0, pump_pressure_ratio * chamber_pressure_Pa - PUMP_INLET_PA)
    return dp / pump_efficiency * (of_ratio / rho_ox + 1 / rho_fuel) / (1 + of_ratio)


def turbine_work(T1_K, cp, k, pressure_ratio, efficiency) -> float:
    """Shaft work per kilogram of turbine gas [J/kg] (Eq. 10-18)."""
    return efficiency * cp * T1_K * (1 - pressure_ratio ** (-(k - 1) / k))


def gas_generator(oxidizer, fuel, of_ratio, chamber_pressure_Pa, rho_ox, rho_fuel, *, turbine_temperature_K=None,
                  turbine_efficiency=None, pump_efficiency=None, pump_pressure_ratio=None, turbine_gas_source=None) -> dict:
    """The turbine's share of the engine's flow, and what that leaves the chamber."""
    et = turbine_efficiency or DEFAULTS["turbine_efficiency"]
    ep = pump_efficiency or DEFAULTS["pump_efficiency"]
    rp = pump_pressure_ratio or DEFAULTS["pump_pressure_ratio"]
    g = turbine_gas(oxidizer, fuel, turbine_temperature_K, turbine_gas_source or "table")
    pr = max(1.2, min(TURBINE_PR_MAX, chamber_pressure_Pa / TURBINE_EXHAUST_PA))
    wt = turbine_work(g["T_K"], g["cp"], g["k"], pr, et)
    wp = pump_work(of_ratio, chamber_pressure_Pa, rho_ox, rho_fuel, ep, rp)
    x = wp / wt                                         # the pumps carry the turbine's own flow too, so this is of the total
    ofc = chamber_of(of_ratio, x, g["of"])
    if not (x < 0.25 and 0.05 < ofc < 50.0):
        raise CeaError(f"At this chamber pressure the turbine would take {100 * x:.0f} % of the propellant: a gas generator "
                       f"cannot drive these pumps", "chamber_pressure_Pa")
    # the exhaust, cooled by the work it gave, leaves through a sonic nozzle
    T2, k, R = g["T_K"] - wt / g["cp"], g["k"], g["cp"] * (g["k"] - 1) / g["k"]
    cs = math.sqrt(R * T2 / k) * (2 / (k + 1)) ** (-(k + 1) / (2 * (k - 1)))
    vac = cs * (k + 1) * (2 / (k + 1)) ** (k / (k - 1)) / G0
    p2 = chamber_pressure_Pa / pr
    return {"turbine_share": x, "chamber_of": ofc, "turbine_of": g["of"], "turbine_temperature_K": g["T_K"],
            "turbine_gas_basis": g["basis"], "turbine_pressure_ratio": pr,
            "turbine_table": bool(TURBINE_GAS.get((oxidizer, fuel)) or NEAREST.get((oxidizer, fuel))), "exhaust_isp_vac_s": vac,
            "exhaust_isp_sl_s": max(0.0, vac - P0_PA * cs / (p2 * G0)), "pump_work_J_kg": wp}


# ----------------------------------------------------------------------------------------- M118, flow separation
def separation_ratio(mach: float) -> float:
    """Wall pressure over ambient at which the flow leaves the wall: Schmucker, NASA TM-77396, Eq. 11, p.38."""
    return (1.88 * min(mach, _SEP_MACH_MAX) - 1.0) ** -0.64


def _margin(oxidizer, fuel, of_ratio, pc, eps):
    """(exit pressure / sea-level pressure over the criterion, the criterion), with the Mach number of his Eq. 6, p.30."""
    pe = ce.ideal(oxidizer, fuel, of_ratio, pc, eps)["exit_pressure_Pa"]
    g = _SEP_GAMMA.get(fuel) or _SEP_GAMMA.get(oxidizer, 1.23)
    k = separation_ratio(math.sqrt(2 / (g - 1) * ((pc / pe) ** ((g - 1) / g) - 1)))
    return pe / (P0_PA * k), k, pe


def separation(oxidizer, fuel, of_ratio, chamber_pressure_Pa, expansion_ratio) -> dict:
    """Whether the nozzle runs full at sea level: `full`, `may_separate` (the criterion says it separates, yet engines that
    fire at sea level run there) or `separates`. And the largest area ratio that runs full, and the altitude from which
    this one does."""
    from .atmosphere import us76
    k = (oxidizer, fuel, of_ratio, float(chamber_pressure_Pa))
    m, crit, pe = _margin(*k, float(expansion_ratio))
    lo, hi = 1.5, ce.LIMITS["expansion_ratio"][1]
    if _margin(*k, lo)[0] < 1:
        full = None
    else:
        for _ in range(18):
            mid = math.sqrt(lo * hi)
            lo, hi = (mid, hi) if _margin(*k, round(mid, 4))[0] >= 1 else (lo, mid)
        full = math.floor(lo * 10) / 10
    alt = 0.0
    if m < 1:
        a, b = 0.0, 80e3
        for _ in range(30):
            h = 0.5 * (a + b)
            a, b = (h, b) if us76(h).pressure_Pa * crit > pe else (a, h)
        alt = b
    return {"state": "full" if m >= 1 else "may_separate" if m >= FLOWN_MARGIN else "separates", "margin": m,
            "criterion": crit, "exit_over_ambient": pe / P0_PA, "full_flow_expansion_ratio": full, "full_from_altitude_m": alt}


# ------------------------------------------------------------------------------------ M119, chamber and nozzle size
def _bell_angles(eps, fraction):
    """Wall angle after the throat and at the exit [deg]: Sutton & Biblarz Table 3-3, p.78, for 60 and 80 % bells."""
    t80, t60 = ((10, 25, 10), (25, 30, 8), (50, 32, 7.5)), ((10, 32.5, 14), (25, 36, 17), (50, 39, 18))

    def at(t):
        e = min(max(eps, 10), 50)
        for a, b in zip(t, t[1:]):
            if e <= b[0]:
                x = math.log(e / a[0]) / math.log(b[0] / a[0])
                return [p + (q - p) * x for p, q in zip(a[1:], b[1:])]
    x = min(max((fraction - 0.6) / 0.2, 0.0), 1.0)
    return [p + (q - p) * x for p, q in zip(at(t60), at(t80))]


def dimensions(chamber_flow_kg_s, cstar_mps, chamber_pressure_Pa, expansion_ratio, contraction_ratio, lstar_m,
               bell_fraction=0.80) -> dict:
    """One thrust chamber: throat, chamber, convergent part and bell. Lengths are the gas path's, injector face to exit,
    without the gimbal, the turbopump or the pipes. `contour` is the inside wall, (x, radius), x = 0 at the throat."""
    At = chamber_flow_kg_s * cstar_mps / chamber_pressure_Pa
    Rt = math.sqrt(At / math.pi)
    Rc, Re = Rt * math.sqrt(contraction_ratio), Rt * math.sqrt(expansion_ratio)
    Lconv = (Rc - Rt) / math.tan(math.radians(CONVERGENT_HALF_ANGLE_DEG))                       # Edberg & Costa Eq. 8:33
    Vconv = math.pi * Lconv * (Rc * Rc + Rc * Rt + Rt * Rt) / 3
    Lcyl = (lstar_m * At - Vconv) / (contraction_ratio * At)                                    # Vc = L* At
    if Lcyl < 0:
        raise CeaError(f"The convergent part alone holds more than L* allows: use an L* of at least {Vconv / At + 5e-4:.3f} m, "
                       f"or a smaller contraction ratio", "lstar_m")
    Ln = 2 * (Re - Rt) * bell_fraction / (2 * math.tan(math.radians(15)))                       # Edberg & Costa Eq. 8:30
    # the wall: an arc of 0.382 Rt after the throat, then the parabola tangent at both ends (de Iaco Veris, pp.90-93)
    tn, te = (math.radians(a) for a in _bell_angles(expansion_ratio, bell_fraction))
    xn, rn = 0.382 * Rt * math.sin(tn), Rt * (1 + 0.382 * (1 - math.cos(tn)))
    xq = (Re - rn + math.tan(tn) * xn - math.tan(te) * Ln) / (math.tan(tn) - math.tan(te))
    rq = rn + math.tan(tn) * (xq - xn)
    wall = [(-Lconv - Lcyl, Rc), (-Lconv, Rc), (0.0, Rt)]
    if xn < xq < Ln and rn < rq <= Re:
        wall += [(xn, rn)] + [((1 - t) ** 2 * xn + 2 * t * (1 - t) * xq + t * t * Ln,
                               (1 - t) ** 2 * rn + 2 * t * (1 - t) * rq + t * t * Re) for t in (i / 16 for i in range(1, 17))]
    else:
        wall += [(Ln, Re)]                              # too short for that curve: drawn as a cone
    return {"throat_diameter_m": 2 * Rt, "chamber_diameter_m": 2 * Rc, "exit_diameter_m": 2 * Re,
            "chamber_length_m": Lcyl + Lconv, "cylinder_length_m": Lcyl, "nozzle_length_m": Ln,
            "length_m": Lcyl + Lconv + Ln, "contour": wall}


# ------------------------------------------------------------------------------------------------- all of it together
def chamber_efficiency_of(mer: dict | None, frozen: bool = False) -> float:
    if frozen:
        return float((mer or {}).get("cea_chamber_efficiency_frozen") or DEFAULT_CHAMBER_EFFICIENCY_FROZEN)
    return float((mer or {}).get("cea_chamber_efficiency") or DEFAULT_CHAMBER_EFFICIENCY)


def _isp(oxidizer, fuel, of_ratio, pc, eps, eta, cycle, rho, opts, frozen=False):
    """(vacuum Isp, sea-level Isp or None, chamber ideal, gas generator or None) of the whole engine."""
    gg = gas_generator(oxidizer, fuel, of_ratio, pc, *rho, **opts) if cycle == "gas_generator" else None
    a = ce.ideal(oxidizer, fuel, round(gg["chamber_of"], 4) if gg else of_ratio, pc, eps, frozen=bool(frozen))
    vac = eta * a["isp_vac_s"]
    sl = ce.sea_level_isp(vac, a["cstar_mps"], pc, eps)
    if gg:
        x = gg["turbine_share"]
        vac, sl = (1 - x) * vac + x * gg["exhaust_isp_vac_s"], (1 - x) * sl + x * gg["exhaust_isp_sl_s"]
    return vac, sl if sl > 0 else None, a, gg


def estimate(oxidizer, fuel, of_ratio, chamber_pressure_Pa, expansion_ratio, *, cycle=None, efficiency=None, mer=None,
             densities=(None, None), body=None, chemistry=None) -> dict:
    """The estimate the dialog shows. With no cycle stated the efficiency covers the turbine too (cea_engine, M116); with
    one, it is the thrust chamber's own and a gas generator's flow is worked out. `body` carries the optional inputs of
    LIMITS; chamber and nozzle sizes come only with a thrust."""
    body, cycle, chemistry = body or {}, cycle or None, chemistry or "shifting"
    ce.check_propellants(oxidizer, fuel)
    if chemistry not in ce.CHEMISTRY:
        raise CeaError(f"The expansion is either shifting or frozen, not '{chemistry}'", "chemistry")
    fr = chemistry == "frozen"
    eta = efficiency if efficiency not in (None, "") else (chamber_efficiency_of(mer, fr) if cycle else ce.efficiency_of(mer, fr))
    ce._check(of_ratio=of_ratio, chamber_pressure_Pa=chamber_pressure_Pa, expansion_ratio=expansion_ratio, efficiency=eta)
    of, pc, eps, eta = float(of_ratio), float(chamber_pressure_Pa), float(expansion_ratio), float(eta)
    opts = {k: _num(body, k, DEFAULTS.get(k)) for k in ("turbine_temperature_K", "turbine_efficiency", "pump_efficiency",
                                                        "pump_pressure_ratio")}
    opts["turbine_gas_source"] = body.get("turbine_gas_source") or "table"
    if opts["turbine_gas_source"] not in TURBINE_GAS_SOURCES:
        raise CeaError(f"The turbine gas comes from the table or from CEA, not '{opts['turbine_gas_source']}'",
                       "turbine_gas_source")
    if cycle in ("gas_generator", "electric_pump") and not all(densities):
        raise CeaError("The pumps need the density of both propellants", "fuel")
    vac, sl, a, gg = _isp(oxidizer, fuel, of, pc, eps, eta, cycle, densities, opts, fr)
    ofc = round(gg["chamber_of"], 4) if gg else of
    out = {"isp_vac_s": vac, "isp_sl_s": sl, "isp_sl_attached_s": sl, "cstar_mps": a["cstar_mps"], "efficiency": eta,
           "ideal": a, "chemistry": chemistry,
           "ideal_frozen_isp_vac_s": ce.ideal(oxidizer, fuel, ofc, pc, eps, frozen=True)["isp_vac_s"],
           "ideal_shifting_isp_vac_s": ce.ideal(oxidizer, fuel, ofc, pc, eps)["isp_vac_s"],
           "cycle": cycle, "chamber_of": ofc, "gas_generator": gg, "used": dict(opts)}
    if gg:
        out["used"]["turbine_temperature_K"] = gg["turbine_temperature_K"]
    sep = out["separation"] = separation(oxidizer, fuel, ofc, pc, eps)
    if sep["state"] == "separates":
        # the separation criterion's margin was measured on shifting exit pressures (FLOWN_MARGIN), so it stays on them
    # thrust as of the nozzle cut where the flow leaves it (Sutton & Biblarz p.69): shown, never written to the design
        cut = sep["full_flow_expansion_ratio"]
        sep["separated_isp_sl_s"] = _isp(oxidizer, fuel, of, pc, cut, eta, cycle, densities, opts, fr)[1] if cut else None
        out["isp_sl_s"] = None
    F = _num(body, "thrust_vac_N", None)
    if F:
        flow = F / (G0 * vac)
        x = gg["turbine_share"] if gg else 0.0
        lstar = L_STAR.get((oxidizer, fuel), (1.15, None))
        size = {"contraction_ratio": _num(body, "contraction_ratio", CONTRACTION.get(cycle, CONTRACTION[None])),
                "lstar_m": _num(body, "lstar_m", lstar[0]), "bell_fraction": _num(body, "bell_fraction", DEFAULTS["bell_fraction"])}
        out["used"].update(size)
        out["lstar_range"] = lstar[1]
        out["flow_kg_s"] = flow
        out["dimensions"] = dimensions(flow * (1 - x), a["cstar_mps"], pc, eps, **size)
        if cycle in ("gas_generator", "electric_pump"):
            out["pump_power_W"] = flow * pump_work(of, pc, *densities, opts["pump_efficiency"], opts["pump_pressure_ratio"])
    f = lambda o: _isp(oxidizer, fuel, o, pc, eps, eta, cycle, densities, opts, fr)[0]          # noqa: E731
    out["sweep"] = ce.of_sweep(oxidizer, fuel, pc, eps, eta, around=of, isp=f)
    if gg:
        out["pressure_sweep"] = pressure_sweep(oxidizer, fuel, of, pc, a["exit_pressure_Pa"], eta, densities, opts, frozen=fr)
    return out


def pressure_sweep(oxidizer, fuel, of_ratio, pc, exit_pressure_Pa, eta, densities, opts, n: int = 25, frozen=False) -> dict:
    """Vacuum Isp against chamber pressure with the nozzle's exit pressure held, so the area ratio grows with it: what a
    higher pressure gains, and what the turbine takes back. `without_turbine_s` is the same chamber with no turbine flow."""
    lo, hi = max(1.0e6, 0.3 * pc), min(4.0e7, max(3.0 * pc, 2.0e7))
    out = {"chamber_pressure_Pa": [], "isp_vac_s": [], "without_turbine_s": [], "expansion_ratio": []}
    for i in range(n):
        p = lo * (hi / lo) ** (i / (n - 1))
        try:
            eps = ce.expansion_ratio_for(oxidizer, fuel, of_ratio, p, exit_pressure_Pa)
            v = _isp(oxidizer, fuel, of_ratio, p, eps, eta, "gas_generator", densities, opts, frozen)[0]
            w = eta * ce.ideal(oxidizer, fuel, of_ratio, p, eps, frozen=bool(frozen))["isp_vac_s"]
        except CeaError:
            continue                                    # no such engine: a gap, not a guess
        for k, q in zip(out, (p, v, w, eps)):
            out[k].append(q)
    return out
