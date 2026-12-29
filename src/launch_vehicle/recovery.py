"""A first stage that comes back and lands on its engines (method register M121-M123). SUPPLEMENTARY.

Edberg & Costa describe recovery (Sec. 14.9) without a method. What the sizing needs is three things, all carried by the
stage through its whole ascent and paid for in payload:

* descent propellant, kept in the tanks at staging. `simulated` (the default) flies the ascent, takes the state the stage is
  left in, flies it down (descent.py) and sizes again until the two agree. `fraction` is the 8.5 % of the ascent propellant
  Goldyn et al. advise for a landing downrange (J. Spacecraft and Rockets, 2025, doi 10.2514/1.A36174, Eqs. 44-45).
  `user` is a load you give;
* hardware: landing legs at 9 % of the rest of the stage's dry mass and four grid fins from the stage diameter (their
  Table D1, p.19), and anything else you add;
* a reserve on the simulated propellant: 14 %, the 7 t RETALT1 keeps on top of its 50 t (De Zaiacomo et al., FAR 2022).

The landed mass decides the propellant and the propellant the landed mass, but their ratio hardly depends on the size of
the stage, only on how fast it was going. So the sizing loop holds the ratio, as a function of the stage's delta-v, and
this module finds it.
"""
from __future__ import annotations

import copy
import math

from . import descent
from .atmosphere import P0_PA

MODES = ("expendable", "ship", "rtls")
METHODS = ("simulated", "fraction", "user")
PROPELLANT_FRACTION_MAX = 0.5
DEFAULTS = {"mode": "expendable", "propellant_method": "simulated", "propellant_fraction": 0.085, "propellant_kg": None,
            "reserve_fraction": 0.14, "q_limit_Pa": 100e3, "legs_fraction": 0.09, "grid_fins": 4, "other_hardware_kg": 0.0,
            "entry_engines": None, "landing_engines": None}
#: (stage delta-v, descent propellant over landed mass) before anything has flown: a Falcon 9-like stage flown down from
#: its own separation, slower and faster (docs/RECOVERY.md). Only where the search starts; every design flies its own
FIRST_GUESS = {"ship": [(2150.0, 0.27), (3050.0, 0.54), (3950.0, 0.96)],
               "rtls": [(2150.0, 1.21), (2750.0, 2.00), (3350.0, 3.50), (3650.0, 6.00)]}
#: a share of the delta-v offered when the stage is dropped too fast: what the optimiser gives a Falcon 9 in each mode
SLOW_ENOUGH_MPS = {"rtls": 2600.0, "ship": 3100.0}
TOL = 0.005
MAX_ROUNDS = 8
#: how far the stage's delta-v is moved to see how the propellant follows it: while sizing, and for the optimiser, which
#: tries splits far from where it starts
DV_STEPS_MPS = (-400.0, 400.0)
WIDE_STEPS_MPS = (-1200.0, -800.0, -400.0, 400.0)

# grid fins, Goldyn et al. Table D1 and Fig. D1(a): a lattice of 130 mm cells with 10 mm walls, 0.4 stage diameters long.
# The depth of the lattice is not given there. The attachment stiffener t_b in their formula is not defined, and left out
FIN_CELL_M, FIN_WALL_M, FIN_DEPTH_M = 0.130, 0.010, 0.10        # depth ASSUMED
FIN_DENSITY = 4430.0                                             # titanium, as Falcon 9 flies (ASSUMED for others)


class RecoveryError(ValueError):
    def __init__(self, message, field=None, options=None):
        super().__init__(message)
        self.field, self.options = field, list(options or ())


def _usual(k, v) -> str:
    """A default as a label says it (review/REVIEW_27.md F7: "Put back the usual value" did not say 8.5 %)."""
    if k.endswith("fraction"):
        return f"{100 * v:g} %"
    if k == "q_limit_Pa":
        return f"{v / 1e3:g} kPa"
    if k.endswith("_kg"):
        return f"{v:,.0f} kg"
    return f"{v:g}"


def read(block: dict | None, ctx: str) -> dict | None:
    """The stage's `recovery` block with its defaults filled in, or None for an expendable stage."""
    b = {k: v for k, v in (block or {}).items() if v is not None and v != ""}
    for k in ("mode", "propellant_method"):
        # "RTLS" was refused, and each of its three fixes sized (review/REVIEW_26.md C8)
        if isinstance(b.get(k), str):
            b[k] = b[k].strip().lower()
    if b.get("mode", "expendable") == "expendable":
        return None
    out = dict(DEFAULTS, **b)
    # the fraction's ceiling was 1.0, and 1.0 then left no usable propellant with no fix (review/REVIEW_17.md B3):
    # PROPELLANT_FRACTION_MAX is ASSUMED, some six times the 8.5 % Goldyn et al. advise for a downrange landing
    num = {"propellant_fraction": (0.0, PROPELLANT_FRACTION_MAX), "reserve_fraction": (0.0, 2.0), "q_limit_Pa": (5e3, 1e6),
           "legs_fraction": (0.0, 1.0), "grid_fins": (0, 12), "other_hardware_kg": (0.0, 1e6), "propellant_kg": (0.0, 1e7),
           "entry_engines": (1, 99), "landing_engines": (1, 99)}
    if out["mode"] not in MODES:
        # a landing chosen here was refused next for another input of the block, -5 kg typed with "parachute"
        # (review/REVIEW_28.md R2): the landing fixes put those back too
        fixes = {}
        for k, (lo, hi) in num.items():
            unread_k = (k == "propellant_kg" and out["propellant_method"] != "user") or \
                       (k == "propellant_fraction" and out["propellant_method"] != "fraction")
            if out.get(k) is None or unread_k:
                continue
            try:
                ok = lo <= float(out[k]) <= hi
            except (TypeError, ValueError):
                ok = False
            if not ok:
                if DEFAULTS.get(k) is not None:
                    fixes[f"{ctx}.recovery.{k}"] = DEFAULTS[k]
                else:
                    fixes[f"{ctx}.recovery.propellant_method"] = "simulated"
        if out["propellant_method"] not in METHODS:
            fixes[f"{ctx}.recovery.propellant_method"] = "simulated"

        def land(label, mode):
            if not fixes:
                return {"label": label, "path": f"{ctx}.recovery.mode", "value": mode}
            return {"label": label, "set": dict({f"{ctx}.recovery.mode": mode}, **fixes),
                    "note": "also sets " + ", ".join(f"{k.rsplit('.', 1)[1].replace('_', ' ')} to {v!r}" for k, v in fixes.items())
                            + ": what was typed for it is out of range, and the landing would be refused next for it"}
        raise RecoveryError(f"{ctx}: recovery must be one of {', '.join(MODES)}, not {out['mode']!r}", f"{ctx}.recovery.mode",
                            [land("Land on a ship downrange", "ship"), land("Fly back to the launch site", "rtls"),
                             {"label": "Expendable", "path": f"{ctx}.recovery.mode", "value": "expendable"}])
    if out["propellant_method"] not in METHODS:
        raise RecoveryError(f"{ctx}: the descent propellant must be one of {', '.join(METHODS)}", f"{ctx}.recovery.propellant_method",
                            [{"label": "Simulate the landing", "path": f"{ctx}.recovery.propellant_method", "value": "simulated"}])
    # an input the chosen method does not read is not checked: -5 kg left under "simulated" refused the fix that chose
    # it (review/REVIEW_18.md)
    unread = {"propellant_kg": out["propellant_method"] != "user",
              "propellant_fraction": out["propellant_method"] != "fraction"}
    for k, (lo, hi) in num.items():
        if out[k] is None or unread.get(k):
            continue
        try:
            ok = lo <= float(out[k]) <= hi
        except (TypeError, ValueError):
            ok = False
        if not ok:
            d = DEFAULTS[k]
            raise RecoveryError(f"{ctx}: recovery {k.replace('_', ' ')} must be between {lo:g} and {hi:g}, not {out[k]}",
                                f"{ctx}.recovery.{k}",
                                [{"label": f"Put back {_usual(k, d)}, the usual value", "path": f"{ctx}.recovery.{k}",
                                  "value": d}]
                                if d is not None else
                                # "Leave it blank" was refused next under the method that needs it (review/REVIEW_17.md B2)
                                [{"label": "Simulate the landing instead", "path": f"{ctx}.recovery.propellant_method",
                                  "value": "simulated"}])
    if out["propellant_method"] == "fraction" and float(out["propellant_fraction"] or 0.0) == 0.0:
        # a landing with none kept sized as if it were free, ship and RTLS alike (review/REVIEW_19.md nits)
        raise RecoveryError(f"{ctx}: a landing needs some of the stage's propellant kept for it, and the fraction kept is 0",
                            f"{ctx}.recovery.propellant_fraction",
                            [{"label": f"Put back {_usual('propellant_fraction', DEFAULTS['propellant_fraction'])}, the usual value",
                              "path": f"{ctx}.recovery.propellant_fraction",
                              "value": DEFAULTS["propellant_fraction"]},
                             {"label": "Simulate the landing instead", "path": f"{ctx}.recovery.propellant_method",
                              "value": "simulated"}])
    if out["propellant_method"] == "user" and out["propellant_kg"] is None:
        raise RecoveryError(f"{ctx}: type the descent propellant, or let it be simulated", f"{ctx}.recovery.propellant_kg",
                            [{"label": "Simulate the landing", "path": f"{ctx}.recovery.propellant_method", "value": "simulated"}])
    if out["propellant_method"] == "user" and float(out["propellant_kg"]) == 0.0:
        # 0 kg typed landed for free, where a fraction of 0 was refused (review/REVIEW_26.md C2)
        raise RecoveryError(f"{ctx}: a landing needs some propellant kept for it, and the descent propellant typed is 0 kg",
                            f"{ctx}.recovery.propellant_kg",
                            [{"label": "Simulate the landing instead", "path": f"{ctx}.recovery.propellant_method",
                              "value": "simulated"},
                             {"label": f"Keep {DEFAULTS['propellant_fraction']:.1%} of the ascent propellant instead",
                              "set": {f"{ctx}.recovery.propellant_method": "fraction",
                                      f"{ctx}.recovery.propellant_fraction": DEFAULTS["propellant_fraction"]}}])
    return out


# --------------------------------------------------------------------------------------------- what the sizing loop uses
class Ratio:
    """Loaded descent propellant over landed mass, against the stage's delta-v: straight lines between flown points."""

    def __init__(self, points):
        self.points = sorted(points)

    def __call__(self, dv):
        p = self.points
        if len(p) == 1:
            return p[0][1]
        i = 0
        while i < len(p) - 2 and dv > p[i + 1][0]:
            i += 1
        (x0, y0), (x1, y1) = p[i], p[i + 1]
        return min(8.0, max(0.05, y0 + (y1 - y0) * (dv - x0) / (x1 - x0)))

    def __deepcopy__(self, memo):
        return self                                             # read only: the optimiser copies designs by the hundred


def first_guess(r) -> Ratio:
    return Ratio([(x, y * (1 + r["reserve_fraction"])) for x, y in FIRST_GUESS[r["mode"]]])


def recovered(spec):
    """The stage that is recovered, or None."""
    return next((s for s in spec.stages if getattr(s, "recovery", None)), None)


def shares(stage, dv: float) -> tuple:
    """(a, b, c): the descent propellant is a x dry mass + b x ascent propellant + c [kg]."""
    r = getattr(stage, "recovery", None)
    if not r:
        return 0.0, 0.0, 0.0
    if r["propellant_method"] == "fraction":
        return 0.0, float(r["propellant_fraction"]), 0.0
    if r["propellant_method"] == "user":
        return 0.0, 0.0, float(r["propellant_kg"])
    k = (r.get("ratio") or first_guess(r))(dv)
    return k, k * (stage.residual_fraction + stage.loading_margin_fraction), 0.0


def fin_mass_kg(diameter_m: float) -> float:
    """One grid fin: rho depth [ab - 2 na nb ls^2 + 2 (a + b - 2t) t], Goldyn et al. Table D1."""
    pitch = (FIN_CELL_M + FIN_WALL_M) * math.sqrt(2)
    a0 = 0.4 * diameter_m
    na, nb = max(1, round(a0 / pitch)), max(1, round(a0 * 9 / 11 / pitch))
    a, b = na * pitch, nb * pitch
    area = a * b - 2 * na * nb * FIN_CELL_M ** 2 + 2 * (a + b - 2 * FIN_WALL_M) * FIN_WALL_M
    return FIN_DENSITY * FIN_DEPTH_M * area


def hardware(stage, other_dry_kg: float) -> dict:
    """{component: mass} of the recovery hardware, on the dry mass of everything else."""
    r = getattr(stage, "recovery", None)
    if not r:
        return {}
    out = {"Landing legs": r["legs_fraction"] * other_dry_kg}
    if r["grid_fins"]:
        out["Grid fins"] = int(r["grid_fins"]) * fin_mass_kg(stage.diameter_m)
    if r["other_hardware_kg"]:
        out["Other recovery hardware"] = float(r["other_hardware_kg"])
    return {k: v for k, v in out.items() if v > 0}


#: whatever the design's ascent uses. The entry burn is sized by the air at 15 to 45 km, where Edberg & Costa's exponential
#: atmosphere is too dense: with it a Falcon 9-like stage seems to need 0.31 of its landed mass instead of 0.40
DESCENT_ATMOSPHERE = "us76"
HARDWARE = ("Landing legs", "Grid fins", "Other recovery hardware")


#: a folded leg's length in stage diameters. Only for the drawing (ASSUMED): the sizing knows the legs' mass, not their shape
LEG_LENGTH_OVER_D = 2.4
FIN_LENGTH_OVER_D, FIN_WIDTH_OVER_D = 0.4, 0.4 * 9 / 11          # as fin_mass_kg


def drawn(res) -> dict | None:
    """Where the folded legs and grid fins go on a side view, or None for a vehicle that does not land. Markings only:
    their mass is in the sizing, their drag on the way up is not."""
    st = recovered(res.spec)
    if st is None or not getattr(res, "geometry", None):
        return None
    D, segs = st.diameter_m, res.geometry.stage_segments(st.index)
    z0 = res.geometry.stage_base_z[st.index]
    out = {"stage": st.index, "D": D, "legs": None, "fins": None}
    if st.recovery["legs_fraction"] > 0:
        top = next(s.z0 for s in segs if s.kind == "fwd_skirt")
        out["legs"] = {"z0": z0, "z1": z0 + min(LEG_LENGTH_OVER_D * D, 0.6 * (top - z0)), "width": 0.30 * D, "depth": 0.09 * D}
    if int(st.recovery["grid_fins"] or 0):
        side = FIN_LENGTH_OVER_D * D
        home = next((s for s in reversed(segs) if s.kind in ("interstage", "fwd_skirt") and s.length >= side), None)
        zt = home.z1 if home else res.geometry.stage_top_z[st.index]
        if home is not None and abs(home.d_top - home.d_bot) > 1e-9:          # on a taper: just under it
            zt = home.z0
        out["fins"] = {"n": int(st.recovery["grid_fins"]), "z0": zt - 1.15 * side, "z1": zt - 0.15 * side, "width": FIN_WIDTH_OVER_D * D,
                       "depth": FIN_DEPTH_M}
    return out


def drawn_boosters(res) -> dict | None:
    """Where one landing booster's folded legs and grid fins go on a side view (vehicle z), as `drawn` for a stage, or None
    for boosters that are thrown away. Markings only, as the stage's."""
    b = getattr(res.spec, "boosters", None)
    geom = getattr(res, "geometry", None)
    if b is None or not getattr(b, "recovery", None) or geom is None or not geom.booster_segments:
        return None
    segs = geom.booster_segments
    case = next((s for s in segs if s.kind == "booster_case"), None)
    if case is None:
        return None
    nose = next((s for s in segs if s.kind == "booster_nose"), None)
    D, r = res.boosters.diameter_m, b.recovery
    out = {"D": D, "legs": None, "fins": None}
    if r["legs_fraction"] > 0:
        out["legs"] = {"z0": case.z0, "z1": case.z0 + min(LEG_LENGTH_OVER_D * D, 0.6 * (case.z1 - case.z0)), "width": 0.30 * D,
                       "depth": 0.09 * D}
    if int(r["grid_fins"] or 0):
        side, zt = FIN_LENGTH_OVER_D * D, (nose.z0 if nose is not None else case.z1)
        out["fins"] = {"n": int(r["grid_fins"]), "z0": zt - 1.15 * side, "z1": zt - 0.15 * side, "width": FIN_WIDTH_OVER_D * D,
                       "depth": FIN_DEPTH_M}
    return out


def hardware_kg(stage_result, stage) -> float:
    m = sum(v for k, v in stage_result.components.items() if k in HARDWARE)
    return m * (1 + stage.inert_margin_fraction)


# --------------------------------------------------------------------------------------------- finding the propellant
_LAST: dict = {}                                                # design name and mode -> the last settled Ratio, for the preview


def _key(spec):
    st = recovered(spec)
    return spec.name, st.index, st.recovery["mode"], st.recovery["q_limit_Pa"]


def needs_flight(spec) -> bool:
    st = recovered(spec)
    return bool(st and st.recovery["propellant_method"] == "simulated" and not st.recovery.get("ratio"))


def with_ratio(spec, ratio):
    """A copy of the design whose recovered stage holds this ratio (None: forget it, so the next sizing flies)."""
    s = copy.copy(spec)
    s.stages = list(spec.stages)
    i = recovered(spec).index - 1
    s.stages[i] = copy.copy(spec.stages[i])
    s.stages[i].recovery = dict(spec.stages[i].recovery, ratio=ratio)
    return s


def held(spec):
    """The design with the last ratio found for it, or the first guess: for the live preview, which cannot wait. Landing
    strap-ons are held the same way."""
    if booster_needs_flight(spec):
        spec = with_booster_ratio(spec, _LAST_BOOSTER.get(_booster_key(spec)) or booster_shares(spec.boosters)[0])
    if not needs_flight(spec):
        return spec
    r = recovered(spec).recovery
    return with_ratio(spec, _LAST.get(_key(spec)) or first_guess(r))


def _ascent(res, memory=None):
    """(the flown ascent, the Flight): the first stage's flight, aimed nowhere. The ascent need not close: a vehicle short
    of its orbit still stages."""
    from . import aerodynamics, ascent, trajectory as tj
    o = tj.flight_options(res.spec)
    drag = aerodynamics.model_from_config(res.spec.mission.get("aerodynamics"))
    veh = tj.ascent_vehicle_from_result(res, drag, o["atmosphere"], last_ascent_stage=o["last_ascent_stage"])
    f = ascent.flight_for(res, veh, o["profile"], o["parking_altitude_m"] or ascent.PARKING_M, None, o["last_ascent_stage"],
                          rise_s=o["vertical_rise_s"])
    sol, tried = f.search(memory.solution if memory else None)
    if not sol.ok:
        sol = f.closest(tried) or sol
    out = ascent.fly(f, sol, veh.name, 0.5, aim=False)        # the first stage's flight: the orbit's aim does not matter
    if memory is not None and out.converged:
        memory.solution = sol
    return out, f


def separation(res, memory=None) -> tuple:
    """({h, v, gamma_rad, x, t} of the recovered stage when it is dropped, the Flight). The ascent need not close: a
    vehicle short of its orbit still stages."""
    k = recovered(res.spec).index
    out, f = _ascent(res, memory)
    e = next((e for e in reversed(out.events) if e["name"].startswith(f"stage {k} ") and e["name"].endswith(("burnout", "cutoff"))), None)
    if e is None or e["h_m"] < 5e3:
        raise RecoveryError("the ascent of this vehicle fails before its first stage burns out, so there is no landing to fly",
                            f"stages[{k - 1}].recovery.propellant_method",
                            [{"label": "Use 8.5 % of the ascent propellant instead", "path": f"stages[{k - 1}].recovery.propellant_method",
                              "value": "fraction", "note": "the figure Goldyn et al. (2025) advise for a downrange landing"}])
    return dict(h=e["h_m"], v=e["v_mps"], gamma_rad=math.radians(e["gamma_deg"]), x=e["x_m"], t=e["t_s"]), f, DESCENT_ATMOSPHERE


def descent_of(res, sep, flight, atmosphere, record=False, speed=0.0, guess=None) -> dict:
    """The descent of the recovered stage from `sep`, with `speed` added to what it was dropped at."""
    st = recovered(res.spec)
    r, sr, e = st.recovery, res.stages[st.index - 1], st.engine
    landed = sr.m_dry_kg + st.residual_fraction * sr.m_prop_mission_kg + sr.m_margin_prop_kg
    n = e.n_engines
    T = sr.thrust_vac_N / n
    ae = max(sr.thrust_vac_N - (sr.thrust_sl_N or sr.thrust_vac_N), 0.0) / P0_PA / n
    q = (sep["v"] + speed) / sep["v"]
    return descent.fly(dict(sep, v=sep["v"] * q, x=sep["x"] * q), landed, mode=r["mode"], q_limit_Pa=r["q_limit_Pa"], n_engines=n,
                       thrust_vac_each_N=T, isp_vac_s=e.isp_vac_s, exit_area_each_m2=ae, throttle_min=float(e.throttle_min or 1.0),
                       diameter_m=st.diameter_m, mu=flight.mu, radius=flight.R, omega=flight.om, atmosphere=atmosphere,
                       entry_engines=r["entry_engines"], landing_engines=r["landing_engines"], record=record, ratio_guess=guess)


def _table(res, sep, f, atm, dv, ratio, up, steps) -> Ratio:
    """The propellant ratio at the flown delta-v and around it."""
    points = [(dv, up * ratio)]
    for step in steps:
        try:                                                    # a faster stage arrives faster, nearly one for one
            points.append((dv + step, up * descent_of(res, sep, f, atm, speed=0.9 * step, guess=ratio)["ratio"]))
        except descent.DescentError:
            continue
    if len(points) == 1:                                        # nothing slower or faster lands: keep the usual slope
        g = first_guess(recovered(res.spec).recovery)
        points.append((dv + steps[0], points[0][1] * g(dv + steps[0]) / g(dv)))
    return Ratio(points)


def optimise(spec, verify: bool = True, **kw):
    """The best split of a vehicle whose stage comes back. The search holds the propellant ratio as a function of the
    stage's delta-v; the optimum is then flown, the ratio found again around it, and the search repeated until it stays."""
    from . import optimization as op
    from .validation import InputError
    from .convergence import SizingError
    r = recovered(spec).recovery
    i = recovered(spec).index - 1
    ratio, at, s, note = None, None, spec, None
    try:
        res = size(spec, False)
        ratio = wide(res) if res.converged else None
    except (SizingError, InputError) as ex:
        # its own split cannot land: the search may find one that can, starting from the landing propellant flown at
        # the split its refusal offers. The first guess alone (fitted without strap-ons) was 2.7 times what the core of
        # examples/example_boosters.yaml burns landing back at the site, and every split the search tried was refused
        # though a typed 28 % landed (review/REVIEW_12.md B3, measured 2026-12-25)
        ratio = _seed_from_offer(spec, ex)
    ratio = ratio or first_guess(r)
    for _ in range(3):
        s, note = op.apply_optimum(with_ratio(spec, ratio), verify, **kw)
        if not (note or {}).get("applied"):
            return spec, note
        now = s.dv_fractions[i]
        if at is not None and abs(now - at) < 0.005:
            break
        at = now
        try:
            res = size(with_ratio(s, None), False)
            if not res.converged:
                break
            ratio = wide(res)
        except (SizingError, InputError) as ex:
            # too fast to land from there: put that point on the curve as steep as it is, and search again
            ratio = Ratio([(x, y * 1.3) for x, y in ratio.points])
            at, note = None, dict(note, applied=False, why=f"the best split found cannot land its stage: {ex}")
    if not note.get("applied"):
        return spec, note
    return with_ratio(s, None), note


def _seed_from_offer(spec, ex):
    """The ratio from a landing flown at the split a refusal offers ("Give stage N X % of the delta-v"), or None."""
    from .convergence import SizingError
    from .validation import InputError
    for o in getattr(ex, "options", None) or []:
        fr = (o.get("set") or {}).get("vehicle.dv_fractions") if isinstance(o, dict) else None
        if not fr:
            continue
        own = list(spec.dv_fractions or [])
        tries = [list(fr)]
        if len(own) == len(fr):
            # with strap-ons the offered share can be below what the boosters already give stage 1, and is refused
            # (Delta IV Heavy, Atlas V: review/REVIEW_14.md B4); then shares stepping up towards the design's own
            tries += [[a + k / SEED_STEPS * (b - a) for a, b in zip(fr, own)] for k in range(1, SEED_STEPS)]
        for f in tries:
            s = copy.copy(spec)
            s.dv_fractions = f
            try:
                res = size(s, False)
            except (SizingError, InputError):
                continue
            if res.converged:
                return wide(res)
    return None


#: the shares tried between the offered split and the design's own when the offered one does not land: ASSUMED, each is a
#: sizing with a flown landing (about 30 s)
SEED_STEPS = 4


def wide(res) -> Ratio:
    """The ratio over the whole range of delta-v the optimiser may try, from a vehicle that has landed."""
    q = res.recovery
    st = recovered(res.spec)
    sep, f, atm = separation(res)
    up = 1 + st.recovery["reserve_fraction"]
    return _table(res, sep, f, atm, res.stages[st.index - 1].dv_mps, q["flight"]["ratio"], up, WIDE_STEPS_MPS)


def boosted_dv(stage_result) -> float:
    """The delta-v a stage gets while its strap-ons burn beside it (its parallel phases), 0 without strap-ons. No
    split of the delta-v takes it away: the core burns alongside them whatever its share."""
    return float(sum(p.dv_mps for p in (getattr(stage_result, "phases", None) or [])
                     if str(getattr(p, "name", "")).startswith("Parallel burn")))


def size(spec, keep_history: bool = True):
    """Size a vehicle whose first stage comes back, with the propellant its own landing burns."""
    from .convergence import SizingError, size_vehicle
    from .simulated_loss import Memory
    st = recovered(spec)
    ctx, r = f"stages[{st.index - 1}]", st.recovery
    up = 1 + r["reserve_fraction"]
    # always from the same start, not from the last landing: the same design must size to the same number every time
    memory, ratio, rounds = Memory(), first_guess(r), 0
    # the method and the fraction together: with the method already "fraction" and the fraction at 0, the method alone
    # changed nothing and was refused again (review/REVIEW_22.md 4)
    to_fraction = {"label": "Use 8.5 % of the ascent propellant instead",
                   "set": {f"{ctx}.recovery.propellant_method": "fraction",
                           f"{ctx}.recovery.propellant_fraction": DEFAULTS["propellant_fraction"]}}
    ship = {"label": "Land on a ship instead", "path": f"{ctx}.recovery.mode", "value": "ship"}
    simulated = spec.mission.get("loss_model") == "simulated"

    def splits(total, floor=0.0):
        """The ways to drop the stage slower: let the search find the split, or type the share that usually works.
        `floor`: the delta-v the stage gets while its strap-ons burn, which no split takes away."""
        out = []
        # a frozen stage takes no share of the delta-v: the split fixes were offered on the q-limit refusal of a frozen
        # core, and each was refused after 154 s (review/REVIEW_27.md F1)
        if len(spec.stages) < 2 or st.frozen or all(s.frozen for s in spec.stages):
            return out
        if floor >= 0.95 * SLOW_ENOUGH_MPS[r["mode"]]:
            # the strap-ons alone bring the core near or past the speed a landing stage is dropped at: on a two-stage
            # vehicle with four liquid strap-ons, 2,593-2,983 m/s against 2,600 m/s, and both split fixes were refused,
            # the share as "the boosters give this stage more than its delta-v share" (review/REVIEW_36.md R2,
            # measured 2026-12-29). The message says so instead
            return out
        if not (spec.optimise_dv and simulated):
            out.append({"label": "Let MERLIN find a split that lands", "set": {"vehicle.optimise_dv_split": True, "mission.losses.model": "simulated"},
                        "note": "every split the search tries is flown; it takes a minute or two"})
        if spec.dv_fractions and total > 0:
            # never below what the strap-ons give it: 5 % above, since that delta-v moves with the vehicle - ASSUMED
            i, share = st.index - 1, round(max(SLOW_ENOUGH_MPS[r["mode"]], 1.05 * floor) / total, 3)
            if share < 0.95 * spec.dv_fractions[i]:
                rest = (1 - share) / (1 - spec.dv_fractions[i])
                fr = [share if k == i else round(f * rest, 3) for k, f in enumerate(spec.dv_fractions)]
                out.append({"label": f"Give stage {st.index} {100 * share:.0f} % of the delta-v", "set": {"vehicle.dv_fractions": fr, "vehicle.optimise_dv_split": False, "mission.losses.model": "simulated"},
                            "note": "dropped slower" + (" and closer, as Falcon 9's is when it flies back" if r["mode"] == "rtls" else "") + "; losses from the flight"})
        return out
    expendable = {"label": "Make the stage expendable", "path": f"{ctx}.recovery.mode", "value": "expendable"}
    while True:
        rounds += 1
        try:
            res = size_vehicle(with_ratio(spec, ratio), keep_history)
        except SizingError as ex:
            # an unburned fraction that leaves no usable propellant, or an ascent time that diverges, carried no fix with
            # a value on five strap-on vehicles landing (review/REVIEW_14.md B5): the stage is set to land, so landing
            # elsewhere or not at all are the ways out
            if any(isinstance(o, dict) and ("value" in o or o.get("set")) for o in (getattr(ex, "options", None) or [])):
                raise
            raise SizingError(f"{str(ex).rstrip('. ')}. Stage {st.index} is set to land ({r['mode']}): the propellant it keeps for that is "
                              "part of why", field=f"{ctx}.recovery.mode",
                              options=list(getattr(ex, "options", None) or []) + ([ship] if r["mode"] == "rtls" else [])
                              + ([to_fraction] if r.get("propellant_method") == "simulated" else []) + [expendable]) from ex
        if not res.converged and st.frozen:
            # "grows without end" was said of a frozen stage, with split fixes that cannot apply (review/REVIEW_26.md C6)
            raise SizingError(f"stage {st.index} is frozen, so its propellant load is fixed, and the sizing does not settle "
                              f"with it keeping enough of that load to land ({r['mode']})", field=f"{ctx}.recovery.mode",
                              options=([ship] if r["mode"] == "rtls" else [])
                              + ([to_fraction] if r.get("propellant_method") == "simulated" else []) + [expendable])
        if not res.converged:
            floor = boosted_dv(res.stages[st.index - 1])
            slow = SLOW_ENOUGH_MPS[r["mode"]]
            why = (f". Its strap-ons alone bring it to about {floor:,.0f} m/s while they burn, against the about {slow:,.0f} m/s "
                   f"a stage that {'flies back' if r['mode'] == 'rtls' else 'lands on a ship'} is dropped at, so no split of "
                   "the delta-v lands it" if floor >= 0.95 * slow else "")
            raise SizingError(f"no vehicle closes with stage {st.index} landing from this split: it is dropped so fast that the "
                              "propellant it must keep to land makes it grow without end" + why, field=f"{ctx}.recovery.mode",
                              options=splits(sum(s.dv_mps for s in res.stages), floor) + ([ship] if r["mode"] == "rtls" else []) + [expendable])
        dv = res.stages[st.index - 1].dv_mps
        try:
            sep, f, atm = separation(res, memory)
            now = descent_of(res, sep, f, atm, guess=ratio(dv) / up)
        except (RecoveryError, descent.DescentError) as ex:
            raise SizingError(f"stage {st.index} cannot be recovered as asked: {ex}", field=ex.field or f"{ctx}.recovery.mode",
                              options=splits(sum(s.dv_mps for s in res.stages)) + list(ex.options) + ([] if any(o.get("value") == "fraction" for o in ex.options) else
                                                          [to_fraction] if r["mode"] == "ship" else []) + [expendable]) from ex
        new = now["ratio"] * up
        if abs(new - ratio(dv)) < TOL * (1 + new):
            break
        if rounds >= MAX_ROUNDS:
            # it read as if enough were kept and still refused (review/REVIEW_27.md F7): it is the round limit
            raise SizingError(f"the recovery of stage {st.index} does not settle: after {rounds} rounds the descent propellant "
                              f"still swings, the last sized with {ratio(dv):.2f} t per tonne landed and flown needing {new:.2f}. "
                              + ("The stage is frozen, so its load and thrust stay as typed: keep a share of its propellant "
                                 "for the landing instead, or let it be expended" if st.frozen else
                                 "Usually the stage is too close to what it can carry: give it a smaller share of the "
                                 "delta-v, or more thrust"), field=f"{ctx}.recovery.mode",
                              options=[to_fraction, expendable])
        ratio = _table(res, sep, f, atm, dv, now["ratio"], up, DV_STEPS_MPS)
    _LAST[_key(spec)] = ratio
    res.recovery = dict(summary(res, descent_of(res, sep, f, atm, record=True, guess=now["ratio"])), separation=sep, rounds=rounds)
    _frozen_payload_landed(spec, res, lambda s: size(s, False))
    _LAST[_key(spec)] = ratio
    return res


def summary(res, flown: dict | None = None) -> dict:
    """What the Summary and the Recovery tab show. Without a simulated descent, only the masses and the payload cost."""
    st = recovered(res.spec)
    sr = res.stages[st.index - 1]
    r = st.recovery
    out = {"stage": st.index, "mode": r["mode"], "method": r["propellant_method"], "descent_propellant_kg": sr.m_recovery_prop_kg,
           "share_of_ascent": sr.m_recovery_prop_kg / sr.m_prop_mission_kg, "reserve_fraction": r["reserve_fraction"],
           "hardware_kg": hardware_kg(sr, st), "hardware": {k: v for k, v in sr.components.items() if k in HARDWARE},
           "landed_kg": sr.m_dry_kg + st.residual_fraction * sr.m_prop_mission_kg + sr.m_margin_prop_kg,
           "flight": flown}
    out.update(payload_cost(res))
    return out


def payload_cost(res) -> dict:
    """The payload the same vehicle would carry if the stage were thrown away: its descent propellant burned on the way up,
    its legs and fins left off."""
    from . import performance as pf
    st = recovered(res.spec)
    i, sr = st.index - 1, res.stages[st.index - 1]
    try:
        fv = pf.freeze(res)
        back = pf.payload_capability_kg(res.spec, fv)
        fv.m_dry_kg[i] -= hardware_kg(sr, st)
        fv.m_unusable_kg[i] -= sr.m_recovery_prop_kg
        if sr.mdot_kgs > 0:
            fv.ascent_time_s += sr.m_recovery_prop_kg / sr.mdot_kgs
        away = pf.payload_capability_kg(res.spec, fv)
    except Exception:                                           # noqa: BLE001 - a comparison must not stop the sizing
        return {"payload_recovered_kg": None, "payload_expendable_kg": None, "payload_lost_fraction": None}
    return {"payload_recovered_kg": back, "payload_expendable_kg": away, "payload_lost_fraction": 1 - back / away if away > 0 else None}


# --------------------------------------------------------------------------------------------- strap-on boosters that land
# (M128, SUPPLEMENTARY.) The same three things as a stage that lands, carried by each booster: descent propellant kept in
# its tanks and dropped with it, legs and grid fins, and the reserve. The booster's propellant load is an input, its tanks,
# so what it keeps for landing comes out of it: it burns less, for a shorter time at the same thrust, and is dropped slower,
# as Falcon Heavy's side boosters are. A booster is flown down from where the
# ascent drops it, by the same descent model as a stage. Every booster of a group is the same, so one is flown per group,
# and all carry what the hardest of them needs.

#: descent propellant over landed mass before anything has flown: the slowest point of FIRST_GUESS, since a booster is
#: dropped slower than a core stage would be. Only where the search starts
BOOSTER_FIRST_GUESS = {"ship": FIRST_GUESS["ship"][0][1], "rtls": FIRST_GUESS["rtls"][0][1]}
#: a booster has no throttle input: its descent burns at full thrust, as a stage with no minimum throttle given does
BOOSTER_THROTTLE_MIN = 1.0


def booster_recovery(spec):
    """The boosters' recovery block, or None (no boosters, or thrown away)."""
    b = getattr(spec, "boosters", None)
    return getattr(b, "recovery", None) if b is not None else None


def booster_shares(b) -> tuple:
    """(a, b, c): each booster keeps a x its landed mass + b x its ascent propellant + c [kg] for its descent."""
    r = getattr(b, "recovery", None) if b is not None else None
    if not r:
        return 0.0, 0.0, 0.0
    if r["propellant_method"] == "fraction":
        return 0.0, float(r["propellant_fraction"]), 0.0
    if r["propellant_method"] == "user":
        return 0.0, 0.0, float(r["propellant_kg"])
    k = r.get("ratio")
    return (float(k) if k is not None else BOOSTER_FIRST_GUESS[r["mode"]] * (1 + r["reserve_fraction"])), 0.0, 0.0


def booster_needs_flight(spec) -> bool:
    r = booster_recovery(spec)
    return bool(r and r["propellant_method"] == "simulated" and r.get("ratio") is None)


def with_booster_ratio(spec, ratio):
    """A copy of the design whose boosters keep this descent propellant per kg landed (None: fly to find it)."""
    s = copy.copy(spec)
    s.boosters = copy.copy(spec.boosters)
    s.boosters.recovery = dict(spec.boosters.recovery, ratio=ratio)
    return s


_LAST_BOOSTER: dict = {}                                       # design name and mode -> the last settled ratio, for the preview


def _booster_key(spec):
    r = booster_recovery(spec)
    return spec.name, r["mode"], r["q_limit_Pa"]


def booster_separations(res, memory=None) -> tuple:
    """([{h, v, gamma_rad, x, t} of each booster group when it is dropped], the Flight, the descent atmosphere)."""
    b = res.spec.boosters
    out, f = _ascent(res, memory)
    evs = [e for e in out.events if "Jettison" in e["name"] and b.name in e["name"]]
    if not evs or min(e["h_m"] for e in evs) < 1e3:
        raise RecoveryError("the ascent of this vehicle fails before its boosters burn out, so there is no landing to fly",
                            "boosters.recovery.propellant_method",
                            [{"label": "Keep a share of the boosters' propellant instead", "set": {
                                "boosters.recovery.propellant_method": "fraction",
                                "boosters.recovery.propellant_fraction": DEFAULTS["propellant_fraction"]},
                              "note": "8.5 %, what Goldyn et al. (2025) advise for a landing downrange; flying back needs more"}])
    return [dict(h=e["h_m"], v=e["v_mps"], gamma_rad=math.radians(e["gamma_deg"]), x=e["x_m"], t=e["t_s"]) for e in evs], f, DESCENT_ATMOSPHERE


def booster_landed_kg(res) -> float:
    br = res.boosters
    return br.m_inert_each_kg - br.m_recovery_prop_each_kg


def booster_descent(res, sep, flight, atmosphere, record=False, guess=None) -> dict:
    """One booster's descent from `sep`."""
    b, br = res.spec.boosters, res.boosters
    r = b.recovery
    n = max(1, int(b.n_engines or 1))
    T = br.thrust_vac_each_N / n
    ae = max(br.thrust_vac_each_N - (br.thrust_sl_each_N or br.thrust_vac_each_N), 0.0) / P0_PA / n
    try:
        return descent.fly(sep, booster_landed_kg(res), mode=r["mode"], q_limit_Pa=r["q_limit_Pa"], n_engines=n,
                           thrust_vac_each_N=T, isp_vac_s=b.isp_vac_s, exit_area_each_m2=ae, throttle_min=BOOSTER_THROTTLE_MIN,
                           diameter_m=b.diameter_m, mu=flight.mu, radius=flight.R, omega=flight.om, atmosphere=atmosphere,
                           entry_engines=r["entry_engines"], landing_engines=r["landing_engines"], record=record,
                           ratio_guess=guess)
    except descent.DescentError as ex:
        # the descent model names the stage's inputs; these are the boosters'
        ex.field = (ex.field or "").replace("stages[0].recovery", "boosters.recovery") or "boosters.recovery.mode"
        ex.options = [dict(o, path=o["path"].replace("stages[0].recovery", "boosters.recovery")) if o.get("path") else o
                      for o in ex.options]
        if "cannot hold the stage up" in str(ex) and n == 1:
            ex.options.append({"label": "Give each booster more engines", "path": "boosters.n_engines",
                               "note": "the booster's thrust is shared between them, so fewer can be lit to land"})
        raise


def size_boosters(spec, keep_history: bool = True):
    """Size a vehicle whose strap-on boosters come back, with the propellant their own landing burns."""
    from .convergence import SizingError, size_vehicle
    from .simulated_loss import Memory
    r = booster_recovery(spec)
    up = 1 + r["reserve_fraction"]
    memory, k, rounds = Memory(), booster_shares(spec.boosters)[0], 0
    to_fraction = {"label": "Keep a share of the boosters' propellant instead", "set": {
        "boosters.recovery.propellant_method": "fraction", "boosters.recovery.propellant_fraction": DEFAULTS["propellant_fraction"]},
        "note": "8.5 % of the ascent propellant, what Goldyn et al. (2025) advise for a landing downrange"}
    ship = {"label": "Land the boosters on a ship instead", "path": "boosters.recovery.mode", "value": "ship"}
    expendable = {"label": "Throw the boosters away", "path": "boosters.recovery.mode", "value": "expendable"}
    while True:
        rounds += 1
        try:
            res = size_vehicle(with_booster_ratio(spec, k), keep_history)
        except SizingError as ex:
            if any(isinstance(o, dict) and ("value" in o or o.get("set")) for o in (getattr(ex, "options", None) or [])):
                raise
            raise SizingError(f"{str(ex).rstrip('. ')}. The boosters are set to land ({r['mode']}): the propellant they keep "
                              "for that is part of why", field="boosters.recovery.mode",
                              options=_once(list(getattr(ex, "options", None) or []) + ([ship] if r["mode"] == "rtls" else [])
                                            + [to_fraction, expendable])) from ex
        if not res.converged:
            return res                                          # the sizing says why; nothing to land
        try:
            seps, f, atm = booster_separations(res, memory)
            flights = [booster_descent(res, s, f, atm, guess=k / up) for s in seps]
        except (RecoveryError, descent.DescentError) as ex:
            raise SizingError(f"the boosters cannot be recovered as asked: {ex}", field=getattr(ex, "field", None) or "boosters.recovery.mode",
                              options=_once(list(getattr(ex, "options", None) or []) + ([ship] if r["mode"] == "rtls" else [])
                                            + [to_fraction, expendable])) from ex
        worst = max(range(len(flights)), key=lambda i: flights[i]["ratio"])
        new = flights[worst]["ratio"] * up
        if abs(new - k) < TOL * (1 + new):
            break
        if rounds >= MAX_ROUNDS:
            raise SizingError(f"the boosters' landing does not settle: after {rounds} rounds the descent propellant still "
                              f"swings, the last sized with {k:.2f} kg per kg landed and flown needing {new:.2f}",
                              field="boosters.recovery.mode",
                              options=([ship] if r["mode"] == "rtls" else []) + [to_fraction, expendable])
        k = new
    _LAST_BOOSTER[_booster_key(spec)] = k
    flown = booster_descent(res, seps[worst], f, atm, record=True, guess=flights[worst]["ratio"])
    res.booster_recovery = dict(booster_summary(res, flown), separation=seps[worst], rounds=rounds)
    _frozen_payload_landed(spec, res, lambda s: size_boosters(s, False))
    _LAST_BOOSTER[_booster_key(spec)] = k
    return res


def _once(opts):
    """The options with repeats dropped: the same change offered twice, with different notes (review/REVIEW_29.md N5)."""
    out, seen = [], set()
    for o in opts:
        key = repr(sorted((o.get("set") or {o.get("path"): o.get("value")}).items())) if isinstance(o, dict) else repr(o)
        if key not in seen:
            seen.add(key)
            out.append(o)
    return out


def _frozen_payload_landed(spec, res, sizer):
    """With every stage frozen, the payload the verdict offers was found with the landing propellant of the payload asked
    for; another payload separates the boosters (or the stage) elsewhere and needs another landing, and the figure fell
    38-151 m/s short (review/REVIEW_26.md C3). Flown again here with its own landing. Only when the verdict is a refusal:
    a vehicle that reaches its orbit is not flown again to refine the payload it could carry."""
    from .convergence import _IN_VERDICT
    from . import simulated_loss as sl
    if _IN_VERDICT or sl._IN_FROZEN_PAYLOAD or not all(st.frozen for st in spec.stages):
        return
    if not any(getattr(i, "code", "") == "ALLFROZEN" and i.level == "ERROR" for i in res.issues):
        return
    sl._frozen_payload(spec, res, None, False, None, sizer=sizer)


def booster_summary(res, flown: dict | None = None) -> dict:
    """What the Recovery tab shows of the boosters: per booster, and for all of them."""
    b, br = res.spec.boosters, res.boosters
    r = b.recovery
    hw = {k: v for k, v in br.components.items() if k in HARDWARE}
    return {"name": b.name, "n": b.n_total, "mode": r["mode"], "method": r["propellant_method"],
            "descent_propellant_each_kg": br.m_recovery_prop_each_kg,
            "share_of_ascent": br.m_recovery_prop_each_kg / br.m_prop_each_kg if br.m_prop_each_kg else None,
            "reserve_fraction": r["reserve_fraction"], "hardware_each_kg": br.recovery_hardware_each_kg, "hardware": hw,
            "landed_each_kg": booster_landed_kg(res), "flight": flown}
