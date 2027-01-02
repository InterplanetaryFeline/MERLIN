"""Optional optimisation mode - separate from the converged sizing solution.

Searches the stage delta-v allocation (the free design variables of a serial stack at fixed stage count,
propellants, diameters and structural model). Each objective evaluation is a full converged sizing. The
result is a LOCAL optimum inside the stated bounds; global optimality is NOT claimed. Stage count and
propellant combinations are compared by evaluating explicitly supplied configurations (compare_designs),
never by implicit search.

WHY THERE IS AN EXPLORATION PHASE, which is the part worth understanding.

The first version went straight to a local search from the equal split. On a two-stage vehicle that works.
On `examples/example_3stage_leo.yaml` it FAILED SILENTLY: the equal split does not size at all, every
neighbouring point in the simplex is equally infeasible, so the search saw a flat penalty, gave up after 11
evaluations and returned the equal split it started from - reporting it as the optimum. The GUI then wrote
that worse split into the user's design. A random multi-start finds 338,329 kg against the design's own
355,389 kg, so the answer was there to be found; nothing was looking in the right place.

The lesson is structural, not a tuning problem. A launch vehicle's feasible region in the staging simplex is
a narrow band - most splits ask some stage for more delta-v than it can carry - and a local search started
outside it has no gradient to follow, because "infeasible" is one flat value however far outside you are.
So the search now SAMPLES the simplex first, keeps the feasible points, and refines from the best of them.
That is also what the MDO literature does for the same reason (Balesdent 2011, App. B.1, measured a 10 %
success rate for a local search started at random on this problem; our own measurement is in ACCURACY.md).

THRUST-TO-WEIGHT (vehicle.optimise_thrust_to_weight, SUPPLEMENTARY - Edberg & Costa give the mass and loss relations,
not this search). When asked, each stage whose thrust follows from a T/W joins the search as one more variable, bounded
by vehicle.tw_liftoff_range for the first stage and vehicle.tw_upper_range for the others. More thrust is heavier
engines, gimbals and thrust structure (Table 8.9 scales with thrust); less is longer burns and larger losses. With
Edberg & Costa's loss regression T/W reaches the losses only through the total ascent time, so the simulated loss model, which
flies each candidate, is the one that makes the answer mean something; the validation says so. A stage with a fixed
thrust (a real engine, or a thrust typed in) keeps it.

With T/W free, the burnout acceleration limit (constraints.max_accel_g) BINDS: a candidate whose stage exceeds it is
ranked with the vehicles that carry a validation error, below every one that respects it. Without it the search ran to
lift-off T/W of 2.2-2.5 and 8-9 g at burnout, because the mass model charges thrust only through engine, gimbal and
thrust-structure mass and nothing else stops it. With the split alone the limit stays a warning, as it always was, so
the split optimum and the accuracy figures measured for it do not move.

With the simulated losses the maximum dynamic pressure binds as well (constraints.max_dynamic_pressure_Pa): every
candidate's peak is interpolated from the flights, like its losses, and one over the limit is ranked the same way. More
thrust low in the atmosphere is more speed in dense air. With Edberg & Costa's losses nothing is flown, so there is no peak to
check, and the result says so. The same goes for the air loads: each flight's peak q-alpha in the design's winds
(constraints.max_q_alpha_Pa_deg; the gust angle atan(wind / v) the Loads analysis uses) binds in the same way.

OBJECTIVES are normalised before the penalties are added. The three objectives have wildly different scales
- kilograms, dollars, kilograms of payload - so a fixed penalty of 1e9 that sits above GLOM sits BELOW a
development cost, and the ordering silently inverts. Everything the search sees is divided by the baseline
value first, so a penalty of 1e3 means the same thing whatever is being minimised.
"""
from __future__ import annotations
import math
import re
import copy
import numpy as np
from scipy.optimize import minimize_scalar, minimize
from .convergence import size_vehicle, SizingError
from .validation import InputError

PENALTY = 1e12

#: Penalties on the NORMALISED objective (value / baseline ~ 1), one per rung of the feasibility ladder, so
#: the search always prefers a feasible design to an error-carrying one and an error-carrying one to a
#: vehicle that would not size - while still ordering within each rung by the objective itself.
PENALTY_ERRORS = 1e3          # sized and converged, but validation reports an ERROR
PENALTY_NO_CONVERGE = 1e4     # sized, did not converge
PENALTY_NO_SIZE = 1e5         # refused to size at all
#: ERRORs no split can change, so they do not make a split infeasible: a booster's length follows its own propellant,
#: an input, and with a booster length limit every split was counted infeasible and the design's own split sized
#: instead (Delta II +26 %, review/REVIEW_9.md B1). They are still reported on the result.
SPLIT_BLIND_ERRORS = ("BOOSTLEN",)
#: length limits a split can meet or miss: a search that finds no split names them rather than saying the vehicle
#: "cannot fly this mission"
LENGTH_LIMIT_ERRORS = ("STAGELEN", "VEHLEN")


def _split_errors(res):
    return [i for i in res.issues if i.level == "ERROR" and i.code not in SPLIT_BLIND_ERRORS]

#: Exploration is adaptive: sample in batches until there are enough feasible points to seed the local
#: searches, then stop. An easy two-stage vehicle finds its feasible band almost immediately and should not
#: pay for two hundred sizings; a vehicle whose feasible band is narrow keeps looking until the cap. The cap
#: is what a hard case costs - 200 sizings, about 7 s - and the floor is what an easy one costs.
DEFAULT_SAMPLES = 200         # cap on exploration points
SAMPLE_BATCH = 25
ENOUGH_FEASIBLE = 12          # feasible points that make further sampling unlikely to change the answer
DEFAULT_STARTS = 4
DEFAULT_SEED = 20260101

OBJECTIVES = ("glom", "cost", "payload")


def _glom(spec, fractions):
    """GLOM for one allocation, or PENALTY. Kept for `staging_sweep` and `glom_for_fractions`, which want a
    single number per point and do not care about the feasibility ladder."""
    ev = evaluate(spec, fractions, "glom")
    return ev["glom_kg"] if ev["rung"] == 0 and ev["glom_kg"] else PENALTY


def tw_stages(spec) -> list:
    """Indices (0-based) of the stages whose thrust follows from a thrust-to-weight ratio, the only ones whose T/W is
    free: a liquid stage with a T/W and no fixed thrust, a solid in T/W mode."""
    out = []
    for i, st in enumerate(spec.stages):
        p = st.prop_system
        if getattr(st, "frozen", None):
            continue                        # a frozen stage's thrust is part of its fixed hardware
        if st.is_solid:
            if getattr(p, "thrust_mode", None) == "tw_ignition" and getattr(p, "tw_ignition", None):
                out.append(i)
        elif getattr(p, "tw_ignition", None) is not None:
            out.append(i)
    return out


def tw_bounds(spec, idx: list) -> list:
    """(lo, hi) for each free stage: the lift-off range for stage 1 (never below the design's own minimum lift-off
    T/W), the upper-stage range for the rest."""
    lo1, hi1 = (getattr(spec, "tw_liftoff_range", None) or (1.2, 2.5))
    lou, hiu = (getattr(spec, "tw_upper_range", None) or (0.5, 1.5))
    floor = float((spec.constraints or {}).get("min_tw_liftoff", 0.0) or 0.0)
    out = []
    for i in idx:
        lo, hi = (max(float(lo1), floor), float(hi1)) if i == 0 else (float(lou), float(hiu))
        out.append((lo, max(hi, lo + 1e-6)))
    return out


def struct_factors(spec, fractions, tw) -> dict:
    """{stage: factor on its tank and unpressurised-structure relations} when the structure follows the flight loads
    (tick box, simulated losses): the shells' required thickness against the design as entered, interpolated from the
    flights. Empty otherwise."""
    m = spec.mission.get("simulated_loss_map")
    if m is None or not hasattr(m, "value") or tw is None or "structure" not in set(getattr(spec, "tw_bind", ())):
        return {}
    out = {}
    for k in range(1, len(spec.stages) + 1):
        v = m.value(f"struct_f{k}", list(fractions), tw)
        if v:
            out[k] = max(0.3, min(3.0, v))
    return out


def tw_of(spec, idx: list) -> list:
    return [float(spec.stages[i].prop_system.tw_ignition) for i in idx]


def with_tw(spec, idx: list, tw):
    """A copy of the design with these stages' T/W set; `tw=None` leaves the design as it is."""
    if tw is None or not idx:
        return spec
    s = copy.deepcopy(spec)
    for i, v in zip(idx, tw):
        s.stages[i].prop_system.tw_ignition = float(v)
    return s


def _sized(spec, fractions, tw=None, why: list | None = None):
    """Size the vehicle for one delta-v allocation (and, when given, one T/W per free stage). Returns the result, or
    None if it would not size; then the refusal's message is appended to `why`, when given."""
    idx = tw_stages(spec) if tw is not None else []
    s = copy.deepcopy(with_tw(spec, idx, tw))
    s.dv_mode, s.dv_fractions, s.dv_fixed = "fractions", list(fractions), None
    flown = spec.mission.get("simulated_loss_map")
    if flown is not None:
        s.mission["simulated_loss_mps"] = flown(list(fractions), tw)
        for k, f in struct_factors(spec, fractions, tw).items():
            s.stages[k - 1].structure_mass_factor *= f
    try:
        return size_vehicle(s, keep_history=False)
    except (SizingError, InputError) as ex:
        if why is not None:
            why.append(str(ex))
        return None


def reason(message: str) -> str:
    """A sizing refusal in a form that groups: the same cause at two splits reads the same, so the search can count
    them. The tank that is too wide for what it holds gets its own wording, because the split, not the tank, is what
    the search changed."""
    import re
    m = str(message or "")
    if "TOO WIDE FOR WHAT IT HOLDS" in m:
        st = re.search(r"stage (\d+)", m)
        return (f"stage {st.group(1) if st else '?'}'s tanks are too wide for the propellant that split gives it "
                "(the domes leave no barrel)")
    for lead in ("the converged design is infeasible: ", "sizing failed before any usable iteration: "):
        m = m.replace(lead, "")
    m = re.sub(r"^infeasible design at iteration \d+: ", "", m)
    m = re.sub(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+|\d{3,}", "…", m)
    return m.split(". ")[0][:160] or "the vehicle would not size"


def _cost_usd(res) -> float | None:
    """DEVELOPMENT cost, and deliberately not cost per flight.

    The development CERs are mass-driven (Fig. 17.16, effort ~ dry mass^0.555 per stage) and respond to the split.
    The cost per flight now responds too, but it also depends on launch rate and production run, which are
    assumptions rather than properties of the vehicle, so development is what `cost` means here.

    Worth knowing before choosing it: the development-cost optimum is NOT the GLOM optimum. On the shipped
    default, minimum GLOM is near a 35/65 split and minimum development cost near 53/47, because the sum of
    per-element powers of mass is not minimised by minimising the total. That is a real trade, not an error.
    """
    from . import cost as _cost
    try:
        return float(_cost.estimate(res).development_usd) or None
    except Exception:                                        # noqa: BLE001 - costing must not kill a search
        return None


def _payload_at_glom_cap(spec, fractions, cap_kg: float, tol_kg: float = 1.0, max_iter: int = 24, tw=None):
    """The largest payload this allocation can carry without the vehicle exceeding `cap_kg` of lift-off mass.

    GLOM rises monotonically with payload at a fixed allocation, so a bisection is enough. This is what
    "maximise payload" has to mean here: the tool sizes a vehicle TO a payload, so payload is only a free
    quantity once something else is held fixed, and the honest thing to hold fixed is the lift-off mass.
    """
    lo_p, hi_p = 0.0, max(spec.payload_mass_kg * 4.0, 1.0)
    best = None
    r0 = _sized(_with_payload(spec, hi_p), fractions, tw)
    if r0 is not None and r0.converged and r0.glom_kg <= cap_kg:
        return hi_p, r0                                      # the cap does not bind inside the bracket
    for _ in range(max_iter):
        mid = 0.5 * (lo_p + hi_p)
        r = _sized(_with_payload(spec, mid), fractions, tw)
        if r is not None and r.converged and r.glom_kg <= cap_kg:
            best, lo_p = (mid, r), mid
        else:
            hi_p = mid
        if hi_p - lo_p < tol_kg:
            break
    return best if best else (None, None)


def _with_payload(spec, payload_kg: float):
    s = copy.deepcopy(spec)
    s.payload_mass_kg = float(payload_kg)
    return s


def _over_accel(res, limit_g):
    """(worst burnout acceleration over the limit, as a fraction of it, and the message), or (0, None)."""
    if not limit_g:
        return 0.0, None
    worst = max(res.stages, key=lambda st: st.accel_max_g)
    # a hair inside the limit, so the optimum that hugs it does not trip the validation's own (strict) check
    over = worst.accel_max_g / (0.998 * limit_g) - 1.0
    if over <= 0.0:
        return 0.0, None
    return over, f"stage {worst.index} burns out at {worst.accel_max_g:.1f} g, over the {limit_g:g} g limit"


def _over_q(spec, fractions, tw, limit_pa, limit_qa=None):
    """(how far the flown peaks are over their limits, as a fraction, and the message), or (0, None) - the peak dynamic
    pressure and, when given, the peak q-alpha in the design's winds, both interpolated from the flights of the
    simulated losses; nothing when there are none."""
    m = spec.mission.get("simulated_loss_map")
    if m is None or not hasattr(m, "max_q"):
        return 0.0, None
    over, msgs = 0.0, []
    q = m.max_q(list(fractions), tw) if limit_pa else None
    if q is not None and q > 0.998 * limit_pa:
        over += q / (0.998 * limit_pa) - 1.0
        msgs.append(f"peak dynamic pressure about {q / 1e3:,.1f} kPa, over the {limit_pa / 1e3:,.1f} kPa limit")
    qa = m.max_qalpha(list(fractions), tw) if (limit_qa and hasattr(m, "max_qalpha")) else None
    if qa is not None and qa > 0.998 * limit_qa:
        over += qa / (0.998 * limit_qa) - 1.0
        msgs.append(f"peak q-alpha in the design's winds about {qa:,.0f} Pa deg, over the {limit_qa:,.0f} Pa deg limit")
    return (over, "; ".join(msgs)) if over > 0 else (0.0, None)


def evaluate(spec, fractions, objective: str = "glom", glom_cap_kg: float | None = None, tw=None,
             accel_limit_g: float | None = None, q_limit_pa: float | None = None,
             qalpha_limit: float | None = None) -> dict:
    """One point of the search: size the vehicle and say how good and how legal it is.

    `rung` is the feasibility ladder - 0 feasible, 1 sized with validation ERRORs, 2 did not converge, 3
    would not size - and `value` is the quantity being MINIMISED (payload is negated). Both are reported
    raw; the normalisation and the penalties happen in the search, which knows the baseline.
    """
    if objective not in OBJECTIVES:
        raise InputError(f"objective must be one of {OBJECTIVES}, not {objective!r}")

    if objective == "payload":
        if not glom_cap_kg:
            raise InputError("maximising payload needs a lift-off mass to hold it under (glom_cap_kg)")
        payload, res = _payload_at_glom_cap(spec, fractions, glom_cap_kg, tw=tw)
        if res is None:
            return dict(fractions=list(fractions), tw=tw, rung=3, value=None, glom_kg=None, payload_kg=None,
                        cost_usd=None, errors=[], why="no payload at all fits under the lift-off mass cap")
        errs = _split_errors(res)
        over, msg = _over_accel(res, accel_limit_g)
        oq, mq = _over_q(spec, fractions, tw, q_limit_pa, qalpha_limit)
        over, msg = over + oq, "; ".join(x for x in (msg, mq) if x) or None
        return dict(fractions=list(fractions), tw=tw, rung=1 if (errs or over) else 0,
                    value=-payload * (1.0 - over) if over else -payload,
                    glom_kg=res.glom_kg, payload_kg=payload, cost_usd=None,
                    errors=[f"{i.code}: {i.message}" for i in errs] + ([msg] if msg else []),
                    accel_max_g=max(st.accel_max_g for st in res.stages),
                    why=msg or ("" if not errs else "validation error " + ", ".join(sorted({i.code for i in errs}))))

    refusal = []
    res = _sized(spec, fractions, tw, refusal)
    if res is None:
        return dict(fractions=list(fractions), tw=tw, rung=3, value=None, glom_kg=None, payload_kg=None,
                    cost_usd=None, errors=[], why=reason(refusal[0]) if refusal else "the vehicle would not size")
    if not res.converged:
        return dict(fractions=list(fractions), tw=tw, rung=2, value=None, glom_kg=res.glom_kg, payload_kg=None,
                    cost_usd=None, errors=[], why="the sizing loop did not converge")
    errs = _split_errors(res)
    value = res.glom_kg if objective == "glom" else _cost_usd(res)
    if value is None:
        return dict(fractions=list(fractions), tw=tw, rung=2, value=None, glom_kg=res.glom_kg, payload_kg=None,
                    cost_usd=None, errors=[], why="the cost model could not price this vehicle")
    over, msg = _over_accel(res, accel_limit_g)
    oq, mq = _over_q(spec, fractions, tw, q_limit_pa, qalpha_limit)
    over, msg = over + oq, "; ".join(x for x in (msg, mq) if x) or None
    # an acceleration over the limit is ranked with the errors, still ordered by how far over, so a search that strays
    # past the limit is pulled back towards it
    return dict(fractions=list(fractions), tw=tw, rung=1 if (errs or over) else 0,
                value=value * (1.0 + over) if over else value, glom_kg=res.glom_kg,
                payload_kg=spec.payload_mass_kg, cost_usd=value if objective == "cost" else None,
                errors=[f"{i.code}: {i.message}" for i in errs] + ([msg] if msg else []),
                accel_max_g=max(st.accel_max_g for st in res.stages),
                why=msg or ("" if not errs else "validation error " + ", ".join(sorted({i.code for i in errs}))))


def _simplex_samples(n_stages: int, n: int, lo: float, hi: float, rng) -> list:
    """Points spread over the allocation simplex, inside the per-stage bounds.

    A Dirichlet(1,...,1) draw is uniform on the simplex, which is what "sample the possibilities" should
    mean. Draws that fall outside [lo, hi] on any stage are redrawn rather than clipped, because clipping
    piles samples up on the bound and makes the edge look more interesting than it is.
    """
    out, guard = [], 0
    while len(out) < n and guard < 60 * n:
        guard += 1
        f = rng.dirichlet(np.ones(n_stages))
        if all(lo <= x <= hi for x in f):
            out.append([float(x) for x in f])
    return out


def _to_simplex(v, n_stages: int) -> list:
    e = np.exp(np.clip(v, -6, 6))
    return [float(x) for x in np.append(e, 1.0) / (e.sum() + 1.0)]


def _from_simplex(fr) -> np.ndarray:
    f = np.clip(np.asarray(fr, dtype=float), 1e-9, None)
    return np.log(f[:-1] / f[-1])


def optimize_dv_split(spec, lo: float = 0.05, hi: float = 0.95, objective: str = "glom",
                      samples: int = DEFAULT_SAMPLES, starts: int = DEFAULT_STARTS,
                      seed: int = DEFAULT_SEED, glom_cap_kg: float | None = None, optimise_tw: bool | None = None,
                      **_ignored) -> dict:
    """Search the stage delta-v allocation for the best `objective`.

    Explore then refine: sample the simplex, keep what is feasible, run a local search from the best few.
    The spread across those searches is reported rather than hidden, because it is the only honest evidence
    about whether the answer is a local optimum or THE optimum, and this returns a local one.
    """
    N = len(spec.stages)
    if N == 1:
        raise InputError("nothing to optimise for a single stage")
    if objective not in OBJECTIVES:
        raise InputError(f"objective must be one of {OBJECTIVES}, not {objective!r}")
    m = spec.mission
    if optimise_tw is None:
        optimise_tw = bool(getattr(spec, "optimise_tw", False))
    idx = tw_stages(spec) if optimise_tw else []
    bounds = tw_bounds(spec, idx)
    K = len(idx)
    if m.get("loss_model") == "simulated" and m.get("simulated_loss_map") is None and m.get("simulated_loss_mps") is None:
        from . import simulated_loss
        return simulated_loss.optimise_split(spec, optimize_dv_split, lo=lo, hi=hi, objective=objective, samples=samples,
                                             starts=starts, seed=seed, glom_cap_kg=glom_cap_kg, optimise_tw=optimise_tw,
                                             tw_idx=idx, tw_bounds=bounds)
    rng = np.random.default_rng(seed)
    # with T/W in the search the space has more dimensions, so it is sampled harder before it is refined
    if K:
        samples = int(samples * (1 + 0.5 * K))
    base_tw = [min(max(v, b[0]), b[1]) for v, b in zip(tw_of(spec, idx), bounds)] if K else None
    # with T/W free, the burnout acceleration limit binds (see the module notes); with the split alone it does not
    binds = set(getattr(spec, "tw_bind", ("acceleration", "dynamic_pressure", "q_alpha")))   # the user's tick boxes
    accel_limit = (float((spec.constraints or {}).get("max_accel_g") or 0.0) or None) \
        if (K and "acceleration" in binds) else None
    flown_map = m.get("simulated_loss_map")
    q_limit = (float((spec.constraints or {}).get("max_dynamic_pressure_Pa") or 0.0) or None) \
        if (K and "dynamic_pressure" in binds and flown_map is not None and hasattr(flown_map, "max_q")) else None
    qa_limit = (float((spec.constraints or {}).get("max_q_alpha_Pa_deg") or 0.0) or None) \
        if (K and "q_alpha" in binds and flown_map is not None and hasattr(flown_map, "max_qalpha")) else None

    def to_tw(z):
        return [b[0] + (b[1] - b[0]) / (1.0 + math.exp(-float(np.clip(x, -30, 30)))) for x, b in zip(z, bounds)]

    def from_tw(tw):
        out = []
        for v, b in zip(tw, bounds):
            u = min(max((v - b[0]) / (b[1] - b[0]), 1e-6), 1 - 1e-6)
            out.append(math.log(u / (1 - u)))
        return out

    # Maximising payload is only meaningful with something held fixed, and the honest thing to hold fixed is
    # the lift-off mass the design already has: "the same rocket, carrying as much as it can". Settle that
    # BEFORE the baseline is evaluated, because the baseline evaluation needs it too.
    if objective == "payload" and not glom_cap_kg:
        base_sized = _sized(spec, list(spec.dv_fractions)) if spec.dv_fractions else None
        glom_cap_kg = base_sized.glom_kg if base_sized is not None else None
        if not glom_cap_kg:
            raise InputError("maximising payload needs a lift-off mass cap, and the current design does not "
                             "size, so there is no mass to hold it to. Give glom_cap_kg explicitly.")

    # the design as it stands, which is both the thing to beat and the scale everything is measured in
    baseline = evaluate(spec, list(spec.dv_fractions), objective, glom_cap_kg, base_tw, accel_limit, q_limit, qa_limit) \
        if spec.dv_mode == "fractions" and spec.dv_fractions else None

    n_eval = 0

    def look(fr, tw=None):
        nonlocal n_eval
        n_eval += 1
        return evaluate(spec, fr, objective, glom_cap_kg, tw if K else None, accel_limit, q_limit, qa_limit)

    # ---- explore: find the feasible band before trying to walk down it, in batches so that an easy
    # vehicle stops early and a hard one keeps looking up to the cap
    seen = [baseline] if baseline else []
    feasible = [e for e in seen if e["rung"] == 0 and e["value"] is not None]
    drawn = 0
    while drawn < samples and len(feasible) < ENOUGH_FEASIBLE:
        batch = min(SAMPLE_BATCH, samples - drawn)
        pts = _simplex_samples(N, batch, lo, hi, rng)
        if not pts:
            break
        drawn += len(pts)
        for f in pts:
            e = look(f, [float(rng.uniform(b[0], b[1])) for b in bounds] if K else None)
            seen.append(e)
            if e["rung"] == 0 and e["value"] is not None:
                feasible.append(e)
    if not feasible:
        why = {}
        for e in seen:
            why[e["why"]] = why.get(e["why"], 0) + 1
        top = max(why, key=why.get) if why else ""
        # an input check stopping most splits (ENGFIT: the nozzles do not fit) is not the mission: the note said "a
        # vehicle that cannot fly this mission" over a design that sized and reached orbit at its own split, and wrote
        # the reasons as "67x …" (review round 45, R1)
        check = re.match(r"validation error ([A-Z0-9_]+)", top)
        shape = not check and "too wide for the propellant" in top
        counts = "; ".join(f"in {v} of the {len(seen)} splits tried: {k}" for k, v in sorted(why.items(), key=lambda kv: -kv[1]))
        counts = counts[:1].upper() + counts[1:]
        dots = " (… stands for a number that differs from split to split)" if any("…" in k for k in why) else ""
        return dict(fractions=list(spec.dv_fractions) if spec.dv_fractions else [1.0 / N] * N,
                    glom_kg=None, baseline_glom_kg=(baseline or {}).get("glom_kg"), evaluations=n_eval,
                    success=False, objective=objective, starts=[], spread_rel=None, active_constraints=[],
                    note=("No allocation of the delta-v between these stages produces a vehicle that sizes, "
                          f"out of {len(seen)} tried. "
                          + (("Every split tried breaks a length limit: no split keeps every stage and the vehicle "
                              "within its limit. Raising the limit, or widening the stage, lets more splits size. ")
                             if why and all(any(c in k for c in LENGTH_LIMIT_ERRORS) for k in why) else
                             (f"The commonest reason is an input check, {check.group(1)}, not the mission: fix what it "
                              "names (its own fix is on the Checks tab), and the search has splits to try. ")
                             if check else
                             ("The commonest reason is the stages' geometry, not the mission: a tank too wide for the "
                              "propellant a split gives it. ")
                             if shape else
                             "No split the search tried sizes, so with these stages this mission is out of reach as "
                             "specified. " + ("A length limit is among the reasons too. "
                                              if any(c in k for k in why for c in LENGTH_LIMIT_ERRORS) else ""))
                          + counts + dots
                          + (". A tank too wide for its propellant is a property of the splits the search tried, "
                             "not only of your own: narrowing that stage's tanks (tank.diameter_m) or flattening its "
                             "domes (tank.dome_aspect_ratio) lets more of the splits size"
                             if any("too wide for the propellant" in k for k in why) else "")))

    # the scale everything is judged on: the baseline if it is usable, otherwise the best sample
    ref = abs(baseline["value"]) if (baseline and baseline["rung"] == 0 and baseline["value"]) \
        else abs(min(feasible, key=lambda e: e["value"])["value"])
    ref = ref or 1.0

    def scalar(v):
        e = look(_to_simplex(v[:N - 1], N), to_tw(v[N - 1:]) if K else None)
        if e["rung"] == 0:
            return e["value"] / ref
        rung_penalty = {1: PENALTY_ERRORS, 2: PENALTY_NO_CONVERGE, 3: PENALTY_NO_SIZE}[e["rung"]]
        # still ordered by the objective within a rung where there is one, so the search can climb back out
        return rung_penalty + (e["value"] / ref if e["value"] is not None else 0.0)

    # ---- refine: a local search from each of the best few feasible samples
    feasible.sort(key=lambda e: e["value"])
    seeds, used = [], []
    for e in feasible:
        key = list(e["fractions"]) + [t / 5.0 for t in (e.get("tw") or [])]
        if any(len(key) == len(s) and np.allclose(key, s, atol=0.02) for s in used):
            continue                                        # do not spend a start on a near-duplicate
        used.append(key)
        seeds.append(e)
        if len(seeds) >= max(1, starts):
            break

    runs = []
    for e in seeds:
        x0 = np.concatenate([_from_simplex(e["fractions"]), from_tw(e["tw"]) if K else []])
        res = minimize(scalar, x0, method="Nelder-Mead",
                       options=dict(xatol=1e-4, fatol=1e-4, maxiter=400 + 200 * K))
        fr = _to_simplex(res.x[:N - 1], N)
        got = look(fr, to_tw(res.x[N - 1:]) if K else None)
        if got["rung"] == 0 and got["value"] is not None:
            runs.append(got)
        else:
            runs.append(e)                                  # the search wandered out; keep where it started

    best = min(runs + feasible, key=lambda e: e["value"])
    # the next-best distinct points, best first: apply_optimum steps back towards them when the optimum, sized in full,
    # turns out to sit just past a wall the search could only see through interpolated losses
    candidates, keys = [], []
    for e in sorted(runs + feasible, key=lambda e: e["value"]):
        key = list(e["fractions"]) + [t / 5.0 for t in (e.get("tw") or [])]
        if any(len(key) == len(q) and np.allclose(key, q, atol=2e-3) for q in keys):
            continue
        keys.append(key)
        candidates.append(dict(fractions=list(e["fractions"]), tw=list(e["tw"]) if (K and e.get("tw")) else None,
                               structure_factors=struct_factors(spec, e["fractions"], e.get("tw")) if K else {}))
        if len(candidates) >= 12:
            break
    vals = sorted(r["value"] for r in runs)
    spread = (vals[-1] - vals[0]) / abs(vals[0]) if len(vals) > 1 and vals[0] else 0.0

    # ---- what the optimum is pressed against, which is the engineering answer: a number alone does not
    # tell you what to change. Reported as a DIFFERENCE against the design the user started from, because
    # the warnings a design already carried are properties of that design and not of the optimisation -
    # listing them here would bury the one new constraint under housekeeping the user has already seen.
    final = _sized(spec if objective != "payload" else _with_payload(spec, best["payload_kg"]),
                   best["fractions"], best.get("tw") if K else None)
    base_codes = set()
    if baseline:
        b = _sized(spec, list(spec.dv_fractions), base_tw) if spec.dv_fractions else None
        if b is not None:
            base_codes = {i.code for i in b.issues if i.level in ("ERROR", "WARNING")}
    active = []
    if final is not None:
        active = [f"{i.code}: {i.message}" for i in final.issues
                  if i.level in ("ERROR", "WARNING") and i.code not in base_codes][:8]

    base_val = baseline["value"] if (baseline and baseline["value"] is not None) else None
    gain = (base_val - best["value"]) / abs(base_val) if base_val else None
    at_bound = []
    if accel_limit and best.get("accel_max_g") and best["accel_max_g"] >= 0.98 * accel_limit:
        # an engine that can throttle holds the limit by easing off, which is not the limit holding the T/W down
        can_throttle = all((not spec.stages[i].is_solid) and float(getattr(spec.stages[i].prop_system, "throttle_min", 1.0)
                                                                     or 1.0) < 1.0 for i in idx)
        at_bound.append(f"the engines throttle to hold the burnout acceleration limit ({accel_limit:g} g)" if can_throttle
                        else f"the burnout acceleration limit ({accel_limit:g} g) binds: the T/W is held down by it")
    best_q = flown_map.max_q(best["fractions"], best.get("tw")) if q_limit else None
    if q_limit and best_q and best_q >= 0.98 * q_limit:
        at_bound.append(f"the dynamic-pressure limit ({q_limit / 1e3:,.0f} kPa) binds: the T/W is held down by it")
    best_qa = flown_map.max_qalpha(best["fractions"], best.get("tw")) if qa_limit else None
    if qa_limit and best_qa and best_qa >= 0.98 * qa_limit:
        at_bound.append(f"the q-alpha limit ({qa_limit:,.0f} Pa deg in the design's winds) binds: the T/W is held down by it")
    off = [n for k, n in (("acceleration", "the acceleration limit"), ("dynamic_pressure", "the dynamic-pressure limit"),
                          ("q_alpha", "the q-alpha limit")) if k not in binds]
    best_sf = struct_factors(spec, best["fractions"], best.get("tw")) if K else {}
    if best_sf:
        at_bound.append("the structure follows the flight loads: " + ", ".join(
            f"stage {k} x{f:.2f}" for k, f in best_sf.items()) + " on its relation mass, against the design as entered")
    q_note = ("" if not K else
              (" The maximum dynamic pressure and q-alpha were not checked: with Edberg & Costa's losses nothing is flown."
               if flown_map is None else "")
              + (f" Not held in the search, as chosen: {', '.join(off)}." if off else ""))
    for i, (v, b) in enumerate(zip(best.get("tw") or [], bounds)):
        if min(v - b[0], b[1] - v) < 0.01 * (b[1] - b[0]):
            at_bound.append(f"stage {idx[i] + 1} T/W is at its {'lower' if v - b[0] < b[1] - v else 'upper'} bound "
                            f"({b[0]:.2f}-{b[1]:.2f}): the optimum may lie beyond it")
    return dict(
        fractions=best["fractions"],
        tw=best.get("tw") if K else None,
        tw_stages=[i + 1 for i in idx],
        tw_bounds=bounds if K else None,
        accel_limit_g=accel_limit,
        accel_max_g=best.get("accel_max_g"),
        q_limit_pa=q_limit,
        max_q_pa=best_q,
        qalpha_limit=qa_limit,
        max_qalpha=best_qa,
        structure_factors=best_sf or None,
        baseline_tw=base_tw,
        tw_at_bound=at_bound,
        glom_kg=best["glom_kg"],
        baseline_glom_kg=(baseline or {}).get("glom_kg"),
        objective=objective,
        objective_value=best["value"] if objective != "payload" else -best["value"],
        baseline_objective_value=(base_val if objective != "payload" or base_val is None else -base_val),
        payload_kg=best.get("payload_kg"),
        cost_usd=best.get("cost_usd"),
        improvement_rel=gain,
        evaluations=n_eval,
        feasible_samples=len(feasible),
        samples=len(seen),
        starts=[r["value"] if objective != "payload" else -r["value"] for r in runs],
        spread_rel=spread,
        active_constraints=active,
        candidates=candidates,
        success=True,
        note=(f"Local optimum of {objective} over the stage delta-v allocation"
              + (f" and the thrust-to-weight of stage{'s' if K > 1 else ''} {', '.join(str(i + 1) for i in idx)}" if K else "")
              + f", from {len(seeds)} start(s) "
              f"chosen out of {len(feasible)} feasible points in {len(seen)} sampled. Stage count, "
              f"propellants, diameters and the structural model are fixed. "
              + " ".join(s_ + "." for s_ in at_bound) + (" " if at_bound else "")
              + (f"The {len(runs)} searches agreed to within {100 * spread:.2f} %. " if len(runs) > 1 else "")
              + "This is a local optimum, not a global one." + q_note))


def apply_optimum(spec, verify: bool = True, **kw):
    """If this design asks to be optimised, return a copy whose delta-v split IS the optimum.

    WHY THIS EXISTS. The optimiser used to run as a study: the report printed an optimal split and the GLOM
    it would give, next to a vehicle sized from the user's own split. Two different rockets in one document,
    and the better one existed only as a footnote - to act on it you had to read the number off the report
    and type it back into the design by hand. Anyone who did not do that was reading a lift-off mass for a
    staging decision the report had already told them was not the best one.

    With `vehicle.optimise_dv_split` set, the allocation is replaced BEFORE sizing, so the mass, the
    geometry, the loads, the drawing and the cost all describe the same vehicle as the split that is shown.
    The user's own split is not lost - it is returned in the note as `was`, and the design file on disk is
    untouched until they save.

    Returns (spec_to_size, note_or_None). The note is what the interface tells the user, because silently
    changing someone's staging decision would be worse than not offering the option at all.
    """
    if not getattr(spec, "optimise_dv", False):
        return spec, None
    if len(spec.stages) < 2:
        return spec, {"applied": False, "why": "a single-stage vehicle has no allocation to optimise"}
    # An input refused whatever the split (a latitude past the pole) was tried at 201 splits and then reported as "the
    # optimiser could not apply" (found checking the second 2026-12-23 review's fixes). Refusals that name only the
    # split are left to the search, which replaces it.
    from .validation import validate_spec, InputError as _IE
    try:
        validate_spec(spec)
    except _IE as ex:
        # the allocation mode is not the split: 'FIXED' was passed to the search, which set it to 'fractions', so it sized
        # without a word (review round 66)
        if any(not str(f).startswith("vehicle.dv_") or str(f) == "vehicle.dv_allocation_mode"
               for f in (getattr(ex, "fields", None) or [getattr(ex, "field", None)])):
            return spec, None
    from . import recovery
    if recovery.booster_needs_flight(spec):
        # landing strap-ons: their landing is flown once at the design's own split and held while the split is searched
        # (a booster is dropped at much the same speed whatever the split above it), then flown again at the optimum
        try:
            k = (size_vehicle(spec, keep_history=False).spec.boosters.recovery or {}).get("ratio")
        except Exception:                                       # noqa: BLE001 - the search may find a split that lands
            k = None
        s, note = apply_optimum(recovery.with_booster_ratio(spec, k or recovery.booster_shares(spec.boosters)[0]), verify, **kw)
        if not (note or {}).get("applied"):
            return spec, note
        s = recovery.with_booster_ratio(s, None)
        if verify and k is not None:
            # the optimum was found with the landing held at the own split's ratio; flown at the optimum, the landing
            # can take more: Soyuz with boosters returning to the pad sized at its own 57 / 43 % and was refused at
            # the 31 / 69 % found that way, and every fix offered was refused again (review/REVIEW_30.md D1, case 43).
            # It is sized once as run_sizing will size it, and where it is refused the design's own split is kept
            try:
                size_vehicle(s, keep_history=False)
            except (InputError, SizingError) as ex:
                pct = lambda fr: " / ".join(f"{100 * x:.1f} %" for x in fr)                   # noqa: E731
                return spec, {"applied": False, "objective": note.get("objective"),
                              "why": f"the split it found, {pct(note.get('now') or [])}, sizes with the strap-ons' "
                                     "landing propellant held at your own split's and is refused once their landing "
                                     f"is flown at it ({str(ex)[:120].rstrip()}...), so your own split is sized"}
        return s, note
    if recovery.needs_flight(spec):
        return recovery.optimise(spec, verify, **kw)            # comes back here with the landing propellant held
    frozen = [st.index for st in spec.stages if getattr(st, "frozen", None)]
    if frozen and len(spec.stages) - len(frozen) < 2:
        # one open stage takes whatever delta-v the frozen ones leave: there is no split left to choose
        open_ = [st.index for st in spec.stages if not getattr(st, "frozen", None)]
        why = ("every stage is frozen, so there is no split to optimise: the vehicle is flown as built" if not open_ else
               f"stage{'s' if len(frozen) > 1 else ''} {', '.join(map(str, frozen))} "
               f"{'are' if len(frozen) > 1 else 'is'} frozen, so stage {open_[0]} "
               "takes whatever delta-v the frozen hardware leaves: there is no split to optimise")
        return spec, {"applied": False, "objective": getattr(spec, "optimise_objective", "glom") or "glom", "why": why}
    objective = getattr(spec, "optimise_objective", "glom") or "glom"
    try:
        out = optimize_dv_split(spec, objective=objective, **kw)
    except (InputError, SizingError) as ex:
        # the simulated losses refuse when no split both sizes and flies; the design is then sized as it stands, so the
        # user sees its own refusal - with its one-click fixes - rather than the optimiser's
        return spec, {"applied": False, "why": str(ex), "objective": objective}
    if not out.get("success"):
        return spec, {"applied": False, "why": out.get("note", "the search found no feasible allocation"),
                      "objective": objective}
    was = list(spec.dv_fractions) if spec.dv_fractions else None
    idx = [i - 1 for i in (out.get("tw_stages") or [])]
    tw_was = tw_of(spec, idx) if out.get("tw") else None
    s, step_note, out = _sizable_optimum(spec, idx, out, verify)
    if s is not None and frozen:
        # A frozen stage's share in the search is a flat direction: its delta-v is what its hardware gives. Report and
        # apply the split the vehicle actually flies, so the panel does not show a share the sizing never used.
        try:
            r_ = size_vehicle(s, keep_history=False)
            tot = sum(st_.dv_mps for st_ in r_.stages)
            if tot > 0:
                s = copy.deepcopy(s)
                s.dv_fractions = [st_.dv_mps / tot for st_ in r_.stages]
                out = dict(out, fractions=list(s.dv_fractions))
        except (InputError, SizingError):
            pass
    if s is None:
        return spec, {"applied": False, "objective": objective,
                      "why": "the optimum the search found does not size when the vehicle is sized in full, and "
                             "neither do the next-best splits it found: " + step_note}
    pct = lambda fr: " / ".join(f"{100 * x:.1f} %" for x in fr)                           # noqa: E731
    refused = _flight_refusal(spec, s, out, pct) if verify else None
    neither = ""
    if refused and refused.get("neither"):
        neither, refused = refused["neither"], None
    if refused and objective == "glom":
        back = _flying_step_back(spec, idx, out, tw_was)
        if back is not None:
            s, out, fly_note = back
            step_note = ". ".join(x for x in (step_note, fly_note) if x)
            refused = None
    if refused:
        return spec, dict(refused, objective=objective)
    gain = out.get("improvement_rel")
    tw_txt = ""
    if out.get("tw"):
        tw_txt = "; thrust-to-weight " + ", ".join(f"stage {i + 1} {a:.2f} -> {b:.2f}"
                                                  for i, a, b in zip(idx, tw_was, out["tw"]))
    note = {"applied": True, "objective": objective, "was": was, "now": list(out["fractions"]),
            "tw_stages": out.get("tw_stages"), "tw_was": tw_was, "tw_now": out.get("tw"),
            "tw_at_bound": out.get("tw_at_bound") or [],
            "improvement_rel": gain, "result": out,
            "why": (f"the delta-v split{' and thrust-to-weight were' if out.get('tw') else ' was'} optimised for "
                    f"{objective} before sizing: "
                    + (f"{pct(was)} -> " if was else "") + pct(out["fractions"]) + tw_txt
                    + (f", {objective} {100 * abs(gain):.2f} % "
                       f"{('higher' if gain > 0 else 'lower') if objective == 'payload' else ('lower' if gain > 0 else 'higher')}"
                       if gain else "")
                    + (". " + " ".join(out.get("tw_at_bound") or []) if out.get("tw_at_bound") else "")
                    + (". " + step_note if step_note else "")
                    + (". " + neither if neither else "")
                    + ". This design file is unchanged until you save it.")}
    if neither:
        note["neither_flies"] = True
    return s, note


#: the loss models that are a formula rather than this vehicle's own flight: under them the search cannot see whether
#: the split it settles on can fly, so its optimum is flown before it replaces the design's own split
_FORMULA_LOSSES = ("book_penalty", "book_k1k2", "book_simple", "user")


def _orbit(spec):
    """trajectory.orbit_check of `spec` sized in full, or None when it does not size or the flight has no answer."""
    from .convergence import size_vehicle
    from . import trajectory as _tj
    try:
        res = size_vehicle(spec, keep_history=False)
    except (InputError, SizingError):
        return None
    if not res.converged:
        return None
    return _tj.orbit_check(res)


def _flight_refusal(spec, s, out, pct):
    """The not-applied note when the optimum does not reach orbit but the design's own split does; otherwise None.

    Reported 2026-12-11: on Edberg & Costa's loss regression (Eq. 3:37, which sees only the ascent time, the lift-off
    acceleration and the mean Isp) the search gave a three-stage vehicle 6 % of the delta-v on stage 1 - a 38 s burn -
    because that moves the delta-v onto the stages with the better Isp and the regression charges nothing for lighting
    stage 2 low, slow and steep at a thrust-to-weight of 1.0. That vehicle sized and converged, and could not fly. The
    optimum is refused only when the design's own split DOES reach orbit: when neither flies, the split is not what
    stops it, and the Summary says the vehicle does not reach orbit either way."""
    if (spec.mission.get("loss_model") or "book_penalty") not in _FORMULA_LOSSES:
        return None
    now = _orbit(s)
    if now is None or now["reached"]:
        return None
    own = _orbit(spec)
    if own is None:
        # the design's own split does not size, so there is nothing to fall back on: applied, but said (the second
        # 2026-12-23 review's case 90 applied a split that misses orbit with no word of it)
        return {"neither": "This split does not reach orbit when the vehicle is flown, and your own split does not "
                           "size, so it is the one shown; see the orbit check on the Summary"}
    if not own["reached"]:
        # said, not refused: the split is not what stops this vehicle, but a Summary that says "optimised" over a vehicle
        # that cannot fly reads as the optimiser's fault (23 cases in the 2026-12-23 review)
        return {"neither": "Neither this split nor your own reaches orbit when the vehicle is flown: the split is not "
                           "what stops it; see the orbit check on the Summary"}
    why_not = ((now.get("status") if now.get("verdict") == "no_ascent" else now.get("headline"))
               or "it does not reach orbit").rstrip(".")
    return {"applied": False, "result": out, "flight": now,
            "why": (f"the split the search found, {pct(out['fractions'])}, sizes but does not reach orbit when the vehicle "
                    f"is flown ({why_not[:1].lower()}{why_not[1:]}). The loss estimate it was optimised on is a formula "
                    "that cannot see when each stage lights or how steeply the vehicle is still climbing, so it favoured "
                    "a split this vehicle cannot fly. Your own split, which does reach orbit, was sized instead"),
            "options": [{"label": "Optimise on losses from the simulated flight", "path": "mission.losses.model",
                         "value": "simulated",
                         "note": "every split the search tries is flown, so it can only settle on one that reaches orbit; "
                                 "slower (about a minute on a three-stage vehicle)"},
                        {"label": "Keep your own split, no optimisation", "path": "vehicle.optimise_dv_split",
                         "value": False}]}


#: flights spent stepping back from an optimum that does not fly towards the design's own split, which does
FLY_HALVINGS = 4


def _flying_step_back(spec, idx, out, tw_was, halvings: int = FLY_HALVINGS):
    """The lightest split on the line from the design's own split (which flies) to the optimum (which does not) that
    reaches orbit and is lighter than the design's own, found by bisection; None when no point tried is both.

    The 3-stage example's optimum on Edberg & Costa's loss regression, 5.8 / 42.1 / 52.1 %, was refused on every Size,
    about 20 s spent to size the vehicle's own 25 / 30 / 45 % (review round 58, N13). Stepping back keeps what the search
    found where the vehicle can fly it. Returns (spec_to_size, out, note)."""
    from . import trajectory as _tj
    own_fr = list(spec.dv_fractions) if spec.dv_fractions else None
    base = out.get("baseline_glom_kg")
    if not own_fr or len(own_fr) != len(out["fractions"]) or not base:
        return None
    a = (own_fr, list(tw_was) if tw_was else None, {})
    b = (list(out["fractions"]), out.get("tw"), dict(out.get("structure_factors") or {}))

    def at(t):
        fr = [(1 - t) * x + t * y for x, y in zip(a[0], b[0])]
        fr = [x / sum(fr) for x in fr]
        tw = [(1 - t) * x + t * y for x, y in zip(a[1], b[1])] if (a[1] and b[1]) else (b[1] if t > 0 else a[1])
        sf = {k: (1 - t) * a[2].get(k, 1.0) + t * b[2].get(k, 1.0) for k in set(a[2]) | set(b[2])}
        return fr, tw, sf

    lo, hi, best = 0.0, 1.0, None                     # t = 0 flies (own split), t = 1 does not (the optimum)
    for _ in range(halvings):
        t = 0.5 * (lo + hi)
        fr, tw, sf = at(t)
        s = _spec_at(spec, idx, fr, tw, sf)
        try:
            r = size_vehicle(s, keep_history=False)
            ok = r.converged and _tj.orbit_check(r)["reached"]
        except (InputError, SizingError):
            ok = False
        if ok:
            lo, best = t, (s, fr, tw, sf, r)
        else:
            hi = t
    if best is None or best[4].glom_kg >= base:
        return None
    s, fr, tw, sf, r = best
    pct = lambda f: " / ".join(f"{100 * x:.1f} %" for x in f)                              # noqa: E731
    fr0 = list(out["fractions"])
    out = dict(out, fractions=list(fr), tw=list(tw) if tw else out.get("tw"), structure_factors=sf or None,
               glom_kg=r.glom_kg, objective_value=r.glom_kg, improvement_rel=(base - r.glom_kg) / base,
               stepped_back_from=fr0, flight_stepped_back=True)
    note = (f"The search's optimum, {pct(fr0)}, sizes but does not reach orbit when the vehicle is flown: the loss "
            "estimate it was optimised on is a formula that cannot see when each stage lights. The split was stepped "
            "back towards your own to the lightest one tried that does reach orbit")
    return s, out, note


def _spec_at(spec, idx, fractions, tw, factors):
    """The design with this split, these T/W and this structure, as apply_optimum hands it on to be sized."""
    s = copy.deepcopy(with_tw(spec, idx, tw))
    s.dv_mode, s.dv_fractions, s.dv_fixed = "fractions", [float(x) for x in fractions], None
    for k, f in (factors or {}).items():
        s.stages[int(k) - 1].structure_mass_factor *= float(f)
    return s


def _sizable_optimum(spec, idx, out, verify=True, tries: int = 8, halvings: int = 5):
    """(design to size, note, result) - the optimum, checked by sizing it exactly as the run will.

    WHY. The search judges every split by sizing it, but with simulated losses those losses are interpolated between a
    few flights, while the run that follows flies its own. An optimum pressed against a hard wall - a tank whose domes
    only just leave a barrel - can land a few millimetres past it once the real losses are flown. The run then failed
    with "stage 2: the tank is too wide", and narrowing the tank as the error offered only moved the optimum to the new
    wall: the same error, 2 cm narrower, every time (default design, 3,000 kg payload, simulated losses: five rounds).

    So the optimum is sized in full first. If it refuses, the next-best points the search found are tried in order, and
    between the optimum and the first that sizes a bisection finds the split closest to the optimum that sizes. The
    note says it stepped back and why. (None, reason, out) when nothing sizes."""
    def sizes(fr, tw, sf):
        try:
            r = size_vehicle(_spec_at(spec, idx, fr, tw, sf), keep_history=False)
        except (SizingError, InputError) as ex:
            return None, str(ex)
        return (r, "") if r.converged else (None, f"the sizing loop did not converge ({r.status})")

    fr0, tw0, sf0 = list(out["fractions"]), out.get("tw"), dict(out.get("structure_factors") or {})
    if not verify:
        return _spec_at(spec, idx, fr0, tw0, sf0), "", out
    r, why0 = sizes(fr0, tw0, sf0)
    if r is not None:
        return _spec_at(spec, idx, fr0, tw0, sf0), "", out
    good = None
    for c in [c for c in (out.get("candidates") or [])
              if not np.allclose(c["fractions"], fr0, atol=1e-6) or (c.get("tw") or None) != (tw0 or None)][:tries]:
        rc, _w = sizes(c["fractions"], c.get("tw"), c.get("structure_factors"))
        if rc is not None:
            good = (c["fractions"], c.get("tw"), dict(c.get("structure_factors") or {}), rc)
            break
    if good is None:
        return None, reason(why0), out

    def blend(t):
        a, b = good, (fr0, tw0, sf0)
        fr = [(1 - t) * x + t * y for x, y in zip(a[0], b[0])]
        fr = [x / sum(fr) for x in fr]
        tw = [(1 - t) * x + t * y for x, y in zip(a[1], b[1])] if (a[1] and b[1]) else a[1]
        sf = {k: (1 - t) * a[2].get(k, 1.0) + t * b[2].get(k, 1.0) for k in set(a[2]) | set(b[2])}
        return fr, tw, sf

    lo_t, hi_t, best = 0.0, 1.0, good                  # t = 0 sizes (the candidate), t = 1 does not (the optimum)
    for _ in range(halvings):
        t = 0.5 * (lo_t + hi_t)
        fr, tw, sf = blend(t)
        rt, _w = sizes(fr, tw, sf)
        if rt is not None:
            lo_t, best = t, (fr, tw, sf, rt)
        else:
            hi_t = t
    fr, tw, sf, rb = best
    pct = lambda f: " / ".join(f"{100 * x:.1f} %" for x in f)                              # noqa: E731
    out = dict(out, fractions=list(fr), tw=list(tw) if tw else out.get("tw"), structure_factors=sf or None,
               glom_kg=rb.glom_kg, stepped_back_from=fr0)
    base = out.get("baseline_glom_kg")
    if out.get("objective") == "glom":
        out["objective_value"] = rb.glom_kg
        out["improvement_rel"] = (base - rb.glom_kg) / base if base else None
    else:
        out["improvement_rel"] = None                  # the search's figure was for the point it could not keep
    note = (f"The search's optimum, {pct(fr0)}, does not size when the vehicle is sized in full ({reason(why0)}), so "
            f"the split was stepped back to the nearest one that does")
    return _spec_at(spec, idx, fr, tw, sf), note, out


def compare_designs(specs: dict) -> list:
    rows = []
    for name, sp in specs.items():
        try:
            r = size_vehicle(sp, keep_history=False)
            rows.append(dict(name=name, glom_kg=r.glom_kg, converged=r.converged, feasible=not any(i.level == "ERROR" for i in r.issues),
                             length_m=r.geometry.total_length, dv_req=r.dv_required_mps))
        except (SizingError, InputError) as ex:
            rows.append(dict(name=name, glom_kg=float("nan"), converged=False, feasible=False, length_m=float("nan"), dv_req=float("nan"), note=str(ex)))
    return rows


# --------------------------------------------------------------------------- analytical optimum (Edberg & Costa Sec. 5.8)
def analytical_optimum(c_eff_mps: list, sigma: list, dv_total_mps: float, tol: float = 1e-10) -> dict:
    """Edberg & Costa Eqs. 5:30-5:33 (pp.287-288): the Lagrange-multiplier optimum of the step mass ratios.

    Edberg & Costa write mu_i = (1 + L c_i)/(L c_i sigma_i) with a Lagrange multiplier L that comes out negative;
    substituting lam = -L gives the equivalent positive form used here,

        mu_i = (lam c_i - 1) / (lam c_i sigma_i),        v_f = sum_i c_i ln mu_i,

    which is solved for lam by bisection. mu_i > 1 requires lam > 1/(c_i (1 - sigma_i)), so the search starts just
    above the largest of those bounds; mu_i < 1/sigma_i holds automatically, i.e. the optimum is always feasible.

    This is the *unrestricted* staging optimum: it assumes each step's structural ratio sigma_i and effective
    exhaust speed c_i are fixed and independent of its size. In this tool they are not - sigma comes out of a
    mass build-up that depends on the stage's own size - so the analytical answer is a cross-check and a first
    guess, not a replacement for the numerical search (see optimize_dv_split).
    """
    n = len(c_eff_mps)
    if n != len(sigma) or n < 2:
        raise InputError("analytical staging optimum needs at least two steps with matching c and sigma")
    if any(s <= 0 or s >= 1 for s in sigma):
        raise InputError("structural ratios must lie strictly between 0 and 1")
    lam_lo = max(1.0 / (c * (1.0 - s)) for c, s in zip(c_eff_mps, sigma)) * (1.0 + 1e-12)

    def dv_of(lam):
        tot = 0.0
        for c, s in zip(c_eff_mps, sigma):
            mu = (lam * c - 1.0) / (lam * c * s)
            if mu <= 1.0:
                return -1.0
            tot += c * math.log(mu)
        return tot

    lam_hi = lam_lo * 2.0
    for _ in range(200):
        if dv_of(lam_hi) > dv_total_mps:
            break
        lam_hi *= 2.0
    else:
        raise InputError("no Lagrange multiplier reaches the required delta-v with these structural ratios")
    lo, hi = lam_lo, lam_hi
    for _ in range(300):
        mid = 0.5 * (lo + hi)
        if dv_of(mid) < dv_total_mps:
            lo = mid
        else:
            hi = mid
        if hi - lo < tol * max(1.0, hi):
            break
    lam = 0.5 * (lo + hi)
    mus = [(lam * c - 1.0) / (lam * c * s) for c, s in zip(c_eff_mps, sigma)]
    dvs = [c * math.log(mu) for c, mu in zip(c_eff_mps, mus)]
    tot = sum(dvs)
    return dict(lagrange_lambda=lam, lagrange_L=-lam, mass_ratios=mus, dv_mps=dvs,
                fractions=[d / tot for d in dvs], dv_total_mps=tot,
                note="Edberg & Costa Eqs. 5:32-5:33 (pp.288). Valid for fixed sigma_i and c_i; sigma here is the converged "
                     "structural factor of each stage, so the result is a cross-check on the numerical optimum.")


def analytical_optimum_from_result(res) -> dict:
    """Apply Edberg & Costa's analytical optimum to a converged design, using its own c_eff and structural factors."""
    from .units import G0
    c = [G0 * s.isp_eff_s for s in res.stages]
    sig = [s.structural_factor_s for s in res.stages]
    out = analytical_optimum(c, sig, res.dv_required_mps)
    out["c_eff_mps"] = c
    out["sigma"] = sig
    return out


def equal_isp_optimum(c_eff_mps: float, sigma: list, dv_total_mps: float) -> dict:
    """Edberg & Costa Eqs. 5:36-5:39: the closed form when every step has the same exhaust speed.

    mu_i = (1/sigma_i) exp[-(1/N)(v_f/c + sum_j ln sigma_j)] ... rearranged from the printed form; with equal
    sigma it reduces to the familiar 'each step provides v_f/N' (restricted staging, p.289).
    """
    n = len(sigma)
    k = math.exp((dv_total_mps / c_eff_mps + sum(math.log(s) for s in sigma)) / n)
    mus = [k / s for s in sigma]
    dvs = [c_eff_mps * math.log(mu) for mu in mus]
    tot = sum(dvs)
    return dict(mass_ratios=mus, dv_mps=dvs, fractions=[d / tot for d in dvs], dv_total_mps=tot,
                note="Edberg & Costa Eqs. 5:37-5:39 (p.289); equal exhaust speed for every step")


def glom_for_fractions(spec, fractions) -> float | None:
    """GLOM of a design whose delta-v is split in the given proportions, or None when that split is infeasible.

    Used to price the analytical optimum inside this tool's own model: the closed form assumes fixed structural
    ratios, so its split has to be re-sized here before its mass can be compared with anything.
    """
    g = _glom(spec, list(fractions))
    return None if g >= PENALTY else g


def restricted_staging_speed_ratio(n_steps: int, payload_ratio: float, sigma: float) -> float:
    """Edberg & Costa Eq. 5:40 (p.289): normalised burnout speed of a vehicle of N *similar* steps (restricted staging).

        v_f / v_e = N ln[ 1 / (pi^(1/N) (1 - sigma) + sigma) ],   and  (1 - sigma) ln(1/pi)  as N -> infinity.

    This is the curve behind Edberg & Costa's Fig. 5.11 and the honest answer to "is another step worth it": the gain
    per added step collapses after three or four. `n_steps=None` returns the infinite-step limit.
    """
    if payload_ratio <= 0 or payload_ratio >= 1:
        raise InputError("payload ratio must lie strictly between 0 and 1")
    if sigma <= 0 or sigma >= 1:
        raise InputError("structural ratio must lie strictly between 0 and 1")
    if n_steps is None:
        return (1.0 - sigma) * math.log(1.0 / payload_ratio)
    if n_steps < 1:
        raise InputError("a vehicle has at least one step")
    return n_steps * math.log(1.0 / (payload_ratio ** (1.0 / n_steps) * (1.0 - sigma) + sigma))


def staging_sweep(spec, n: int = 25, lo: float = 0.15, hi: float = 0.9) -> list:
    """GLOM against the share of delta-v given to stage 1 (two-stage vehicles only) - the curve behind the
    optimum, so a reader can see how flat or sharp it is."""
    if len(spec.stages) != 2:
        return []
    out = []
    for k in range(n):
        f1 = lo + (hi - lo) * k / (n - 1)
        g = _glom(spec, [f1, 1.0 - f1])
        if g < PENALTY:
            out.append(dict(f1=f1, glom_kg=g))
    return out
