"""The sized vehicle as one MATLAB struct, written to a .mat file (docs/MATLAB_EXPORT.md describes every field).

    from launch_vehicle.matlab_export import export_mat
    export_mat(res, "falcon9.mat", extras=extras, design_path=..., assumptions_path=..., overrides=...)

Design rules, each one there so a MATLAB script written against this file keeps working:

* ONE top-level variable, `vehicle`, a nested struct. Nothing is flattened into hundreds of loose variables.
* Every quantity is SI and its field name ends in its unit (`_kg`, `_m`, `_s`, `_N`, `_Pa`, `_mps`, `_deg`, ...), the
  convention MERLIN uses internally. Numbers are stored as double, so nothing is rounded on the way out.
* Missing is never zero. A number MERLIN could not compute is NaN; an optional block that does not apply (boosters
  on a vehicle without them, an analysis that was not run) is an empty array []. `isnan` and `isempty` tell them
  apart from a real 0.
* Repeated things - stages, tanks, ledger items, load stations, trajectory samples - are struct arrays or vectors,
  indexed from 1 in flight order (stage 1 lifts off). Every stage has the same fields whether it is liquid or solid;
  the fields that do not apply to it are empty.
* Names that are data - "Tank structure (fuel)" - stay data, in a `name` field, rather than being mangled into
  field names, so no information is lost to MATLAB's identifier rules.
* The schema below is the single source of truth: the exporter builds from it, docs/MATLAB_EXPORT.md is generated
  from it (`python -m launch_vehicle.matlab_export --doc`), and a test fails if a field is exported undocumented.
  `vehicle.meta.schema_version` changes only when an existing field changes meaning; new fields only add.
"""
from __future__ import annotations

import dataclasses
import datetime as _dt
import math
import os
import re

import numpy as np

SCHEMA_VERSION = "1.0"
_IDENT = re.compile(r"[^0-9A-Za-z_]")


# =========================================================================== schema
class Field:
    """One documented field: where it sits, its MATLAB type, its unit and what it means."""

    def __init__(self, key, mtype, units, desc, get=None):
        self.key, self.mtype, self.units, self.desc, self.get = key, mtype, units, desc, get


def F(key, mtype, units, desc, get=None):
    return Field(key, mtype, units, desc, get)


def _num(x):
    """A number for MATLAB: float, NaN when there is none (never 0 for 'unknown')."""
    if x is None:
        return math.nan
    if isinstance(x, bool):
        return bool(x)
    try:
        return float(x)
    except (TypeError, ValueError):
        return math.nan


def _txt(x):
    return "" if x is None else str(x)


def _g(obj, name, default=None):
    return getattr(obj, name, default) if obj is not None else default


# --- blocks: (doc path, intro, fields). A field's getter receives the block's context object(s).
META = ("vehicle.meta", "Where this file came from and how to read it.", [
    F("schema_version", "char", "-", "Version of this structure. Changes only when an existing field changes meaning."),
    F("merlin_version", "char", "-", "MERLIN version that produced the file."),
    F("exported_utc", "char", "-", "Time of export, ISO 8601, UTC."),
    F("design_name", "char", "-", "The design's name."),
    F("design_file", "char", "-", "Design file the vehicle was sized from, relative to the project folder."),
    F("assumptions_file", "char", "-", "Engineering-assumptions file used."),
    F("converged", "logical", "-", "Whether the sizing loop converged. A false here means every number is suspect."),
    F("status", "char", "-", "The sizing loop's own status message."),
    F("iterations", "double", "-", "Sizing-loop iterations used."),
    F("residual", "double", "-", "Final relative residual of the sizing loop."),
    F("units_convention", "char", "-", "How units are encoded: SI, unit suffix on every field name."),
    F("missing_value_convention", "char", "-", "NaN = could not be computed; [] = block does not apply or was not run."),
    F("coordinate_convention", "char", "-", "Axial coordinate z: metres from the stage-1 nozzle exit plane, positive up."),
    F("analyses_run", "cell of char", "-", "Names of the analyses present in vehicle.analyses."),
    F("analyses_not_run", "cell of char", "-", "Analyses MERLIN offers that were not run for this file (their fields are [])."),
    F("optimised_split", "struct or []", "-", "When the delta-v split was optimised before sizing: applied (logical), "
      "objective (char), was (double row, the design file's own fractions), now (double row, the split sized), "
      "improvement_rel (double). [] when the design does not ask for it."),
])

MISSION = ("vehicle.mission", "What the vehicle has to do, and the delta-v that takes.", [
    F("payload_mass_kg", "double", "kg", "Payload mass delivered (excluding the payload adapter)."),
    F("orbit_type", "char", "-", "LEO | SSO | GTO | GEO_VIA_GTO | GEO_DIRECT | CUSTOM."),
    F("perigee_altitude_m", "double", "m", "Injection (perigee) altitude."),
    F("apogee_altitude_m", "double", "m", "Apogee altitude; NaN for a circular orbit given by its perigee only."),
    F("eccentricity", "double", "-", "Eccentricity if given instead of the apogee; NaN otherwise."),
    F("inclination_deg", "double", "deg", "Orbit inclination as used (computed for SSO)."),
    F("orbit_semi_major_axis_m", "double", "m", "Semi-major axis of the target orbit."),
    F("orbit_eccentricity", "double", "-", "Eccentricity of the target orbit as computed."),
    F("v_injection_mps", "double", "m/s", "Inertial speed needed at injection (perigee)."),
    F("site_latitude_deg", "double", "deg", "Launch-site latitude."),
    F("site_longitude_deg", "double", "deg", "Launch-site longitude; NaN when not given."),
    F("site_altitude_m", "double", "m", "Launch-site altitude (recorded, not used by the performance model)."),
    F("launch_azimuth_deg", "double", "deg", "Launch azimuth as used."),
    F("azimuth_source", "char", "-", "Whether the azimuth was computed or given."),
    F("include_earth_rotation", "logical", "-", "Whether Earth's rotation is credited."),
    F("v_site_mps", "double", "m/s", "Speed of the launch site from Earth's rotation."),
    F("loss_model", "char", "-", "How ascent losses are estimated: book_penalty | book_k1k2 | book_simple | simulated | user."),
    F("design_margin_fraction", "double", "-", "Delta-v design margin, applied once to the subtotal."),
    F("staging_delay_s", "double", "s", "Staging/ignition delay entering the loss regression."),
    F("dv_required_mps", "double", "m/s", "Total delta-v requirement the stages were sized to."),
    F("dv_achieved_mps", "double", "m/s", "Sum of the stage delta-vs as sized."),
    F("dv_budget", "struct array", "-", "The delta-v budget, one element per line: name (char), value_mps (double), "
      "category (char: ideal | rotation | loss | maneuver | margin ...), in_total (logical: counted in the total), "
      "source (char: the method or reference)."),
    F("earth_model", "char", "-", "Earth model: wgs84_j2 (WGS-84 with J2 in the ascent), wgs84 or book (Edberg & Costa)."),
    F("air_launch", "struct or []", "-", "Carrier release conditions for an air launch, else []."),
    F("aerodynamics", "struct or []", "-", "The drag-model settings of the design, as written in it."),
    F("wind", "struct or []", "-", "The winds-aloft settings: profile, kind, gust_increment_mps."),
    F("pad_height_m", "double", "m", "Height of the launch mount, for the ground-wind load case."),
])

CONFIG = ("vehicle.configuration", "Vehicle-level choices that are not one stage's.", [
    F("n_stages", "double", "-", "Number of serial stages."),
    F("dv_allocation_mode", "char", "-", "fractions (split by fraction) or fixed (delta-v per stage given)."),
    F("dv_fractions", "double row", "-", "Share of the total delta-v given to each stage, as sized (sums to 1)."),
    F("optimise_dv_split", "logical", "-", "Whether the design asks for the split to be optimised before sizing."),
    F("optimise_objective", "char", "-", "glom | cost | payload."),
    F("payload_adapter_method", "char", "-", "mer | fraction | auto | user."),
    F("constraints", "struct", "-", "The limits the design must respect, as written in it (field names as in the YAML)."),
    F("convergence_tol", "double", "-", "Sizing-loop relative tolerance."),
    F("convergence_max_iter", "double", "-", "Sizing-loop iteration limit."),
])

PAYLOAD = ("vehicle.payload", "The payload and its adapter.", [
    F("mass_kg", "double", "kg", "Payload mass."),
    F("adapter_mass_kg", "double", "kg", "Payload adapter (PAF) mass."),
    F("envelope_diameter_m", "double", "m", "Payload envelope diameter the fairing must clear."),
    F("envelope_length_m", "double", "m", "Payload envelope length."),
    F("adapter_z_bottom_m", "double", "m", "Axial position of the adapter's base."),
    F("adapter_z_top_m", "double", "m", "Axial position of the adapter's top."),
    F("payload_z_bottom_m", "double", "m", "Axial position of the payload envelope's base."),
    F("payload_z_top_m", "double", "m", "Axial position of the payload envelope's top."),
])

FAIRING = ("vehicle.fairing", "The payload fairing.", [
    F("diameter_m", "double", "m", "Outer diameter."),
    F("nose_length_over_D", "double", "-", "Nose length over diameter."),
    F("axial_clearance_m", "double", "m", "Clearance above the payload envelope."),
    F("radial_clearance_m", "double", "m", "Clearance around the payload envelope."),
    F("material", "char", "-", "metal | composite."),
    F("jettison_at_stage_start", "double", "-", "Stage at whose start the fairing is jettisoned (N+1 = carried to burnout)."),
    F("mass_kg", "double", "kg", "Fairing mass as sized."),
    F("z_base_m", "double", "m", "Axial position of the fairing's base."),
])

STAGE = ("vehicle.stages(i)", "One element per serial stage, i = 1 .. n_stages in flight order. Every element has "
         "the same fields; those that do not apply to the stage's type are empty.", [
    F("index", "double", "-", "Stage number, 1 = lifts off."),
    F("name", "char", "-", "Stage name."),
    F("type", "char", "-", "liquid | solid."),
    F("diameter_m", "double", "m", "Outer diameter."),
    F("length_m", "double", "m", "Stage length, aft skirt to forward skirt/interstage."),
    F("z_base_m", "double", "m", "Axial position of the stage's base."),
    F("z_top_m", "double", "m", "Axial position of the stage's top."),
    F("fuel", "char", "-", "Fuel (liquid stages)."),
    F("oxidizer", "char", "-", "Oxidiser (liquid stages)."),
    F("propellant", "char", "-", "Solid propellant (solid stages)."),
    F("mixture_ratio_OF", "double", "-", "Oxidiser-to-fuel mass ratio (liquid); NaN for solid."),
    F("residual_fraction", "double", "-", "Residual propellant fraction."),
    F("loading_margin_fraction", "double", "-", "Propellant loading margin fraction."),
    F("startup_time_s", "double", "s", "Start-up time whose propellant gives no delta-v."),
    F("structure_mode", "char", "-", "bottom_up (component build-up) or aggregate_s (given structural factor)."),
    F("inert_margin_fraction", "double", "-", "Mass-growth margin on the inert mass."),
    F("structure_mass_factor", "double", "-", "Multiplier on tank and unpressurised-structure relations."),
    F("performance", "struct", "-", "Delta-v and propulsion results: dv_mps, dv_check_mps (rocket equation recomputed "
      "from the masses), isp_eff_s, mass_ratio, structural_factor_s (Edberg & Costa convention), burn_time_s, tw_ignition, "
      "tw_burnout, accel_max_g, thrust_vac_N, thrust_sl_N (NaN above the atmosphere), thrust_ref_N, "
      "thrust_ref_condition (char), mdot_kgs."),
    F("mass", "struct", "kg", "Stage masses: prop_loaded_kg, prop_mission_kg (burned for delta-v), startup_kg, "
      "residual_kg, descent_kg (kept for a recovered stage's landing; part of residual_kg), deorbit_kg (the same for a last stage brought down), loading_margin_kg, dry_kg, inert_burnout_kg (dry + residual + margin), carried_kg (everything "
      "above at ignition), ignition_kg, burn_start_kg, burnout_kg, after_separation_kg, engine_each_kg."),
    F("components", "struct array", "kg", "Dry-mass build-up, one element per item: name (char), mass_kg (double)."),
    F("propulsion", "struct", "-", "The engines (liquid) or motor (solid): kind (engine | motor), name, count, "
      "isp_vac_s, isp_sl_s, isp_mode, expansion_ratio, chamber_pressure_Pa, cstar_mps, exit_diameter_m, length_m "
      "(installed envelope), embed_fraction, cycle, database_entry; liquid: thrust_vac_per_engine_N (NaN when sized "
      "by T/W), tw_ignition_input, mass_method, gimbal_method, throttle_min; solid: thrust_mode, casing_mass_method, "
      "burn_time_input_s."),
    F("tanks", "struct array", "-", "Liquid stages: one element per propellant (count: how many equal tanks it fills, more than 1 side by side; volumes, sizes and area are of one, masses of all); solid stages: one element, the "
      "motor casing. Fields: role (fuel | oxidizer | grain), propellant, mass_loaded_kg, volume_internal_m3, "
      "volume_liquid_m3, radius_internal_m, diameter_external_m, cylinder_length_m, dome_height_m, "
      "dome_aspect_ratio, wall_thickness_m, dome_thickness_m, length_external_m, area_external_m2, tank_mass_kg, "
      "insulation_mass_kg, mass_method, count, bulkhead, z_bottom_m, z_top_m, and for a casing bore_radius_m and web_m "
      "(NaN for liquid tanks)."),
    F("tank_inputs", "struct", "-", "Liquid stages: the tank inputs (arrangement, order_bottom_to_top, "
      "dome_aspect_ratio, material, ullage, pressure_Pa, mass_method, insulated, load_temperature_K); [] for solid."),
    F("parallel_phases", "struct array or []", "-", "When strap-ons burn alongside this stage: one element per "
      "burn phase with name, duration_s, mdot_total_kgs, isp_eff_s, thrust_eff_N, m_start_kg, m_end_kg, dv_mps."),
    F("warnings", "cell of char", "-", "Warnings the sizing raised for this stage."),
])

BOOSTERS = ("vehicle.boosters", "The strap-on boosters, or [] when the vehicle has none.", [
    F("name", "char", "-", "Booster name."),
    F("kind", "char", "-", "solid | liquid."),
    F("n_total", "double", "-", "Number of boosters."),
    F("n_ground_lit", "double", "-", "How many ignite on the ground (the rest light when those burn out)."),
    F("attach_stage", "double", "-", "Core stage the boosters burn alongside."),
    F("propellant", "char", "-", "Solid propellant; '' for liquid."),
    F("fuel", "char", "-", "Liquid fuel; '' for solid."),
    F("oxidizer", "char", "-", "Liquid oxidiser; '' for solid."),
    F("isp_vac_s", "double", "s", "Vacuum Isp."),
    F("isp_sl_s", "double", "s", "Sea-level Isp; NaN when not given."),
    F("isp_eff_s", "double", "s", "Effective Isp as used."),
    F("prop_mass_each_kg", "double", "kg", "Propellant per booster."),
    F("inert_mass_each_kg", "double", "kg", "Inert mass per booster."),
    F("loaded_mass_each_kg", "double", "kg", "Loaded mass per booster."),
    F("total_mass_kg", "double", "kg", "All boosters, loaded."),
    F("thrust_vac_each_N", "double", "N", "Vacuum thrust per booster."),
    F("thrust_sl_each_N", "double", "N", "Sea-level thrust per booster; NaN when not given."),
    F("mdot_each_kgs", "double", "kg/s", "Mass flow per booster."),
    F("burn_time_s", "double", "s", "Burn time."),
    F("structural_factor_s", "double", "-", "Structural factor, Edberg & Costa convention."),
    F("diameter_m", "double", "m", "Diameter."),
    F("length_m", "double", "m", "Length."),
    F("x_offset_m", "double", "m", "Lateral distance of each booster's axis from the core's."),
    F("z_base_m", "double", "m", "Axial position of the booster's base."),
    F("z_top_m", "double", "m", "Axial position of the booster's top."),
    F("components", "struct array", "kg", "Inert-mass build-up per booster: name, mass_kg."),
    F("case", "struct or []", "-", "Motor casing / tank geometry, same fields as a stage's tanks element."),
])

GEOMETRY = ("vehicle.geometry", "The vehicle's outline, as drawn.", [
    F("total_length_m", "double", "m", "Overall length, nozzle exit to fairing tip."),
    F("max_diameter_m", "double", "m", "Largest core diameter."),
    F("max_span_m", "double", "m", "Overall width including strap-ons."),
    F("segments", "struct array", "-", "The core's outline, bottom to top, one element per segment: stage (double; 0 "
      "payload adapter, -1 fairing), kind (char: aft_skirt, tank, intertank, fwd_skirt, interstage, casing, "
      "fwd_adapter, paf, fairing_boattail, fairing_cyl, fairing_nose ...), name (char), z_bottom_m, z_top_m, length_m, "
      "diameter_bottom_m, diameter_top_m."),
    F("booster_segments", "struct array or []", "-", "One booster's outline, same fields; [] without boosters."),
    F("engine_exit_z_m", "double row", "m", "Axial position of each stage's nozzle exit plane."),
])

MASS = ("vehicle.mass", "Masses of the whole vehicle and where they sit.", [
    F("liftoff_mass_kg", "double", "kg", "Gross lift-off mass."),
    F("payload_fraction", "double", "-", "Payload over lift-off mass."),
    F("propellant_total_kg", "double", "kg", "Loaded propellant of all core stages (boosters excluded)."),
    F("dry_total_kg", "double", "kg", "Dry mass of all core stages (boosters excluded)."),
    F("ledger", "struct array", "-", "Every mass item, one element each: stage (double; 0 payload, -1 fairing, -2 "
      "boosters), group, name, mass_kg, z_m (its centre of mass), kind (dry | prop_loaded | prop_resid | ...), "
      "shape (inertia model), at_liftoff (logical: on board at lift-off; burnout residuals are false, because they "
      "are inside the loaded propellant), source."),
    F("events", "struct array", "-", "Mass properties at flight events: event, mass_kg, z_cm_m, z_cm_over_L, "
      "J_roll_kgm2, J_pitch_kgm2, J_yaw_kgm2."),
])

RESULTS = ("vehicle.results", "Headline numbers, repeated here so a script need not dig for them.", [
    F("liftoff_mass_kg", "double", "kg", "Gross lift-off mass."),
    F("liftoff_thrust_N", "double", "N", "Thrust at lift-off, strap-ons included."),
    F("liftoff_tw", "double", "-", "Thrust-to-weight at lift-off."),
    F("payload_fraction", "double", "-", "Payload over lift-off mass."),
    F("total_length_m", "double", "m", "Overall length."),
    F("max_diameter_m", "double", "m", "Largest core diameter."),
    F("dv_required_mps", "double", "m/s", "Delta-v requirement."),
    F("dv_achieved_mps", "double", "m/s", "Delta-v of the stages as sized."),
])

CHECKS = ("vehicle.checks", "Every check the sizing raised, one element each.", [
    F("level", "char", "-", "ERROR | WARNING | INFO."),
    F("code", "char", "-", "Short code of the check."),
    F("message", "char", "-", "What it says."),
    F("field", "char", "-", "The input to change to address it, as the GUI spells the path; '' when none."),
])

INPUTS = ("vehicle.inputs", "Every input of the design, as sized: one element per input, with its provenance.", [
    F("path", "char", "-", "Dotted path of the input in the design (stages[0].diameter_m)."),
    F("label", "char", "-", "Readable name."),
    F("value", "double, char, logical, cell or []", "as units", "Value as sized (after any GUI change). [] when blank."),
    F("units", "char", "-", "Units as written in the design file (may be km, deg, ...); the rest of the file is SI."),
    F("provenance", "char", "-", "user | reference | assumed: whether the value was chosen, comes from a source, "
      "or is an assumption."),
    F("source", "char", "-", "Where the value comes from."),
    F("description", "char", "-", "What the input is."),
    F("section", "char", "-", "Where the GUI shows it (Mission, Stage 1, ...)."),
    F("changed_in_gui", "logical", "-", "True when the value was changed in the GUI and differs from the file."),
])

ANALYSES = ("vehicle.analyses", "One field per analysis MERLIN offers. A field is [] when that analysis was not run. "
            "Each is converted from MERLIN's own result object, so its field names are the Python ones; the ones "
            "below are the stable, documented core of each.", [
    F("trajectory", "struct or []", "-", "The flown ascent. Vectors, one sample per row of time: t_s, h_m, x_m "
      "(downrange), v_mps, gamma_deg, m_kg, q_Pa, mach, accel_g, drag_N, thrust_N, alpha_deg. Scalars: converged, "
      "status, burnout_v_mps, burnout_h_m, burnout_gamma_deg, burnout_t_s, max_q_Pa, max_q_t_s, max_accel_g, "
      "ideal_dv_mps, gravity_loss_mps, drag_loss_mps, steering_loss_mps, propulsion_loss_mps. events: struct array "
      "of t_s and name."),
    F("aerodynamics", "struct or []", "-", "Drag coefficient against Mach number as the ascent used it: mach (row), "
      "cd (row), altitude_m (row: where the ascent reached each Mach number), model (char), reference_area_m2. "
      "[] when no trajectory was run."),
    F("loads", "struct or []", "-", "Ground and flight load cases. cases: struct array, one per case, with name, "
      "condition, z_m / axial_N / shear_N / moment_Nm (rows, one value per station along the vehicle) and the "
      "case's state; governing_bending_case, governing_axial_case."),
    F("structure", "struct or []", "-", "Shell sizing (Edberg & Costa Chapter 10): shells struct array with name, stage, "
      "R_m, L_m, t_installed_m, t_required_m, governing_driver, governing_case, mass_sized_kg, mass_model_kg; "
      "factor_of_safety, mass_ratio, notes."),
    F("stability", "struct or []", "-", "Static stability against Mach: rows (struct array of Mach, CNa, centre of "
      "pressure, static margin) and the reference area."),
    F("control", "struct or []", "-", "Control authority through the ascent: points (struct array), budget, checks."),
    F("payload_environment", "struct or []", "-", "Quasi-static load factors by event (rows) and the flight "
      "environment: flight.t_s, flight.axial_g, flight.fmh_W_m2, flight.p_kPa, flight.dpdt_kPa_s and their "
      "maxima."),
    F("ascent_optimum", "struct or []", "-", "Pitch-programme trade: baseline, best, sweep, binding limit, gains."),
    F("ballistics", "struct array or []", "-", "Solid-motor internal ballistics, one element per solid stage: "
      "points (struct array of t_s, pc_Pa, thrust_N, A_b_m2, Kn ...), action_time_s, web_burnout_t_s, "
      "thrust_max_N, pc_max_Pa, tail_fraction, ok, reason."),
    F("performance", "struct or []", "-", "Payload capability curves against altitude and inclination."),
    F("cost", "struct or []", "-", "TRANSCOST 7.2 estimate: development_wyr, flight_wyr, development_usd, flight_usd, "
      "year, elements (struct array) and the inputs used."),
    F("uncertainty", "struct or []", "-", "Monte-Carlo over the mass relationships: glom_kg (row of samples), p05, "
      "p50, p95, nominal_glom_kg, sensitivity (struct array)."),
    F("staging", "struct or []", "-", "Staging optimum: analytical and numerical optima, the sweep."),
])

BLOCKS = [META, MISSION, CONFIG, PAYLOAD, FAIRING, STAGE, BOOSTERS, GEOMETRY, MASS, RESULTS, CHECKS, INPUTS, ANALYSES]
ANALYSIS_KEYS = {"trajectory": "trajectory", "loads": "loads", "structure": "structure", "stability": "stability",
                 "control": "control", "payload_env": "payload_environment", "ascent_optimum": "ascent_optimum",
                 "ballistics": "ballistics", "performance": "performance", "cost": "cost",
                 "uncertainty": "uncertainty", "staging": "staging"}


# =========================================================================== generic conversion
def ident(name: str) -> str:
    """A valid MATLAB field name (letters, digits, underscore; starts with a letter; at most 63 characters)."""
    s = _IDENT.sub("_", str(name)).strip("_") or "x"
    if not s[0].isalpha():
        s = "x_" + s
    return s[:63]


def to_mat(v):
    """Python value -> something scipy writes as the natural MATLAB type. None becomes NaN, never 0."""
    if v is None:
        return math.nan
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, float, np.integer, np.floating)):
        return float(v)
    if isinstance(v, str):
        return v
    if isinstance(v, np.ndarray):
        return v.astype(float) if v.dtype.kind in "iuf" else v
    if dataclasses.is_dataclass(v) and not isinstance(v, type):
        return to_mat({f.name: getattr(v, f.name) for f in dataclasses.fields(v)})
    if isinstance(v, dict):
        return {ident(k): to_mat(x) for k, x in v.items() if not callable(x)}
    if isinstance(v, (list, tuple)):
        if not v:
            return np.zeros((1, 0))
        if all(isinstance(x, (int, float, np.integer, np.floating)) and not isinstance(x, bool) or x is None for x in v):
            return np.array([_num(x) for x in v], dtype=float)
        if all(isinstance(x, (bool, np.bool_)) for x in v):
            return np.array(v, dtype=bool)
        if all(isinstance(x, str) for x in v):
            return _cell(v)
        if all(isinstance(x, dict) or dataclasses.is_dataclass(x) for x in v):
            return struct_array([to_mat(x) for x in v])
        if all(isinstance(x, (list, tuple)) for x in v):
            return _cell([to_mat(x) for x in v])
        return _cell([to_mat(x) for x in v])
    if hasattr(v, "__dict__"):
        return to_mat({k: x for k, x in vars(v).items() if not k.startswith("_")})
    return str(v)


def _cell(items):
    a = np.empty((1, len(items)), dtype=object)
    for i, x in enumerate(items):
        a[0, i] = x
    return a


def struct_array(dicts: list):
    """A MATLAB struct array: every element gets every field; a field an element lacks is []."""
    if not dicts:
        return np.zeros((0, 0))
    keys = []
    for d in dicts:
        for k in d:
            if k not in keys:
                keys.append(k)
    a = np.empty((1, len(dicts)), dtype=[(k, object) for k in keys])
    for i, d in enumerate(dicts):
        for k in keys:
            a[0, i][k] = d.get(k, np.zeros((0, 0)))
    return a


EMPTY = np.zeros((0, 0))


# =========================================================================== the vehicle
def _zget(z, k):
    """A per-stage position, whether the geometry keeps it as a dict by stage number or a list in stage order."""
    if not z:
        return None
    if isinstance(z, dict):
        return z.get(k)
    return z[k - 1] if k - 1 < len(z) else None


def _tank(t, stage_index=None) -> dict:
    return {
        "role": _txt(_g(t, "role")) or ("grain" if hasattr(t, "R_bore") else ""),
        "propellant": _txt(_g(t, "propellant")),
        "mass_loaded_kg": _num(_g(t, "m_liquid_loaded")), "volume_internal_m3": _num(_g(t, "V_int")),
        "volume_liquid_m3": _num(_g(t, "V_liquid")), "radius_internal_m": _num(_g(t, "R_int")),
        "diameter_external_m": _num(2.0 * (_g(t, "R_int", math.nan) + _g(t, "t_wall", math.nan))),
        "cylinder_length_m": _num(_g(t, "h_cyl")), "dome_height_m": _num(_g(t, "h_dome")),
        "dome_aspect_ratio": _num(_g(t, "AR")), "wall_thickness_m": _num(_g(t, "t_wall")),
        "dome_thickness_m": _num(_g(t, "t_dome")), "length_external_m": _num(_g(t, "L_ext")),
        "area_external_m2": _num(_g(t, "area_ext")), "tank_mass_kg": _num(_g(t, "mass_tank_kg")),
        "insulation_mass_kg": _num(_g(t, "mass_insulation_kg")), "mass_method": _txt(_g(t, "mass_method")),
        "count": _num(_g(t, "count", 1)), "bulkhead": _txt(_g(t, "bulkhead")), "z_bottom_m": _num(_g(t, "z_bottom")), "z_top_m": _num(_g(t, "z_top")),
        "bore_radius_m": _num(_g(t, "R_bore")), "web_m": _num(_g(t, "web_m")),
    }


def _components(comp: dict):
    return struct_array([{"name": k, "mass_kg": _num(v)} for k, v in (comp or {}).items()])


def _propulsion(st, sr) -> dict:
    ps = st.motor if st.is_solid else st.engine
    env = sr.envelope
    common = {
        "kind": "motor" if st.is_solid else "engine", "name": _txt(_g(ps, "name")),
        "count": _num(_g(ps, "n_motors") if st.is_solid else _g(ps, "n_engines")),
        "isp_vac_s": _num(ps.isp_vac_s), "isp_sl_s": _num(ps.isp_sl_s), "isp_mode": _txt(ps.isp_mode),
        "expansion_ratio": _num(ps.expansion_ratio), "chamber_pressure_Pa": _num(ps.chamber_pressure_Pa),
        "cstar_mps": _num(_g(ps, "cstar_mps")),
        "exit_diameter_m": _num(_g(env, "exit_diameter_m", _g(ps, "exit_diameter_m"))),
        "length_m": _num(_g(env, "length_m", _g(ps, "length_m", _g(ps, "nozzle_length_m")))),
        "embed_fraction": _num(_g(env, "embed_fraction", ps.embed_fraction)),
        "cycle": _txt(_g(ps, "cycle")), "database_entry": _txt(_g(ps, "db_entry")),
        # liquid
        "thrust_vac_per_engine_N": _num(_g(ps, "thrust_vac_per_engine_N")), "tw_ignition_input": _num(_g(ps, "tw_ignition")),
        "mass_method": _txt(_g(ps, "mass_method")), "gimbal_method": _txt(_g(ps, "gimbal_method")),
        "throttle_min": _num(_g(ps, "throttle_min")),
        # solid
        "thrust_mode": _txt(_g(ps, "thrust_mode")), "casing_mass_method": _txt(_g(ps, "casing_mass_method")),
        "burn_time_input_s": _num(_g(ps, "burn_time_s")),
    }
    return common


def _stage(st, sr, geom) -> dict:
    k = sr.index
    tanks = [_tank(t) for t in (sr.tanks or [])]
    if st.is_solid and not tanks:
        tanks = [_tank(s.tank) for s in geom.stage_segments(k) if s.tank is not None]
    ti = EMPTY
    if not st.is_solid and st.tank is not None:
        tk = st.tank
        ti = {"arrangement": tk.arrangement, "order_bottom_to_top": _cell(list(tk.order_bottom_to_top)),
              "dome_aspect_ratio": _num(tk.dome_AR), "material": tk.material.name,
              "ullage_fuel": _num(tk.ullage_fraction.get("fuel")), "ullage_oxidizer": _num(tk.ullage_fraction.get("oxidizer")),
              "pressure_fuel_Pa": _num(tk.pressure_Pa.get("fuel")), "pressure_oxidizer_Pa": _num(tk.pressure_Pa.get("oxidizer")),
              "mass_method_fuel": tk.mass_method.get("fuel"), "mass_method_oxidizer": tk.mass_method.get("oxidizer"),
              "insulated_fuel": bool(tk.insulated.get("fuel")), "insulated_oxidizer": bool(tk.insulated.get("oxidizer")),
              "load_temperature_K": _num(tk.load_temperature_K), "diameter_m": _num(tk.diameter_m)}
    phases = struct_array([to_mat({"name": p.name, "duration_s": p.duration_s, "mdot_total_kgs": p.mdot_total_kgs,
                                   "isp_eff_s": p.isp_eff_s, "thrust_eff_N": p.thrust_eff_N, "m_start_kg": p.m_start_kg,
                                   "m_end_kg": p.m_end_kg, "dv_mps": p.dv_mps}) for p in (sr.phases or [])])
    return {
        "index": float(k), "name": _txt(sr.name), "type": _txt(sr.stage_type), "diameter_m": _num(st.diameter_m),
        "length_m": _num(sr.length_m), "z_base_m": _num(_zget(geom.stage_base_z, k)), "z_top_m": _num(_zget(geom.stage_top_z, k)),
        "fuel": "" if st.is_solid else _txt(st.fuel), "oxidizer": "" if st.is_solid else _txt(st.oxidizer),
        "propellant": _txt(st.propellant) if st.is_solid else "",
        "mixture_ratio_OF": math.nan if st.is_solid else _num(st.of_ratio),
        "residual_fraction": _num(st.residual_fraction), "loading_margin_fraction": _num(st.loading_margin_fraction),
        "startup_time_s": _num(st.startup_time_s), "structure_mode": _txt(st.structure_mode),
        "inert_margin_fraction": _num(st.inert_margin_fraction), "structure_mass_factor": _num(st.structure_mass_factor),
        "performance": {"dv_mps": _num(sr.dv_mps), "dv_check_mps": _num(sr.dv_check_mps), "isp_eff_s": _num(sr.isp_eff_s),
                        "mass_ratio": _num(sr.mass_ratio), "structural_factor_s": _num(sr.structural_factor_s),
                        "burn_time_s": _num(sr.burn_time_s), "tw_ignition": _num(sr.tw_ignition),
                        "tw_burnout": _num(sr.tw_burnout), "accel_max_g": _num(sr.accel_max_g),
                        "thrust_vac_N": _num(sr.thrust_vac_N), "thrust_sl_N": _num(sr.thrust_sl_N),
                        "thrust_ref_N": _num(sr.thrust_ref_N), "thrust_ref_condition": _txt(sr.thrust_ref_condition),
                        "mdot_kgs": _num(sr.mdot_kgs)},
        "mass": {"prop_loaded_kg": _num(sr.m_prop_loaded_kg), "prop_mission_kg": _num(sr.m_prop_mission_kg),
                 "startup_kg": _num(sr.m_startup_kg), "residual_kg": _num(sr.m_residual_kg), "descent_kg": _num(sr.m_recovery_prop_kg), "deorbit_kg": _num(sr.m_deorbit_prop_kg),
                 "loading_margin_kg": _num(sr.m_margin_prop_kg), "dry_kg": _num(sr.m_dry_kg),
                 "inert_burnout_kg": _num(sr.m_inert_burnout_kg), "carried_kg": _num(sr.m_carried_kg),
                 "ignition_kg": _num(sr.m_ignition_kg), "burn_start_kg": _num(sr.m_burn_start_kg),
                 "burnout_kg": _num(sr.m_burnout_kg), "after_separation_kg": _num(sr.m_after_sep_kg),
                 "engine_each_kg": _num(sr.engine_mass_each_kg)},
        "components": _components(sr.components),
        "propulsion": _propulsion(st, sr),
        "tanks": struct_array(tanks),
        "tank_inputs": ti,
        "parallel_phases": phases if sr.phases else EMPTY,
        "warnings": _cell([str(w) for w in (sr.warnings or [])]),
    }


def _boosters(res):
    b, bs = res.boosters, res.spec.boosters
    if b is None or bs is None:
        return EMPTY
    return {
        "name": _txt(b.name), "kind": _txt(b.kind), "n_total": float(b.n_total), "n_ground_lit": float(b.n_ground_lit),
        "attach_stage": float(b.attach_stage), "propellant": _txt(bs.propellant), "fuel": _txt(bs.fuel),
        "oxidizer": _txt(bs.oxidizer), "isp_vac_s": _num(bs.isp_vac_s), "isp_sl_s": _num(bs.isp_sl_s),
        "isp_eff_s": _num(b.isp_eff_s), "prop_mass_each_kg": _num(b.m_prop_each_kg),
        "inert_mass_each_kg": _num(b.m_inert_each_kg), "loaded_mass_each_kg": _num(b.m_loaded_each_kg),
        "total_mass_kg": _num(b.m_total_kg), "thrust_vac_each_N": _num(b.thrust_vac_each_N),
        "thrust_sl_each_N": _num(b.thrust_sl_each_N), "mdot_each_kgs": _num(b.mdot_each_kgs),
        "burn_time_s": _num(b.burn_time_s), "structural_factor_s": _num(b.structural_factor_s),
        "diameter_m": _num(b.diameter_m), "length_m": _num(b.length_m), "x_offset_m": _num(b.x_offset_m),
        "z_base_m": _num(b.z0), "z_top_m": _num(b.z1), "components": _components(b.components),
        "case": _tank(b.case) if b.case is not None else EMPTY,
    }


def _segments(segs):
    return struct_array([{"stage": float(s.stage), "kind": s.kind, "name": s.name, "z_bottom_m": _num(s.z0),
                          "z_top_m": _num(s.z1), "length_m": _num(s.length), "diameter_bottom_m": _num(s.d_bot),
                          "diameter_top_m": _num(s.d_top)} for s in segs or []])


def _aero(res, traj, design_path=""):
    """Cd against Mach as the ascent used it: the lift-off shape's drag model, each Mach number taken at the altitude
    the ascent reached it (a typical altitude for a Mach number it never reached), as trajectory.drag_table does."""
    if traj is None:
        return EMPTY
    try:
        from . import aerodynamics, trajectory as tj, drag_buildup as db
        drag = aerodynamics.model_from_config(res.spec.mission.get("aerodynamics"),
                                              root=os.path.dirname(design_path) if design_path else "")
        d = tj.ascent_vehicle_from_result(res, drag=drag).drag_for_burn(0)
        mach = [round(0.1 * i, 1) for i in range(1, 81)]
        alt = []
        for m in mach:
            h = db.representative_altitude_m(m)
            for k in range(1, len(traj.mach or [])):
                if traj.mach[k - 1] <= m <= traj.mach[k]:
                    h = traj.h_m[k]
                    break
            alt.append(h)
        cd = [float(d.cd(m, h)) for m, h in zip(mach, alt)]
        return {"mach": np.array(mach), "cd": np.array(cd), "altitude_m": np.array(alt, dtype=float),
                "model": _txt(d.kind), "reference_area_m2": _num(getattr(d, "reference_area_m2", None)
                                                                  or math.pi * res.geometry.max_diameter ** 2 / 4.0)}
    except Exception:                                            # noqa: BLE001 - an optional block, [] if it fails
        return EMPTY


def _loads(cases):
    if not cases:
        return EMPTY
    out = []
    for c in cases.values():
        if not hasattr(c, "stations"):
            continue
        st = c.stations
        out.append({"name": c.name, "condition": getattr(c, "condition", ""),
                    "z_m": np.array([s.z_m for s in st], dtype=float),
                    "axial_N": np.array([s.axial_below_N for s in st], dtype=float),
                    "shear_N": np.array([s.shear_below_N for s in st], dtype=float),
                    "moment_Nm": np.array([s.moment_Nm for s in st], dtype=float),
                    "max_moment_Nm": _num(c.max_moment_Nm), "max_axial_N": _num(c.max_axial_N),
                    "max_shear_N": _num(c.max_shear_N), "state": to_mat(getattr(c, "state", {}) or {})})
    return {"cases": struct_array(out),
            "governing_bending_case": _txt(cases.get("governing_bending_case")),
            "governing_axial_case": _txt(cases.get("governing_axial_case")),
            "governing_flight_case": _txt(cases.get("governing_flight_case"))}


def _structure(sc):
    if not sc:
        return EMPTY
    shells = [{"name": s.name, "kind": s.kind, "stage": float(s.stage), "material": s.material.name,
               "R_m": _num(s.R_m), "L_m": _num(s.L_m), "pressurised": bool(s.pressurised),
               "t_installed_m": _num(s.t_installed_m), "t_required_m": _num(s.t_required_m),
               "governing_driver": s.governing_driver, "governing_case": s.governing_case,
               "margin": _num(s.margin), "mass_sized_kg": _num(s.mass_sized_kg), "mass_model_kg": _num(s.mass_model_kg),
               "min_gauge_applied": bool(s.min_gauge_applied)} for s in sc.get("shells", [])]
    return {"shells": struct_array(shells), "factor_of_safety": _num(sc.get("factor_of_safety")),
            "mass_sized_kg": _num(sc.get("mass_sized_kg")), "mass_model_kg": _num(sc.get("mass_model_kg")),
            "mass_ratio": _num(sc.get("mass_ratio")), "notes": _cell(list(sc.get("notes") or [])),
            "skipped": _cell(list(sc.get("skipped") or []))}


def _cost(c):
    if c is None:
        return EMPTY
    from . import cost as _c
    return to_mat(_c.as_json(c))


def build(res, extras=None, design_path="", assumptions_path="", overrides=None, opt_note=None, inputs=None) -> dict:
    """The `vehicle` struct as nested Python, ready for scipy.io.savemat. Reads `res`; changes nothing."""
    from . import __version__
    from .mass_properties import at_liftoff
    extras = extras or {}
    spec, geom, m = res.spec, res.geometry, res.spec.mission
    info = res.budget.info if res.budget is not None else {}
    orbit = info.get("orbit")
    run = [k for k in ANALYSIS_KEYS if k in extras]
    from .paths import ROOT as root

    def rel(p):
        if not p:
            return ""
        try:
            return os.path.relpath(p, root).replace(os.sep, "/")
        except ValueError:
            return str(p)

    v = {}
    v["meta"] = {
        "schema_version": SCHEMA_VERSION, "merlin_version": __version__,
        "exported_utc": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "design_name": _txt(spec.name), "design_file": rel(design_path), "assumptions_file": rel(assumptions_path),
        "converged": bool(res.converged), "status": _txt(res.status), "iterations": float(res.iterations),
        "residual": _num(res.residual),
        "units_convention": "SI throughout; every field name ends in its unit (_kg, _m, _s, _N, _Pa, _mps, _deg, _K, "
                            "_kgs = kg/s, _m2, _m3, _wyr = work-years, _usd); fields without a suffix are dimensionless",
        "missing_value_convention": "NaN = a number that could not be computed; [] = a block that does not apply or an "
                                    "analysis that was not run; never 0 for unknown",
        "coordinate_convention": "z: metres along the axis from the stage-1 nozzle exit plane, positive towards the nose",
        "analyses_run": _cell([ANALYSIS_KEYS[k] for k in run]),
        "analyses_not_run": _cell([ANALYSIS_KEYS[k] for k in ANALYSIS_KEYS if k not in extras]),
        "optimised_split": to_mat({k: x for k, x in (opt_note or {}).items() if k != "result"}) if opt_note else EMPTY,
    }
    budget = struct_array([{"name": l.name, "value_mps": _num(l.value_mps), "category": l.category,
                            "in_total": bool(l.in_total), "source": l.source} for l in res.budget.lines])
    v["mission"] = {
        "payload_mass_kg": _num(spec.payload_mass_kg), "orbit_type": _txt(m.get("orbit_type")),
        "perigee_altitude_m": _num(m.get("perigee_altitude_m")), "apogee_altitude_m": _num(m.get("apogee_altitude_m")),
        "eccentricity": _num(m.get("eccentricity")), "inclination_deg": _num(info.get("inclination_deg", m.get("inclination_deg"))),
        "orbit_semi_major_axis_m": _num(_g(orbit, "a_m")), "orbit_eccentricity": _num(_g(orbit, "e")),
        "v_injection_mps": _num(info.get("v_injection_mps")), "site_latitude_deg": _num(m.get("site_latitude_deg")),
        "site_longitude_deg": _num(m.get("site_longitude_deg")), "site_altitude_m": _num(m.get("site_altitude_m")),
        "launch_azimuth_deg": _num(info.get("azimuth_deg")), "azimuth_source": _txt(info.get("azimuth_source")),
        "include_earth_rotation": bool(m.get("include_earth_rotation")), "v_site_mps": _num(info.get("v_site_mps")),
        "loss_model": _txt(m.get("loss_model")), "design_margin_fraction": _num(m.get("design_margin_fraction")),
        "staging_delay_s": _num(m.get("staging_delay_s")), "dv_required_mps": _num(res.dv_required_mps),
        "dv_achieved_mps": _num(res.dv_achieved_mps), "dv_budget": budget, "earth_model": _txt(spec.earth_model),
        "air_launch": to_mat(m.get("air_launch")) if m.get("air_launch") else EMPTY,
        "aerodynamics": to_mat(m.get("aerodynamics")) if m.get("aerodynamics") else EMPTY,
        "wind": to_mat(m.get("wind")) if m.get("wind") else EMPTY,
        "pad_height_m": _num(m.get("pad_height_m") or 0.0),
    }
    tot = sum(s.dv_mps for s in res.stages) or 1.0
    v["configuration"] = {
        "n_stages": float(len(res.stages)), "dv_allocation_mode": _txt(spec.dv_mode),
        "dv_fractions": np.array([s.dv_mps / tot for s in res.stages], dtype=float),
        "optimise_dv_split": bool(spec.optimise_dv), "optimise_objective": _txt(spec.optimise_objective),
        "payload_adapter_method": _txt(spec.paf_method), "constraints": to_mat(spec.constraints or {}),
        "convergence_tol": _num(spec.convergence.tol), "convergence_max_iter": float(spec.convergence.max_iter),
    }
    f = spec.fairing
    v["payload"] = {"mass_kg": _num(res.payload_mass_kg), "adapter_mass_kg": _num(res.paf_mass_kg),
                    "envelope_diameter_m": _num(f.envelope_diameter_m), "envelope_length_m": _num(f.envelope_length_m),
                    "adapter_z_bottom_m": _num(geom.paf_z0), "adapter_z_top_m": _num(geom.paf_z1),
                    "payload_z_bottom_m": _num(geom.payload_z0), "payload_z_top_m": _num(geom.payload_z1)}
    v["fairing"] = {"diameter_m": _num(f.diameter_m), "nose_length_over_D": _num(f.nose_length_over_D),
                    "axial_clearance_m": _num(f.axial_clearance_m), "radial_clearance_m": _num(f.radial_clearance_m),
                    "material": _txt(f.material), "jettison_at_stage_start": float(f.jettison_stage),
                    "mass_kg": _num(res.fairing_mass_kg), "z_base_m": _num(geom.fairing_base_z)}
    v["stages"] = struct_array([_stage(st, sr, geom) for st, sr in zip(spec.stages, res.stages)])
    v["boosters"] = _boosters(res)
    v["geometry"] = {"total_length_m": _num(geom.total_length), "max_diameter_m": _num(geom.max_diameter),
                     "max_span_m": _num(geom.max_span_m), "segments": _segments(geom.segments),
                     "booster_segments": _segments(geom.booster_segments) if geom.booster_segments else EMPTY,
                     "engine_exit_z_m": np.array([_num(_zget(geom.engine_exit_z, k)) for k in range(1, len(res.stages) + 1)],
                                                 dtype=float)}
    ev = (res.mass_properties or {}).get("events", [])
    v["mass"] = {
        "liftoff_mass_kg": _num(res.glom_kg), "payload_fraction": _num(res.payload_mass_kg / res.glom_kg if res.glom_kg else None),
        "propellant_total_kg": _num(sum(s.m_prop_loaded_kg for s in res.stages)),
        "dry_total_kg": _num(sum(s.m_dry_kg for s in res.stages)),
        "ledger": struct_array([{"stage": float(i.stage), "group": i.group, "name": i.name, "mass_kg": _num(i.mass_kg),
                                 "z_m": _num(i.z_m), "kind": i.kind, "shape": i.shape, "at_liftoff": bool(at_liftoff(res, i)),
                                 "source": i.source} for i in res.ledger]),
        "events": struct_array([{"event": e["event"], "mass_kg": _num(e["mass_kg"]), "z_cm_m": _num(e["z_cm_m"]),
                                 "z_cm_over_L": _num(e["z_cm_over_L"]), "J_roll_kgm2": _num(e["J_roll"]),
                                 "J_pitch_kgm2": _num(e["J_pitch"]), "J_yaw_kgm2": _num(e.get("J_yaw"))} for e in ev]),
    }
    v["results"] = {"liftoff_mass_kg": _num(res.glom_kg), "liftoff_thrust_N": _num(res.liftoff_thrust_N),
                    "liftoff_tw": _num(res.liftoff_tw), "payload_fraction": v["mass"]["payload_fraction"],
                    "total_length_m": _num(geom.total_length), "max_diameter_m": _num(geom.max_diameter),
                    "dv_required_mps": _num(res.dv_required_mps), "dv_achieved_mps": _num(res.dv_achieved_mps)}
    v["checks"] = struct_array([{"level": i.level, "code": i.code, "message": i.message, "field": _txt(i.field)}
                                for i in res.issues])
    ov = overrides or {}
    v["inputs"] = struct_array([{
        "path": it["path"], "label": _txt(it.get("label")),
        "value": to_mat(ov[it["path"]] if it["path"] in ov else it.get("value")) if (ov.get(it["path"], it.get("value")) is not None) else EMPTY,
        "units": _txt(it.get("units")), "provenance": _txt(it.get("provenance")), "source": _txt(it.get("source")),
        "description": _txt(it.get("description")), "section": _txt(it.get("section")),
        "changed_in_gui": bool(it["path"] in ov and ov[it["path"]] != it.get("value"))} for it in (inputs or [])])

    traj = extras.get("trajectory")
    a = {name: EMPTY for name in ANALYSIS_KEYS.values()}
    a["aerodynamics"] = _aero(res, traj, design_path)
    if traj is not None:
        a["trajectory"] = to_mat(traj)
    if "loads" in extras:
        a["loads"] = _loads(extras["loads"])
    if "structure" in extras:
        a["structure"] = _structure(extras["structure"])
    for k in ("stability", "control", "ascent_optimum", "performance", "uncertainty", "staging"):
        if extras.get(k) is not None:
            a[ANALYSIS_KEYS[k]] = to_mat(extras[k])
    if extras.get("payload_env") is not None:
        a["payload_environment"] = to_mat(extras["payload_env"])
    if extras.get("ballistics"):
        a["ballistics"] = to_mat(extras["ballistics"])
    if extras.get("cost") is not None:
        a["cost"] = _cost(extras["cost"])
    v["analyses"] = a
    return v


def export_mat(res, path, extras=None, design_path="", assumptions_path="", overrides=None, opt_note=None,
               inputs=None) -> str:
    """Write the vehicle to `path` as a MATLAB .mat file holding one struct, `vehicle`. Returns the path.

    `inputs` is the design's input list (webgui.design_inputs); when omitted it is read from `design_path`, so a
    script outside the GUI gets the same provenance table."""
    from scipy.io import savemat
    if inputs is None and design_path:
        from .webgui import design_inputs
        inputs = design_inputs(design_path, assumptions_path or None, describe=True)["items"]
    tree = build(res, extras, design_path, assumptions_path, overrides, opt_note, inputs)
    savemat(path, {"vehicle": tree}, long_field_names=True, do_compression=True, oned_as="row")
    return path


# =========================================================================== documentation
def markdown() -> str:
    """docs/MATLAB_EXPORT.md, generated from the schema above so the two cannot disagree."""
    out = [DOC_HEAD.strip(), ""]
    for path, intro, fields in BLOCKS:
        out += [f"### `{path}`", "", intro, "", "| Field | MATLAB type | Units | Description |", "|---|---|---|---|"]
        for fd in fields:
            out.append(f"| `{fd.key}` | {fd.mtype} | {fd.units} | {fd.desc.replace('|', '/')} |")
        out.append("")
    out.append(DOC_TAIL.strip())
    return "\n".join(out) + "\n"


DOC_HEAD = r"""
# MATLAB export

The Summary tab's **Export to MATLAB** button (or `launch_vehicle.matlab_export.export_mat` from Python) writes the
sized vehicle to a `.mat` file holding **one variable, `vehicle`**: a nested struct with the design's inputs, every
calculated result and every analysis that was run. It is meant for carrying a MERLIN preliminary design into
further engineering work in MATLAB.

This page is generated from the schema in `src/launch_vehicle/matlab_export.py`
(`python -m launch_vehicle.matlab_export --doc`), and a test fails if the exporter writes a field this page does not
describe, so the two cannot drift apart.

## Conventions

* **One struct.** Everything is under `vehicle`; nothing is flattened into loose variables.
* **SI units, named in the field.** Every quantity is SI and its field name ends in its unit: `_kg`, `_m`, `_s`,
  `_N`, `_Pa`, `_mps` (m/s), `_deg`, `_K`, `_kgs` (kg/s), `_m2`, `_m3`, `_kgm2` (kg m^2), `_wyr` (work-years),
  `_usd`. A field without a suffix is dimensionless (ratios, fractions, counts) or text. The one exception is
  `vehicle.inputs(i).value`, which keeps the units the design file writes (km, deg ...), stated in `units` beside it.
* **Precision.** Numbers are written as double. Nothing is rounded.
* **Missing is never zero.** A number MERLIN could not compute is `NaN`. A block that does not apply - boosters on a
  vehicle without them, an analysis that was not run, the tank inputs of a solid stage - is an empty array `[]`.
  Test with `isnan` and `isempty`.
* **Indexing.** Stages are a struct array, `vehicle.stages(1)` lifting off; tanks, ledger items, segments, load
  stations and trajectory samples are struct arrays or row vectors in the order MERLIN lists them (bottom to top
  for geometry, in time for flight). Every stage has the same fields whether liquid or solid, so
  `[vehicle.stages.diameter_m]` works; the fields that do not apply to a stage's type are empty or NaN.
* **Axial coordinate.** `z` is metres along the axis from the stage-1 nozzle exit plane, positive towards the nose.
* **Names stay data.** Item names such as "Tank structure (fuel)" are kept in `name` fields, never turned into field
  names, so nothing is lost to MATLAB's identifier rules. Where a Python key is not a valid MATLAB name (inside the
  analyses), it is sanitised: characters other than letters, digits and `_` become `_`, and it is cut to 63
  characters.
* **Provenance.** `vehicle.inputs` lists every input with its value as sized, units, source, description and
  provenance tag (`user`, `reference` or `assumed`), and whether it was changed in the GUI.
* **Extending it.** New MERLIN capabilities add fields; they do not rename or repurpose existing ones.
  `vehicle.meta.schema_version` changes only if an existing field changes meaning, so a script can check it.

## Structure

```
vehicle
  meta            where the file came from, conventions, which analyses ran
  mission         payload, orbit, launch site, delta-v budget
  configuration   staging split, optimiser, limits, convergence settings
  payload         payload and adapter
  fairing         payload fairing
  stages(i)       one element per serial stage
    performance     delta-v, Isp, thrust, burn time, T/W
    mass            loaded, mission, residual, dry, ignition, burnout masses
    components(j)   dry-mass build-up
    propulsion      engines or motor
    tanks(j)        propellant tanks, or the motor casing
    tank_inputs     tank settings (liquid stages)
    parallel_phases(j)  burn phases with strap-ons attached
  boosters        strap-on boosters, or []
  geometry        outline segments, overall dimensions
  mass            lift-off totals, mass ledger, mass properties at events
  results         headline numbers
  checks(i)       every check the sizing raised
  inputs(i)       every input, with provenance
  analyses        trajectory, aerodynamics, loads, structure, stability, control, payload_environment,
                  ascent_optimum, ballistics, performance, cost, uncertainty, staging
```

## Fields
"""

DOC_TAIL = r"""
## Using it in MATLAB

```matlab
S = load('falcon9.mat');            % one variable, vehicle
v = S.vehicle;

v.meta.merlin_version               % '1.4.0'
v.results.liftoff_mass_kg           % gross lift-off mass [kg]

% stages are a struct array, stage 1 first
n = numel(v.stages);
dv  = arrayfun(@(s) s.performance.dv_mps, v.stages);       % delta-v per stage [m/s]
isp = arrayfun(@(s) s.propulsion.isp_vac_s, v.stages);     % vacuum Isp per stage [s]
D   = [v.stages.diameter_m];                               % diameters [m]

% the first stage's tanks
t = v.stages(1).tanks;
for k = 1:numel(t)
    fprintf('%s tank: %.0f kg of %s, %.2f m long\n', t(k).role, t(k).mass_loaded_kg, ...
            t(k).propellant, t(k).length_external_m);
end

% boosters are [] when there are none
if ~isempty(v.boosters)
    fprintf('%d x %s, %.0f kg each\n', v.boosters.n_total, v.boosters.name, v.boosters.loaded_mass_each_kg);
end

% the mass ledger: what is on board at lift-off
L = v.mass.ledger;
onboard = sum([L([L.at_liftoff]).mass_kg]);                 % equals v.mass.liftoff_mass_kg

% an analysis is [] when it was not run
if ~isempty(v.analyses.trajectory)
    tr = v.analyses.trajectory;
    plot(tr.t_s, tr.h_m/1e3); xlabel('t [s]'); ylabel('altitude [km]');
end

% provenance of an input
in = v.inputs(strcmp({v.inputs.path}, 'mission.payload_mass_kg'));
fprintf('%s = %g %s (%s: %s)\n', in.label, in.value, in.units, in.provenance, in.source);
```

## What is not exported

* The sizing loop's iteration history (it is not kept for a GUI run).
* The drawings and charts themselves; their data is here (outline segments, trajectory, loads, ballistics).
* Library entries the design does not use (propellants, materials and engines that appear in no stage).
"""


if __name__ == "__main__":                                       # pragma: no cover
    import sys
    if "--doc" in sys.argv:
        from launch_vehicle.paths import ROOT as here
        with open(os.path.join(here, "docs", "MATLAB_EXPORT.md"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(markdown())
        print("wrote docs/MATLAB_EXPORT.md")
