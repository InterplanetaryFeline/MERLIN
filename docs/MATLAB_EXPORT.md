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

### `vehicle.meta`

Where this file came from and how to read it.

| Field | MATLAB type | Units | Description |
|---|---|---|---|
| `schema_version` | char | - | Version of this structure. Changes only when an existing field changes meaning. |
| `merlin_version` | char | - | MERLIN version that produced the file. |
| `exported_utc` | char | - | Time of export, ISO 8601, UTC. |
| `design_name` | char | - | The design's name. |
| `design_file` | char | - | Design file the vehicle was sized from, relative to the project folder. |
| `assumptions_file` | char | - | Engineering-assumptions file used. |
| `converged` | logical | - | Whether the sizing loop converged. A false here means every number is suspect. |
| `status` | char | - | The sizing loop's own status message. |
| `iterations` | double | - | Sizing-loop iterations used. |
| `residual` | double | - | Final relative residual of the sizing loop. |
| `units_convention` | char | - | How units are encoded: SI, unit suffix on every field name. |
| `missing_value_convention` | char | - | NaN = could not be computed; [] = block does not apply or was not run. |
| `coordinate_convention` | char | - | Axial coordinate z: metres from the stage-1 nozzle exit plane, positive up. |
| `analyses_run` | cell of char | - | Names of the analyses present in vehicle.analyses. |
| `analyses_not_run` | cell of char | - | Analyses MERLIN offers that were not run for this file (their fields are []). |
| `optimised_split` | struct or [] | - | When the delta-v split was optimised before sizing: applied (logical), objective (char), was (double row, the design file's own fractions), now (double row, the split sized), improvement_rel (double). [] when the design does not ask for it. |

### `vehicle.mission`

What the vehicle has to do, and the delta-v that takes.

| Field | MATLAB type | Units | Description |
|---|---|---|---|
| `payload_mass_kg` | double | kg | Payload mass delivered (excluding the payload adapter). |
| `orbit_type` | char | - | LEO / SSO / GTO / GEO_VIA_GTO / GEO_DIRECT / CUSTOM. |
| `perigee_altitude_m` | double | m | Injection (perigee) altitude. |
| `apogee_altitude_m` | double | m | Apogee altitude; NaN for a circular orbit given by its perigee only. |
| `eccentricity` | double | - | Eccentricity if given instead of the apogee; NaN otherwise. |
| `inclination_deg` | double | deg | Orbit inclination as used (computed for SSO). |
| `orbit_semi_major_axis_m` | double | m | Semi-major axis of the target orbit. |
| `orbit_eccentricity` | double | - | Eccentricity of the target orbit as computed. |
| `v_injection_mps` | double | m/s | Inertial speed needed at injection (perigee). |
| `site_latitude_deg` | double | deg | Launch-site latitude. |
| `site_longitude_deg` | double | deg | Launch-site longitude; NaN when not given. |
| `site_altitude_m` | double | m | Launch-site altitude (recorded, not used by the performance model). |
| `launch_azimuth_deg` | double | deg | Launch azimuth as used. |
| `azimuth_source` | char | - | Whether the azimuth was computed or given. |
| `include_earth_rotation` | logical | - | Whether Earth's rotation is credited. |
| `v_site_mps` | double | m/s | Speed of the launch site from Earth's rotation. |
| `loss_model` | char | - | How ascent losses are estimated: book_penalty / book_k1k2 / book_simple / simulated / user. |
| `design_margin_fraction` | double | - | Delta-v design margin, applied once to the subtotal. |
| `staging_delay_s` | double | s | Staging/ignition delay entering the loss regression. |
| `dv_required_mps` | double | m/s | Total delta-v requirement the stages were sized to. |
| `dv_achieved_mps` | double | m/s | Sum of the stage delta-vs as sized. |
| `dv_budget` | struct array | - | The delta-v budget, one element per line: name (char), value_mps (double), category (char: ideal / rotation / loss / maneuver / margin ...), in_total (logical: counted in the total), source (char: the method or reference). |
| `earth_model` | char | - | Earth model: wgs84_j2 (WGS-84 with J2 in the ascent), wgs84 or book (Edberg & Costa). |
| `air_launch` | struct or [] | - | Carrier release conditions for an air launch, else []. |
| `aerodynamics` | struct or [] | - | The drag-model settings of the design, as written in it. |
| `wind` | struct or [] | - | The winds-aloft settings: profile, kind, gust_increment_mps. |
| `pad_height_m` | double | m | Height of the launch mount, for the ground-wind load case. |

### `vehicle.configuration`

Vehicle-level choices that are not one stage's.

| Field | MATLAB type | Units | Description |
|---|---|---|---|
| `n_stages` | double | - | Number of serial stages. |
| `dv_allocation_mode` | char | - | fractions (split by fraction) or fixed (delta-v per stage given). |
| `dv_fractions` | double row | - | Share of the total delta-v given to each stage, as sized (sums to 1). |
| `optimise_dv_split` | logical | - | Whether the design asks for the split to be optimised before sizing. |
| `optimise_objective` | char | - | glom / cost / payload. |
| `payload_adapter_method` | char | - | mer / fraction / auto / user. |
| `constraints` | struct | - | The limits the design must respect, as written in it (field names as in the YAML). |
| `convergence_tol` | double | - | Sizing-loop relative tolerance. |
| `convergence_max_iter` | double | - | Sizing-loop iteration limit. |

### `vehicle.payload`

The payload and its adapter.

| Field | MATLAB type | Units | Description |
|---|---|---|---|
| `mass_kg` | double | kg | Payload mass. |
| `adapter_mass_kg` | double | kg | Payload adapter (PAF) mass. |
| `envelope_diameter_m` | double | m | Payload envelope diameter the fairing must clear. |
| `envelope_length_m` | double | m | Payload envelope length. |
| `adapter_z_bottom_m` | double | m | Axial position of the adapter's base. |
| `adapter_z_top_m` | double | m | Axial position of the adapter's top. |
| `payload_z_bottom_m` | double | m | Axial position of the payload envelope's base. |
| `payload_z_top_m` | double | m | Axial position of the payload envelope's top. |

### `vehicle.fairing`

The payload fairing.

| Field | MATLAB type | Units | Description |
|---|---|---|---|
| `diameter_m` | double | m | Outer diameter. |
| `nose_length_over_D` | double | - | Nose length over diameter. |
| `axial_clearance_m` | double | m | Clearance above the payload envelope. |
| `radial_clearance_m` | double | m | Clearance around the payload envelope. |
| `material` | char | - | metal / composite. |
| `jettison_at_stage_start` | double | - | Stage at whose start the fairing is jettisoned (N+1 = carried to burnout). |
| `mass_kg` | double | kg | Fairing mass as sized. |
| `z_base_m` | double | m | Axial position of the fairing's base. |

### `vehicle.stages(i)`

One element per serial stage, i = 1 .. n_stages in flight order. Every element has the same fields; those that do not apply to the stage's type are empty.

| Field | MATLAB type | Units | Description |
|---|---|---|---|
| `index` | double | - | Stage number, 1 = lifts off. |
| `name` | char | - | Stage name. |
| `type` | char | - | liquid / solid. |
| `diameter_m` | double | m | Outer diameter. |
| `length_m` | double | m | Stage length, aft skirt to forward skirt/interstage. |
| `z_base_m` | double | m | Axial position of the stage's base. |
| `z_top_m` | double | m | Axial position of the stage's top. |
| `fuel` | char | - | Fuel (liquid stages). |
| `oxidizer` | char | - | Oxidiser (liquid stages). |
| `propellant` | char | - | Solid propellant (solid stages). |
| `mixture_ratio_OF` | double | - | Oxidiser-to-fuel mass ratio (liquid); NaN for solid. |
| `residual_fraction` | double | - | Residual propellant fraction. |
| `loading_margin_fraction` | double | - | Propellant loading margin fraction. |
| `startup_time_s` | double | s | Start-up time whose propellant gives no delta-v. |
| `structure_mode` | char | - | bottom_up (component build-up) or aggregate_s (given structural factor). |
| `inert_margin_fraction` | double | - | Mass-growth margin on the inert mass. |
| `structure_mass_factor` | double | - | Multiplier on tank and unpressurised-structure relations. |
| `performance` | struct | - | Delta-v and propulsion results: dv_mps, dv_check_mps (rocket equation recomputed from the masses), isp_eff_s, mass_ratio, structural_factor_s (Edberg & Costa convention), burn_time_s, tw_ignition, tw_burnout, accel_max_g, thrust_vac_N, thrust_sl_N (NaN above the atmosphere), thrust_ref_N, thrust_ref_condition (char), mdot_kgs. |
| `mass` | struct | kg | Stage masses: prop_loaded_kg, prop_mission_kg (burned for delta-v), startup_kg, residual_kg, descent_kg (kept for a recovered stage's landing; part of residual_kg), deorbit_kg (the same for a last stage brought down), loading_margin_kg, dry_kg, inert_burnout_kg (dry + residual + margin), carried_kg (everything above at ignition), ignition_kg, burn_start_kg, burnout_kg, after_separation_kg, engine_each_kg. |
| `components` | struct array | kg | Dry-mass build-up, one element per item: name (char), mass_kg (double). |
| `propulsion` | struct | - | The engines (liquid) or motor (solid): kind (engine / motor), name, count, isp_vac_s, isp_sl_s, isp_mode, expansion_ratio, chamber_pressure_Pa, cstar_mps, exit_diameter_m, length_m (installed envelope), embed_fraction, cycle, database_entry; liquid: thrust_vac_per_engine_N (NaN when sized by T/W), tw_ignition_input, mass_method, gimbal_method, throttle_min; solid: thrust_mode, casing_mass_method, burn_time_input_s. |
| `tanks` | struct array | - | Liquid stages: one element per propellant (count: how many equal tanks it fills, more than 1 side by side; volumes, sizes and area are of one, masses of all); solid stages: one element, the motor casing. Fields: role (fuel / oxidizer / grain), propellant, mass_loaded_kg, volume_internal_m3, volume_liquid_m3, radius_internal_m, diameter_external_m, cylinder_length_m, dome_height_m, dome_aspect_ratio, wall_thickness_m, dome_thickness_m, length_external_m, area_external_m2, tank_mass_kg, insulation_mass_kg, mass_method, count, bulkhead, z_bottom_m, z_top_m, and for a casing bore_radius_m and web_m (NaN for liquid tanks). |
| `tank_inputs` | struct | - | Liquid stages: the tank inputs (arrangement, order_bottom_to_top, dome_aspect_ratio, material, ullage, pressure_Pa, mass_method, insulated, load_temperature_K); [] for solid. |
| `parallel_phases` | struct array or [] | - | When strap-ons burn alongside this stage: one element per burn phase with name, duration_s, mdot_total_kgs, isp_eff_s, thrust_eff_N, m_start_kg, m_end_kg, dv_mps. |
| `warnings` | cell of char | - | Warnings the sizing raised for this stage. |

### `vehicle.boosters`

The strap-on boosters, or [] when the vehicle has none.

| Field | MATLAB type | Units | Description |
|---|---|---|---|
| `name` | char | - | Booster name. |
| `kind` | char | - | solid / liquid. |
| `n_total` | double | - | Number of boosters. |
| `n_ground_lit` | double | - | How many ignite on the ground (the rest light when those burn out). |
| `attach_stage` | double | - | Core stage the boosters burn alongside. |
| `propellant` | char | - | Solid propellant; '' for liquid. |
| `fuel` | char | - | Liquid fuel; '' for solid. |
| `oxidizer` | char | - | Liquid oxidiser; '' for solid. |
| `isp_vac_s` | double | s | Vacuum Isp. |
| `isp_sl_s` | double | s | Sea-level Isp; NaN when not given. |
| `isp_eff_s` | double | s | Effective Isp as used. |
| `prop_mass_each_kg` | double | kg | Propellant per booster. |
| `inert_mass_each_kg` | double | kg | Inert mass per booster. |
| `loaded_mass_each_kg` | double | kg | Loaded mass per booster. |
| `total_mass_kg` | double | kg | All boosters, loaded. |
| `thrust_vac_each_N` | double | N | Vacuum thrust per booster. |
| `thrust_sl_each_N` | double | N | Sea-level thrust per booster; NaN when not given. |
| `mdot_each_kgs` | double | kg/s | Mass flow per booster. |
| `burn_time_s` | double | s | Burn time. |
| `structural_factor_s` | double | - | Structural factor, Edberg & Costa convention. |
| `diameter_m` | double | m | Diameter. |
| `length_m` | double | m | Length. |
| `x_offset_m` | double | m | Lateral distance of each booster's axis from the core's. |
| `z_base_m` | double | m | Axial position of the booster's base. |
| `z_top_m` | double | m | Axial position of the booster's top. |
| `components` | struct array | kg | Inert-mass build-up per booster: name, mass_kg. |
| `case` | struct or [] | - | Motor casing / tank geometry, same fields as a stage's tanks element. |

### `vehicle.geometry`

The vehicle's outline, as drawn.

| Field | MATLAB type | Units | Description |
|---|---|---|---|
| `total_length_m` | double | m | Overall length, nozzle exit to fairing tip. |
| `max_diameter_m` | double | m | Largest core diameter. |
| `max_span_m` | double | m | Overall width including strap-ons. |
| `segments` | struct array | - | The core's outline, bottom to top, one element per segment: stage (double; 0 payload adapter, -1 fairing), kind (char: aft_skirt, tank, intertank, fwd_skirt, interstage, casing, fwd_adapter, paf, fairing_boattail, fairing_cyl, fairing_nose ...), name (char), z_bottom_m, z_top_m, length_m, diameter_bottom_m, diameter_top_m. |
| `booster_segments` | struct array or [] | - | One booster's outline, same fields; [] without boosters. |
| `engine_exit_z_m` | double row | m | Axial position of each stage's nozzle exit plane. |

### `vehicle.mass`

Masses of the whole vehicle and where they sit.

| Field | MATLAB type | Units | Description |
|---|---|---|---|
| `liftoff_mass_kg` | double | kg | Gross lift-off mass. |
| `payload_fraction` | double | - | Payload over lift-off mass. |
| `propellant_total_kg` | double | kg | Loaded propellant of all core stages (boosters excluded). |
| `dry_total_kg` | double | kg | Dry mass of all core stages (boosters excluded). |
| `ledger` | struct array | - | Every mass item, one element each: stage (double; 0 payload, -1 fairing, -2 boosters), group, name, mass_kg, z_m (its centre of mass), kind (dry / prop_loaded / prop_resid / ...), shape (inertia model), at_liftoff (logical: on board at lift-off; burnout residuals are false, because they are inside the loaded propellant), source. |
| `events` | struct array | - | Mass properties at flight events: event, mass_kg, z_cm_m, z_cm_over_L, J_roll_kgm2, J_pitch_kgm2, J_yaw_kgm2. |

### `vehicle.results`

Headline numbers, repeated here so a script need not dig for them.

| Field | MATLAB type | Units | Description |
|---|---|---|---|
| `liftoff_mass_kg` | double | kg | Gross lift-off mass. |
| `liftoff_thrust_N` | double | N | Thrust at lift-off, strap-ons included. |
| `liftoff_tw` | double | - | Thrust-to-weight at lift-off. |
| `payload_fraction` | double | - | Payload over lift-off mass. |
| `total_length_m` | double | m | Overall length. |
| `max_diameter_m` | double | m | Largest core diameter. |
| `dv_required_mps` | double | m/s | Delta-v requirement. |
| `dv_achieved_mps` | double | m/s | Delta-v of the stages as sized. |

### `vehicle.checks`

Every check the sizing raised, one element each.

| Field | MATLAB type | Units | Description |
|---|---|---|---|
| `level` | char | - | ERROR / WARNING / INFO. |
| `code` | char | - | Short code of the check. |
| `message` | char | - | What it says. |
| `field` | char | - | The input to change to address it, as the GUI spells the path; '' when none. |

### `vehicle.inputs`

Every input of the design, as sized: one element per input, with its provenance.

| Field | MATLAB type | Units | Description |
|---|---|---|---|
| `path` | char | - | Dotted path of the input in the design (stages[0].diameter_m). |
| `label` | char | - | Readable name. |
| `value` | double, char, logical, cell or [] | as units | Value as sized (after any GUI change). [] when blank. |
| `units` | char | - | Units as written in the design file (may be km, deg, ...); the rest of the file is SI. |
| `provenance` | char | - | user / reference / assumed: whether the value was chosen, comes from a source, or is an assumption. |
| `source` | char | - | Where the value comes from. |
| `description` | char | - | What the input is. |
| `section` | char | - | Where the GUI shows it (Mission, Stage 1, ...). |
| `changed_in_gui` | logical | - | True when the value was changed in the GUI and differs from the file. |

### `vehicle.analyses`

One field per analysis MERLIN offers. A field is [] when that analysis was not run. Each is converted from MERLIN's own result object, so its field names are the Python ones; the ones below are the stable, documented core of each.

| Field | MATLAB type | Units | Description |
|---|---|---|---|
| `trajectory` | struct or [] | - | The flown ascent. Vectors, one sample per row of time: t_s, h_m, x_m (downrange), v_mps, gamma_deg, m_kg, q_Pa, mach, accel_g, drag_N, thrust_N, alpha_deg. Scalars: converged, status, burnout_v_mps, burnout_h_m, burnout_gamma_deg, burnout_t_s, max_q_Pa, max_q_t_s, max_accel_g, ideal_dv_mps, gravity_loss_mps, drag_loss_mps, steering_loss_mps, propulsion_loss_mps. events: struct array of t_s and name. |
| `aerodynamics` | struct or [] | - | Drag coefficient against Mach number as the ascent used it: mach (row), cd (row), altitude_m (row: where the ascent reached each Mach number), model (char), reference_area_m2. [] when no trajectory was run. |
| `loads` | struct or [] | - | Ground and flight load cases. cases: struct array, one per case, with name, condition, z_m / axial_N / shear_N / moment_Nm (rows, one value per station along the vehicle) and the case's state; governing_bending_case, governing_axial_case. |
| `structure` | struct or [] | - | Shell sizing (Edberg & Costa Chapter 10): shells struct array with name, stage, R_m, L_m, t_installed_m, t_required_m, governing_driver, governing_case, mass_sized_kg, mass_model_kg; factor_of_safety, mass_ratio, notes. |
| `stability` | struct or [] | - | Static stability against Mach: rows (struct array of Mach, CNa, centre of pressure, static margin) and the reference area. |
| `control` | struct or [] | - | Control authority through the ascent: points (struct array), budget, checks. |
| `payload_environment` | struct or [] | - | Quasi-static load factors by event (rows) and the flight environment: flight.t_s, flight.axial_g, flight.fmh_W_m2, flight.p_kPa, flight.dpdt_kPa_s and their maxima. |
| `ascent_optimum` | struct or [] | - | Pitch-programme trade: baseline, best, sweep, binding limit, gains. |
| `ballistics` | struct array or [] | - | Solid-motor internal ballistics, one element per solid stage: points (struct array of t_s, pc_Pa, thrust_N, A_b_m2, Kn ...), action_time_s, web_burnout_t_s, thrust_max_N, pc_max_Pa, tail_fraction, ok, reason. |
| `performance` | struct or [] | - | Payload capability curves against altitude and inclination. |
| `cost` | struct or [] | - | TRANSCOST 7.2 estimate: development_wyr, flight_wyr, development_usd, flight_usd, year, elements (struct array) and the inputs used. |
| `uncertainty` | struct or [] | - | Monte-Carlo over the mass relationships: glom_kg (row of samples), p05, p50, p95, nominal_glom_kg, sensitivity (struct array). |
| `staging` | struct or [] | - | Staging optimum: analytical and numerical optima, the sweep. |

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
