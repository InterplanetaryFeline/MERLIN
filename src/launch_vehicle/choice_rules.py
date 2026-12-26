"""Choices that exclude each other, written down once and enforced twice.

Two dropdowns could be set so that they contradict: Edberg & Costa's simple loss form with a geostationary orbit, LOX in
the fuel box, a stage that names the LOX/RP-1 combination and declares liquid hydrogen, an RD-180 on a hydrogen
stage, a fixed delta-v per stage with "optimise the split" ticked. Each rule below says which option of which input
a choice elsewhere rules out, and why.

The same rules run in two places, from the same code:

* `options_state(values, ctx)` - for the page, from its current values: which options to disable, with the reason
  shown beside them, and which current selections a change elsewhere has made invalid. The page asks after every
  change, so the dropdowns are never offered in a state the engine would refuse.
* `spec_conflicts(spec)` - for validation, from the loaded design: every rule a design breaks becomes an ERROR that
  names the input and offers the fixes. A design file written by hand, or a GUI bypassed, still cannot reach the
  sizing loop in a contradictory state.

A rule only rules out what is actually inconsistent. Fuel and oxidiser are each free among the propellants of their
own role, any engine goes with a stage until it names propellants, and so on.
"""
from __future__ import annotations

import re

CIRCULAR_ORBITS = ("LEO", "SSO")
AIR_LAUNCH_LOSSES = ("user", "simulated")
_STAGE = re.compile(r"^stages\[(\d+)\]\.")


class Ctx:
    """What the rules need to know about the libraries: each propellant's role, each combination's pair and each
    real engine's propellants."""

    def __init__(self, roles: dict | None = None, combos: dict | None = None, engines: dict | None = None,
                 tank_mer: set | None = None):
        self.roles = roles or {}            # propellant -> "fuel" | "oxidizer" | None
        self.tank_mer = tank_mer            # propellants Table 8.6 has a coefficient for (None = unknown)
        self.combos = combos or {}          # combination -> {"fuel":, "oxidizer":}
        self.engines = engines or {}        # engine name -> {"fuel":, "oxidizer":} (None where not given)

    @classmethod
    def from_assumptions(cls, assump: dict, engine_db_path: str | None = None) -> "Ctx":
        def v(x):
            return x.get("v") if isinstance(x, dict) else x
        roles = {k: v((p or {}).get("role")) for k, p in (assump.get("propellants") or {}).items()}
        tank_mer = {k for k, p in (assump.get("propellants") or {}).items() if v((p or {}).get("tank_mer_per_kg")) is not None}
        combos = {k: {"fuel": v(c.get("fuel")), "oxidizer": v(c.get("oxidizer"))}
                  for k, c in (assump.get("propellant_combinations") or {}).items() if isinstance(c, dict)}
        engines = {}
        try:
            from . import engine_db
            for e in engine_db.entries(engine_db_path):
                if e.get("kind") != "solid":
                    engines[e["name"]] = {"fuel": e.get("fuel"), "oxidizer": e.get("oxidizer")}
        except Exception:                                         # noqa: BLE001 - no database, no engine rules
            pass
        return cls(roles, combos, engines, tank_mer)


def _n_stages(get, paths) -> int:
    ix = {int(m.group(1)) for p in paths for m in [_STAGE.match(p)] if m}
    return (max(ix) + 1) if ix else 0


def _same(a, b) -> bool:
    return a is not None and b is not None and str(a).strip().lower() == str(b).strip().lower()


def _blank(x) -> bool:
    return x is None or (isinstance(x, str) and not x.strip())


def evaluate(get, paths, ctx: Ctx):
    """Run every rule. `get(path)` reads a value; `paths` are the inputs that exist. Returns (disabled, conflicts):
    disabled[path][option] = reason, and the current selections that break a rule as dicts of field, message and
    options (one-click fixes)."""
    disabled: dict = {}
    conflicts: list = []

    def rule_out(path, option, why):
        disabled.setdefault(path, {})[option] = why

    # 1. Edberg & Costa's simple loss form is for circular orbits only (Eq. 3:32)
    otype = get("mission.orbit.type")
    if otype is not None and otype not in CIRCULAR_ORBITS:
        why = f"Edberg & Costa's simple form (Eq. 3:32) is for circular orbits, and the orbit type is {otype}"
        rule_out("mission.losses.model", "book_simple", why)
        if get("mission.losses.model") == "book_simple":
            conflicts.append(dict(field="mission.losses.model", message=f"Loss model 'book_simple': {why}.",
                                  options=[{"label": "Use the Edberg & Costa regression", "path": "mission.losses.model",
                                            "value": "book_penalty", "note": "Eqs. 3:36-3:38, any orbit"}]))
    # 2. an air launch needs losses that are not the ground-launch regression
    if get("mission.air_launch") not in (None, {}, ""):
        why = "an air-launched vehicle needs its own losses or the simulated ones: Edberg & Costa's regressions were fitted to ground launches"
        for opt in ("book_penalty", "book_k1k2", "book_simple"):
            rule_out("mission.losses.model", opt, why)
        if get("mission.losses.model") not in (None,) + AIR_LAUNCH_LOSSES:
            conflicts.append(dict(field="mission.losses.model", message=f"Loss model: {why}.",
                                  options=[{"label": "Use the simulated losses", "path": "mission.losses.model",
                                            "value": "simulated", "note": "from this vehicle's own flight"}]))
    # 3. a fixed delta-v per stage has nothing left for the optimiser to choose
    if get("vehicle.dv_allocation_mode") == "fixed":
        why = "the delta-v per stage is fixed, so there is no split left to optimise"
        rule_out("vehicle.optimise_dv_split", True, why)
        if get("vehicle.optimise_dv_split") is True:
            # not a contradiction the engine must refuse: the optimiser simply does not apply and the fixed values
            # are used as written (Edberg & Costa's Example 1 is sized this way), so it is a warning, not an error
            conflicts.append(dict(field="vehicle.optimise_dv_split", severity="warning",
                                  message=f"Optimise the delta-v split: {why}, so the fixed values are used as written.",
                                  options=[{"label": "Turn the optimiser off", "path": "vehicle.optimise_dv_split",
                                            "value": False, "note": "use the fixed delta-v as written"},
                                           {"label": "Split by fraction instead", "path": "vehicle.dv_allocation_mode",
                                            "value": "fractions", "note": "and let the optimiser choose it"}]))

    # 3b. thrust-to-weight is optimised inside the split search, so it needs that search on; and with Edberg & Costa's loss
    # regression the T/W reaches the losses only through the ascent time, so the answer means more with the simulated
    # losses - a warning, because the search still runs and its answer is still the model's
    tw_path = "vehicle.optimise_thrust_to_weight"
    if tw_path in paths:
        if get("vehicle.optimise_dv_split") is not True:
            why = "it is optimised inside the delta-v split search, which is off"
            rule_out(tw_path, True, why)
            if get(tw_path) is True:
                conflicts.append(dict(field=tw_path, severity="warning",
                                      message=f"Optimise thrust-to-weight: {why}, so the T/W are used as written.",
                                      options=[{"label": "Optimise the split too", "path": "vehicle.optimise_dv_split",
                                                "value": True, "note": "the T/W is searched with it"},
                                               {"label": "Do not optimise T/W", "path": tw_path, "value": False}]))
        elif get(tw_path) is True and get("mission.losses.model") not in (None, "simulated"):
            conflicts.append(dict(field=tw_path, severity="warning",
                                  message=("Optimise thrust-to-weight: with Edberg & Costa's loss regression the T/W changes the "
                                           "losses only through the total ascent time, so the optimum leans on that fit; "
                                           "the simulated losses fly each candidate and give the meaningful answer."),
                                  options=[{"label": "Use the simulated losses", "path": "mission.losses.model",
                                            "value": "simulated", "note": "slower: every candidate is flown"}]))

    # 3c. engine mass is what charges for thrust in the T/W search, and Edberg & Costa's engine relation is light against
    # real engines (mer.engine_calibration_factor, measured over the database): offer the calibrated one
    if get(tw_path) is True and get("vehicle.optimise_dv_split") is True:
        for i in range(_n_stages(get, paths)):
            mp = f"stages[{i}].engine.mass_method"
            if mp in paths and get(mp) == "mer" and get(f"stages[{i}].stage_type") != "solid":
                conflicts.append(dict(
                    field=mp, severity="warning", gui_only=True,
                    message=(f"Stage {i + 1} engine mass: the T/W search trades engine mass against losses, and "
                             "Edberg & Costa's engine relation comes out light against real engines (median -24 % over the 16 "
                             "database engines with a published mass), which pushes the optimum T/W up."),
                    options=[{"label": "Use the calibrated engine relation", "path": mp, "value": "mer_calibrated",
                              "note": "the Edberg & Costa relation times the measured correction (x1.221)"}]))

    for i in range(_n_stages(get, paths)):
        s = f"stages[{i}]"
        if get(f"{s}.stage_type") == "solid":
            continue                                      # a solid stage has no fuel, oxidiser or engine to clash
        fuel, ox = get(f"{s}.fuel"), get(f"{s}.oxidizer")
        combo = get(f"{s}.propellant_combination")
        engine = get(f"{s}.engine.from_database")
        # 4. each box holds a propellant of its own role, and not the same one twice
        for name, role in ctx.roles.items():
            if role == "oxidizer":
                rule_out(f"{s}.fuel", name, f"{name} is an oxidiser")
            elif role == "fuel":
                rule_out(f"{s}.oxidizer", name, f"{name} is a fuel")
        def usual(role, path, other):
            # LOX given as the fuel was refused with nothing to click (review/REVIEW_20.md B3): the usual propellants of
            # the role, those the library has, not the one in the other box
            pref = ("RP-1", "LH2", "LCH4") if role == "fuel" else ("LOX", "N2O4")
            have = [n for n in pref if ctx.roles.get(n) == role and not _same(n, other)]
            return [{"label": f"Use {n}", "path": path, "value": n} for n in have][:3] or None
        for path, val, role, other in ((f"{s}.fuel", fuel, "fuel", ox), (f"{s}.oxidizer", ox, "oxidizer", fuel)):
            if not _blank(val) and ctx.roles.get(val) not in (None, role):
                conflicts.append(dict(field=path, message=f"Stage {i + 1}: {val} is not "
                                                          f"{'an oxidiser' if role == 'oxidizer' else 'a fuel'}.",
                                      options=usual(role, path, other)))
        if not _blank(fuel) and _same(fuel, ox):
            conflicts.append(dict(field=f"{s}.oxidizer", message=f"Stage {i + 1}: the fuel and the oxidiser are both "
                                                                f"{fuel}.", options=usual("oxidizer", f"{s}.oxidizer", fuel)))
        # 4b. the propellant-mass tank relation (Table 8.6) has coefficients for a few propellants only. Validation
        # already refuses the pair (TANKMER, with the fixes); here the page greys the option and says why
        if ctx.tank_mer is not None:
            for role, val in (("fuel", fuel), ("oxidizer", ox)):
                path = f"{s}.tank.mass_method_{role}"
                if _blank(val) or val in ctx.tank_mer or path not in paths:
                    continue
                why = (f"the propellant-mass relation (Table 8.6) has no coefficient for {val}; it covers "
                       f"{', '.join(sorted(ctx.tank_mer))} only")
                rule_out(path, "akin_propellant_mass", why)
                if get(path) == "akin_propellant_mass":
                    conflicts.append(dict(
                        field=path, gui_only=True, message=f"Stage {i + 1}'s {role} tank: {why}.",
                        options=[{"label": "Size it by volume (Table 8.7)", "path": path, "value": "akin_volume",
                                  "note": "the volume relation works for any propellant"},
                                 {"label": "Size it as a pressure vessel", "path": path, "value": "pressure_vessel",
                                  "note": "from the tank pressure and the material's allowable stress"}]))
        # 5. a named combination fixes the pair
        c = ctx.combos.get(combo) if not _blank(combo) else None
        if c:
            for role, val in (("fuel", fuel), ("oxidizer", ox)):
                want = c.get(role)
                if not want:
                    continue
                path = f"{s}.{role}"
                for name in ctx.roles:
                    if not _same(name, want):
                        rule_out(path, name, f"the stage names the {combo} combination, whose {role} is {want}; "
                                             f"clear the combination to choose another")
                e_db = ctx.engines.get(engine) if not _blank(engine) else None
                if not _blank(val) and not _same(val, want) and e_db and _same(e_db.get(role), val):
                    # the stage's propellant is its database engine's, not a leaf of the design: "Use HTP-90" wrote
                    # stages[0].oxidizer, which the HTP example does not have (review/REVIEW_23.md B1)
                    fits = [k for k, o in ctx.combos.items()
                            if all(_same(o.get(r), e_db.get(r)) for r in ("fuel", "oxidizer") if e_db.get(r))]
                    conflicts.append(dict(
                        field=f"{s}.propellant_combination",
                        message=f"Stage {i + 1} names the {combo} combination, whose {role} is {want}, but its engine, "
                                f"{engine}, burns {val}.",
                        options=[{"label": f"Use {k}", "path": f"{s}.propellant_combination", "value": k,
                                  "note": f"what {engine} burns"} for k in fits[:2]]
                        + [{"label": "Clear the combination", "path": f"{s}.propellant_combination", "value": None,
                            "note": f"keep {engine}'s propellants"}]))
                    # no "No database engine" here: the stage then has none of the engine's figures and is refused for
                    # each missing one (checked 2026-12-26)
                    continue
                if not _blank(val) and not _same(val, want):
                    conflicts.append(dict(
                        field=path, message=f"Stage {i + 1} names the {combo} combination, whose {role} is {want}, "
                                            f"but declares {val}: it would be sized on one propellant's density and "
                                            f"another's mixture ratio.",
                        options=[{"label": f"Use {want}", "path": path, "value": want,
                                  "note": f"as the {combo} combination says"},
                                 {"label": "Clear the combination", "path": f"{s}.propellant_combination", "value": None,
                                  "note": f"keep {val}"}]))
            # and rules out the engines that burn something else
            for name, e in ctx.engines.items():
                if (e.get("fuel") and c.get("fuel") and not _same(e["fuel"], c["fuel"])) or \
                        (e.get("oxidizer") and c.get("oxidizer") and not _same(e["oxidizer"], c["oxidizer"])):
                    rule_out(f"{s}.engine.from_database", name,
                             f"{name} burns {e.get('oxidizer')}/{e.get('fuel')}, and the stage names {combo}")
        # 6. a named real engine burns what it burns
        e = ctx.engines.get(engine) if not _blank(engine) else None
        if e:
            for role, val in (("fuel", fuel), ("oxidizer", ox)):
                want = e.get(role)
                if not want:
                    continue
                path = f"{s}.{role}"
                for name in ctx.roles:
                    if not _same(name, want):
                        rule_out(path, name, f"the stage's engine, {engine}, burns {want}; pick another engine "
                                             f"or none to choose another {role}")
                if not _blank(val) and not _same(val, want):
                    conflicts.append(dict(
                        field=path, message=f"Stage {i + 1}'s engine, {engine}, burns {want}, but the stage declares "
                                            f"{val}.",
                        options=[{"label": f"Use {want}", "path": path, "value": want, "note": f"as {engine} burns"},
                                 {"label": "No database engine", "path": f"{s}.engine.from_database", "value": None,
                                  "note": "keep the stage's propellants and give the engine's figures by hand"}]))
            if not c:
                for name, other in ctx.combos.items():
                    if (other.get("fuel") and e.get("fuel") and not _same(other["fuel"], e["fuel"])) or \
                            (other.get("oxidizer") and e.get("oxidizer") and not _same(other["oxidizer"], e["oxidizer"])):
                        rule_out(f"{s}.propellant_combination", name,
                                 f"the stage's engine, {engine}, burns {e.get('oxidizer')}/{e.get('fuel')}")
    return disabled, conflicts


def options_state(values: dict, ctx: Ctx) -> dict:
    """For the page: {"disabled": {path: {option: reason}}, "conflicts": [...]} from its flat path -> value map.
    Options are keyed as strings, because the page compares strings."""
    def get(path):
        if path == "mission.air_launch":                       # a block, present when any of its leaves is set
            how = values.get("mission.launch_site.launched_from")
            if how == "ground":
                return None
            got = {k: v for k, v in values.items() if k.startswith("mission.air_launch.") and v is not None}
            return (got or {"launched_from": "air"}) if how == "air" else (got or None)
        return values.get(path)
    disabled, conflicts = evaluate(get, list(values), ctx)
    return {"disabled": {p: {str(k).lower() if isinstance(k, bool) else str(k): why for k, why in d.items()}
                         for p, d in disabled.items()},
            "conflicts": conflicts}


def spec_conflicts(spec) -> list:
    """For validation: the rules a loaded design breaks, read from the spec itself."""
    m = spec.mission
    combo_of = {}
    for note in getattr(spec, "propellant_combination_notes", []) or []:
        mm = re.match(r"stages\.(\d+)", str(note.get("context", "")))
        if mm:
            combo_of[int(mm.group(1))] = note.get("entry")
    flat = {"mission.orbit.type": m.get("orbit_type"), "mission.losses.model": m.get("loss_model"),
            "mission.air_launch": m.get("air_launch"), "vehicle.dv_allocation_mode": spec.dv_mode,
            "vehicle.optimise_dv_split": bool(spec.optimise_dv),
            "vehicle.optimise_thrust_to_weight": bool(getattr(spec, "optimise_tw", False))}
    for i, st in enumerate(spec.stages):
        s = f"stages[{i}]"
        flat[f"{s}.stage_type"] = st.stage_type
        if st.is_solid:
            continue
        flat[f"{s}.fuel"], flat[f"{s}.oxidizer"] = st.fuel, st.oxidizer
        flat[f"{s}.propellant_combination"] = combo_of.get(i)
        flat[f"{s}.engine.from_database"] = getattr(st.engine, "db_entry", None)
    _d, conflicts = evaluate(flat.get, list(flat), spec_ctx(spec))
    return [c for c in conflicts if not c.get("gui_only")]       # those validation already refuses on its own


def spec_ctx(spec) -> Ctx:
    roles = {k: getattr(p, "role", None) for k, p in (spec.propellants or {}).items()}
    combos = {k: {"fuel": getattr(c, "fuel", None), "oxidizer": getattr(c, "oxidizer", None)}
              for k, c in (getattr(spec, "propellant_combinations", None) or {}).items()}
    engines = {}
    try:
        from . import engine_db
        for e in engine_db.entries():
            if e.get("kind") != "solid":
                engines[e["name"]] = {"fuel": e.get("fuel"), "oxidizer": e.get("oxidizer")}
    except Exception:                                             # noqa: BLE001
        pass
    return Ctx(roles, combos, engines)
