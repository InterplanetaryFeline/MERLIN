"""Collect what the vehicle poster shows, from the sized result and the analyses that ran with it.

Nothing here computes engineering: every number is read from the `VehicleResult` the Size button produced and
from the analyses stored with it (the capability curves of `performance.standard_curves`, the flown ascent of
`trajectory.fly_design`). A value the model does not have is `None`, and the poster leaves it out or says it is
unavailable - it never substitutes a placeholder.
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field

ORBIT_NAMES = {"LEO": "low Earth orbit", "SSO": "sun-synchronous orbit", "GTO": "geostationary transfer orbit",
               "GEO_VIA_GTO": "geostationary orbit (via a transfer orbit)", "GEO_DIRECT": "geostationary orbit",
               "CUSTOM": "orbit"}
NUMBER_WORDS = {1: "single", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six"}


@dataclass
class PosterData:
    """Everything the poster prints, as plain values. `None` means the model does not provide it."""
    name: str
    design_file: str | None
    config_id: str | None
    version: str
    yaml_description: str | None
    architecture: str                       # "Two-stage liquid-propellant launch vehicle with 4 strap-on boosters"
    propellant_summary: str                 # "LOX/RP-1 · LOX/RP-1"
    converged: bool
    status: str
    mission: dict
    geometry: dict
    masses: dict
    propulsion: list                        # one row per stage, then one for the boosters
    mass_rows: list                         # the lift-off mass by part, adding up to the GLOM
    capability: dict | None
    capability_note: str | None
    trajectory: object | None
    trajectory_note: str | None
    flight: dict
    performance: dict
    issues: dict = field(default_factory=dict)


def _raw_leaf(design_path, dotted, overrides):
    """A leaf of the design file as the run saw it: the override if the run had one, else the file's value."""
    if overrides and dotted in overrides:
        return overrides[dotted]
    if not design_path or not os.path.exists(design_path):
        return None
    try:
        import yaml
        from ..config_io import _Loader
        with open(design_path, encoding="utf-8") as f:
            node = yaml.load(f, Loader=_Loader)
        for part in dotted.split("."):
            node = node[part]
        return node.get("v") if isinstance(node, dict) and "v" in node else node
    except Exception:                                        # noqa: BLE001 - absent is a legitimate answer
        return None


def config_id(design_path, overrides) -> str | None:
    """A short fingerprint of the inputs the run was sized from: the design file's bytes and the overrides on it.
    Two posters with the same identifier describe the same inputs."""
    if not design_path or not os.path.exists(design_path):
        return None
    h = hashlib.sha1()
    with open(design_path, "rb") as f:
        h.update(f.read())
    h.update(json.dumps(overrides or {}, sort_keys=True, default=str).encode("utf-8"))
    return h.hexdigest()[:8]


def _engine_label(ps) -> str:
    """The engine's name as the design gives it. A design that sizes its own engine keeps a generic placeholder name
    (sometimes naming another propellant), so that is said plainly rather than printed as if it were a real engine."""
    name = (getattr(ps, "name", "") or "").strip()
    if getattr(ps, "db_entry", None):
        return getattr(ps, "db_entry")
    if not name or name.lower().startswith("generic"):
        return "Engine sized by MERLIN"
    return name


def _propellant(st) -> str:
    if st.is_solid:
        return st.propellant or "solid"
    return f"{st.oxidizer}/{st.fuel}"


def _architecture(res) -> str:
    n = len(res.stages)
    kinds = {s.stage_type for s in res.stages}
    kind = "solid-propellant" if kinds == {"solid"} else "liquid-propellant" if kinds == {"liquid"} else \
        "mixed liquid and solid"
    words = NUMBER_WORDS.get(n, str(n))
    text = f"{words.capitalize()}-stage {kind} launch vehicle" if n > 1 else f"Single-stage {kind} launch vehicle"
    if res.boosters is not None:
        b = res.boosters
        text += f" with {b.n_total} {b.kind} strap-on booster{'s' if b.n_total != 1 else ''}"
    return text


def _orbit(res) -> dict:
    m = res.spec.mission
    inc = (res.budget.info or {}).get("inclination_deg", m.get("inclination_deg")) if res.budget else \
        m.get("inclination_deg")
    return {"type": m.get("orbit_type"), "name": ORBIT_NAMES.get(m.get("orbit_type"), "orbit"),
            "perigee_km": m["perigee_altitude_m"] / 1e3 if m.get("perigee_altitude_m") is not None else None,
            "apogee_km": m["apogee_altitude_m"] / 1e3 if m.get("apogee_altitude_m") is not None else None,
            "eccentricity": m.get("eccentricity"), "inclination_deg": inc}


def _propulsion_rows(res) -> list:
    rows = []
    for sr in res.stages:
        st = res.spec.stages[sr.index - 1]
        ps = st.prop_system
        n = (ps.n_motors if st.is_solid else ps.n_engines) or 1
        rows.append({
            "label": f"Stage {sr.index}", "kind": sr.stage_type, "propellant": _propellant(st),
            "engine": _engine_label(ps), "n": n, "cycle": getattr(ps, "cycle", None),
            "thrust_sl_N": sr.thrust_sl_N, "thrust_vac_N": sr.thrust_vac_N,
            "thrust_vac_each_N": sr.thrust_vac_N / n if sr.thrust_vac_N else None,
            "isp_sl_s": ps.isp_sl_s, "isp_vac_s": ps.isp_vac_s, "isp_eff_s": sr.isp_eff_s,
            "of_ratio": None if st.is_solid else st.of_ratio,
            "pc_bar": ps.chamber_pressure_Pa / 1e5 if ps.chamber_pressure_Pa else None,
            "expansion_ratio": ps.expansion_ratio, "burn_s": sr.burn_time_s, "dv_mps": sr.dv_mps,
        })
    b, bs = res.boosters, res.spec.boosters
    if b is not None and bs is not None:
        prop = bs.propellant if b.kind == "solid" else f"{bs.oxidizer}/{bs.fuel}"
        rows.append({
            "label": "Boosters", "kind": b.kind, "propellant": prop or b.kind, "engine": b.name, "n": b.n_total,
            "cycle": None,
            "thrust_sl_N": b.thrust_sl_each_N * b.n_total if b.thrust_sl_each_N else None,
            "thrust_vac_N": b.thrust_vac_each_N * b.n_total, "thrust_vac_each_N": b.thrust_vac_each_N,
            "isp_sl_s": bs.isp_sl_s, "isp_vac_s": bs.isp_vac_s, "isp_eff_s": b.isp_eff_s,
            "of_ratio": bs.of_ratio if b.kind != "solid" else None, "pc_bar": None, "expansion_ratio": None,
            "burn_s": b.burn_time_s, "dv_mps": None,
        })
    return rows


def _mass_rows(res) -> list:
    """The lift-off mass by part. They add up to the GLOM exactly (tests/test_poster.py checks it)."""
    rows = []
    b = res.boosters
    if b is not None:
        rows.append({"label": f"Boosters ({b.n_total}×)", "prop_kg": b.m_prop_each_kg * b.n_total,
                     "dry_kg": b.m_total_kg - b.m_prop_each_kg * b.n_total})
    for sr in res.stages:
        rows.append({"label": f"Stage {sr.index}", "prop_kg": sr.m_prop_loaded_kg, "dry_kg": sr.m_dry_kg,
                     "s": sr.structural_factor_s})
    rows.append({"label": "Fairing", "prop_kg": 0.0, "dry_kg": res.fairing_mass_kg})
    rows.append({"label": "Payload adapter", "prop_kg": 0.0, "dry_kg": res.paf_mass_kg})
    rows.append({"label": "Payload", "prop_kg": 0.0, "dry_kg": res.payload_mass_kg, "payload": True})
    for r in rows:
        r["total_kg"] = r["prop_kg"] + r["dry_kg"]
    return rows


def _flight(tr) -> dict:
    """The flown ascent's headline numbers, or an empty dict when there is no flown ascent to quote."""
    if tr is None or not getattr(tr, "attempted", False) or not tr.t_s:
        return {}
    ins = tr.insertion or {}
    fs = tr.final_state or {}
    out = {"converged": tr.converged, "profile": tr.profile,
           "max_q_kPa": tr.max_q_Pa / 1e3, "max_q_t_s": tr.max_q_t_s, "max_q_mach": tr.max_q_mach,
           "max_q_h_km": tr.max_q_h_m / 1e3, "max_accel_g": tr.max_accel_g,
           "cutoff_t_s": tr.burnout_t_s, "cutoff_h_km": tr.burnout_h_m / 1e3, "cutoff_v_mps": tr.burnout_v_mps,
           "downrange_km": tr.downrange_m / 1e3, "losses_mps": tr.total_loss_mps,
           "gravity_loss_mps": tr.gravity_loss_mps, "drag_loss_mps": tr.drag_loss_mps,
           "steering_loss_mps": tr.steering_loss_mps,
           "end_t_s": fs.get("t_s", tr.t_s[-1]),
           "margin_mps": tr.margin_mps if tr.converged and tr.profile else None,
           "propellant_left_kg": tr.propellant_left_kg if tr.converged and tr.profile else None,
           "verdict": ins.get("verdict"), "headline": ins.get("headline"),
           "orbit_perigee_km": ins["perigee_alt_m"] / 1e3 if ins.get("perigee_alt_m") is not None else None,
           "orbit_apogee_km": ins["apogee_alt_m"] / 1e3 if ins.get("apogee_alt_m") is not None else None}
    return out


def collect(res, extras: dict | None = None, design_path: str | None = None, overrides: dict | None = None,
            version: str = "", rel_design: str | None = None, tried=()) -> PosterData:
    """Gather the poster's content from a sized result and the analyses stored with it. `tried` names analyses
    that were run for the poster and produced nothing, so it can say that rather than "not computed"."""
    extras = extras or {}
    spec, geom = res.spec, res.geometry
    m = spec.mission
    orbit = _orbit(res)
    site = _raw_leaf(design_path, "mission.launch_site.site", overrides)
    mission = {"payload_kg": res.payload_mass_kg, "orbit": orbit, "site": site or None,
               "site_latitude_deg": m.get("site_latitude_deg"), "air_launch": bool(m.get("air_launch")),
               "dv_required_mps": res.dv_required_mps, "dv_achieved_mps": res.dv_achieved_mps}
    fair_len = geom.total_length - geom.fairing_base_z if geom.fairing_base_z is not None else None
    geometry = {"height_m": geom.total_length, "max_diameter_m": geom.max_diameter,
                "span_m": geom.max_span_m if res.boosters is not None else None,
                "fairing_diameter_m": spec.fairing.diameter_m, "fairing_length_m": fair_len,
                "stages": [{"index": s.index, "diameter_m": spec.stages[s.index - 1].diameter_m,
                            "length_m": s.length_m} for s in res.stages]}
    b = res.boosters
    dry = sum(s.m_dry_kg for s in res.stages) + (b.m_total_kg - b.m_prop_each_kg * b.n_total if b else 0.0)
    prop = sum(s.m_prop_loaded_kg for s in res.stages) + (b.m_prop_each_kg * b.n_total if b else 0.0)
    masses = {"glom_kg": res.glom_kg, "dry_kg": dry, "propellant_kg": prop,
              "fairing_kg": res.fairing_mass_kg, "paf_kg": res.paf_mass_kg,
              "payload_fraction": res.payload_mass_kg / res.glom_kg if res.glom_kg else None,
              "propellant_fraction": prop / res.glom_kg if res.glom_kg else None,
              "liftoff_thrust_N": res.liftoff_thrust_N, "liftoff_tw": res.liftoff_tw}

    perf = extras.get("performance")
    cap_note = None
    if not perf:
        cap_note = ("The capability analysis ran but produced no curves for this vehicle." if "performance" in tried
                    else "The payload capability curves were not computed for this run.")
    elif not ((perf.get("vs_altitude") or {}).get("curves") or (perf.get("vs_inclination") or {}).get("points")):
        cap_note, perf = "The capability analysis returned no curves for this vehicle.", None
    tr = extras.get("trajectory")
    tr_note = None
    if tr is None:
        tr_note = ("The ascent could not be flown for this vehicle." if "trajectory" in tried
                   else "The ascent trajectory was not flown for this run.")
    elif not getattr(tr, "attempted", False) or not tr.t_s:
        tr_note = f"The ascent was not attempted: {str(getattr(tr, 'status', '')).split('.')[0]}."
        tr = None
    gto = None
    if perf and perf.get("gto"):
        g = perf["gto"]
        r185 = next((r for r in g.get("rows", []) if r.get("payload_kg") is not None), None)
        if r185:
            gto = {"payload_kg": r185["payload_kg"], "perigee_km": r185["perigee_km"], "apogee_km": g["apogee_km"],
                   "inclination_deg": g.get("inclination_deg")}
    performance = {"design_point_kg": (perf or {}).get("design_point_kg"), "gto": gto}
    errs = [i.message for i in res.issues if i.level == "ERROR"]
    warns = [i.message for i in res.issues if i.level == "WARNING"]
    return PosterData(
        name=spec.name, design_file=rel_design, config_id=config_id(design_path, overrides), version=version,
        yaml_description=_raw_leaf(design_path, "meta.description", None) or None,
        architecture=_architecture(res),
        propellant_summary=" · ".join(dict.fromkeys(_propellant(st) for st in spec.stages)),
        converged=bool(res.converged), status=res.status, mission=mission, geometry=geometry, masses=masses,
        propulsion=_propulsion_rows(res), mass_rows=_mass_rows(res),
        capability=perf, capability_note=cap_note, trajectory=tr, trajectory_note=tr_note, flight=_flight(tr),
        performance=performance, issues={"errors": errs, "warnings": warns})
