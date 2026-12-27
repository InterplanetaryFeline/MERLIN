"""Size a vehicle with the ascent losses of its own simulated flight (loss model `simulated`). SUPPLEMENTARY.

Edberg & Costa's loss models are regressions: one number for every vehicle of a given burn time and lift-off acceleration.
This one sizes the vehicle with a first estimate, flies it (`ascent.py`), sizes it again with the losses that flight
had, and repeats until the two agree. The losses barely depend on the size of a vehicle whose thrust-to-weight and
split are fixed, so it settles in two or three flights.

It is off unless chosen. It costs a second or two per sizing, and half a minute to a few minutes when the stage split is
optimised as well, because every candidate split has different losses; there the losses are flown at a spread of splits
and interpolated between them, and flown again at each optimum found, until the two agree.

Where the simulated ascent does not close there is no loss to size with, and the sizing says so instead of falling back
to a regression behind the user's back.
"""
from __future__ import annotations

import copy

FIRST_GUESS_MPS = 1800.0
TOL_MPS = 1.0
MAX_FLIGHTS = 8
#: a loss above this is a vehicle running away, not an ascent
RUNAWAY_MPS = 5000.0
#: what a split whose ascent does not close is charged in the optimiser, above the worst that does
NO_ASCENT_PENALTY_MPS = 1500.0


class Memory:
    """The last solution flown, so that the next similar vehicle is searched near it."""

    def __init__(self):
        self.solution, self.loss = None, None


def flown(res, memory: Memory | None = None):
    """(equivalent loss, trajectory) of a sized vehicle; the loss is None when the ascent does not close."""
    from . import aerodynamics, ascent, trajectory as tj
    o = tj.flight_options(res.spec)
    drag = aerodynamics.model_from_config(res.spec.mission.get("aerodynamics"))
    veh = tj.ascent_vehicle_from_result(res, drag, o["atmosphere"], last_ascent_stage=o["last_ascent_stage"])
    f = ascent.flight_for(res, veh, o["profile"], o["parking_altitude_m"] or ascent.PARKING_M, None,
                          o["last_ascent_stage"], rise_s=o["vertical_rise_s"])
    sol = f.search(memory.solution if memory else None)[0]
    out = ascent.fly(f, sol, veh.name, 0.5, aim=False)        # a loss that changes smoothly with the vehicle (ascent.fly)
    if not out.converged:
        out.notes.append(tj._diagnose(res, veh, out))
        return None, out
    if memory is not None:
        memory.solution = sol
    return tj.equivalent_loss_mps(res, out), out


def with_loss(spec, loss_mps: float):
    s = copy.copy(spec)
    s.mission = dict(spec.mission, simulated_loss_mps=float(loss_mps))
    return s


def first_guess(spec) -> float:
    """The Edberg & Costa regression's loss for this vehicle, or a typical one where it does not apply."""
    from .convergence import SizingError, size_vehicle
    from .validation import InputError
    if spec.mission.get("air_launch"):
        return FIRST_GUESS_MPS
    s = copy.copy(spec)
    s.mission = dict(spec.mission, loss_model="book_penalty")
    try:
        r = size_vehicle(s, keep_history=False)
        return r.budget.subtotal("loss") if r.converged else FIRST_GUESS_MPS
    except (SizingError, InputError, ValueError):
        return FIRST_GUESS_MPS


def size(spec, keep_history: bool = True, memory: Memory | None = None, tol_mps: float = TOL_MPS):
    """Size `spec` with the losses of its own ascent."""
    from .convergence import SizingError, size_vehicle
    memory = memory or Memory()
    loss = memory.loss or first_guess(spec)
    tried = []
    for _ in range(MAX_FLIGHTS):
        res = size_vehicle(with_loss(spec, loss), keep_history=keep_history)
        res.spec = spec
        if not res.converged:
            return res
        new, out = flown(res, memory)
        if new is None:
            # a frozen stage 1 at T/W 0.45 was offered only the loss regression, which flew suborbital (review/REVIEW_27.md
            # F4): the thrust fixes come first when it cannot leave the pad
            lift = []
            if not spec.mission.get("air_launch") and (res.liftoff_tw or 0.0) < 1.0:
                from .validation import _twlift_fixes
                lift = _twlift_fixes(res, spec.stages[0], float((spec.constraints or {}).get("min_tw_liftoff", 1.0))) or []
            raise SizingError(
                "the simulated ascent of this vehicle does not close, so there are no losses to size it with: "
                + (out.notes[-1] if out.notes else out.status),
                field="mission.losses.model",
                options=lift + [{"label": "Use Edberg & Costa's loss regression instead", "path": "mission.losses.model",
                                 "value": "book_penalty",
                                 "note": "the Trajectory analysis then says why the ascent of the sized vehicle fails"}])
        tried.append((loss, new))
        if abs(new - loss) < tol_mps:
            break
        if new > RUNAWAY_MPS:
            break
        if len(tried) >= 2 and abs(tried[-1][0] - tried[-2][0]) > 1e-6:
            (x0, y0), (x1, y1) = tried[-2:]
            slope = max(-0.8, min(0.8, (y1 - y0) / (x1 - x0)))      # secant on loss_out(loss_in) = loss_in
            loss = x1 + (y1 - x1) / (1.0 - slope)
        else:
            loss = new
        loss = max(100.0, min(6000.0, loss))
    memory.loss = tried[-1][1]
    res.budget.info["simulated_loss"] = dict(loss_mps=tried[-1][0], flown_mps=tried[-1][1], flights=len(tried),
                                             settled=abs(tried[-1][1] - tried[-1][0]) < tol_mps)
    if not res.budget.info["simulated_loss"]["settled"]:
        raise SizingError(
            f"the simulated losses do not settle: sized with {tried[-1][0]:,.0f} m/s the vehicle loses "
            f"{tried[-1][1]:,.0f} m/s, after {len(tried)} flights. Usually a heavier vehicle on the same engines flies worse, so "
            f"each sizing makes the next loss larger: give it more thrust, or another stage split",
            field="mission.losses.model",
            options=[{"label": "Use Edberg & Costa's loss regression instead", "path": "mission.losses.model",
                      "value": "book_penalty"}])
    if all(st.frozen for st in spec.stages) and not _IN_FROZEN_PAYLOAD:
        _frozen_payload(spec, res, tried[-1][0], keep_history, tol_mps)
    return res


#: the payload of an all-frozen vehicle flown with simulated losses is searched again with each trial's own losses, at
#: most this many flights of the whole loop
FROZEN_PAYLOAD_TRIES = 4
_IN_FROZEN_PAYLOAD = []


def _frozen_payload(spec, res, loss, keep_history, tol_mps, sizer=None):
    """With every stage frozen, the verdict's payload search (convergence._all_frozen_verdict) flies each trial with the
    losses of the payload asked for, but a heavier payload flies a slower, lossier ascent: its figure fell 48-64 m/s
    short. The figure is flown again here with its own settled losses, corrected by a secant on the delta-v to spare,
    and the verdict rewritten with the payload that lands. `sizer`: how each trial is sized instead (recovery.py, whose
    trials fly their own landings), and then the verdict keeps the losses the result was sized with."""
    from .convergence import SizingError, ALL_FROZEN_TOL_MPS, _all_frozen_verdict, _IN_VERDICT
    k = next((i for i, it in enumerate(res.issues) if getattr(it, "code", "") == "ALLFROZEN"), None)
    if k is None:
        return
    opt = next((o for o in (res.issues[k].options or []) if o.get("path") == "mission.payload_mass_kg"), None)
    if opt is None:
        return
    aim = 0.5 * ALL_FROZEN_TOL_MPS              # aimed just above zero, so the payload it sets is not refused again
    m0, f0 = float(spec.payload_mass_kg), res.dv_achieved_mps - res.dv_required_mps - aim
    x, settled = float(opt["value"]), None
    _IN_FROZEN_PAYLOAD.append(1)
    _IN_VERDICT.append(1)                       # each trial's own verdict would search again: not needed here
    try:
        for _ in range(FROZEN_PAYLOAD_TRIES):
            s = copy.copy(spec)
            s.payload_mass_kg = x
            try:
                r = sizer(s) if sizer else size(s, keep_history=False, tol_mps=tol_mps)
            except (SizingError, ValueError):
                return
            f = r.dv_achieved_mps - r.dv_required_mps - aim
            if abs(f) < aim or (-aim <= f and settled is not None):
                settled = x
                break
            if f >= -aim:
                settled = x                     # lands, with some to spare: kept while a closer one is sought
            if f == f0:
                break
            m0, f0, x = x, f, max(0.0, x - f * (x - m0) / (f - f0))
    finally:
        _IN_VERDICT.pop()
        _IN_FROZEN_PAYLOAD.pop()
    if settled is not None and abs(settled - float(opt["value"])) >= 1.0:
        res.issues[k] = _all_frozen_verdict(res.spec if sizer else with_loss(spec, loss), res, cap_given=settled)


# --------------------------------------------------------------------------------------------- the stage split
#: thrust-to-weight is divided by this before it joins the split shares as a coordinate of the loss map, so a
#: change of 0.5 in T/W weighs about as much as a 10 % change of split
TW_SCALE = 5.0


def _spline(xs, ys):
    """Thin-plate spline through the points, or None. A coordinate that never varied (a T/W held at one value) makes
    the linear part singular, so the constant-only form is tried next, then nothing (the caller uses the nearest)."""
    from numpy.linalg import LinAlgError
    from scipy.interpolate import RBFInterpolator
    for degree in (1, 0):
        try:
            return RBFInterpolator(xs, ys, kernel="thin_plate_spline", degree=degree)
        except (LinAlgError, ValueError):
            continue
    return None


class LossMap:
    """Losses flown at some splits (and, when thrust-to-weight is optimised too, some T/W), interpolated between
    them: a thin-plate spline on all shares but the last, plus each free stage's T/W / TW_SCALE."""

    def __init__(self):
        self.x, self.y, self._f = [], [], None
        self.extra = {}                                 # name -> ([keys], [values], interpolator), per flight that closed

    @staticmethod
    def key(fractions, tw=None):
        return [float(v) for v in fractions[:-1]] + [float(t) / TW_SCALE for t in (tw or [])]

    def add(self, fractions, loss, tw=None, **flown):
        """One flight: its loss (None when it did not close) and anything else it measured - max_q_pa, max_qalpha -
        which is interpolated the same way."""
        self.x.append(self.key(fractions, tw))
        self.y.append(loss)
        self._f = None
        if loss is not None:
            for name, v in flown.items():
                if v:
                    xs, ys, _f = self.extra.get(name, ([], [], None))
                    self.extra[name] = (xs + [self.key(fractions, tw)], ys + [float(v)], None)

    def value(self, name, fractions, tw=None):
        """A quantity measured on the flights, interpolated, or None if it was never recorded."""
        import numpy as np
        if name not in self.extra:
            return None
        xs, ys, f = self.extra[name]
        if f is None:
            X, Y = np.array(xs), np.array(ys)
            rbf = _spline(X, Y) if len(Y) >= len(X[0]) + 2 else None
            if rbf is not None:
                f = lambda p: float(rbf(p)[0])                                 # noqa: E731
            else:
                f = lambda p: float(Y[int(np.argmin(np.linalg.norm(X - p, axis=1)))])   # noqa: E731
            self.extra[name] = (xs, ys, f)
        return max(0.0, f(np.array([self.key(fractions, tw)], dtype=float)))

    def max_q(self, fractions, tw=None):
        """Peak dynamic pressure [Pa] interpolated from the flights, or None."""
        return self.value("max_q_pa", fractions, tw)

    def max_qalpha(self, fractions, tw=None):
        """Peak q-alpha in the design's winds [Pa deg] interpolated from the flights, or None."""
        return self.value("max_qalpha", fractions, tw)

    def _build(self):
        import numpy as np
        good = [v for v in self.y if v is not None]
        worst = max(good) + NO_ASCENT_PENALTY_MPS
        xs = np.array(self.x)
        rbf = None
        if len(good) >= len(xs[0]) + 2:
            g = np.array([v is not None for v in self.y])
            rbf = _spline(xs[g], np.array(good))
        ys = self.y

        def f(fr, tw=None):
            p = np.array([LossMap.key(fr, tw)], dtype=float)
            k = int(np.argmin(np.linalg.norm(xs - p, axis=1)))
            if ys[k] is None:                              # the nearest flight did not close: this one will not either
                return float(worst)
            v = float(rbf(p)[0]) if rbf is not None else float(ys[k])
            return min(max(v, 0.7 * min(good)), worst)
        self._f = f

    def __call__(self, fractions, tw=None):
        if self._f is None:
            self._build()
        return self._f(fractions, tw)

    def __deepcopy__(self, memo):
        return self                                        # the optimiser copies specs; they all read this one map


def shell_thickness(res, traj) -> dict | None:
    """{shell name: (stage, required thickness [m], relation mass [kg])} from the loads of a flown ascent -
    Edberg & Costa's Chapter 10 shell sizing (structure.analyse) over the standard load cases. None if it cannot be done."""
    from . import loads, structure, wind
    try:
        prof = wind.load(res.spec.mission.get("wind") or {})
        cases = loads.standard_cases(res, traj, pad_height_m=float(res.spec.mission.get("pad_height_m") or 0.0),
                                     cna_overrides=(res.spec.mission.get("aerodynamics") or {}).get("cna_overrides"),
                                     wind_profiles=prof)
        out = structure.analyse(res, cases)
    except Exception:                                        # noqa: BLE001 - no loads, no structure term
        return None
    return {sh.name: (sh.stage, sh.t_required_m, sh.mass_model_kg) for sh in out["shells"] if sh.mass_model_kg > 0}


def structure_factors(shells: dict, ref: dict, n_stages: int) -> dict:
    """Per stage, the relation mass of its shells weighted by required thickness against the reference design's:
    sum(m_i t_i / t_i,ref) / sum(m_i). 1 for a stage whose shells kept their thickness (minimum gauge included) or
    that the reference does not share."""
    out = {}
    for k in range(1, n_stages + 1):
        num = den = 0.0
        for name, (stage, t, m) in shells.items():
            if stage != k or name not in ref or ref[name][1] <= 0:
                continue
            num += m * t / ref[name][1]
            den += m
        out[k] = num / den if den > 0 else 1.0
    return out


def wind_qalpha(spec, traj) -> float | None:
    """The peak of q times the angle of attack a gust induces, atan(gust / v), along a flown ascent, in Pa deg -
    Edberg & Costa's air-load parameter (its recipe, step 4, p.573, as the Loads analysis uses it), over every wind profile the design
    names. None when the flight has no history or the winds cannot be read."""
    import math
    from . import loads, wind
    if traj is None or not getattr(traj, "q_Pa", None):
        return None
    try:
        profiles = wind.load(spec.mission.get("wind") or {})
    except Exception:                                        # noqa: BLE001 - a missing wind file must not stop the search
        return None
    best = 0.0
    for prof in profiles:
        for q, v, h in zip(traj.q_Pa, traj.v_mps, traj.h_m):
            best = max(best, q * math.degrees(loads.gust_alpha_rad(v, h, prof)))
    return best or None


def sample_splits(n_stages: int, centre, n: int):
    """The design's own split, and `n` others spread round it (a fixed, repeatable set)."""
    import numpy as np
    rng = np.random.default_rng(7)
    out = [list(centre)]
    if n_stages == 2:
        return out + [[float(a), float(1.0 - a)] for a in np.linspace(0.25, 0.65, n)]
    for _ in range(n):
        v = np.array(centre) * np.exp(rng.normal(0.0, 0.35, n_stages))
        out.append([float(q) for q in v / v.sum()])
    return out


def optimise_split(spec, optimise, rounds: int = 3, tw_idx=None, tw_bounds=None, **kw):
    """`optimise(spec, **kw)` (the ordinary split search) with losses that follow the split - and the thrust-to-weight
    of the stages in `tw_idx`, when the search includes it."""
    from .convergence import SizingError, size_vehicle
    from .validation import InputError
    import numpy as np
    N = len(spec.stages)
    centre = list(spec.dv_fractions) if spec.dv_fractions else [1.0 / N] * N
    centre = [c / sum(centre) for c in centre]
    table, memory = LossMap(), Memory()
    idx = list(tw_idx or []) if kw.get("optimise_tw") else []
    # structure that follows the loads (tick box): the first flight - the design as entered - is the reference every
    # other flight's shell thicknesses are measured against
    follow = bool(idx) and "structure" in set(getattr(spec, "tw_bind", ()))
    ref_shells = {}
    base_tw = [min(max(float(spec.stages[i].prop_system.tw_ignition), b[0]), b[1]) for i, b in zip(idx, tw_bounds or [])] \
        if idx else None

    def fly_at(fr, tw=None):
        s = copy.deepcopy(spec)
        for i, v in zip(idx, tw or []):
            s.stages[i].prop_system.tw_ignition = float(v)
        s.dv_mode, s.dv_fractions, s.dv_fixed = "fractions", list(fr), None
        loss = memory.loss or first_guess(s)
        for _ in range(2):                                 # the loss hardly depends on the size: two passes settle it
            try:
                res = size_vehicle(with_loss(s, loss), keep_history=False)
            except (SizingError, InputError):
                return
            if not res.converged:
                return
            new, _o = flown(res, memory)
            if new is None or new > RUNAWAY_MPS:
                table.add(fr, None, tw)
                return
            loss = new
        memory.loss = loss
        extra = {}
        if follow:
            sh = shell_thickness(res, _o)
            if sh:
                if not ref_shells:
                    ref_shells.update(sh)
                for k, f in structure_factors(sh, ref_shells, N).items():
                    extra[f"struct_f{k}"] = f
        table.add(fr, loss, tw, max_q_pa=getattr(_o, "max_q_Pa", None), max_qalpha=wind_qalpha(s, _o), **extra)

    for fr in sample_splits(N, centre, 8 if N == 2 else 10):
        fly_at(fr, base_tw)
    if idx:
        # thrust-to-weight is in the search: fly a spread of T/W as well, round the design's own split (a fixed,
        # repeatable set, like the splits)
        rng = np.random.default_rng(11)
        for k in range(6 * len(idx)):
            tw = [float(rng.uniform(b[0], b[1])) for b in tw_bounds]
            fr = sample_splits(N, centre, 8 if N == 2 else 10)[k % (9 if N == 2 else 11)]
            fly_at(fr, tw)
    if not any(v is not None for v in table.y):
        raise SizingError("none of the stage splits tried gives a vehicle that both sizes and flies, so there are no losses "
                          "to optimise with", field="mission.losses.model",
                          options=[{"label": "Use Edberg & Costa's loss regression instead", "path": "mission.losses.model",
                                    "value": "book_penalty"}])
    out = None
    for _ in range(rounds):
        s = copy.copy(spec)
        s.mission = dict(spec.mission, simulated_loss_map=table)
        out = optimise(s, **kw)
        if not out.get("success", True) or not out.get("fractions"):
            return out
        expected = table(out["fractions"], out.get("tw"))
        n0 = len(table.y)
        fly_at(out["fractions"], out.get("tw"))
        if len(table.y) > n0 and table.y[-1] is not None and abs(table.y[-1] - expected) < 10.0:
            break
    out["note"] = ((out.get("note") or "")
                   + f" Losses were flown at {len(table.y)} {'designs' if idx else 'splits'} and interpolated "
                   "between them.").strip()
    return out
