"""Coupled iterative sizing: performance <-> mass <-> tanks/casings <-> geometry.

Algorithm (stage index 1 = first stage; the sweep runs from the top stage down because each stage carries the
stages above it):
  0. validate inputs, size the strap-on boosters (their propellant load is an input), build the delta-v budget,
     allocate stage delta-v
  1. seed dry masses from an aggregate estimate
  2. repeat: for j = N..1
        carried mass U_j = payload + PAF + fairing (if not yet jettisoned) + sum_{k>j}(dry_k + loaded_k)
        mu_j = exp(dv_j / (g0 Isp_eff))
        propellant m_p from the rocket equation (closed form, staging.py) - or, when strap-on boosters burn in
        parallel with this stage, from the phase sequence of Sec. 5.11 solved for m_p (boosters.py)
        start-up propellant, thrust, mass flow, loaded propellant
        tank volumes / motor casing volume -> geometry -> stage layout -> component masses -> new dry mass
     update lengths (wiring depends on overall length), check relative change of GLOM, dry masses, propellant
  3. converged only if the change is below tol (never merely because max_iter was reached)
"""
from __future__ import annotations
import math
from . import delta_v as dvmod, staging, propulsion as prop, tank_sizing as ts, geometry as geo, mass_budget as mb
from . import solid_motor as sm, boosters as bst, deorbit, recovery
from .units import EARTH_MODELS, G0
from .atmosphere import P0_PA
from .models import StageResult, VehicleResult
from .validation import validate_spec, check_result, Issue


#: Where the fixed-point iteration STARTS. The sizing loop solves a vehicle whose stage masses depend on the
#: masses above them, so it needs a first guess; these three numbers are that guess and nothing more. A
#: converged answer must not depend on them - if it does, the loop has more than one fixed point and every
#: number downstream is a function of where the search happened to begin rather than of the design. That is a
#: property worth being able to state rather than assume, so the seed is named here and
#: `tests/test_convergence.py` sweeps it.
#:
#: SEED_S is a structural fraction typical of a real stage, used only to turn a delta-v into a first
#: propellant mass. SEED_DRY_FACTOR and SEED_LOADED_FACTOR deliberately start the dry mass LOW and the loaded
#: mass HIGH, so the first iteration approaches the solution from a known side instead of overshooting.
SEED_S = 0.10
SEED_DRY_FACTOR = 0.8
SEED_LOADED_FACTOR = 1.03
SEED_LOSS_MPS = 1400.0    # first-pass ascent loss when the losses are simulated (path only)


#: the share of its rocket-equation ceiling a stage is given by the delta-v ceiling refusal's split: ASSUMED, room for
#: a structure heavier than the 10 % seed
DV_CEILING_USE = 0.8


def _split_under_ceilings(spec, dvs, j, isp_of):
    """A delta-v split that brings stage j to DV_CEILING_USE of its ceiling and hands the rest to the other stages in
    their present proportions, or None where that would push another stage past its own, the split is not by fractions
    or a stage is frozen (its delta-v is not a share)."""
    if spec.dv_mode != "fractions" or any(s.frozen for s in spec.stages):
        return None
    total = sum(dvs)
    if total <= 0:
        return None
    cap = [DV_CEILING_USE * G0 * isp_of(s) * math.log(1.0 / SEED_S) for s in spec.stages]
    fr = [d / total for d in dvs]
    new_j = cap[j] / total
    rest = sum(f for i, f in enumerate(fr) if i != j)
    if rest <= 0 or new_j >= fr[j]:
        return None
    split = [new_j if i == j else f * (1.0 - new_j) / rest for i, f in enumerate(fr)]
    if any(split[i] * total > cap[i] for i in range(len(split)) if i != j):
        return None
    split = [round(x, 3) for x in split]
    k = max((i for i in range(len(split)) if i != j), key=lambda i: split[i])
    split[k] = round(1.0 - sum(x for i, x in enumerate(split) if i != k), 3)
    return split


class SizingError(RuntimeError):
    """Sizing could not close.

    When the cause was a single input, `field` names it and `options` carries the ways out, both copied
    from the underlying error so that wrapping does not throw away the one thing that makes the message
    actionable.
    """

    def __init__(self, message, field: str | None = None, options=None):
        super().__init__(message)
        self.field = field
        self.options = list(options or ())


ASCENT_RELAX = 0.5      # under-relaxation of the ascent estimate that feeds the loss regression (path only)


def thrust_mode(st) -> str:
    """'tw' (thrust from lift-off T/W), 'fixed' (given thrust) or 'burn_time' (solid motors: given burn time)."""
    p = st.prop_system
    if st.is_solid:
        return {"tw_ignition": "tw", "fixed_thrust": "fixed", "burn_time": "burn_time"}[p.thrust_mode]
    return "tw" if p.tw_ignition is not None else "fixed"


def throttled_burn(F_vac_N, mdot_kgs, m_start_kg, m_end_kg, limit_g, throttle_min):
    """(burn time [s], highest acceleration [g]) of one constant-Isp burn whose engines throttle down to hold the
    acceleration at `limit_g` once full thrust would exceed it, as far as `throttle_min` allows - the law the simulated
    ascent flies (ascent.Flight.throttle). Without a limit, or an engine that cannot throttle, it is the full-thrust burn.

    Full thrust to the mass m1 = F/(L g0) at which the limit is reached; then thrust proportional to mass, so
    dm/dt = -(L g0 / F) mdot m and m falls exponentially, for t2 = F/(L g0 mdot) ln(m1/m2); below m2 = f_min F/(L g0) the
    engines are at their minimum and the burn finishes at f_min mdot. The delta-v is unchanged (same Isp, same masses);
    only the time, and so the losses, grow."""
    t_full = (m_start_kg - m_end_kg) / mdot_kgs
    a_full = F_vac_N / (m_end_kg * G0)
    if not limit_g or throttle_min >= 1.0 or a_full <= limit_g or F_vac_N <= 0:
        return t_full, a_full
    m1 = F_vac_N / (limit_g * G0)
    if m1 >= m_start_kg:                     # over the limit from ignition: throttled from the start
        m1 = m_start_kg
    t1 = (m_start_kg - m1) / mdot_kgs
    m2 = max(throttle_min * F_vac_N / (limit_g * G0), m_end_kg)
    t2 = F_vac_N / (limit_g * G0 * mdot_kgs) * math.log(m1 / m2) if m1 > m2 else 0.0
    t3 = (m2 - m_end_kg) / (throttle_min * mdot_kgs) if m2 > m_end_kg else 0.0
    # held at the limit, unless the minimum throttle still pushes harder by burnout
    return t1 + t2 + t3, min(a_full, max(limit_g, throttle_min * F_vac_N / (m_end_kg * G0)))


def _thrust_block(st, pre_kg, isp_ref_s, boost_mass_kg, boost_thrust_ref_N, mp_kg):
    """Return (mdot, m_startup, M0_at_ignition, T_ref_of_this_stage) for one stage.

    'pre' is everything that is on the vehicle at ignition except the start-up propellant and the boosters.
    With boosters attached, `thrust_to_weight_ignition` is interpreted as the TOTAL lift-off T/W (core +
    ground-lit boosters), which is how published figures are quoted; the core thrust is the remainder.
    """
    p = st.prop_system
    tstart = st.startup_time_s
    mode = thrust_mode(st)
    if mode == "tw":
        k = p.tw_ignition * tstart / isp_ref_s
        if k >= 1:
            raise SizingError(f"stage {st.index}: start-up propellant fraction >= 1")
        startup = tstart * (p.tw_ignition * G0 * (pre_kg + boost_mass_kg) - boost_thrust_ref_N) / (G0 * isp_ref_s * (1 - k))
        if startup < 0:
            # same situation as the T_ref <= 0 branch below, reached a step earlier; it used to offer no way out
            m_lift = pre_kg + boost_mass_kg
            tw_min = boost_thrust_ref_N / (m_lift * G0) if m_lift > 0 else 0.0
            tw_path = f"stages[{st.index - 1}].{'motor' if st.is_solid else 'engine'}.thrust_to_weight_ignition"
            opts = [{"label": "Fewer or smaller boosters", "field": "boosters",
                     "note": "the strap-ons alone supply more than the whole lift-off thrust this design asks for"}]
            # No "lift off harder" fix: a harder lift-off flies a lighter vehicle, which the same strap-ons lift
            # harder still, so a T/W worked out here was overtaken every time it was tried (0 of 15 in the
            # 2026-12-23 review). The loop's handler offers less strap-on thrust instead (`_strap_on_relief`).
            e = SizingError(f"stage {st.index}: the boosters alone already exceed the requested lift-off T/W "
                            f"({tw_min:.2f} against {p.tw_ignition:.2f}), so there is no thrust left for the core",
                            field=(tw_path if tw_min > 0 else "boosters"), options=opts)
            e.too_strong = tw_min / p.tw_ignition if p.tw_ignition > 0 else None
            raise e
        M0 = pre_kg + boost_mass_kg + startup
        T_ref = p.tw_ignition * M0 * G0 - boost_thrust_ref_N
        if T_ref <= 0:
            # The boosters alone already supply the whole lift-off thrust the design asked for, so the core
            # engines are being asked for a negative amount. Either the vehicle should lift off harder, or
            # there is too much booster bolted to it. The first is a number computable right here - the T/W
            # the boosters by themselves produce - so it is offered rather than described.
            tw_min = boost_thrust_ref_N / (M0 * G0) if M0 > 0 else 0.0
            # the lift-off T/W is a field of the stage's own propulsion block, and which block that is
            # depends on the stage: a solid stage carries `motor`, a liquid one `engine`
            tw_path = (f"stages[{st.index - 1}]."
                       f"{'motor' if st.is_solid else 'engine'}.thrust_to_weight_ignition")
            opts = [{"label": "Fewer or smaller boosters",
                     "field": "boosters",
                     "note": "the strap-ons are supplying more thrust than this vehicle's whole lift-off "
                             "needs. Fewer of them, or less propellant each, gives the core something to do"}]
            e = SizingError(
                f"stage {st.index}: the strap-on boosters alone already produce a lift-off thrust-to-weight "
                f"of {tw_min:.2f}, and this design asks for {p.tw_ignition:.2f} - so there is NO THRUST LEFT "
                "for the core engines, which is not a vehicle. Either raise the lift-off T/W above what the "
                "boosters give on their own, or fit fewer or smaller boosters.",
                field=(tw_path if tw_min > 0 else "boosters"), options=opts)
            e.too_strong = tw_min / p.tw_ignition if p.tw_ignition > 0 else None
            raise e
        mdot = T_ref / (G0 * isp_ref_s)
    elif mode == "fixed":
        T_vac = p.thrust_vac_total_N if st.is_solid else p.n_engines * p.thrust_vac_per_engine_N
        mdot = T_vac / (G0 * p.isp_vac_s)
        startup = prop.startup_propellant(mdot, tstart)
        M0 = pre_kg + boost_mass_kg + startup
        T_ref = mdot * G0 * isp_ref_s
    else:                                   # burn_time (solid motors)
        mdot = mp_kg / p.burn_time_s
        startup = prop.startup_propellant(mdot, tstart)
        M0 = pre_kg + boost_mass_kg + startup
        T_ref = mdot * G0 * isp_ref_s
    return mdot, startup, M0, T_ref


#: headroom on the stage share offered when the boosters alone exceed it: the core's mass flow follows the stage's
#: mass, so the limit moves as the stage grows, and an exact share would refuse again on the next iteration
SHARE_HEADROOM = 1.05
#: a lift-off mass past which the sizing is taken to have diverged: ASSUMED, 20,000 t, some four times Starship. It
#: was 1e10 kg, and fix chains came back "sized" at 8.2e9 and 9.4e9 kg (review/REVIEW_16.md B1, REVIEW_18.md); then
#: 1e8 kg, and one came back at 6.7e7 kg with a lift-off T/W of 0.02 (review/REVIEW_19.md A1)
GLOM_DIVERGED_KG = 2e7
#: the same, during the iterations: a first guess can pass 2e7 kg on its way down (SLS Block 1, whose answer is 2,300 t),
#: so the iterations are stopped only past 1e8 kg and the 2e7 kg line is drawn on the converged answer
GLOM_RUNAWAY_KG = 1e8
#: a payload fraction below which the sizing is taken to have run away: ASSUMED, 0.1 %, some nine times below the lowest
#: of the 24 real vehicles (Scout G-1, 0.87 %)
PAYLOAD_FRACTION_DIVERGED = 1e-3
#: how fast a core's minimum delta-v alongside its boosters rises with the delta-v it is given: ASSUMED from one
#: measurement, 0.53 on Delta IV Heavy (5,139 -> 5,970 m/s given, 5,489 -> 5,973 m/s minimum; review/REVIEW_15.md A2)
LIMIT_FOLLOWS = 0.5
#: the largest secant slope taken when settling a frozen stage's delta-v. 0.95 was not enough: Ariane 64 with stage 1
#: frozen settles at a slope just under it and did not converge in 200 passes; at 0.99 it does in 148 (2026-12-12)
FZ_SLOPE_CAP = 0.99
#: the seed mass ratio (as mu x s) for a boosted stage whose share the core alone could not give: a starting guess only
SEED_BOOSTED_MU_S = 0.8


#: headroom on the core mass flow offered with the lower lift-off T/W, for the same reason as SHARE_HEADROOM
FLOW_HEADROOM = 0.9


def _share_fixes(spec, st, dv, dv_min, mdot_now=None, mdot_max=None, isp_ref=None, boost_thrust=0.0, booster_opts=()):
    """One-click fixes when the boosters give a stage more delta-v than its share (boosters.solve_core_propellant).

    A core whose thrust is set by a fixed thrust or a burn time keeps its mass flow when the share grows, so a larger
    share settles in a click or two. A core whose thrust follows the lift-off T/W does not: more share is more core,
    more thrust and a higher minimum, a fix that chases itself (56, 66, 71, 77, 81 % in five clicks on a Falcon
    Heavy-like vehicle, measured 2026-12-12). For it the lever is a lower lift-off T/W, which lowers the core flow
    directly; the share is not offered."""
    out = []
    j, n = st.index - 1, len(spec.stages)
    mode = thrust_mode(st)
    p = st.prop_system
    tw_new = None
    floor = max(1.0, float((spec.constraints or {}).get("min_tw_liftoff", 0.0) or 0.0))
    if mode == "tw" and mdot_max and mdot_now and isp_ref and p.tw_ignition:
        t_now = mdot_now * G0 * isp_ref
        t_new = FLOW_HEADROOM * mdot_max * G0 * isp_ref
        tw_new = p.tw_ignition * (t_new + boost_thrust) / (t_now + boost_thrust)
        tw_boost = p.tw_ignition * boost_thrust / (t_now + boost_thrust)     # what the strap-ons give on their own
        if tw_new < floor:
            tw_new = None                   # below the design's lift-off floor: a vehicle that does not leave the pad
        elif tw_new < 1.05 * tw_boost:      # 5 % for the core to add, at least
            tw_new = None                   # the strap-ons alone would exceed it ("1.20 against 1.18", second review)
    if tw_new is not None:
        tw_path = f"stages[{j}].{'motor' if st.is_solid else 'engine'}.thrust_to_weight_ignition"
        out.append({"label": f"Lift off at a T/W of {tw_new:.2f} instead of {p.tw_ignition:.2f}",
                    "path": tw_path, "value": round(tw_new, 3),
                    "note": f"the core's thrust is what the lift-off T/W leaves after the boosters, so a lower T/W is a "
                            f"slower core: {FLOW_HEADROOM * mdot_max:,.0f} kg/s instead of {mdot_now:,.0f}, which "
                            f"outlasts the boosters within this stage's {dv:,.0f} m/s; 10 % is left in hand because "
                            "the limit moves. Throttling the core while the strap-ons burn is the other way"})
    thr = _throttle_fix(spec, mdot_now, mdot_max)
    if thr:
        out.insert(0, thr)
    new_split = None
    if spec.dv_mode == "fractions" and spec.dv_fractions and n > 1 and dv > 0:
        fr = [float(x) for x in spec.dv_fractions]
        tot = sum(fr) or 1.0
        fr = [x / tot for x in fr]
        # the limit moves as the share grows: on Delta IV Heavy (review/REVIEW_15.md A2, case 39) a share 16 % larger
        # raised the stage's minimum delta-v by 8.8 %, about half as fast, and the offer at dv_min alone was refused
        # again. Aiming at dv_min + LIMIT_FOLLOWS x (the rise), solved for the share, cleared it in one step
        aim = (dv_min - LIMIT_FOLLOWS * dv) / (1.0 - LIMIT_FOLLOWS) if dv_min > dv else dv_min
        want = min(0.9, fr[j] * aim * SHARE_HEADROOM / dv)
        rest = 1.0 - fr[j]
        # at the 90 % ceiling the offer was the share the stage already had, and offered itself again (Ariane 5 ECA,
        # review/REVIEW_17.md B1): a share that changes nothing is not offered
        if want > fr[j] + 0.005:
            new_split = (want, [round(want if i == j else (x * (1.0 - want) / rest if rest > 0 else (1.0 - want) / (n - 1)), 4)
                                for i, x in enumerate(fr)])
    if mode == "tw" and tw_new is None:
        # No lift-off T/W both leaves the pad and slows the core enough, and a larger share chases itself (the core's
        # thrust follows its mass). Neither a share nor a fixed full core thrust settles either: tried 2026-12-12 on
        # Falcon Heavy- and Delta IV Heavy-like vehicles, 56 -> 85 % in five clicks. The real vehicles in this position
        # throttle the core to outlast same-size boosters, which this model does not, so it is said rather than offered.
        out.append({"label": "Why no split is offered", "explain": True,
                    "note": "this core's thrust follows the lift-off T/W, so a larger share only makes a bigger, "
                            "thirstier core. Real vehicles in this position (Falcon Heavy, Delta IV Heavy) throttle the "
                            "core to outlast boosters of their own size: throttle it while the strap-ons burn "
                            "(boosters.core_throttle_fraction), or use smaller boosters"})
    if mode != "tw" and new_split:
        want = new_split[0]
        out.append({"label": f"Give stage {st.index} {100 * want:.1f} % of the delta-v",
                    "path": "vehicle.dv_fractions", "value": new_split[1],
                    "note": f"covers the {dv_min:,.0f} m/s the stage delivers while its core outlasts the boosters, with "
                            f"{100 * (SHARE_HEADROOM - 1):.0f} % in hand because the limit moves as the stage grows; the "
                            "other stages keep their proportions"})
    # No "let the optimiser choose the split": it starts from the split refused here, and was offered 12 times in the
    # 2026-12-23 review and refused again with this message every time.
    if spec.dv_mode != "fractions":
        out.append({"label": "Go to the delta-v per stage", "field": "vehicle.dv_fixed_mps"})
    # the order: shrinking the boosters first when they outweigh the core, then this stage's own lever (share or T/W),
    # then the shorter booster burn, then the rest - the booster levers keep the order they were measured to settle in
    shrink = [s for s in (_checked_shrink(spec, o) for o in booster_opts if o.get("booster") == "shrink") if s]
    burn = [o for o in booster_opts if o.get("booster") == "burn"]
    own = [o for o in out if o.get("path") in ("vehicle.dv_fractions",) or str(o.get("path", "")).endswith("thrust_to_weight_ignition")]
    rest = [o for o in out if o not in own and o is not thr]
    return ([thr] if thr else []) + shrink + own + burn + rest


#: when "carry less propellant per booster" does not size as worked out, each further try carries this fraction of the
#: last, at most SHRINK_TRIES times. The worked-out value matches the boosters' propellant to what the core burns
#: alongside them, but the vehicle it gives burns more core propellant again: the 2026-12-23 full suite clicked it five
#: times on the small solid launcher with four 17 t strap-ons and settled at 4,795 kg, still refused
SHRINK_STEP = 0.75
SHRINK_TRIES = 6
#: the scaled-down booster (load, diameter and burn time together) goes on further: on the solid smallsat with six
#: Soyuz-sized strap-ons the first load that sized was 3,000 kg, 0.08 of the 39 t they carried (measured 2026-12-26)
SCALED_TRIES = 10


def _checked_shrink(spec, opt):
    """The "carry less propellant per booster" fix, sized before it is offered: the worked-out value if it gets past
    this refusal (it sizes, or the next refusal is another one with its own fix), else the first of SHRINK_TRIES smaller
    loads (each SHRINK_STEP of the last) that does; None if none does, so that a button which brings the user straight
    back here is never offered.

    Each load is tried as it is, and then as a smaller booster of the same proportions: the diameter and the burn time
    scaled as the cube root of the load (the thrust following, when the boosters are set by their thrust). The load
    alone kept a 2.68 m casing with no barrel left between its domes, and a 120 s burn the core still had to outlast:
    on the solid smallsat with Soyuz-sized strap-ons every load-only offer was refused (review/REVIEW_18.md B2,
    REVIEW_24.md B3), while 2 strap-ons of 5 t, 1.4 m and 60 s sized to 28 t (measured 2026-12-26)."""
    import copy
    b = getattr(spec, "boosters", None)
    if b is None or _IN_RELIEF or not opt.get("value"):
        return opt
    by_thrust = getattr(b, "thrust_mode", "burn_time") == "thrust"
    each = float(opt["value"])
    m0 = float(b.prop_mass_each_kg)

    def gets_past(s, sized_only=False):
        _IN_RELIEF.append(1)
        try:
            return size_vehicle(s, keep_history=False).converged
        except (SizingError, ValueError) as ex2:
            # past this refusal, onto another with its own fix; a casing with no barrel is this load's own dead end
            # (a liquid booster's tanks say it as "too wide", review/REVIEW_27.md F2)
            return (not sized_only and "more than its delta-v share" not in str(ex2) and "no barrel length" not in str(ex2)
                    and "TOO WIDE" not in str(ex2).upper())
        finally:
            _IN_RELIEF.pop()

    for k in range(max(SHRINK_TRIES, SCALED_TRIES) + 1):
        s = copy.deepcopy(spec)
        s.boosters.prop_mass_each_kg = each
        if k <= SHRINK_TRIES and gets_past(s):
            if k == 0:
                return opt
            return dict(opt, value=round(each, 1),
                        label=f"Carry {each:,.0f} kg per booster instead of {m0:,.0f} kg",
                        note="the load that brings the boosters' propellant down to what the core burns alongside "
                             "them still left them too large once the vehicle was resized; this one gets past it")
        r = (each / m0) ** (1.0 / 3.0) if m0 > 0 else 1.0
        d_new = round(float(b.diameter_m) * r, 2) if b.diameter_m else None
        t_new = round(float(b.burn_time_s) * r, 1) if b.burn_time_s else None
        s = copy.deepcopy(spec)
        s.boosters.prop_mass_each_kg = each
        if d_new:
            s.boosters.diameter_m = d_new
        if t_new:
            s.boosters.burn_time_s = t_new
            if by_thrust:
                s.boosters.thrust_vac_each_N = round(each * G0 * b.isp_vac_s / t_new, -2)
        # sized, not only past: smaller boosters past this refusal were refused next for a lift-off T/W of 2.04 from
        # the strap-ons alone against the 2.00 asked for, and the smaller load after it sized
        if gets_past(s, sized_only=True):
            sets = {opt["path"]: round(each, 1)}
            if d_new:
                sets["boosters.diameter_m"] = d_new
            if t_new:
                if by_thrust:
                    sets["boosters.thrust_vac_each_N"] = s.boosters.thrust_vac_each_N
                else:
                    sets["boosters.burn_time_s"] = t_new
            out = {k_: v for k_, v in opt.items() if k_ not in ("path", "value")}
            out["set"] = sets
            out["label"] = (f"Smaller boosters: {each:,.0f} kg each instead of {m0:,.0f} kg"
                            + (f", {d_new:.2f} m across" if d_new else "") + (f", a {t_new:.0f} s burn" if t_new else ""))
            out["note"] = ("the same booster scaled down: its load to what the core burns alongside it, and its "
                           "diameter and burn time as the cube root of the load, so the casing keeps its proportions "
                           "and the core has less to outlast. A starting point, not an optimum")
            return out
        each *= SHRINK_STEP
    return None


#: the core throttle offered as a fix waits this long after lift-off, and goes no lower than this fraction
THROTTLE_FIX_AFTER_S = 10.0
THROTTLE_FIX_MIN = 0.4


def _throttle_fix(spec, mdot_now, mdot_max):
    """The one-click fix that throttles the core while the strap-ons burn, so it outlasts them: the fraction that brings
    the core's flow over the strap-on burn down to FLOW_HEADROOM of the most it may use, from THROTTLE_FIX_AFTER_S after
    lift-off. Sized before it is offered (None if it does not size, or needs less than THROTTLE_FIX_MIN, or the core
    already throttles)."""
    import copy
    b = getattr(spec, "boosters", None)
    if b is None or core_throttle(spec) is not None or not mdot_now or not mdot_max or _IN_RELIEF \
            or spec.stages[b.attach_stage - 1].is_solid:        # a solid core cannot throttle
        return None
    tb = float(b.burn_time_s)
    a = THROTTLE_FIX_AFTER_S
    if tb <= a:
        return None
    f = (FLOW_HEADROOM * mdot_max / mdot_now * tb - a) / (tb - a)
    for _ in range(3):
        f = math.floor(f * 100.0) / 100.0
        if not THROTTLE_FIX_MIN <= f < 1.0:
            return None
        s = copy.deepcopy(spec)
        s.boosters.core_throttle_fraction, s.boosters.core_throttle_after_s = f, a
        _IN_RELIEF.append(1)
        try:
            r = size_vehicle(s, keep_history=False)
            if r.converged:
                return {"label": f"Throttle the core to {f:.0%} while the strap-ons burn",
                        "set": {"boosters.core_throttle_fraction": f, "boosters.core_throttle_after_s": a},
                        "note": f"from {a:.0f} s after lift-off until they burn out, as Falcon Heavy and Delta IV Heavy "
                                "do, so the core outlasts them; sized with it, it does"}
            return None
        except (SizingError, ValueError):     # ValueError: an input check (InputError) on the trial
            f -= 0.1
        finally:
            _IN_RELIEF.pop()
    return None


def burn_fixes_as_thrust(spec, field, options):
    """(field, options) of a refusal, with a booster burn-time fix turned into the vacuum thrust that gives that burn
    time when the boosters are set by their thrust (`thrust_mode: thrust`): the burn-time field is hidden then, and a
    fix writing it would change nothing. t = m_prop g0 Isp_vac / F, so F = m_prop g0 Isp_vac / t."""
    b = getattr(spec, "boosters", None)
    if b is None or getattr(b, "thrust_mode", "burn_time") != "thrust":
        return field, options
    out = []
    for o in options or []:
        if isinstance(o, dict) and o.get("path") == "boosters.burn_time_s" and o.get("value"):
            F = b.prop_mass_each_kg * G0 * b.isp_vac_s / float(o["value"])
            o = dict(o, path="boosters.thrust_vac_each_N", value=round(F, -2),
                     label=f"{'Raise' if F > (b.thrust_vac_each_N or 0) else 'Lower'} the booster thrust to {F / 1e3:,.0f} kN "
                           f"(a {float(o['value']):.0f} s burn)")
        out.append(o)
    if field == "boosters.burn_time_s":
        field = "boosters.thrust_vac_each_N"
    return field, (out if options is not None else None)


#: the strap-on fix leaves the core these shares of the lift-off thrust the design asks for, tried in turn until one
#: sizes: too small a share leaves a core that burns for an hour
STRAP_ON_RELIEF_CORE_SHARES = (0.25, 0.4, 0.55, 0.7)
_IN_RELIEF = []


def _strap_on_relief(spec, too_strong):
    """The one-click fix for strap-ons that give more lift-off thrust than the whole vehicle asks for: less thrust
    from each (a lower vacuum thrust with `thrust_mode: thrust`, a longer burn of the same propellant otherwise),
    worked out and then sized to check that it lands, the core given a larger share each try
    (STRAP_ON_RELIEF_CORE_SHARES). If none sizes, the first that gets past this refusal, with a note that it may need
    another change; None if none does. `too_strong` is the strap-ons' T/W over the T/W asked for, at the pass that
    refused."""
    import copy
    b = getattr(spec, "boosters", None)
    if b is None or _IN_RELIEF or not too_strong or too_strong <= 0:
        return None
    by_thrust = getattr(b, "thrust_mode", "burn_time") == "thrust"
    first = None
    for share in STRAP_ON_RELIEF_CORE_SHARES:
        k = (1.0 - share) / too_strong                          # the strap-on thrust is scaled by this
        s = copy.deepcopy(spec)
        if by_thrust:
            F = round(float(b.thrust_vac_each_N) * k, -3)
            s.boosters.thrust_vac_each_N = F
            s.boosters.burn_time_s = b.prop_mass_each_kg * G0 * b.isp_vac_s / F
            fix = {"label": f"Lower the strap-on thrust to {F / 1e3:,.0f} kN each", "path": "boosters.thrust_vac_each_N",
                   "value": F}
        else:
            t = round(float(b.burn_time_s) / k, 1)
            s.boosters.burn_time_s = t
            fix = {"label": f"Burn the strap-ons longer, {t:,.1f} s, at less thrust", "path": "boosters.burn_time_s",
                   "value": t}
        _IN_RELIEF.append(1)
        try:
            r = size_vehicle(s, keep_history=False)
            if r.converged:
                fix["note"] = (f"the same propellant at less thrust leaves the core {share:.0%} of the lift-off thrust; "
                               f"sized with it the vehicle lifts off at T/W {r.liftoff_tw:.2f}")
                return fix
        except (SizingError, ValueError) as ex2:
            if first is None and isinstance(ex2, SizingError) and not getattr(ex2.__cause__, "too_strong", None):
                first = dict(fix, note="this leaves the core thrust to add; the design may then need another change")
        finally:
            _IN_RELIEF.pop()
    return first


#: a stage whose burn makes the ascent too long for the loss regression is offered the thrust for a burn this long
LONG_ASCENT_TARGET_BURN_S = 400.0
#: a vacuum Isp below this is below every real rocket stage's (ASSUMED: storable and solid stages give 280-320 s, and
#: even a hydrazine monopropellant stage about 230 s), so it, rather than the split, is named as the cause
LOW_ISP_S = 200.0
#: the loss models whose losses grow with the ascent time, so that the two can feed each other
ASCENT_TIME_MODELS = ("book_penalty", "book_simple", "book_k1k2")


def _ran_away(ascents) -> bool:
    """Whether the ascent time was running away when the stage algebra gave up: still rising over the last five
    iterations and half as long again as at the start. A stage refused on its own merits has a settled ascent time."""
    last = ascents[-5:]
    return len(last) == 5 and all(b > a for a, b in zip(last, last[1:])) and last[-1] > 1.5 * ascents[0]


def _long_ascent(spec, passes, t_asc, boost_T_sl, grew_from=None):
    """The refusal for an ascent too long for Edberg & Costa's loss regression, naming the stage whose burn makes it
    long and offering the thrust-to-weight that gives that stage a LONG_ASCENT_TARGET_BURN_S burn. A first stage with
    strap-ons has its thrust set by the vehicle's total lift-off T/W, so stronger strap-ons leave a weaker core that
    burns longer: said so, since the old text blamed an upper stage for it."""
    N = len(spec.stages)
    j = max(range(N), key=lambda k: passes[k][0]["burn_s"])
    st, p = spec.stages[j], passes[j][0]
    burn = p["burn_s"]
    strap = j == 0 and boost_T_sl > 0
    who = (f"the core (stage 1) burns {burn:,.0f} s: its thrust is what the lift-off T/W leaves after the strap-ons, "
           "and here they leave it little" if strap else
           f"stage {j + 1} burns {burn:,.0f} s on its thrust")
    opts = []
    if thrust_mode(st) == "tw" and burn > LONG_ASCENT_TARGET_BURN_S:
        T_core = p["T_ref"]
        T_new = T_core * burn / LONG_ASCENT_TARGET_BURN_S
        tw_new = (T_new + (boost_T_sl if j == 0 else 0.0)) / (p["M0"] * G0)
        path = f"stages[{j}].{'motor' if st.is_solid else 'engine'}.thrust_to_weight_ignition"
        opts.append({"label": f"Give stage {j + 1} a T/W of {tw_new:.2f}" + (" at lift-off" if j == 0 else ""),
                     "path": path, "value": round(tw_new, 2),
                     "note": f"about a {LONG_ASCENT_TARGET_BURN_S:.0f} s burn for this stage"})
    elif thrust_mode(st) == "fixed" and not st.is_solid and burn > LONG_ASCENT_TARGET_BURN_S \
            and getattr(st.engine, "thrust_vac_per_engine_N", None):
        # a typed engine thrust had only "Choose another loss model", nothing to click (review/REVIEW_29.md N6, Ariane 62
        # and 64 to far orbits): the same burn target, as more engines of the same kind or as more thrust per engine
        e = st.engine
        k = math.ceil(e.n_engines * burn / LONG_ASCENT_TARGET_BURN_S)
        F = round(e.thrust_vac_per_engine_N * burn / LONG_ASCENT_TARGET_BURN_S, -3)
        note = f"about a {LONG_ASCENT_TARGET_BURN_S:.0f} s burn for this stage"
        if k <= 4 * max(e.n_engines, 1) and k > e.n_engines:
            opts.append({"label": f"Give stage {j + 1} {k} engines", "path": f"stages[{j}].engine.n_engines",
                         "value": k, "note": f"{k} of the same engine: " + note})
        opts.append({"label": f"Raise each stage-{j + 1} engine to {F / 1e3:,.0f} kN",
                     "path": f"stages[{j}].engine.thrust_vac_per_engine_N", "value": F, "note": note})
    if strap and getattr(spec.boosters, "thrust_mode", "burn_time") == "thrust":
        opts.append({"label": "Lower the strap-on thrust", "field": "boosters.thrust_vac_each_N"})
    opts.append({"label": "Use the losses of the simulated flight", "path": "mission.losses.model", "value": "simulated",
                 "note": "the losses come from flying the vehicle, so no regression range applies; slower"})
    opts.append({"label": "Choose another loss model", "field": "mission.losses.model"})
    model = spec.mission.get("loss_model")
    if model in ("book_simple", "book_k1k2"):
        # the simple and k1/k2 forms ran away on CZ-12 with nothing to click but "another loss model" (review round 41, C1)
        opts.insert(len(opts) - 2, {"label": "Use Edberg & Costa's loss formula", "path": "mission.losses.model",
                                    "value": "book_penalty", "note": "the regression that also counts the lift-off thrust-to-weight"})
    if grew_from is not None:
        # the losses grow with the ascent time and the ascent time with the losses: on CZ-12 with the simple form it went
        # from 966 s to 2,750 s, then 35,000 s in one step, past the 3,000 s check, and the stage algebra failed instead
        text = (f"the ascent losses and the burn times feed each other and run away with this loss model: the ascent time "
                f"grew from {grew_from:,.0f} s to {t_asc:,.0f} s and was still growing, and {who}. Give it more thrust, use another loss model, set "
                "mission.losses.ascent_time_override_s (powered ascent time to the parking orbit), or use loss_model 'user'")
    else:
        text = (f"ascent time {t_asc:,.0f} s is far outside the range Edberg & Costa's loss regression was fitted to, and the "
                f"loss-vs-burn-time coupling is diverging: {who}. Give it more thrust, set "
                "mission.losses.ascent_time_override_s (powered ascent time to the parking orbit), or use loss_model 'user'")
    return SizingError(
        text,
        field=opts[0].get("path") or opts[0].get("field"),
        options=opts)


def core_throttle(spec):
    """(fraction, after_s) of the core throttle-down while strap-ons burn (boosters.core_throttle_*), or None."""
    b = getattr(spec, "boosters", None)
    f = float(getattr(b, "core_throttle_fraction", 1.0) or 1.0) if b is not None else 1.0
    return (f, float(getattr(b, "core_throttle_after_s", 0.0) or 0.0)) if f < 1.0 else None


def _stage_pass(spec, st, dv, U, dry_prev, wiring_kg, avionics_kg, next_stage, next_env,
                groups=None, boost_mass=0.0, boost_thrust_ref=0.0, isp_sl_derived=None):
    p = st.prop_system
    isp_eff = prop.effective_isp(p.isp_vac_s, p.isp_sl_s, p.isp_mode, p.isp_weight_sl, p.isp_user_s)
    mu = staging.mass_ratio_from_dv(dv, isp_eff)
    f_un = st.residual_fraction + st.loading_margin_fraction
    # a stage that comes back, and a last stage that is brought down, keep ra x dry + rb x propellant + rc for it
    down = deorbit.shares(spec, st, U)
    ra, rb, rc = down if any(down) else recovery.shares(st, dv)
    core_thr = core_throttle(spec) if groups else None
    # A first stage with no sea-level Isp still lifts off at sea level: its thrust there follows from the vacuum
    # thrust and the nozzle exit area (Edberg & Costa Eq. 6:52), carried from one pass of the sizing loop to the next. Taking
    # the vacuum thrust instead reported a lift-off T/W the vehicle did not have.
    isp_sl = p.isp_sl_s if p.isp_sl_s is not None else isp_sl_derived
    use_sl = (st.index == 1 and isp_sl is not None)
    isp_ref = isp_sl if use_sl else p.isp_vac_s
    cond = "sea_level" if use_sl else "vacuum"
    phases = []

    fz = st.frozen
    dv_ach = None
    if fz:
        # A FROZEN stage (stages[N].frozen): its hardware is an input, not sized. Propellant, dry mass and thrust are
        # held; its delta-v is what they give under the stack above it, and the open stages share the rest
        # (size_vehicle). Asked for 2026-12-12: "a fixed design of 1st stage that we want to utilize, and optimise
        # the 2nd and 3rd that are yet to be developed".
        mp, dry = fz["m_prop_kg"], fz["m_dry_kg"]
        mdot = fz["thrust_vac_N"] / (G0 * p.isp_vac_s)
        land_p = ra * dry + rb * mp + rc
        res_p, mar_p = st.residual_fraction * mp + land_p, st.loading_margin_fraction * mp
        startup = prop.startup_propellant(mdot, st.startup_time_s)
        pre = U + dry + mp + res_p + mar_p
        M0 = pre + boost_mass + startup
        T_ref = mdot * G0 * isp_ref
        m_bs, m_bo = M0 - startup, U + dry + res_p + mar_p
        if groups:
            try:
                phases = bst.phase_sequence(m_bs, mdot, isp_eff, mp, groups, core_thr)
            except bst.BoosterError as ex:
                raise SizingError(f"stage {st.index} is frozen, and with its fixed propellant and thrust the core does "
                                  f"not outlast its boosters: {ex}", field=f"stages[{st.index - 1}].frozen.enabled",
                                  options=[{"label": f"Unfreeze stage {st.index}",
                                            "path": f"stages[{st.index - 1}].frozen.enabled", "value": False}]) from ex
            dv_ach = bst.total_dv(phases)
        else:
            dv_ach = staging.delta_v(isp_eff, m_bs, m_bo)
        mu = m_bs / m_bo
    else:
        if st.structure_mode == "aggregate_s":
            if groups:
                # refused with nothing to click (review/REVIEW_21.md B2)
                raise SizingError("aggregate_s structure mode does not support strap-on boosters",
                                  field=f"stages[{st.index - 1}].structure_mode",
                                  options=[{"label": "Itemise the stage's masses (bottom-up)",
                                            "path": f"stages[{st.index - 1}].structure_mode", "value": "bottom_up"}])
            s = st.structural_factor_s
            mp = staging.propellant_aggregate(U, s, mu)
            dry = staging.inert_from_propellant_s(mp, s) - f_un * mp
            if dry <= 0:
                raise SizingError(f"stage {st.index}: aggregate structural factor too small to contain residual+margin propellant")
        else:
            dry = dry_prev
            dry_c, f_c = dry * (1 + ra) + rc, f_un + rb               # carried to burnout, landing propellant included
            mp = staging.propellant_bottom_up(U, dry_c, mu, f_c)
            if groups:
                # thrust depends on lift-off mass, which depends on the propellant: small inner fixed point
                for _ in range(200):
                    pre_i = U + dry_c + mp * (1.0 + f_c)
                    mdot_i, _, _, _ = _thrust_block(st, pre_i, isp_ref, boost_mass, boost_thrust_ref, mp)
                    try:
                        mp_new, phases = bst.solve_core_propellant(dv, U, dry_c, f_c, mdot_i, isp_eff, groups,
                                                                   core_throttle=core_thr)
                    except bst.BoosterError as ex:
                        opts, why = getattr(ex, "options", None), ""
                        if getattr(ex, "dv_min_mps", None):
                            opts = _share_fixes(spec, st, dv, ex.dv_min_mps, mdot_now=mdot_i,
                                                mdot_max=getattr(ex, "mdot_max_kgs", None), isp_ref=isp_ref,
                                                boost_thrust=boost_thrust_ref, booster_opts=ex.options or [])
                            # an explanation is text, not a button: it goes into the message
                            why = "".join(". " + o["note"][:1].upper() + o["note"][1:] for o in opts if o.get("explain"))
                            opts = [o for o in opts if not o.get("explain")]
                        # a smaller load per booster was refused next as too wide for its domes (review/REVIEW_27.md F2)
                        from .mass_budget import fit_load_fix
                        opts = [fit_load_fix(spec, o) if isinstance(o, dict) else o for o in (opts or [])]
                        raise SizingError(f"stage {st.index}: {ex}{why}",
                                          field=getattr(ex, "field", None), options=opts) from ex
                    if abs(mp_new - mp) <= 1e-13 * max(mp, 1.0):
                        mp = mp_new
                        break
                    mp = mp_new
                else:
                    raise SizingError(f"stage {st.index}: parallel-burn propellant iteration did not converge")

        land_p = ra * dry + rb * mp + rc
        res_p, mar_p = st.residual_fraction * mp + land_p, st.loading_margin_fraction * mp
        pre = U + dry + mp + res_p + mar_p
        mdot, startup, M0, T_ref = _thrust_block(st, pre, isp_ref, boost_mass, boost_thrust_ref, mp)
    F_vac = mdot * G0 * p.isp_vac_s
    F_sl = mdot * G0 * isp_sl if isp_sl else None
    loaded = mp + res_p + mar_p + startup
    env = prop.envelope(st, F_vac / (1 if st.is_solid else p.n_engines))
    if geo.nested(spec):
        geo.seat_nozzle(st, env)
    isp_sl_next = None
    if st.index == 1 and p.isp_sl_s is None and not spec.mission.get("air_launch"):
        back = env.n * 0.25 * math.pi * env.exit_diameter_m ** 2 * P0_PA
        isp_sl_next = max(p.isp_vac_s - back / (mdot * G0), 0.1 * p.isp_vac_s)
    if st.is_solid:
        tanks = sm.size_solid_stage(st, loaded, spec.solid_propellants)
    else:
        tanks = ts.size_stage_tanks(st, loaded, spec.propellants, spec.mer)
    layout = geo.build_layout(st, tanks, next_stage, env, next_env,
                              None if next_stage is not None else geo.stage_cone_diameter(spec), geo.nested(spec))
    stage_len = sum(sg.length for sg in layout)
    eng_each = gim_each = 0.0
    if st.structure_mode == "bottom_up":
        if st.is_solid:
            comps = mb.solid_stage_components(spec, st, tanks[0], layout, avionics_kg, wiring_kg)
        else:
            comps, eng_each, gim_each = mb.stage_components(spec, st, tanks, layout, T_ref, F_vac, loaded,
                                                            avionics_kg, wiring_kg)
        base = sum(comps.values())
        comps["Mass growth margin"] = st.inert_margin_fraction * base
        dry_new = base + comps["Mass growth margin"]
    else:
        comps, dry_new = {}, dry
    if fz:
        # the dry mass is the frozen one; the relations' breakdown is kept for the mass table, scaled to add up to it
        k = dry / dry_new if dry_new > 0 else 1.0
        comps = {name: v * k for name, v in comps.items()}
        dry_new = dry
    ox_fuel = (0.0, 0.0) if st.is_solid else ts.split_propellant(loaded, st.of_ratio)
    # an engine that can throttle holds the acceleration limit, as the simulated ascent flies it: the burn is longer
    # and the highest acceleration is the limit (or what the minimum throttle leaves); a solid, or a burn alongside
    # strap-ons, burns at full thrust
    thr_min = 1.0 if st.is_solid or phases else float(getattr(p, "throttle_min", 1.0) or 1.0)
    m_bs_, m_bo_ = M0 - startup, M0 - startup - mp
    burn_s, accel_g = throttled_burn(F_vac, mdot, m_bs_, m_bo_, (spec.constraints or {}).get("max_accel_g"), thr_min) \
        if mdot > 0 and m_bo_ > 0 else (mp / mdot if mdot else 0.0, F_vac / (max(m_bo_, 1e-9) * G0))
    return dict(isp_eff=isp_eff, mu=mu, mp=mp, res=res_p, mar=mar_p, startup=startup, loaded=loaded, dry=dry,
                dry_new=dry_new, M0=M0, T_ref=T_ref, cond=cond, mdot=mdot, F_vac=F_vac, F_sl=F_sl, tanks=tanks,
                layout=layout, len=stage_len, comps=comps, eng_each=eng_each, ox_fuel=ox_fuel, env=env, phases=phases,
                isp_sl_next=isp_sl_next, burn_s=burn_s, accel_g=accel_g, throttled=burn_s > mp / mdot + 1e-6 if mdot else False,
                dv_ach=dv_ach, landing_prop=0.0 if any(down) else land_p, deorbit_prop=land_p if any(down) else 0.0)


def size_vehicle(spec, keep_history: bool = True) -> VehicleResult:
    from .run_watch import tick
    tick()                        # counted for the page, and where a stop asked for from it takes effect (run_watch.py)
    if recovery.booster_needs_flight(spec):
        # strap-ons that come back: their landing is flown around everything else (a core that lands included)
        return recovery.size_boosters(spec, keep_history)
    if recovery.needs_flight(spec):
        # a stage that comes back: the propellant its landing takes is found by flying it (recovery.py)
        return recovery.size(spec, keep_history)
    from . import engine_match
    if engine_match.wanted(spec):
        # stage 1 on a multiple of stage 2's engines: the count is chosen by sizing the candidates, each normally
        return engine_match.size(spec, keep_history)
    warns = validate_spec(spec)
    if spec.mission.get("loss_model") == "simulated" and spec.mission.get("simulated_loss_mps") is None:
        from . import simulated_loss
        return simulated_loss.size(spec, keep_history)
    earth = EARTH_MODELS[spec.earth_model]
    mission = spec.mission
    N = len(spec.stages)

    # ---- strap-on boosters: their propellant load is an input, so they are sized once -----------------
    bres, groups_all = (None, [])
    if spec.boosters:
        try:
            bres, groups_all = mb.build_booster(spec)
        except ts.InfeasibleGeometry as ex:
            # a booster casing that cannot be built is a refusal like any other, with its fixes; it used to escape
            # raw, and the GUI showed it as "InfeasibleGeometry: ..." with a traceback (found 2026-12-12)
            raise SizingError(str(ex), field=getattr(ex, "field", None), options=getattr(ex, "options", None)) from ex
    boost_mass = bres.m_total_kg if bres else 0.0
    boost_T_sl = (bres.n_ground_lit * (bres.thrust_sl_each_N or bres.thrust_vac_each_N)) if bres else 0.0

    def make_budget(ascent, m=mission):
        bd = dvmod.build_budget(earth, m, ascent)
        if mission.get("dv_override_mps") is not None:
            ov = mission["dv_override_mps"]
            bd.lines = [dvmod.BudgetLine("USER OVERRIDE of total launch-vehicle delta-v (budget bypassed)", ov, "ideal", "User override")]
            bd.notes.append("Delta-v budget bypassed by user override")
        return bd

    def isp_of(st):
        p = st.prop_system
        return prop.effective_isp(p.isp_vac_s, p.isp_sl_s, p.isp_mode, p.isp_weight_sl, p.isp_user_s)

    p0 = spec.stages[0].prop_system
    tw0 = getattr(p0, "tw_ignition", None) or 1.3
    ascent = dict(t_ascent_s=450.0 + 3.0 * (N - 1), accel0_mps2=tw0 * G0,
                  isp_s=sum(isp_of(st) for st in spec.stages) / N)
    # The seed is cruder than the vehicle (a tenth of every stage is structure) and refuses a split the sized vehicle
    # can carry, so a fixed loss starts low and is charged in full from the second pass on, as the regression is.
    seed = mission
    if mission.get("loss_model") == "simulated":
        seed = dict(mission, simulated_loss_mps=min(mission["simulated_loss_mps"], SEED_LOSS_MPS))
    budget = make_budget(ascent, seed)
    dv_req = budget.total_mps
    # Frozen stages (stages[N].frozen) deliver what their fixed hardware gives under the stack above them; the open
    # stages share the rest of the requirement in proportion to their own shares. dv_fz holds each frozen stage's
    # delta-v from the last pass - a fixed point the loop closes along with everything else. The first guess is its
    # share of the split.
    frozen_idx = [j for j, st in enumerate(spec.stages) if st.frozen]
    # Every stage frozen: nothing is sized. The loop still builds the vehicle around the payload (fairing, adapter,
    # strap-ons, the frozen stages' delta-v under the stack above each), and the result says what the hardware
    # delivers against what the mission needs and what payload it lifts (`_all_frozen_verdict`). Refused until
    # 2026-12-22, which left no way to ask what strap-ons add to a vehicle whose stages are built.
    all_frozen = len(frozen_idx) == N
    dv_fz = {}
    if frozen_idx:
        w0 = (list(spec.dv_fractions) if spec.dv_mode == "fractions" and spec.dv_fractions
              else [float(v or 1.0) for v in (spec.dv_fixed or [1.0] * N)])
        dv_fz = {j: dv_req * float(w0[j]) / sum(float(x) for x in w0) for j in frozen_idx}
        # A frozen stage with nothing still to be sized above it has a delta-v that follows from its own hardware under
        # the payload, so it starts there, not at its share of the split: Falcon Heavy with Falcon 9's upper stage frozen
        # was refused on the first pass, its frozen stage seeded at 5,150 m/s of the split where its hardware gives about
        # 2,900 m/s under 63.8 t (2026-12-23). Lower frozen stages keep the split's share (the loop settles them).
        U = spec.payload_mass_kg * 1.05                     # the adapter and fairing are not known yet: 5 % for them
        for j in range(N - 1, -1, -1):
            fz = spec.stages[j].frozen
            if not fz:
                break
            m_p, m_d = float(fz["m_prop_kg"]), float(fz["m_dry_kg"])
            dv_fz[j] = G0 * isp_of(spec.stages[j]) * math.log((U + m_p + m_d) / (U + m_d))
            U += m_p + m_d

    def allocate(total):
        if not frozen_idx:
            try:
                return staging.allocate_dv(total, N, spec.dv_mode, spec.dv_fractions, spec.dv_fixed)
            except staging.StagingError as ex:              # a refusal with its fixes, not a raw StagingError
                raise SizingError(str(ex), field=getattr(ex, "field", None), options=getattr(ex, "options", None)) from ex
        if all_frozen:
            return [dv_fz[j] for j in range(N)]
        open_ = [j for j in range(N) if j not in dv_fz]
        rem = total - sum(dv_fz.values())
        if rem <= 0:
            names = ", ".join(str(j + 1) for j in sorted(dv_fz))
            raise SizingError(
                f"the frozen stage{'s' if len(dv_fz) > 1 else ''} {names} already deliver{'' if len(dv_fz) > 1 else 's'} "
                f"{sum(dv_fz.values()):,.0f} m/s of the {total:,.0f} m/s this mission needs, so nothing is left for the "
                f"stage{'s' if len(open_) > 1 else ''} still to be designed ({', '.join(str(j + 1) for j in open_)}). "
                "The vehicle could fly a heavier payload or a harder orbit on the frozen hardware, or have fewer stages",
                field=f"stages[{min(dv_fz)}].frozen.enabled",
                options=[{"label": f"Unfreeze stage {j + 1}", "path": f"stages[{j}].frozen.enabled", "value": False}
                         for j in sorted(dv_fz)] + [{"label": "Give the vehicle fewer stages", "field": "stage_count"}])
        w = (list(spec.dv_fractions) if spec.dv_mode == "fractions" and spec.dv_fractions
             else [float(v or 1.0) for v in (spec.dv_fixed or [1.0] * N)])
        sw = sum(float(w[j]) for j in open_) or 1.0
        return [dv_fz[j] if j in dv_fz else rem * float(w[j]) / sw for j in range(N)]

    dvs = allocate(dv_req)
    fz_hist = {}                        # each frozen stage's last (delta-v in, delta-v out), for the secant step
    geo.check_fairing_fit(spec)
    paf_m = mb.paf_mass(spec)
    D_top = spec.stages[-1].diameter_m
    paf_len = spec.paf_length_over_D * D_top
    fair_segs = geo.fairing_segments(spec, paf_len)
    fair_m = mb.fairing_mass(spec, fair_segs)
    fair_len = sum(s.length for s in fair_segs)
    avi = mb.avionics_mass_by_stage(spec)
    J = spec.fairing.jettison_stage

    def carried(j, dry, loaded):
        u = spec.payload_mass_kg + paf_m + (fair_m if (j + 1) < J else 0.0)   # j is 0-based; J is a 1-based stage number
        return u + sum(dry[k] + loaded[k] for k in range(j + 1, N))

    # seed dry masses: aggregate guess at SEED_S (see the constants for why these three numbers exist)
    dry = [0.0] * N
    loaded = [0.0] * N
    for j in range(N - 1, -1, -1):
        st = spec.stages[j]
        if st.frozen:
            fz = st.frozen                  # a frozen stage's masses are known: they are its seed
            dry[j] = fz["m_dry_kg"]
            loaded[j] = fz["m_prop_kg"] * (1.0 + st.residual_fraction + st.loading_margin_fraction) + \
                fz["thrust_vac_N"] / (G0 * st.prop_system.isp_vac_s) * st.startup_time_s
            continue
        mu = staging.mass_ratio_from_dv(dvs[j], isp_of(st))
        try:
            mp = staging.propellant_aggregate(carried(j, dry, loaded), SEED_S, mu)
        except staging.StagingError as ex:
            if spec.boosters is not None and j == spec.boosters.attach_stage - 1:
                # The ceiling below is the rocket equation for the core ALONE, and this stage has strap-ons adding
                # their own delta-v, so it is not this stage's ceiling: a share the boosters make reachable was
                # refused here before the parallel burn was ever solved (found 2026-12-12 applying the stage-share
                # fix offered by boosters.solve_core_propellant). Seed with a capped mass ratio instead; the
                # parallel-burn solve is the real check, and it refuses with its own reason when no core can fly.
                mp = staging.propellant_aggregate(carried(j, dry, loaded), SEED_S, SEED_BOOSTED_MU_S / SEED_S)
                dry[j] = staging.inert_from_propellant_s(mp, SEED_S) * SEED_DRY_FACTOR
                loaded[j] = mp * SEED_LOADED_FACTOR
                continue
            # The staging algebra's own message is correct but internal: mu*s >= 1 says nothing about what the
            # user should do. What it MEANS is that this stage has been asked for more delta-v than any single
            # stage of that structural fraction can give, whatever it is built from - the rocket equation caps
            # one stage at Isp*g0*ln(1/s). That is the staging lesson, and it is reached in one click now that
            # the stage count is a control, so it says which field is at fault and what the ways out are.
            isp = isp_of(st)
            ceiling = G0 * isp * math.log(1.0 / SEED_S)
            share = dvs[j] / sum(dvs) if sum(dvs) else 0.0
            # "THIS VEHICLE NEEDS THE DELTA-V SPREAD OVER MORE STAGES" offered only Undo (review round 45, F2): another
            # stage is a button now, built as the stage-count control builds it
            opts = [{"label": f"Give the vehicle {N + 1} stages", "path": "stage_count", "value": N + 1,
                     "note": "splitting the delta-v over more stages is the only way past this ceiling, "
                             "because it is the rocket equation and not a limit of the model"}] if N < 6 else []
            if N > 1:
                o = {"label": f"Give stage {st.index} a smaller share of the delta-v",
                     "path": "vehicle.dv_fractions",
                     "note": f"it is carrying {100 * share:.0f} % of {sum(dvs):,.0f} m/s. Moving some "
                             "of that to another stage brings this one back inside the ceiling"}
                split = _split_under_ceilings(spec, dvs, j, isp_of)
                if split:
                    # a split worked out, not only the field: the refusal had no one-click fix in 2 of 2
                    # (review/REVIEW_3.md C5, still open in REVIEW_8)
                    o.update(label=f"Give stage {st.index} {100 * split[j]:.0f} % of the delta-v", value=split,
                             note=o["note"] + f": {', '.join(f'{100 * x:.0f}' for x in split)} % puts every stage "
                                              f"at no more than {100 * DV_CEILING_USE:.0f} % of its own ceiling")
                opts.append(o)
            opts.append({"label": "Raise this stage's specific impulse",
                         "note": f"the ceiling scales with Isp: at {isp:.0f} s it is {ceiling:,.0f} m/s, and "
                                 f"reaching {dvs[j]:,.0f} m/s on one stage would need about "
                                 f"{dvs[j] / (G0 * math.log(1.0 / SEED_S)):,.0f} s"})
            raise SizingError(
                f"stage {st.index} has been asked for {dvs[j]:,.0f} m/s on its own, which needs a mass ratio "
                f"of {mu:.1f}. At {isp:.0f} s of specific impulse, a stage that is 10 % structure cannot "
                f"exceed about {ceiling:,.0f} m/s however it is built, so no amount of resizing will close "
                f"this. This vehicle needs the delta-v spread over more stages, or this stage needs a smaller "
                f"share of it" + (f", or an Isp nearer what its propellants give: {isp:.0f} s is below every real "
                                  "stage's" if isp < LOW_ISP_S else "") + f". ({ex})",
                # an Isp of 50 s named the split as the field at fault (review round 45, F2)
                field=(f"stages[{j}].{'motor' if st.is_solid else 'engine'}.isp_vac_s" if isp < LOW_ISP_S
                       else "vehicle.dv_fractions" if N > 1 else "stage_count"), options=opts)
        dry[j] = staging.inert_from_propellant_s(mp, SEED_S) * SEED_DRY_FACTOR
        loaded[j] = mp * SEED_LOADED_FACTOR

    L_prev, len_prev = None, [0.0] * N
    history, status, converged = [], "max iterations reached without convergence", False
    prev = None
    next_budget = None
    results = [None] * N
    cv = spec.convergence
    it = 0
    best = float("inf")
    stall = 0
    final_envs = {}
    # R34: tolerate a tank that is too wide for its contents WHILE ITERATING. The early iterates are crude -
    # the seed under-fills a hydrolox core whose boosters carry most of the lift-off impulse - and refusing
    # there rejected real vehicles (Ariane 62, whose converged LLPM holds 384 m3 in a tank that comfortably
    # fits it) for a property their converged design does not have. The converged design is re-checked
    # WITHOUT this tolerance after the loop, so a genuinely unbuildable tank still fails with the same
    # message and the same one-click fixes. Entered as a plain guard rather than a `with` block so that the
    # loop body below keeps its indentation and stays reviewable against earlier versions.
    isp_sl_first = None                 # stage 1's sea-level Isp, derived when the design gives none
    ascents, last_ok = [], None         # the ascent time of each iteration, for a loss model that depends on it
    _tank_tol = ts.tolerate_oversized_tanks()
    _tank_tol.__enter__()
    try:
        for it in range(1, cv.max_iter + 1):
            if it > 1 and next_budget is not None:
                budget = next_budget
                dv_req = budget.total_mps
                dvs = allocate(dv_req)
            elif it > 1:
                dvs = allocate(dv_req)
            new_dry, new_loaded = list(dry), list(loaded)
            passes = [None] * N
            envs = {}
            fz_new = dict(dv_fz)
            for j in range(N - 1, -1, -1):
                st = spec.stages[j]
                U = carried(j, new_dry, new_loaded)
                if L_prev:
                    wiring = spec.mer["wiring_kg_per_m"] * (len_prev[j] + (fair_len if j == N - 1 else 0.0))
                else:
                    wiring = 0.0
                nxt = spec.stages[j + 1] if j + 1 < N else None
                use_b = spec.boosters is not None and spec.boosters.attach_stage == st.index
                p = _stage_pass(spec, st, dvs[j], U, dry[j], wiring, avi[st.index], nxt, envs.get(j + 2),
                                groups_all if use_b else None, boost_mass if use_b else 0.0,
                                boost_T_sl if use_b else 0.0, isp_sl_first if st.index == 1 else None)
                if st.index == 1 and p["isp_sl_next"] is not None:
                    isp_sl_first = p["isp_sl_next"]
                passes[j] = (p, U)
                if p.get("dv_ach") is not None:
                    fz_new[j] = p["dv_ach"]
                envs[st.index] = p["env"]
                new_dry[j] = dry[j] + cv.relax * (p["dry_new"] - dry[j]) if st.structure_mode == "bottom_up" else p["dry"]
                new_loaded[j] = p["loaded"]
            lens = [passes[j][0]["len"] for j in range(N)]
            L0 = sum(lens) + envs[1].protrusion_m + paf_len + fair_len
            glom = spec.payload_mass_kg + paf_m + fair_m + sum(new_dry) + sum(new_loaded) + boost_mass
            t_asc = sum(passes[j][0]["burn_s"] + spec.stages[j].startup_time_s for j in range(N)) \
                + mission["staging_delay_s"] * (N - 1)
            if mission.get("ascent_time_override_s"):
                # vehicles whose last stage circularises after a long coast (e.g. a low-thrust storable upper
                # stage) must not charge that burn to the ascent-loss regression
                t_asc = mission["ascent_time_override_s"]
            elif t_asc > 3000.0 and mission.get("loss_model") in ASCENT_TIME_MODELS:
                # the 3,000 s range is the regression's; the simple and k1/k2 forms are said to run away instead
                raise _long_ascent(spec, passes, t_asc, boost_T_sl, grew_from=ascents[0] if ascents and
                                   mission.get("loss_model") != "book_penalty" else None)
            if mission.get("loss_model") in ASCENT_TIME_MODELS and not mission.get("ascent_time_override_s"):
                ascents.append(t_asc)
                last_ok = (passes, t_asc)
            mp_tot = sum(passes[j][0]["mp"] for j in range(N))
            T_lift = passes[0][0]["T_ref"] + boost_T_sl
            ascent_new = dict(t_ascent_s=t_asc, accel0_mps2=T_lift / passes[0][0]["M0"],
                              isp_s=sum(passes[j][0]["mp"] * passes[j][0]["isp_eff"] for j in range(N)) / mp_tot)
            # The loss regression depends on burn times and lift-off acceleration, which in turn depend on the
            # delta-v it produces. That feedback can oscillate (a low-thrust upper stage makes it violent), so the
            # ascent estimate is under-relaxed. This changes only the path, not the converged fixed point, because
            # convergence still requires the delta-v change between iterations to fall below the tolerance.
            ascent = {k: ascent[k] + ASCENT_RELAX * (v - ascent[k]) for k, v in ascent_new.items()} \
                if it > 1 else ascent_new
            next_budget = make_budget(ascent)
            dv_change = abs(next_budget.total_mps - budget.total_mps) / budget.total_mps
            if dv_fz:
                # a frozen stage's delta-v moves with the stack above it: the loop is not done until it has settled
                dv_change = max([dv_change] + [abs(fz_new[j] - dv_fz[j]) / max(budget.total_mps, 1.0) for j in dv_fz])
                # That fixed point approaches slowly and from one side - on Ariane 64 with stage 1 frozen each pass
                # moved 92 % as far as the last and 200 passes did not reach the tolerance (measured 2026-12-12). A
                # secant step on each frozen stage's delta-v jumps to where it is heading; the slope is capped so a
                # step can never run away, and a plain update is taken until two passes give a slope.
                for j in dv_fz:
                    x1, g1 = dv_fz[j], fz_new[j]
                    h = fz_hist.get(j)
                    step = g1
                    if h is not None and abs(x1 - h[0]) > 1e-9:
                        slope = (g1 - h[1]) / (x1 - h[0])
                        if -FZ_SLOPE_CAP < slope < FZ_SLOPE_CAP:
                            step = x1 + (g1 - x1) / (1.0 - slope)
                    fz_hist[j] = (x1, g1)
                    dv_fz[j] = step
            if prev is None:
                resid = 1.0
            else:
                resid = max(abs(glom - prev["glom"]) / glom,
                            max(abs(new_dry[j] - prev["dry"][j]) / max(new_dry[j], 1.0) for j in range(N)),
                            max(abs(new_loaded[j] - prev["loaded"][j]) / new_loaded[j] for j in range(N)),
                            abs(L0 - (L_prev or L0)) / L0 if L_prev else 1.0, dv_change)
            if keep_history:
                history.append(dict(iteration=it, glom_kg=glom, residual=resid, dry_kg=list(new_dry), loaded_kg=list(new_loaded), length_m=L0))
            if not math.isfinite(glom) or glom > GLOM_RUNAWAY_KG:
                # the mass shown is the iteration before, under the line; said so (review/REVIEW_21.md B1)
                status, converged = (f"diverged (the iterations ran past {GLOM_RUNAWAY_KG:.0e} kg; the last iteration "
                                     "under it is shown)"), False
                break
            prev = dict(glom=glom, dry=list(new_dry), loaded=list(new_loaded))
            dry, loaded = new_dry, new_loaded
            L_prev, len_prev = L0, lens
            results = passes
            final_envs = envs
            if resid < cv.tol:
                converged, status = True, "converged"
                if glom > GLOM_DIVERGED_KG:
                    converged, status = False, f"diverged (> {GLOM_DIVERGED_KG:.0e} kg)"
                elif spec.payload_mass_kg > 0 and spec.payload_mass_kg / glom < PAYLOAD_FRACTION_DIVERGED:
                    # 12,000-19,000 t "vehicles" for a 4-10 t payload came back sized under the mass line, at lift-off
                    # T/W 0.06 (review/REVIEW_20.md 1): a payload fraction no launcher has is a sizing that ran away
                    converged = False
                    status = (f"diverged (payload fraction {100 * spec.payload_mass_kg / glom:.3f} % is below "
                              f"{100 * PAYLOAD_FRACTION_DIVERGED:g} %)")
                break
            if resid < best * 0.999:
                best, stall = resid, 0
            else:
                stall += 1
            if stall >= 30 and it > 60:
                status = f"stalled / oscillating (residual {resid:.2e} not decreasing for 30 iterations)"
                break
        if not converged and status.startswith(("max iterations", "stalled")) and glom > 0 and (
                glom > GLOM_DIVERGED_KG or (spec.payload_mass_kg > 0 and spec.payload_mass_kg / glom < PAYLOAD_FRACTION_DIVERGED)):
            # a 66-million-kg, 4.2 km vehicle stopped at "max iterations" (review/REVIEW_23.md): it ran away
            status = f"diverged (the last iteration is {glom:,.0f} kg for {spec.payload_mass_kg:,.0f} kg of payload)"
    except (staging.StagingError, SizingError, bst.BoosterError, ts.InfeasibleGeometry, prop.PropulsionError, ValueError) as ex:
        _tank_tol.__exit__(None, None, None)
        if isinstance(ex, staging.StagingError) and _ran_away(ascents):
            ex = _long_ascent(spec, *last_ok, boost_T_sl, grew_from=ascents[0])
        field, options = getattr(ex, "field", None), getattr(ex, "options", None)
        if getattr(ex, "too_strong", None):
            relief = _strap_on_relief(spec, ex.too_strong)
            if relief:
                field, options = relief["path"], [relief] + list(options or [])
        field, options = burn_fixes_as_thrust(spec, field, options)
        frozen_ = [s_ for s_ in spec.stages if s_.frozen]
        if "leaves no usable propellant" in str(ex) and frozen_ and not all(s_.frozen for s_ in spec.stages):
            # "mu=43.9 leaves no usable propellant" named neither the cause nor a way out (review/REVIEW_29.md N4): the
            # frozen stages give too little, so the open stages are asked for a mass ratio no stage reaches
            from .validation import unfreeze_fix
            import re as _re
            m_ = _re.search(r"mu=([0-9.]+)", str(ex))
            ex = SizingError(
                f"frozen stage{'s' if len(frozen_) > 1 else ''} {', '.join(str(s_.index) for s_ in frozen_)} "
                f"deliver{'' if len(frozen_) > 1 else 's'} too little of the delta-v, so an open stage is "
                f"asked for a mass ratio{' of ' + m_.group(1) if m_ else ''} that leaves no room for its own unburned "
                f"propellant ({ex})")
            payload = round(0.5 * spec.payload_mass_kg, 0)
            options = [unfreeze_fix(s_) for s_ in frozen_] + (
                [{"label": f"Halve the payload, to {payload:,.0f} kg", "path": "mission.payload_mass_kg", "value": payload,
                  "note": "a starting point: a lighter payload asks less of the open stages"}] if payload > 0 else []) \
                + list(options or [])
            field = field or f"stages[{frozen_[0].index - 1}].frozen.enabled"
        if not options and "leaves no usable propellant" in str(ex):
            # a landing fraction the field accepts (0.5) left nothing to burn, and nothing was offered
            # (review/REVIEW_21.md B2): the propellant kept for landing is the cause, so it is the fix
            for s2 in spec.stages:
                rec = getattr(s2, "recovery", None) or {}
                if rec.get("mode") in ("ship", "rtls"):
                    c = f"stages[{s2.index - 1}].recovery"
                    field = field or c + ".propellant_fraction"
                    options = ([{"label": "Keep the usual 8.5 % for the landing", "path": c + ".propellant_fraction",
                                 "value": 0.085}] if rec.get("propellant_method") == "fraction" else []) \
                        + [{"label": f"Make stage {s2.index} expendable", "path": c + ".mode", "value": "expendable"}]
                    break
        raise SizingError(f"infeasible design at iteration {it}: {ex}", field=field, options=options) from ex

    # R34: the loop is done, so the tolerance comes off and the CONVERGED design is re-checked. A tank that
    # is still too wide for its contents here is a real property of the answer, not of a guess, and it fails
    # exactly as it did before this tolerance existed - same message, same one-click fixes. Re-sizing the
    # tanks is the whole check: size_stage_tanks raises InfeasibleGeometry if a barrel would be negative.
    _tank_tol.__exit__(None, None, None)
    if results[0] is None:
        raise SizingError(f"sizing failed before any usable iteration: {status}")
    if converged:
        # every stage is checked before refusing: narrowing stage 4's too-wide tanks was refused next for stage 5's
        # (review/REVIEW_28.md R3), so when several are too wide a fix narrows them all at once
        bad = []
        for j in range(N):
            st = spec.stages[j]
            if st.is_solid:
                continue
            try:
                ts.size_stage_tanks(st, results[j][0]["loaded"], spec.propellants, spec.mer)
            except ts.InfeasibleGeometry as ex:
                bad.append((st, ex))
            except (KeyError, TypeError):
                # The pass dictionary's key for the loaded mass differs across stage types; the geometry was
                # already exercised inside the loop, so a key mismatch here must not invent a failure.
                pass
        if bad:
            st, ex = bad[0]
            opts = list(getattr(ex, "options", None) or [])
            if len(bad) > 1:
                narrow = {}
                for st_b, ex_b in bad:
                    o = next((o for o in getattr(ex_b, "options", None) or []
                              if str(o.get("path", "")).endswith(".tank.diameter_m")), None)
                    if o:
                        narrow[o["path"]] = o["value"]
                if len(narrow) == len(bad):
                    names = ", ".join(str(s_.index) for s_, _ in bad[:-1]) + f" and {bad[-1][0].index}"
                    # one stage's own fixes leave the other too wide, and were refused next for it: not offered
                    opts = [o for o in opts if not (o.get("path") or o.get("set"))]
                    opts.insert(0, {"label": f"Narrow the tanks of stages {names}",
                                    "set": narrow,
                                    "note": "each to the widest tank whose end caps still leave a barrel: "
                                            + ", ".join(f"stage {s_.index} {narrow[p_]:.2f} m" for (s_, _), p_
                                                        in zip(bad, narrow))})
            raise SizingError(
                f"the converged design is infeasible: stage {st.index} is not buildable: {ex}"
                + (f" (stage{'s' if len(bad) > 2 else ''} {', '.join(str(s_.index) for s_, _ in bad[1:])} too)"
                   if len(bad) > 1 else ""),
                field=getattr(ex, "field", None), options=opts) from ex
    # ---- assemble final results from the last pass --------------------------------------
    stage_res = []
    for j in range(N):
        st = spec.stages[j]
        p, U = results[j]
        m_ign = p["M0"]
        m_bs = m_ign - p["startup"]
        m_inert = p["dry"] + p["res"] + p["mar"]
        m_bo = U + m_inert
        dv_chk = bst.total_dv(p["phases"]) if p["phases"] else staging.delta_v(p["isp_eff"], m_bs, m_bo)
        sr = StageResult(
            index=st.index, name=st.name, dv_mps=(p["dv_ach"] if p.get("dv_ach") is not None else dvs[j]),
            isp_eff_s=p["isp_eff"], mass_ratio=m_bs / m_bo, m_carried_kg=U,
            m_prop_mission_kg=p["mp"], m_startup_kg=p["startup"], m_residual_kg=p["res"], m_margin_prop_kg=p["mar"],
            m_prop_loaded_kg=p["loaded"], m_dry_kg=p["dry"], m_inert_burnout_kg=m_inert, m_ignition_kg=m_ign,
            m_burn_start_kg=m_bs, m_burnout_kg=m_bo, m_after_sep_kg=U,
            structural_factor_s=m_inert / (m_inert + p["mp"]), dv_check_mps=dv_chk,
            thrust_ref_N=p["T_ref"], thrust_ref_condition=p["cond"], thrust_vac_N=p["F_vac"], thrust_sl_N=p["F_sl"],
            mdot_kgs=p["mdot"], burn_time_s=p["burn_s"], tw_ignition=(p["T_ref"] + (boost_T_sl if (spec.boosters and spec.boosters.attach_stage == st.index) else 0.0)) / (m_ign * G0),
            tw_burnout=p["F_vac"] / (m_bo * G0), accel_max_g=p["accel_g"], engine_mass_each_kg=p["eng_each"],
            prop_masses=dict(oxidizer=p["ox_fuel"][0], fuel=p["ox_fuel"][1]), components=p["comps"], tanks=p["tanks"],
            layout=p["layout"], length_m=p["len"], stage_type=st.stage_type, phases=p["phases"],
            nozzle_dims=p["env"].dims, m_recovery_prop_kg=p["landing_prop"], m_deorbit_prop_kg=p["deorbit_prop"])
        sr.envelope = p["env"]
        if st.is_solid:
            g = p["tanks"][0]
            sr.motor_info = dict(web_m=g.web_m, bore_radius_m=g.R_bore, grain_volume_m3=g.V_prop,
                                 casing_volume_m3=g.V_int, volume_factor=g.volume_factor,
                                 casing_mass_kg=g.mass_tank_kg,
                                 implied_burn_rate_mm_s=1e3 * g.implied_burn_rate_mps(p["mp"] / p["mdot"]),
                                 casing_k=g.mass_tank_kg / p["loaded"] if p["loaded"] else 0.0)
        if st.structure_mode == "aggregate_s":
            sr.warnings.append("aggregate structural-factor mode: component masses not computed")
        if p["phases"]:
            sr.warnings.append("parallel burn with strap-on boosters: the single mass ratio of this stage is NOT the "
                               "rocket-equation ratio - see the phase table (Edberg & Costa Fig. 5.21)")
        stage_res.append(sr)

    layouts = {sr.index: sr.layout for sr in stage_res}
    geom = geo.assemble(spec, layouts, paf_len, final_envs, bres.case if bres else None)
    if bres:
        bb = [s for s in geom.booster_segments]
        bres.z0, bres.z1 = (min(s.z0 for s in bb), max(s.z1 for s in bb)) if bb else (0.0, 0.0)
        bres.x_offset_m = geom.booster_x_m
    glom = spec.payload_mass_kg + paf_m + fair_m + sum(s.m_dry_kg + s.m_prop_loaded_kg for s in stage_res) + boost_mass
    dv_ach = sum(s.dv_check_mps for s in stage_res)
    T_lift = stage_res[0].thrust_ref_N + boost_T_sl
    res = VehicleResult(spec=spec, budget=budget, stages=stage_res, payload_mass_kg=spec.payload_mass_kg, paf_mass_kg=paf_m,
                        fairing_mass_kg=fair_m, glom_kg=glom, dv_required_mps=dv_req, dv_achieved_mps=dv_ach,
                        converged=converged, status=status, iterations=it, residual=history[-1]["residual"] if history else float("nan"),
                        history=history, geometry=geom, allocation=dvs, boosters=bres,
                        liftoff_thrust_N=T_lift, liftoff_tw=T_lift / (glom * G0))
    from .mass_properties import build_ledger, event_table
    res.ledger = build_ledger(res)
    res.mass_properties = event_table(res)
    if recovery.recovered(spec):
        res.recovery = recovery.summary(res)
    if recovery.booster_recovery(spec) and bres is not None:
        res.booster_recovery = recovery.booster_summary(res)
    if deorbit.wanted(spec):
        res.deorbit = deorbit.summary(res)
    res.issues = [Issue("WARNING", "INPUT", str(w)) if not isinstance(w, Issue) else w for w in warns] + check_result(res)
    if all_frozen:
        res.issues.insert(0, _all_frozen_verdict(spec, res))
    return res


#: a frozen vehicle within this of the delta-v it needs is taken to reach the orbit, and the payload search stops there
ALL_FROZEN_TOL_MPS = 1.0
#: and it must leave the pad: a lift-off thrust at least this many times its weight (not checked for an air launch)
ALL_FROZEN_MIN_TW = 1.0
_IN_VERDICT = []                       # set while the payload search flies the vehicle, so it does not search again


class _GivenCap(Exception):
    """The payload search is skipped: the caller found the payload (`_all_frozen_verdict(cap_given=...)`)."""


def _all_frozen_verdict(spec, res, cap_given=None):
    """What a vehicle with every stage frozen does: the delta-v it delivers against the delta-v it needs, and the payload
    it lifts to the orbit, as an Issue (INFO when it gets there, ERROR when it falls short) with the payload it lifts as
    a one-click fix.

    The payload is found by flying the frozen vehicle itself (this loop, which settles in two passes when nothing is
    sized) in a secant search, started from performance.payload_capability_kg on its hardware (architecture.pin with
    strap-ons). That estimate keeps its own bookkeeping and was 2 m/s off the loop on the default design with four GEM
    boosters, so a payload it gave was refused when flown. Not raised as an error: the simulated losses settle by
    sizing again and again, and an early guess of the loss may fall short where the settled one does not.

    `cap_given`: the payload found by the caller instead (simulated_loss.size, which flies each trial with its own
    settled losses: this search holds the losses of the payload asked for, and its figure fell 48-64 m/s short in 4 of
    7 cases in the second 2026-12-23 review).
    """
    import copy
    margin = res.dv_achieved_mps - res.dv_required_mps
    if _IN_VERDICT:
        return Issue("INFO", "ALLFROZEN", f"every stage frozen: {round(margin):+,} m/s")
    from . import performance as pf
    m0 = spec.payload_mass_kg

    # A vehicle that cannot leave the pad lifts nothing, however much delta-v its stages hold: the payload is also
    # bounded by a lift-off T/W of 1 (not for an air launch, which is dropped).
    tw_min = None if spec.mission.get("air_launch") else ALL_FROZEN_MIN_TW
    r_of = {}

    def flown_with(m):
        if m not in r_of:
            s = copy.copy(spec)
            s.payload_mass_kg = m
            _IN_VERDICT.append(1)
            try:
                r_of[m] = size_vehicle(s, keep_history=False)
            finally:
                _IN_VERDICT.pop()
        return r_of[m]

    def short_by(m):                   # delta-v to spare with payload m (negative: short)
        r = flown_with(m)
        return r.dv_achieved_mps - r.dv_required_mps

    def tw_cap():                      # the heaviest payload that still leaves the pad
        x = m0
        for _ in range(6):             # the payload enters the lift-off mass about one for one; the adapter follows it
            r = res if x == m0 else flown_with(x)
            spare = r.liftoff_thrust_N / (tw_min * G0) - r.glom_kg
            if abs(spare) < 0.5:
                break
            x = x + spare
            if x <= 0.0:
                return 0.0
        return x

    cap, why = None, ""
    try:
        if cap_given is not None:
            raise _GivenCap()
        try:
            guess = pf.payload_capability_kg(spec, __import__("launch_vehicle.architecture", fromlist=["pin"]).pin(res)
                                             if res.boosters is not None else pf.freeze(res))
        except pf.NoCapability:
            guess = 0.0
        x0, f0 = m0, margin
        x1 = guess if abs(guess - m0) > 1.0 else m0 * (1.05 if margin > 0 else 0.95)
        f1 = short_by(x1)
        for _ in range(12):
            if abs(f1) < 0.5 * ALL_FROZEN_TOL_MPS or f1 == f0:
                break
            x0, f0, x1 = x1, f1, max(0.0, x1 - f1 * (x1 - x0) / (f1 - f0))
            f1 = short_by(x1)
        if x1 <= 0.0 and f1 < 0:
            why = f"{-f1:,.0f} m/s short even with no payload"
        elif abs(f1) < ALL_FROZEN_TOL_MPS:
            cap = x1
        else:
            why = "the payload search did not settle"
    except _GivenCap:
        cap = cap_given
    except (pf.NoCapability, SizingError, ValueError) as ex:
        why = str(ex)
    pad = ""                           # why the payload is less than the delta-v alone would carry
    tw0 = res.liftoff_tw
    m_tw = None
    if tw_min is not None:
        try:
            m_tw = tw_cap()
        except (SizingError, ValueError):
            m_tw = None
    if m_tw is not None and (cap is None or m_tw < cap):
        if m_tw <= 0.0:
            cap, why = None, "nopad"
        elif cap is not None or tw0 < tw_min:
            cap = m_tw
            pad = " (with more it cannot leave the pad: its lift-off T/W would be below 1)"
    from .validation import unfreeze_fix
    unfreeze = [unfreeze_fix(spec.stages[j]) for j in range(len(spec.stages))]
    if cap is not None:                # the figure the sentence gives is the one the button sets
        cap = float(m0) if abs(cap - m0) < 1.0 else float(math.floor(cap))
    lift = (f"it lifts the {m0:,.0f} kg asked for to this orbit, and no more{pad}" if cap is not None and abs(cap - m0) < 1.0 else
            f"it lifts {cap:,.0f} kg to this orbit{pad}" if cap is not None else
            "it could not leave the pad even with no payload" if why == "nopad" else
            f"it cannot be said what payload it lifts to this orbit ({why})")
    set_pl = ([{"label": f"Set the payload to {cap:,.0f} kg", "path": "mission.payload_mass_kg",
                "value": cap}] if cap is not None and abs(cap - m0) >= 1.0 else [])
    if tw_min is not None and tw0 < tw_min:
        return Issue("ERROR", "ALLFROZEN",
                     f"Every stage is frozen, so nothing was sized, and this vehicle cannot leave the pad: its lift-off "
                     f"thrust is {tw0:.2f} of its weight with {m0:,.0f} kg on top. "
                     f"{lift[0].upper() + lift[1:]}. "
                     + ("Add strap-ons" if why == "nopad" else "Lower the payload, add strap-ons")
                     + ", or unfreeze stage 1 to have its thrust sized.", field="mission.payload_mass_kg", options=set_pl + unfreeze)
    if margin < -ALL_FROZEN_TOL_MPS:
        return Issue("ERROR", "ALLFROZEN",
                     f"Every stage is frozen, so nothing was sized, and this hardware does not reach the orbit: it falls "
                     f"{-margin:,.0f} m/s short, delivering {res.dv_achieved_mps:,.0f} m/s of the "
                     f"{res.dv_required_mps:,.0f} m/s the mission needs with {m0:,.0f} kg on top. "
                     f"{lift[0].upper() + lift[1:]}. Lower the payload, add strap-ons, or unfreeze a stage to have it "
                     "sized for the mission.", field="mission.payload_mass_kg", options=set_pl + unfreeze)
    return Issue("INFO", "ALLFROZEN",
                 f"Every stage is frozen, so nothing was sized: the vehicle is flown as built. It delivers "
                 f"{res.dv_achieved_mps:,.0f} m/s against the {res.dv_required_mps:,.0f} m/s this mission needs "
                 f"({round(margin):+,} m/s), and {lift}"
                 + ("." if cap is None or abs(cap - m0) < 1.0
                    else f", {round(cap - m0):+,} kg on the {m0:,.0f} kg asked for."),
                 field="mission.payload_mass_kg", options=set_pl or None)
