"""Engine performance from chemical equilibrium: NASA CEA behind the inputs (method register M116).

MERLIN takes an engine's Isp as an input. For an engine that has no published Isp this module works one out: NASA's
CEA (https://github.com/nasa/cea, Apache-2.0, `pip install cea`) gives the IDEAL Isp of the propellants at the stage's
mixture ratio, chamber pressure and expansion ratio, and one efficiency carries it to a delivered figure:

    Isp_vac = eta Isp_vac,CEA          Isp_sl = Isp_vac - P0 eps c*_CEA / (Pc g0)

The efficiency is measured, not derived: the ratio of published to ideal vacuum Isp over the engine database
(tools/validate_cea.py, docs/CEA.md). It lumps combustion, nozzle and turbine-drive losses together, so it cannot say
which of them a particular engine has.

What it is for, and what it is not:

* it only ever FILLS INPUTS, when the user presses the button; sizing itself never calls it, and a published Isp
  always beats an estimate;
* the one thing validation asks it is whether an Isp is above what the chemistry allows (`above_ideal`);
* the package is optional (it needs Python 3.11; MERLIN runs on 3.10). Without it everything else works, the button
  says what to install, and the check is skipped.
"""
from __future__ import annotations

import functools
import math
import threading

from .units import G0

P0_PA = 101325.0
#: used when the assumptions file does not carry mer.cea_isp_efficiency
DEFAULT_EFFICIENCY = 0.94
#: the same, measured against CEA with the composition frozen at the throat (mer.cea_isp_efficiency_frozen)
DEFAULT_EFFICIENCY_FROZEN = 0.98
#: how the expansion is computed: shifting equilibrium (the composition keeps reacting down the nozzle, CEA's upper
#: bound) or frozen at the throat (it stops reacting there, the lower bound). Each has its own measured efficiency.
CHEMISTRY = ("shifting", "frozen")

#: library propellant -> its CEA reactants: (species, mass fraction, temperature [K]). The temperatures are the normal
#: boiling point of a cryogen and 298.15 K for a storable, which are the states CEA's database gives those liquids at.
SPECIES = {
    "LOX": (("O2(L)", 1.0, 90.17),),
    "N2O4": (("N2O4(L)", 1.0, 298.15),),
    "HTP-90": (("H2O2(L)", 0.90, 298.15), ("H2O(L)", 0.10, 298.15)),
    "HTP-98": (("H2O2(L)", 0.98, 298.15), ("H2O(L)", 0.02, 298.15)),
    "RP-1": (("RP-1", 1.0, 298.15),),
    "LH2": (("H2(L)", 1.0, 20.27),),
    "LCH4": (("CH4(L)", 1.0, 111.643),),
    "Propane": (("C3H8(L)", 1.0, 231.076),),
    "MMH": (("CH6N2(L)", 1.0, 298.15),),
    "UDMH": (("C2H8N2(L),UDMH", 1.0, 298.15),),
    "N2H4": (("N2H4(L)", 1.0, 298.15),),
    "A-50": (("N2H4(L)", 0.5, 298.15), ("C2H8N2(L),UDMH", 0.5, 298.15)),
    "Ethanol": (("C2H5OH(L)", 1.0, 298.15),),
    "Methanol": (("CH3OH(L)", 1.0, 298.15),),
    "Nitromethane": (("CH3NO2(L)", 1.0, 298.15),),
}
#: what the calculation accepts. Outside it CEA may still answer, but no engine is there to check the answer against.
LIMITS = {"of_ratio": (0.05, 50.0), "chamber_pressure_Pa": (1.0e5, 5.0e7), "expansion_ratio": (1.05, 500.0),
          "efficiency": (0.5, 1.0)}
NAMES = {"of_ratio": "mixture ratio", "chamber_pressure_Pa": "chamber pressure", "expansion_ratio": "nozzle area ratio",
         "efficiency": "Isp efficiency"}

_LOCK = threading.Lock()                     # the solver is compiled code and the GUI answers from several threads


class CeaError(ValueError):
    """A request CEA cannot answer. `field` is the input at fault, as this module names it."""

    def __init__(self, message: str, field: str | None = None):
        super().__init__(message)
        self.field = field


@functools.lru_cache(maxsize=1)
def _load():
    try:
        import cea
        cea.set_log_level(cea.LOG_NONE)                      # a point that does not solve is reported here, not on the console
        return cea, None
    except Exception as ex:                                  # noqa: BLE001 - absent, or built for another Python
        return None, f"{type(ex).__name__}: {ex}"


def available() -> bool:
    return _load()[0] is not None


def status() -> dict:
    mod, why = _load()
    return {"available": mod is not None, "version": getattr(mod, "__version__", None) if mod else None,
            "reason": None if mod else "NASA CEA is not installed here. Install it with: pip install cea "
                                       f"(it needs Python 3.11 or newer). [{why}]",
            "propellants": sorted(SPECIES)}


def _check(**kw):
    for k, v in kw.items():
        lo, hi = LIMITS[k]
        try:
            ok = v is not None and math.isfinite(float(v)) and lo <= float(v) <= hi
        except (TypeError, ValueError):
            ok = False
        if not ok:
            f, unit = (1e5, " bar") if k.endswith("_Pa") else (1.0, "")          # as the GUI shows it
            got = f"{v / f:g}" if isinstance(v, (int, float)) else v
            raise CeaError(f"CEA needs a {NAMES[k]} between {lo / f:g} and {hi / f:g}{unit}"
                           + (f", not {got}" if v not in (None, "") else "; this stage has none"), k)


def check_propellants(oxidizer: str, fuel: str) -> None:
    for name, what in ((oxidizer, "oxidizer"), (fuel, "fuel")):
        if name not in SPECIES:
            raise CeaError(f"CEA has no reactant matched to '{name}'. It can be asked about "
                           f"{', '.join(sorted(SPECIES))}", what)


@functools.lru_cache(maxsize=32)
def _mixture(oxidizer: str, fuel: str):
    import numpy as np
    cea = _load()[0]
    if cea is None:
        raise CeaError(status()["reason"])
    check_propellants(oxidizer, fuel)
    f, o = SPECIES[fuel], SPECIES[oxidizer]
    names = [s[0] for s in f + o]
    reac = cea.Mixture(names)
    prod = cea.Mixture(names, products_from_reactants=True)
    fw = np.array([s[1] for s in f] + [0.0] * len(o))
    ow = np.array([0.0] * len(f) + [s[1] for s in o])
    return cea, reac, fw, ow, np.array([s[2] for s in f + o]), cea.RocketSolver(prod, reactants=reac)


def stoichiometric_of(oxidizer: str, fuel: str) -> float:
    with _LOCK:
        _, reac, fw, ow, _, _ = _mixture(oxidizer, fuel)
        return float(reac.weight_eq_ratio_to_of_ratio(ow, fw, 1.0))


@functools.lru_cache(maxsize=4096)
def ideal(oxidizer: str, fuel: str, of_ratio: float, chamber_pressure_Pa: float, expansion_ratio: float,
          frozen: bool = False) -> dict:
    """CEA's theoretical rocket performance (infinite-area combustor): shifting equilibrium, or with the composition
    frozen from the throat. Isp in s, c* in m/s, temperature in K."""
    _check(of_ratio=of_ratio, chamber_pressure_Pa=chamber_pressure_Pa, expansion_ratio=expansion_ratio)
    with _LOCK:
        cea, reac, fw, ow, T, solver = _mixture(oxidizer, fuel)
        w = reac.of_ratio_to_weights(ow, fw, float(of_ratio))
        hc = reac.calc_property(cea.ENTHALPY, w, T) / cea.R
        sol = cea.RocketSolution(solver)
        kw = {"n_frz": 2} if frozen else {}
        try:
            # one pressure ratio is compulsory; the area ratio asked for is the last station
            solver.solve(sol, w, float(chamber_pressure_Pa) / 1e5, [10.0], supar=[float(expansion_ratio)], hc=hc,
                         iac=True, **kw)
        except Exception as ex:                              # noqa: BLE001
            raise CeaError(f"CEA could not solve {oxidizer}/{fuel} at O/F {of_ratio:g}: {ex}", "of_ratio") from ex
        out = {"isp_vac_s": float(sol.Isp_vacuum[-1]) / G0, "cstar_mps": float(sol.c_star[-1]),
               "Tc_K": float(sol.T[0]), "gamma": float(sol.gamma_s[0]), "mw_kg_kmol": float(sol.MW[0]),
               "cp_frozen": float(sol.cp_fr[0]) * 1e3,
               "exit_pressure_Pa": float(sol.P[-1]) * 1e5}
        good = bool(sol.converged) and all(math.isfinite(v) for v in out.values()) and out["isp_vac_s"] > 0 \
            and abs(float(sol.ae_at[-1]) / float(expansion_ratio) - 1.0) < 0.01
    if not good:
        raise CeaError(f"CEA did not converge for {oxidizer}/{fuel} at O/F {of_ratio:g}", "of_ratio")
    return out


@functools.lru_cache(maxsize=1024)
def expansion_ratio_for(oxidizer: str, fuel: str, of_ratio: float, chamber_pressure_Pa: float, exit_pressure_Pa: float) -> float:
    """The area ratio that expands to this exit pressure (shifting equilibrium)."""
    _check(of_ratio=of_ratio, chamber_pressure_Pa=chamber_pressure_Pa)
    with _LOCK:
        cea, reac, fw, ow, T, solver = _mixture(oxidizer, fuel)
        w = reac.of_ratio_to_weights(ow, fw, float(of_ratio))
        hc = reac.calc_property(cea.ENTHALPY, w, T) / cea.R
        sol = cea.RocketSolution(solver)
        try:
            solver.solve(sol, w, float(chamber_pressure_Pa) / 1e5, [float(chamber_pressure_Pa) / float(exit_pressure_Pa)],
                         hc=hc, iac=True)
        except Exception as ex:                              # noqa: BLE001
            raise CeaError(f"CEA could not solve {oxidizer}/{fuel} at this exit pressure: {ex}", "chamber_pressure_Pa") from ex
        eps = float(sol.ae_at[-1])
    if not (sol.converged and LIMITS["expansion_ratio"][0] <= eps <= LIMITS["expansion_ratio"][1]):
        raise CeaError("No nozzle in range gives this exit pressure", "expansion_ratio")
    return round(eps, 4)


def sea_level_isp(isp_vac_s, cstar_mps, chamber_pressure_Pa, expansion_ratio):
    """Vacuum Isp less the back pressure on the exit, P0 Ae / (mdot g0) with Ae / mdot = eps c* / Pc."""
    return isp_vac_s - P0_PA * expansion_ratio * cstar_mps / (chamber_pressure_Pa * G0)


def estimate(oxidizer, fuel, of_ratio, chamber_pressure_Pa, expansion_ratio, efficiency=None, frozen=False) -> dict:
    """The delivered performance this engine could be expected to have, beside the ideal it comes from. `frozen`
    takes the ideal with the composition frozen at the throat, and its own efficiency."""
    efficiency = (DEFAULT_EFFICIENCY_FROZEN if frozen else DEFAULT_EFFICIENCY) if efficiency is None else efficiency
    _check(efficiency=efficiency)
    sh = ideal(oxidizer, fuel, of_ratio, chamber_pressure_Pa, expansion_ratio)
    fz = ideal(oxidizer, fuel, of_ratio, chamber_pressure_Pa, expansion_ratio, frozen=True)
    a = fz if frozen else sh
    vac = float(efficiency) * a["isp_vac_s"]
    sl = sea_level_isp(vac, a["cstar_mps"], chamber_pressure_Pa, expansion_ratio)
    return {"isp_vac_s": vac, "isp_sl_s": sl if sl > 0 else None, "cstar_mps": a["cstar_mps"],
            "efficiency": float(efficiency), "ideal": a, "chemistry": CHEMISTRY[bool(frozen)],
            "ideal_frozen_isp_vac_s": fz["isp_vac_s"], "ideal_shifting_isp_vac_s": sh["isp_vac_s"]}


def of_sweep(oxidizer, fuel, chamber_pressure_Pa, expansion_ratio, efficiency=DEFAULT_EFFICIENCY, around=None,
             n: int = 41, isp=None, frozen: bool = False) -> dict:
    """Estimated vacuum Isp against mixture ratio, from well fuel-rich to just past stoichiometric (widened to take in
    `around`, the stage's own ratio), and the ratio where it peaks. `isp(of)` replaces the plain estimate (engine_cycle)."""
    _check(efficiency=efficiency)
    if isp is None:
        def isp(of):
            return efficiency * ideal(oxidizer, fuel, of, chamber_pressure_Pa, expansion_ratio, frozen=frozen)["isp_vac_s"]
    st = stoichiometric_of(oxidizer, fuel)
    lo, hi = 0.35 * st, 1.15 * st
    if around:
        lo, hi = min(lo, 0.9 * around), max(hi, 1.1 * around)
    pts = []
    for i in range(n):
        of = lo + (hi - lo) * i / (n - 1)
        try:
            pts.append((of, isp(round(of, 4))))
        except CeaError:
            continue                                         # a point that does not solve leaves a gap, not a guess
    if len(pts) < 3:
        raise CeaError(f"CEA could not solve {oxidizer}/{fuel} over a range of mixture ratios", "of_ratio")
    k = max(range(len(pts)), key=lambda i: pts[i][1])
    best, top = pts[k]
    if 0 < k < len(pts) - 1:                                 # refine between the neighbours of the best point
        a, b = pts[k - 1][0], pts[k + 1][0]
        for i in range(1, 20):
            of = round(a + (b - a) * i / 20, 3)
            try:
                v = isp(of)
            except CeaError:
                continue
            if v > top:
                best, top = of, v
    return {"of": [p[0] for p in pts], "isp_vac_s": [p[1] for p in pts], "best_of": round(best, 2),
            "best_isp_vac_s": top, "stoichiometric_of": st}


def efficiency_of(mer: dict | None, frozen: bool = False) -> float:
    if frozen:
        return float((mer or {}).get("cea_isp_efficiency_frozen") or DEFAULT_EFFICIENCY_FROZEN)
    return float((mer or {}).get("cea_isp_efficiency") or DEFAULT_EFFICIENCY)


def above_ideal(stage, mer=None, propellants=None):
    """None, or what validation should say: this stage's vacuum Isp is above the ideal (shifting-equilibrium) figure
    for its propellants, mixture ratio, chamber pressure and expansion ratio. Never raises: a stage CEA cannot answer
    for, or a machine without it, is simply not checked."""
    e = getattr(stage, "engine", None)
    if e is None or getattr(stage, "is_solid", False) or not available():
        return None
    try:
        a = ideal(stage.oxidizer, stage.fuel, float(stage.of_ratio), float(e.chamber_pressure_Pa), float(e.expansion_ratio))
        if e.isp_vac_s <= a["isp_vac_s"] * 1.001:
            return None
        k = (stage.oxidizer, stage.fuel, float(stage.of_ratio), float(e.chamber_pressure_Pa), float(e.expansion_ratio))
        try:                                                 # the fix offered is what the dialog would give
            from . import engine_cycle
            rho = tuple(getattr((propellants or {}).get(n), "density_kg_m3", None) for n in k[:2])
            r = engine_cycle.estimate(*k, cycle=getattr(e, "cycle", None), mer=mer, densities=rho)
        except CeaError:
            r = estimate(*k, efficiency_of(mer))
        return dict(r, ideal=a)
    except (CeaError, TypeError, ValueError):
        return None
