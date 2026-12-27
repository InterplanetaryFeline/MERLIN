"""Strap-on boosters: parallel ("zeroth-stage") burn analysis.

Verified Edberg & Costa method (Section 5.11 "Parallel Burns and Staging", printed pp. 305-308):
  Eq. 5:65  T_tot = v_e0 mdot_0 + v_e1 mdot_1 = v_e0ave (mdot_0 + mdot_1)
  Eq. 5:66  v_e0ave = (v_e0 mdot_0 + v_e1 mdot_1)/(mdot_0 + mdot_1)        (mass-averaged exhaust speed)
  Fig. 5.21 (p.308) phase structure: (1) core + strap-ons burning together, (2) strap-ons jettisoned and the
  core continues, (3) upper stage. Edberg & Costa also use the effective Isp = 1/3 Isp_SL + 2/3 Isp_vac for BOTH the
  core and the strap-ons when forming the mass-averaged value (Shuttle exercise, pp. 323-324).

This module turns that into a phase sequence with constant mass flow in each phase. Supported:
  * ground-lit boosters (ignited at lift-off) and, optionally, a second group lit when the first group burns out
    (e.g. Delta II 7920: 6 ground-lit + 3 air-lit GEM-40s),
  * jettison of each group's inert mass at its burnout,
  * the core engine running continuously through all phases, at full mass flow or, with `core_throttle`, at a
    fraction of it from a given time after lift-off until the last strap-on group burns out (Delta IV Heavy's core
    throttles to about 58 % some 50 s into flight to outlast its two same-size strap-ons; added 2026-12-16). The
    throttled engine keeps its full-thrust Isp, which real engines do not quite do (SUPPLEMENTARY extension of M44).
NOT modelled: propellant crossfeed (Edberg & Costa Sec. 5.11.3), other throttling profiles, booster ignition at an arbitrary
time other than the previous group's burnout, boosters attached to a stage other than the one that is burning.
"""
from __future__ import annotations
import math
from dataclasses import dataclass, field
from .units import G0


class BoosterError(ValueError):
    """A booster configuration the parallel-burn model cannot fly.

    `field` and `options` are optional and are propagated by `convergence.size_vehicle` to the GUI, which
    turns them into "go to this input" and one-click fixes. They are worth filling in wherever the way out
    is a number this module can actually compute, rather than advice the user has to translate.
    """

    def __init__(self, message, field=None, options=None, dv_min_mps=None, mdot_max_kgs=None):
        super().__init__(message)
        self.message = message
        self.field = field
        self.options = options
        #: set when the stage's delta-v share is below what a core that outlasts its boosters delivers: the smallest
        #: delta-v such a stage can have, for the caller (which knows the split) to turn into a one-click fix
        self.dv_min_mps = dv_min_mps
        #: with it, the largest core mass flow that fits the stage's share (None: no core flow does)
        self.mdot_max_kgs = mdot_max_kgs


@dataclass
class Phase:
    name: str
    duration_s: float
    mdot_total_kgs: float
    isp_eff_s: float
    thrust_eff_N: float
    m_start_kg: float
    m_end_kg: float
    dv_mps: float
    note: str = ""
    #: the core's mass flow (and so its thrust) in this phase, as a fraction of full: below 1 while it is throttled
    #: alongside strap-ons (`core_throttle`). The flight scales the core's thrust by it (trajectory.ascent_vehicle_...)
    core_fraction: float = 1.0


@dataclass
class BoosterGroup:
    """One ignition group of identical boosters (derived values, not raw inputs)."""
    label: str
    n: int
    mdot_each_kgs: float
    isp_eff_s: float
    m_prop_mission_each_kg: float
    m_inert_each_kg: float          # jettisoned at burnout (dry + residual)
    burn_time_s: float
    thrust_ref_each_N: float = 0.0  # at the reference condition used for T/W (sea level for ground-lit)

    @property
    def m_loaded_each_kg(self) -> float:
        return self.m_prop_mission_each_kg + self.m_inert_each_kg

    @property
    def m_total_kg(self) -> float:
        return self.n * self.m_loaded_each_kg


def _typed_load(g, mission_each):
    """The load typed in boosters.propellant_mass_each_kg, and the load that gives this mission propellant: the two differ
    when the boosters land, and the label quoted the mission figure, 386,852 kg against 395,700 typed (review/REVIEW_26.md C5)."""
    mission = getattr(g, "m_prop_mission_each_kg", 0.0)
    load = getattr(g, "m_load_each_kg", None) or mission
    return load, (mission_each * load / mission if mission > 0 else mission_each)


def mass_averaged_isp(items: list) -> float:
    """Eq. 5:66 expressed with specific impulses: Isp_ave = sum(mdot_i Isp_i)/sum(mdot_i)."""
    num = sum(m * i for m, i in items)
    den = sum(m for m, _ in items)
    if den <= 0:
        raise BoosterError("total mass flow must be positive")
    return num / den


def _windows(t0_s, burn_s, core_throttle):
    """[(duration, core fraction)] of a booster group burning from t0_s for burn_s, under `core_throttle`
    = (fraction, after_s) or None: full flow before `after_s` from lift-off, the fraction from then on."""
    if not core_throttle or core_throttle[0] >= 1.0:
        return [(burn_s, 1.0)]
    f, after = core_throttle
    t1 = t0_s + burn_s
    if after >= t1:
        return [(burn_s, 1.0)]
    if after <= t0_s:
        return [(burn_s, f)]
    return [(after - t0_s, 1.0), (t1 - after, f)]


def core_propellant_alongside(mdot_core_kgs, groups, core_throttle=None):
    """Core propellant burned while the strap-on groups burn, with the throttle profile."""
    t, used = 0.0, 0.0
    for g in groups:
        used += sum(d * f for d, f in _windows(t, g.burn_time_s, core_throttle)) * mdot_core_kgs
        t += g.burn_time_s
    return used


def phase_sequence(m_start_kg: float, mdot_core_kgs: float, isp_core_eff_s: float, m_prop_core_mission_kg: float,
                   groups: list, core_throttle=None) -> list:
    """Build the phases of a parallel burn and return them with delta-v filled in.

    groups must be ordered by ignition: groups[0] is ground-lit; groups[k>0] ignites when groups[k-1] burns out.
    The core burns continuously at mdot_core until its mission propellant is used up; it must outlast the boosters.
    `core_throttle` = (fraction, after_s): from `after_s` after lift-off until the last group burns out the core
    runs at `fraction` of mdot_core, and a group's parallel burn is split into a full and a throttled phase there.
    """
    if mdot_core_kgs <= 0:
        raise BoosterError("core mass flow must be positive")
    phases = []
    m = m_start_kg
    prop_left = m_prop_core_mission_kg
    t_now = 0.0
    for k, g in enumerate(groups):
        if g.n <= 0 or g.burn_time_s <= 0:
            raise BoosterError(f"booster group '{g.label}': n and burn time must be positive")
        wins = _windows(t_now, g.burn_time_s, core_throttle)
        core_used = mdot_core_kgs * sum(d * f for d, f in wins)
        if core_used >= prop_left:
            # The core burns alongside the boosters, so a booster that burns for longer than the core's own
            # propellant lasts is not a flyable configuration. The burn time at which the two exactly meet
            # is computable here, so it is offered as a value rather than left as advice: everything else
            # the user could change (core propellant, throttle) is solved by the loop, not set directly.
            t_max = prop_left / mdot_core_kgs if mdot_core_kgs > 0 else 0.0
            # The margin is 10 % because 10 % is what converges. Shortening the burn changes the vehicle,
            # which changes the core's mass flow, which moves this limit - it is a fixed point, not a
            # one-shot calculation. Measured on the shipped default with an over-long booster burn: a 2 %
            # margin never settles and the user clicks forever, 10 % settles in three clicks, 20 % in two
            # at the cost of more performance given away. An offered fix that loops is worse than none,
            # because it looks like progress.
            m_boost = g.n * getattr(g, "m_prop_mission_each_kg", 0.0)
            # WHICH remedy to lead with. Shortening the burn is the right lever when the boosters are about
            # the size of the core and simply burn a little too long. It is the wrong one when they dwarf
            # it: at fixed propellant, a shorter burn means a higher mass flow and more thrust, the core
            # throttles back, and the limit moves again - that is the oscillation. Carrying less propellant
            # per booster is a different lever, and the one that actually shrinks the boosters.
            #
            # The trigger is not "boosters heavier than the core is bad" - Ariane 5's EAPs carry far more
            # than its core and size perfectly well, and never reach this line. It is: GIVEN that this
            # configuration has already failed, which of the two levers is worth offering first.
            oversized = m_boost > prop_left
            m_each_fit = prop_left / g.n if g.n else 0.0
            typed, m_each_fit = _typed_load(g, m_each_fit)
            shrink = {"label": f"Carry {m_each_fit:,.0f} kg per booster instead of {typed:,.0f} kg",
                      "path": "boosters.propellant_mass_each_kg", "value": round(m_each_fit, 1),
                      "note": "brings the boosters' total propellant down to what the core itself carries. "
                              "At the same burn time that lowers their thrust in proportion, which is what "
                              "shrinking a booster means - it is a starting point, not an optimum"}
            raise BoosterError(
                f"the core stage runs out of propellant {core_used - prop_left:.0f} kg before booster group "
                f"'{g.label}' burns out ({g.burn_time_s:.0f} s): throttle the core, shorten the booster burn, "
                "or add core propellant. If shortening the burn keeps bringing you back here, the boosters "
                f"are simply too large for this core - they carry {m_boost:,.0f} kg against the core's "
                f"{prop_left:,.0f} kg - and the propellant load per booster is the field to change",
                field=("boosters.propellant_mass_each_kg" if oversized else "boosters.burn_time_s"),
                options=([shrink] if oversized else []) + [
                    {"label": f"Shorten the booster burn to {0.90 * t_max:.0f} s",
                     "path": "boosters.burn_time_s", "value": round(0.90 * t_max, 1),
                     "note": f"the core has {prop_left:,.0f} kg left and burns {mdot_core_kgs:.1f} kg/s "
                             f"alongside the boosters, so it lasts {t_max:.0f} s. 10 % is left in hand "
                             "because shortening the burn moves this limit, and a thinner margin oscillates"},
                ] + ([] if oversized else [shrink]) + [
                    {"label": "Or use fewer boosters", "path": "boosters.n_total",
                     "note": "fewer boosters leave more of the lift-off thrust to the core, so the core "
                             "throttles up and gets through its propellant faster"},
                ])
        m_end = m
        for d, f in wins:
            mdot_c = f * mdot_core_kgs
            mdot_tot = mdot_c + g.n * g.mdot_each_kgs
            isp = mass_averaged_isp([(mdot_c, isp_core_eff_s), (g.n * g.mdot_each_kgs, g.isp_eff_s)])
            m_a = m_end
            # the boosters burn their whole load over their burn time, shared out by time between the two windows
            m_end = m_a - (mdot_c * d + g.n * g.m_prop_mission_each_kg * d / g.burn_time_s)
            if m_end <= 0:
                raise BoosterError("non-physical mass during parallel burn")
            name = f"Parallel burn: core + {g.n} x {g.label}" + (f" (core at {100 * f:.0f} %)" if f < 1.0 else "")
            phases.append(Phase(name, d, mdot_tot, isp, mdot_tot * G0 * isp, m_a, m_end,
                                G0 * isp * math.log(m_a / m_end),
                                "Eq. 5:66 mass-averaged Isp" + ("; core throttled" if f < 1.0 else ""), core_fraction=f))
        t_now += g.burn_time_s
        prop_left -= core_used
        m = m_end - g.n * g.m_inert_each_kg
        if m <= 0:
            raise BoosterError("non-physical mass after booster jettison")
        phases.append(Phase(f"Jettison {g.n} x {g.label}", 0.0, 0.0, 0.0, 0.0, m_end, m, 0.0,
                            f"-{g.n * g.m_inert_each_kg:,.0f} kg inert, no delta-v"))
    m_end = m - prop_left
    if m_end <= 0:
        raise BoosterError("non-physical mass at core burnout")
    phases.append(Phase("Core stage alone", prop_left / mdot_core_kgs, mdot_core_kgs, isp_core_eff_s,
                        mdot_core_kgs * G0 * isp_core_eff_s, m, m_end, G0 * isp_core_eff_s * math.log(m / m_end),
                        "series portion after strap-on separation (Fig. 5.21)"))
    return phases


def total_dv(phases: list) -> float:
    return sum(p.dv_mps for p in phases)


def _core_flow_for_share(dv_target_mps, u_above_kg, dry_core_kg, f_unburned, mdot_now, isp_core_eff_s, groups,
                         boost_mass, t_b, core_throttle=None):
    """The largest core mass flow at which a core that just outlasts its boosters still fits a delta-v of
    `dv_target_mps`, or None when even a vanishing core flow does not (the boosters alone exceed it).

    The other way out of the share refusal: in thrust-to-weight mode the core's thrust follows the stage's mass, so a
    larger share makes a larger core with more thrust, and the minimum propellant chases it (measured 2026-12-12 on a
    Falcon Heavy-like vehicle: 56, 66, 71, 77, 81 % in five clicks). Less core flow lowers the minimum directly."""
    def dv_at(mdot):
        mp = core_propellant_alongside(mdot, groups, core_throttle) * (1.0 + 1e-6)
        m0 = u_above_kg + dry_core_kg + mp * (1.0 + f_unburned) + boost_mass
        return total_dv(phase_sequence(m0, mdot, isp_core_eff_s, mp, groups, core_throttle))
    lo, hi = mdot_now * 1e-4, mdot_now
    try:
        if dv_at(lo) >= dv_target_mps:
            return None
    except BoosterError:
        return None
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        try:
            ok = dv_at(mid) < dv_target_mps
        except BoosterError:
            ok = False
        lo, hi = (mid, hi) if ok else (lo, mid)
        if hi - lo <= 1e-6 * mdot_now:
            break
    return lo


def solve_core_propellant(dv_target_mps: float, u_above_kg: float, dry_core_kg: float, f_unburned: float,
                          mdot_core_kgs: float, isp_core_eff_s: float, groups: list,
                          m_startup_kg: float = 0.0, tol: float = 1e-10, max_iter: int = 200,
                          core_throttle=None) -> tuple:
    """Find the core mission propellant that makes the whole parallel+series sequence deliver dv_target.

    Mass at lift-off: M0 = u_above + dry_core + m_p(1+f_unburned) + m_startup + sum(group loaded masses).
    The delta-v burn starts after start-up propellant is consumed. Returns (m_p, phases).
    Monotonic in m_p, so a bracketed bisection is used (robust, no derivative needed).
    """
    boost_mass = sum(g.m_total_kg for g in groups)

    def dv_of(mp):
        m_burn_start = u_above_kg + dry_core_kg + mp * (1.0 + f_unburned) + boost_mass
        return (total_dv(phase_sequence(m_burn_start, mdot_core_kgs, isp_core_eff_s, mp, groups, core_throttle)),
                m_burn_start)

    # The core burns alongside every booster group, so it needs at least mdot x (their burn times) of propellant, and
    # with that much the stage already delivers some delta-v. A target below it has no solution: the bisection used
    # to settle on the boundary and report "the core runs out of propellant 0 kg before the boosters burn out", with
    # fixes to the boosters - the wrong levers (reported 2026-12-12, probing PSLV-, GSLV- and Falcon Heavy-like
    # vehicles). The way out is a larger delta-v share for this stage, or less core thrust, so say that.
    m_min = core_propellant_alongside(mdot_core_kgs, groups, core_throttle)
    if m_min > 0:
        try:
            dv_min, _ = dv_of(m_min * (1.0 + 1e-6))
        except BoosterError:
            dv_min = None                   # another failure (mass, burn time): the checks below report it
        if dv_min is not None and dv_target_mps < dv_min:
            t_b = sum(g.burn_time_s for g in groups)
            mdot_max = _core_flow_for_share(dv_target_mps, u_above_kg, dry_core_kg, f_unburned, mdot_core_kgs,
                                            isp_core_eff_s, groups, boost_mass, t_b, core_throttle)
            # The booster levers the old refusal offered stay, in its order: they were measured to settle (10 % on the
            # burn time; shrink first when the boosters outweigh the core). The caller adds the stage's own levers.
            g0_ = groups[0]
            m_boost = sum(g.n * getattr(g, "m_prop_mission_each_kg", 0.0) for g in groups)
            n_boost = sum(g.n for g in groups) or 1
            lever = []
            if m_boost > m_min:
                typed, each = _typed_load(g0_, m_min / n_boost)
                lever.append({"label": f"Carry {each:,.0f} kg per booster instead of {typed:,.0f} kg",
                              "path": "boosters.propellant_mass_each_kg", "value": round(each, 1), "booster": "shrink",
                              "note": "brings the boosters' total propellant down to what the core burns alongside "
                                      "them. At the same burn time that lowers their thrust in proportion - a starting "
                                      "point, not an optimum"})
            lever.append({"label": f"Shorten the booster burn to {0.90 * g0_.burn_time_s:.0f} s",
                          "path": "boosters.burn_time_s", "value": round(0.90 * g0_.burn_time_s, 1), "booster": "burn",
                          "note": "a shorter burn is less core propellant used alongside the boosters. 10 % at a time "
                                  "because the limit moves with the vehicle, and a thinner margin oscillates"})
            raise BoosterError(
                f"the boosters give this stage more than its delta-v share. The core burns "
                f"{m_min / t_b if t_b > 0 else mdot_core_kgs:,.0f} kg/s{' on average' if core_throttle and core_throttle[0] < 1 else ''} "
                f"alongside them for {t_b:.0f} s, so it needs at least {m_min:,.0f} kg of propellant, and with that "
                f"much the stage already delivers {dv_min:,.0f} m/s against the {dv_target_mps:,.0f} m/s it is "
                "allocated. A core that outlasts its boosters cannot deliver less: give the stage a larger share of "
                "the delta-v, or less core thrust (a smaller core mass flow uses less propellant while the boosters "
                "burn)", field="vehicle.dv_fractions", options=lever, dv_min_mps=dv_min, mdot_max_kgs=mdot_max)
    lo, hi = 1.0, max(10.0, (u_above_kg + dry_core_kg + boost_mass) * 50.0)
    try:
        dv_hi, _ = dv_of(hi)
    except BoosterError as ex:
        raise BoosterError(f"cannot bracket the core propellant solution: {ex}") from ex
    if dv_hi < dv_target_mps:
        raise BoosterError(f"even {hi:,.0f} kg of core propellant delivers only {dv_hi:,.0f} m/s of the required "
                           f"{dv_target_mps:,.0f} m/s: the stage is infeasible with these masses")
    for _ in range(max_iter):
        mid = 0.5 * (lo + hi)
        try:
            dv_mid, _ = dv_of(mid)
        except BoosterError:
            lo = mid           # too little core propellant: core cannot outlast the boosters
            continue
        if dv_mid < dv_target_mps:
            lo = mid
        else:
            hi = mid
        if (hi - lo) <= tol * max(1.0, hi):
            break
    mp = 0.5 * (lo + hi)
    _, m_burn_start = dv_of(mp)
    return mp, phase_sequence(m_burn_start, mdot_core_kgs, isp_core_eff_s, mp, groups, core_throttle)
