"""Stage 1 flies a multiple of stage 2's engines (`stages[0].engine.use_upper_stage_engine`). SUPPLEMENTARY.

The book sizes each stage's thrust on its own, from a thrust-to-weight. Real launchers often share one engine between
the stages instead - nine Merlins below one Merlin Vacuum, nine Rutherfords below one vacuum Rutherford - because one
engine in production is cheaper than two. What is shared is the engine's CORE: the propellants, the mixture ratio, the
chamber and the turbomachinery, so the mass flow per engine. The nozzle is not shared: the upper stage's is expanded
for vacuum and would separate at sea level, so the first stage keeps its own (its expansion ratio, its Isp).

So with the box ticked:

* stage 1 burns stage 2's propellants at stage 2's mixture ratio (different propellants are refused, because the tanks,
  their insulation and their load temperature belong to the propellant and are not this option's to change);
* each stage 1 engine has stage 2's mass flow per engine, and so a vacuum thrust of that mass flow at stage 1's own
  vacuum Isp; its mass follows from that thrust through the engine relations, as any engine's does;
* stage 1 has k x n2 engines, n2 being stage 2's count and k the whole number whose lift-off thrust-to-weight comes
  closest to stage 1's own thrust_to_weight_ignition (the target), never below the minimum lift-off T/W while some k
  reaches it. A stage 1 with a fixed thrust instead takes the T/W that thrust gives as the target.

When stage 2's thrust follows from a thrust-to-weight, its mass flow per engine is what one sizing at the targets gives,
and it is then held there, so that both stages carry exactly the same core; stage 2's T/W can move a little with it.
Each candidate count is a full sizing, so this costs three to five sizings instead of one.
"""
from __future__ import annotations
import copy
import math

from .validation import InputError

G0 = 9.80665


class EngineMatchError(InputError):
    """The option cannot apply to this design. `field` and `options` as for the other refusals."""

    def __init__(self, message, field=None, options=None):
        super().__init__(message)
        self.field = field
        self.options = list(options or ())


def wanted(spec) -> bool:
    return (len(spec.stages) >= 1 and not spec.stages[0].is_solid
            and bool(getattr(spec.stages[0].prop_system, "use_upper_engine", False)))


def _check(spec):
    if len(spec.stages) < 2:
        raise EngineMatchError("stage 1 cannot use a multiple of the second stage's engines: this vehicle has one stage",
                               field="stages[0].engine.use_upper_stage_engine",
                               options=[{"label": "Turn the option off", "path": "stages[0].engine.use_upper_stage_engine",
                                         "value": False}])
    s1, s2 = spec.stages[0], spec.stages[1]
    if s2.is_solid:
        raise EngineMatchError("stage 1 cannot use a multiple of the second stage's engines: stage 2 is a solid motor",
                               field="stages[0].engine.use_upper_stage_engine",
                               options=[{"label": "Turn the option off", "path": "stages[0].engine.use_upper_stage_engine",
                                         "value": False}])
    if (s1.fuel, s1.oxidizer) != (s2.fuel, s2.oxidizer):
        raise EngineMatchError(
            f"stage 1 is set to use a multiple of the second stage's engines, but it burns {s1.oxidizer}/{s1.fuel} and "
            f"stage 2 burns {s2.oxidizer}/{s2.fuel}. One engine core burns one pair of propellants, and the tanks, their "
            "insulation and their load temperature follow the propellant, so this is not changed for you",
            field="stages[0].fuel",
            options=[{"label": "Turn the option off", "path": "stages[0].engine.use_upper_stage_engine", "value": False,
                      "note": "stage 1 then sizes its own engines from its thrust-to-weight"},
                     {"label": f"Give stage 1 the propellants of stage 2 ({s2.oxidizer}/{s2.fuel})", "field": "stages[0].fuel",
                      "note": "and check its tank settings (insulation, load temperature) for the new propellant"}])


def size(spec, keep_history: bool = True):
    """Size `spec` with stage 1 on a multiple of stage 2's engines. The result's `engine_match` says what was chosen."""
    from .convergence import size_vehicle, thrust_mode, SizingError
    _check(spec)
    base = copy.deepcopy(spec)
    b1, b2 = base.stages[0], base.stages[1]
    e1, e2 = b1.prop_system, b2.prop_system
    e1.use_upper_engine = False                          # the copies size normally; this function picks the count
    n2 = max(1, int(e2.n_engines))
    notes = []
    if abs(b1.of_ratio - b2.of_ratio) > 1e-9:
        notes.append(f"stage 1's mixture ratio set to stage 2's, {b2.of_ratio:g} (was {b1.of_ratio:g})")
        b1.of_ratio = b2.of_ratio
    for attr in ("chamber_pressure_Pa", "cycle", "cstar_mps"):
        if getattr(e2, attr, None) is not None:
            setattr(e1, attr, getattr(e2, attr))

    # the target, and a sizing at it: how much stage 1 needs, and (for a T/W-sized stage 2) stage 2's mass flow
    # (a fixed-thrust stage 1 is sized as it is: that sizing already says how much it needs, and turning it into a T/W
    # first can refuse - Ariane 64's core, whose booster burn then does not close)
    r0 = size_vehicle(base, keep_history=False)
    if thrust_mode(b1) == "tw":
        target, target_from = float(e1.tw_ignition), "its thrust-to-weight"
    else:
        target, target_from = float(r0.stages[0].tw_ignition), "the thrust-to-weight its fixed thrust gave"
    if thrust_mode(b2) == "fixed":
        mdot_e = e2.thrust_vac_per_engine_N / (G0 * e2.isp_vac_s)
    else:
        mdot_e = r0.stages[1].mdot_kgs / n2
        e2.thrust_vac_per_engine_N, e2.tw_ignition = mdot_e * G0 * e2.isp_vac_s, None
        notes.append(f"stage 2's thrust is held at the {mdot_e * G0 * e2.isp_vac_s / 1e3:,.1f} kN per engine its "
                     f"thrust-to-weight gave, so both stages carry the same core")
    f1_vac = mdot_e * G0 * e1.isp_vac_s
    # The nozzle. Stage 1 has stage 2's core, so stage 2's THROAT: the exit area is the expansion ratio times the throat
    # area, so stage 1's exit diameter is stage 2's times sqrt(eps1 / eps2), and its length is scaled the same way
    # (geometric similarity). Taken from stage 2's engine rather than stage 1's own typed one, so that writing the result
    # back into the inputs and sizing again gives the same numbers. Keeping the typed nozzle instead put the default
    # design's 1.20 m exit, drawn for 968 kN engines, on 439 kN ones, and 13 of them could not fit the 4 m stage.
    env2 = getattr(r0.stages[1], "envelope", None)
    if (getattr(e1, "geometry_method", "user") == "user" and env2 is not None and env2.exit_diameter_m
            and e1.expansion_ratio and e2.expansion_ratio):
        k_geo = math.sqrt(e1.expansion_ratio / e2.expansion_ratio)
        d_new, l_new = env2.exit_diameter_m * k_geo, env2.length_m * k_geo
        if abs(d_new - e1.exit_diameter_m) > 1e-3 * e1.exit_diameter_m:
            notes.append(f"stage 1's nozzle takes stage 2's throat at its own expansion ratio: {d_new:.2f} m across the "
                         f"exit (stage 2's {env2.exit_diameter_m:.2f} m x sqrt({e1.expansion_ratio:g} / {e2.expansion_ratio:g})) "
                         f"and {l_new:.2f} m long, instead of the {e1.exit_diameter_m:.2f} m typed for its own engines")
        e1.exit_diameter_m, e1.length_m = d_new, l_new
    k_cont = r0.stages[0].mdot_kgs / (mdot_e * n2)
    floor_tw = float((spec.constraints or {}).get("min_tw_liftoff", 0.0) or 0.0)

    tried, errors = {}, []
    sim = (base.mission.get("loss_model") == "simulated" and base.mission.get("simulated_loss_mps") is None)
    seed_loss = ((r0.budget.info or {}).get("simulated_loss") or {}).get("loss_mps") if sim else None

    def at(k):
        if k < 1 or k in tried:
            return tried.get(k)
        s = copy.deepcopy(base)
        p = s.stages[0].prop_system
        p.n_engines, p.thrust_vac_per_engine_N, p.tw_ignition = k * n2, f1_vac, None
        try:
            if seed_loss is not None:
                # simulated losses: start from the loss the sizing at the target settled on, which is close; from the
                # book's first guess a fixed-thrust stage 1 ran out of flights before its loss settled
                from . import simulated_loss
                mem = simulated_loss.Memory()
                mem.loss = seed_loss
                r = simulated_loss.size(s, keep_history, memory=mem)
            else:
                r = size_vehicle(s, keep_history=keep_history)
            tried[k] = r if r.converged else None
            if not r.converged:
                errors.append(f"{k * n2} engines: {r.status}")
        except (SizingError, ValueError) as ex:
            tried[k] = None
            errors.append(f"{k * n2} engines: {ex}")
        return tried[k]

    lo = max(1, math.floor(k_cont))
    for k in (lo, lo + 1):
        at(k)
    # the mass of the engines moves the T/W a little, so look one further out on whichever side is short of the target
    good = {k: r for k, r in tried.items() if r is not None}
    if good and all(r.stages[0].tw_ignition < target for r in good.values()):
        at(max(good) + 1)
    elif good and all(r.stages[0].tw_ignition > target for r in good.values()):
        at(min(good) - 1)
    good = {k: r for k, r in tried.items() if r is not None}
    if not good:
        raise SizingError("stage 1 on a multiple of the second stage's engines does not size at any count near the "
                          f"{target:.2f} thrust-to-weight it aims for: " + "; ".join(errors[:3]),
                          field="stages[0].engine.use_upper_stage_engine",
                          options=[{"label": "Turn the option off", "path": "stages[0].engine.use_upper_stage_engine",
                                    "value": False}])
    # a count whose engines do not fit the stage (ENGFIT: no single ring at this exit diameter) is passed over while
    # another count fits; then the minimum lift-off T/W, the same way
    fits = {k: r for k, r in good.items() if not any(i.code == "ENGFIT" and i.level == "ERROR" for i in r.issues)} or good
    legal = {k: r for k, r in fits.items() if r.stages[0].tw_ignition >= floor_tw} or fits
    # closest to the target; where several counts come within 0.01 of that, the lightest vehicle, because then the count
    # is not buying T/W (with strap-ons burning alongside, Ariane 64's core gave 1.395, 1.396, 1.396 at 8, 9, 10
    # engines while each engine added 8 t: more core thrust burns more core propellant before the boosters separate)
    tws = {kk: r.stages[0].tw_ignition for kk, r in legal.items()}
    closest = min(legal, key=lambda kk: (abs(tws[kk] - target), kk))
    near = [kk for kk in legal if abs(tws[kk] - tws[closest]) <= 0.01]
    k = min(near, key=lambda kk: (legal[kk].glom_kg, kk))
    flat = len(near) > 1
    res = legal[k]
    tw = res.stages[0].tw_ignition
    below = tw < floor_tw
    # an engine-fit refusal on stage 1 is about a count the user did not type: say where it came from
    for i in res.issues:
        if i.code == "ENGFIT" and i.message.startswith("stage 1:"):
            i.message += (f" - {k * n2} is the count 'use a multiple of the 2nd stage's engines' chose for a lift-off T/W "
                          f"of {target:.2f}, each with stage 2's throat at stage 1's expansion ratio. A wider stage 1, a lower "
                          "lift-off T/W or a bigger stage 2 engine (more of the delta-v on stage 2) gives fewer or "
                          "narrower engines; or turn the option off")
    p1 = res.spec.stages[0]
    e1r = p1.prop_system
    # the stage-1 inputs this choice sets, by their input paths, for the GUI to write into the panel (like Lock all
    # diameters does) - rounded, so that writing them back and sizing again gives the same numbers
    stage1 = {"stages[0].engine.n_engines": int(e1r.n_engines), "stages[0].mixture_ratio_OF": round(float(p1.of_ratio), 4),
              "stages[0].engine.exit_diameter_m": round(float(e1r.exit_diameter_m), 3) if e1r.exit_diameter_m else None,
              "stages[0].engine.length_m": round(float(e1r.length_m), 3) if e1r.length_m else None,
              "stages[0].engine.chamber_pressure_Pa": round(float(e1r.chamber_pressure_Pa)) if e1r.chamber_pressure_Pa else None,
              "stages[0].engine.cstar_mps": round(float(e1r.cstar_mps), 1) if getattr(e1r, "cstar_mps", None) else None}
    res.engine_match = dict(
        stage1={k_: v for k_, v in stage1.items() if v is not None},
        k=k, n_engines=k * n2, n_upper=n2, target_tw=target, target_from=target_from, tw=tw,
        thrust_vac_each_N=f1_vac, thrust_vac_each_upper_N=mdot_e * G0 * e2.isp_vac_s, mdot_each_kgs=mdot_e,
        upper_engine=e2.name, tried={str(kk * n2): (r.stages[0].tw_ignition if r is not None else None)
                                     for kk, r in sorted(tried.items())},
        notes=notes,
        why=(f"stage 1 flies {k * n2} engines" + (f", {k} x stage 2's {n2}," if n2 > 1 else "") + " on stage 2's engine core "
             f"({e2.name}: {mdot_e:,.1f} kg/s each) with its own nozzle: {f1_vac / 1e3:,.1f} kN each in vacuum "
             f"against {mdot_e * G0 * e2.isp_vac_s / 1e3:,.1f} kN for stage 2's. Lift-off T/W {tw:.2f} against the "
             f"{target:.2f} aimed for ({target_from}); "
             + ", ".join(f"{kk * n2} engines give {r.stages[0].tw_ignition:.2f}"
                         + (f", below the minimum lift-off T/W of {floor_tw:g}" if r.stages[0].tw_ignition < floor_tw else "")
                         if r is not None
                         else f"{kk * n2} engines do not size" for kk, r in sorted(tried.items()) if kk != k)
             + (". Those counts give nearly the same T/W here, so the lightest vehicle was taken" if flat else "")
             + (f". Below the minimum lift-off T/W of {floor_tw:g}: no count reaches it" if below else "")
             + ("; " + "; ".join(notes) if notes else "")))
    return res
