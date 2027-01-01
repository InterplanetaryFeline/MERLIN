"""What each input IS, in one place, for the page.

A design file's `d` field was written by whoever wrote that file, and often says something about the value rather
than the parameter: "Circular", "Unused", "Vandenberg-like latitude", or just the label again ("Vacuum specific
impulse"). Those notes are worth keeping, but they do not tell a reader what the field means. This table does; the
page shows it as the description and keeps the file's own text underneath as a note when it adds something.

Keys are the normalised paths of gui_meta.normalise, with a library entry's name collapsed to `*` as well
(`propellants.*.role`). Only the meaning is stated here - no values, no page numbers: the values live in the files
and the citations in the method register, so nothing here can go stale against them.
"""
from __future__ import annotations

import re

#: measured 2026-12-23 (first review's C11): a solid motor's chamber pressure, c* and area ratio change its nozzle
#: and nothing else - its Isp is an input and its mass comes from the casing relation
_NOZ_ONLY = " It shapes the nozzle only: the motor's mass and Isp (which you give) do not depend on it."

_STAGE = {
    # --- the stage as a whole
    "name": "A name for this stage, used in the drawings, tables and reports. It has no effect on the sizing.",
    "stage_type": "Liquid (engines fed from tanks) or solid (a motor whose casing holds the propellant). It decides "
                  "which of the other inputs the stage has.",
    "diameter_m": "Outer diameter of the stage's structure (skirts, intertank, interstage). The tanks or motor casing "
                  "fill it unless a narrower tank diameter is set.",
    "max_length_m": "Longest this stage may be, for a stage that travels on its own by road, rail or ship. Measured "
                    "from the aft skirt to the top of the interstage above it (the interstage counts with the stage "
                    "below). A longer stage is refused, offered a higher limit or a wider stage that fits. Empty "
                    "means no limit.",
    "fuel": "The fuel this stage burns, chosen from the propellant library. Its density sizes the fuel tank.",
    "oxidizer": "The oxidiser this stage burns, chosen from the propellant library. Its density sizes the oxidiser "
                "tank.",
    "propellant": "The solid propellant cast in the motor, chosen from the solid propellant library. Its density "
                  "sizes the casing and its c* and burn-rate law feed the internal ballistics.",
    "propellant_combination": "A named fuel/oxidiser pair from the library. Picking one fills the fuel, the oxidiser "
                              "and the mixture ratio; leave it empty to set those yourself.",
    "mixture_ratio_OF": "Mass of oxidiser burned per unit mass of fuel (O/F). It splits the stage's propellant "
                        "between the two tanks.",
    "residual_fraction": "Propellant left on board at burnout - trapped in lines, sumps and tank walls - as a "
                         "fraction of the mission propellant. It is carried all the way and gives no delta-v.",
    "loading_margin_fraction": "Extra propellant loaded beyond what the mission needs, as a fraction of the mission "
                               "propellant. It is still on board at burnout, so it costs mass without adding "
                               "delta-v.",
    "startup_time_s": "Engine start-up time at full propellant flow. The propellant burned in it is loaded and "
                      "consumed but earns no delta-v.",
    "inert_mass_margin_fraction": "Growth margin added once to the stage's summed dry mass, as a fraction of it, for "
                                  "the mass that conceptual relations do not capture.",
    "structure_mode": "How the stage's dry mass is found: built up item by item from the mass relations "
                      "(bottom_up), or as one structural factor of the propellant (aggregate_s).",
    "structural_factor_s": "Inert mass / (inert mass + propellant mass) of the stage, used only when the structure "
                           "is sized as one structural factor (aggregate_s).",
    "structure_mass_factor": "Multiplier on the tank and unpressurised-structure mass relations: 1 keeps the "
                             "metallic values as published; below 1 represents lighter (e.g. composite) structure.",
    "avionics_mass_override_kg": "Avionics mass for this stage, replacing the avionics mass relation. Empty uses the "
                                 "relation.",
    "feed_system_mass_per_engine_kg": "Mass of feed lines and valves per engine that the engine mass relation does "
                                      "not include.",
    "separation_hardware_mass_kg": "Mass of the hardware that separates this stage from the one above (bolts, "
                                   "springs, ordnance). Not added on a solid stage whose casing method is a "
                                   "published whole-stage regression, which already holds it.",
    "other_equipment_mass_kg": "Any other dry mass carried by the stage (power, extra harness, thermal protection), "
                               "lumped into one figure. Not added on a solid stage whose casing method is a "
                               "published whole-stage regression, which already holds it.",
    "pressurant_mass_fraction_of_propellant": "Mass of the tank pressurant gas and its bottles, as a fraction of the "
                                              "loaded propellant.",
    # --- the liquid engine
    "engine.name": "A name for the engine, used in tables and reports.",
    "engine.from_database": "A real engine from the engine database. Picking one fills thrust, Isp, chamber "
                            "pressure, area ratio, mass, size and mixture ratio from the database; leave it empty "
                            "for a 'rubber' engine sized to the vehicle.",
    "engine.n_engines": "Number of engines on this stage. Thrust is shared equally between them.",
    "engine.isp_vac_s": "Specific impulse of the engine in vacuum: the thrust it gives per unit weight of propellant "
                        "burned per second, with no outside air pressure on the nozzle. The figure used for an "
                        "upper stage.",
    "engine.isp_sl_s": "Specific impulse of the engine at sea level, where outside air pressure on the nozzle exit "
                       "lowers it below the vacuum value. Used for a first stage at lift-off.",
    "engine.isp_effective_mode": "Which Isp the rocket equation uses for this stage: the vacuum value, a weighted mix "
                                 "of sea-level and vacuum (for a stage that starts in the atmosphere), or one you give.",
    "engine.isp_sl_weight": "Weight given to the sea-level Isp when the effective Isp is a weighted mix; the vacuum "
                            "Isp gets the rest (1/3 gives one third sea level, two thirds vacuum).",
    "engine.isp_effective_user_s": "The effective Isp to use when the Isp mode is 'user'.",
    "engine.thrust_to_weight_ignition": "Thrust-to-weight ratio at this stage's ignition, from which the engine "
                                        "thrust is sized. For the first stage it is the lift-off T/W, with sea-level "
                                        "thrust and any ground-lit boosters included; for an upper stage, vacuum "
                                        "thrust over the weight at its ignition.",
    "engine.thrust_vac_per_engine_N": "Vacuum thrust of one engine, when the thrust is given rather than sized from "
                                      "a T/W. Empty sizes the thrust from the T/W.",
    "engine.chamber_pressure_Pa": "Pressure in the combustion chamber. It feeds the gimbal mass relation and, when "
                                  "the engine is sized from the Edberg & Costa relations, the throat size.",
    "engine.expansion_ratio": "Nozzle exit area divided by throat area. A larger ratio gives more vacuum Isp and a "
                              "bigger, heavier nozzle.",
    "engine.exit_diameter_m": "Diameter of the nozzle exit. It sets the engine's footprint in the aft skirt and the "
                              "exit area that reduces sea-level thrust.",
    "engine.length_m": "Overall length of the engine, chamber plus nozzle. Part of it sits inside the aft skirt.",
    "engine.embed_fraction": "Fraction of the engine's length that sits inside the aft skirt; the rest protrudes "
                             "below the stage.",
    "engine.geometry_method": "Where the engine's length and exit diameter come from: values you give, or Edberg & Costa's "
                              "relations (which need a chamber pressure and c*).",
    "engine.cstar_mps": "Characteristic velocity c* of the engine, a measure of combustion performance. Read only when "
                        "the engine's size comes from the Edberg & Costa relations, which size the throat from it.",
    "engine.mass_method": "How the engine's dry mass is found: Edberg & Costa's engine mass relation, that relation "
                          "corrected against real engines, or a mass you give.",
    "engine.mass_user_per_engine_kg": "Dry mass of one engine, used when the engine mass method is 'user'.",
    "engine.gimbal_method": "How the gimbal (thrust-vector actuation) mass is found: Edberg & Costa's gimbal relation "
                            "(needs a chamber pressure), a mass you give, or none.",
    "engine.gimbal_user_per_engine_kg": "Gimbal mass per engine, used when the gimbal method is 'user'.",
    "engine.throttle_min_fraction": "Lowest throttle setting the engine can run at, as a fraction of full thrust "
                                    "(1 = it cannot throttle). Below 1, the engines ease off to hold the burnout "
                                    "acceleration limit - in the sizing and in the simulated ascent - and, in the "
                                    "simulated ascent, through maximum dynamic pressure; the burn gets longer.",
    "tank.construction": "Whether the tank wall is the stage's skin. Structural: the tank is the outer skin and carries "
                         "the loads, so it has the stage's diameter. Inside a separate skin: the tank only holds its "
                         "propellant, and a skin at the stage diameter carries the loads; that skin's mass is added, "
                         "at the same mass per square metre as the skirts. Exposed: the tank is narrower than the stage with nothing over it, so "
                         "the stage necks in. Narrowing a structural tank switches it to a separate skin.",
    "engine.feed_system": "How the propellant reaches the engines. Pump-fed: turbopumps, tanks at a few bar. "
                          "Pressure-fed: the tanks push it in, so they must hold more than the chamber pressure; their "
                          "walls are sized from that pressure, and the helium and its bottle replace the pressurant "
                          "fraction. Used on upper stages.",
    "engine.use_upper_stage_engine": "First stage only. Fly a multiple of the second stage's engines: the same engine "
                                     "core (propellants, mixture ratio, mass flow per engine) with this stage's own "
                                     "sea-level nozzle and Isp. The count is the multiple of stage 2's that comes "
                                     "closest to this stage's lift-off thrust-to-weight, and it replaces the engine "
                                     "count above; the Summary says what was chosen and why.",
    "engine.cycle": "The engine's power cycle (gas generator, staged combustion, expander...): how its pumps are driven. "
                    "It changes no mass by itself. The Isp estimate uses it to work out what the turbine takes, and a "
                    "check compares the chamber pressure with what engines of that cycle run at.",
    # --- the solid motor
    "motor.name": "A name for the motor, used in tables and reports.",
    "motor.from_database": "A real solid motor from the database. Picking one fills its propellant, Isp, thrust and "
                           "size; leave it empty to size the motor to the vehicle.",
    "motor.n_motors": "Number of motor casings in this stage.",
    "motor.isp_vac_s": "Specific impulse of the motor in vacuum. The figure used for an upper stage.",
    "motor.isp_sl_s": "Specific impulse of the motor at sea level, lower than the vacuum value because of the "
                      "outside air pressure on the nozzle exit. Used for a first stage at lift-off.",
    "motor.isp_effective_mode": "Which Isp the rocket equation uses for this motor: the vacuum value, a weighted mix "
                                "of sea-level and vacuum, or one you give.",
    "motor.isp_sl_weight": "Weight given to the sea-level Isp when the effective Isp is a weighted mix; the vacuum "
                           "Isp gets the rest.",
    "motor.isp_effective_user_s": "The effective Isp to use when the Isp mode is 'user'.",
    "motor.thrust_mode": "What sets the motor's thrust: a lift-off T/W, a thrust you give, or a burn time you give "
                         "(thrust then follows from propellant mass over burn time).",
    "motor.thrust_to_weight_ignition": "Thrust-to-weight ratio at ignition, used when the thrust mode is T/W. For a "
                                       "first stage, sea-level thrust over lift-off weight.",
    "motor.thrust_vac_total_N": "Total vacuum thrust of the stage's motors, used when the thrust mode is fixed "
                                "thrust.",
    "motor.burn_time_s": "Time the motor burns, used when the thrust mode is burn time; otherwise it is a result.",
    "motor.chamber_pressure_Pa": "Average pressure in the motor case during the burn. With the Edberg & Costa nozzle "
                                 "relations it sets the throat, and so the nozzle's exit diameter and length." + _NOZ_ONLY,
    "motor.cstar_mps": "Characteristic velocity c* of the motor's propellant, a measure of combustion performance. "
                       "It sizes the throat when the nozzle comes from the Edberg & Costa relations." + _NOZ_ONLY,
    "motor.expansion_ratio": "Nozzle exit area divided by throat area. With the Edberg & Costa nozzle relations it "
                             "sets the exit diameter and the length of the nozzle." + _NOZ_ONLY,
    "motor.exit_diameter_m": "Diameter of the nozzle exit. Computed when the nozzle comes from the Edberg & Costa relations.",
    "motor.nozzle_length_m": "Length of nozzle protruding below the casing. Computed when the nozzle comes from "
                             "the Edberg & Costa relations.",
    "motor.nozzle_geometry_method": "Where the nozzle's length and exit diameter come from: Edberg & Costa's relations, or "
                                    "values you give.",
    "motor.embed_fraction": "Fraction of the nozzle submerged inside the aft dome; the rest protrudes.",
    "motor.casing_mass_method": "How the casing (inert) mass is found: one of Edberg & Costa's or published relations, a "
                                "fraction of the propellant, or a mass you give. in_range uses each published relation inside the "
                                "propellant range it was fitted to.",
    "motor.casing_mass_fraction": "Casing mass divided by propellant mass, used when the casing method is a mass "
                                  "fraction.",
    "motor.casing_mass_kg": "Casing mass, used when the casing method is a mass you give.",
    "motor.casing_volume_factor": "Casing internal volume divided by propellant volume: the room the grain's bore "
                                  "and slots and the liner take up.",
    "motor.dome_aspect_ratio": "Shape of the casing's end domes: dome radius divided by dome height (1 = "
                               "hemispherical).",
    "motor.wall_thickness_assumed_m": "Casing wall thickness used to turn the internal volume into outside "
                                      "dimensions for the drawing and layout.",
    "motor.igniter_mass_kg": "Igniter mass carried in addition to the casing. Zero when the casing relation already "
                             "includes it.",
    "motor.tvc_mass_kg": "Thrust-vector-control mass carried in addition to the casing. Zero when the casing relation "
                         "already includes it.",
    # --- tanks
    "tank.arrangement": "Separate tanks joined by an intertank, one tank split by a common bulkhead (shorter and "
                        "lighter), or several small tanks side by side in a ring inside the stage's skin (shortest, for "
                        "small upper stages such as Vega's AVUM).",
    "tank.order_bottom_to_top": "Which tank sits nearer the engines.",
    "tank.diameter_m": "Outer diameter of the tanks. Empty fills the stage diameter; set it lower when the tank end "
                       "caps alone would hold more than the stage needs. For tanks side by side it is the widest one tank may "
                       "be; empty makes each as wide as the ring allows.",
    "tank.material": "The tank wall material, chosen from the material library. It sets the cryogenic shrinkage and "
                     "matters for the pressure-vessel mass method and the structural checks.",
    "tank.dome_aspect_ratio": "Shape of the tank end domes: dome radius divided by dome height (1 = hemisphere, "
                              "about 1.41 = 2:1 ellipsoid). Flatter domes make a shorter stage.",
    "tank.ullage_fuel": "Empty gas space left in the fuel tank above the propellant, as a fraction of the tank "
                        "volume.",
    "tank.ullage_oxidizer": "Empty gas space left in the oxidiser tank above the propellant, as a fraction of the "
                            "tank volume.",
    "tank.load_temperature_K": "Temperature of the tank when it is loaded; for a cryogenic propellant it sets how "
                               "much the tank shrinks from its built size.",
    "tank.insulated_fuel": "Whether the fuel tank carries external insulation (its mass is added from the "
                           "propellant's insulation figure, per square metre of tank). Room-temperature and storable "
                           "propellants have none in the library (RP-1: 0 kg/m2), so for "
                           "them it adds nothing.",
    "tank.insulated_oxidizer": "Whether the oxidiser tank carries external insulation (its mass is added from the "
                               "propellant's insulation figure, per square metre of tank). Storable oxidisers have "
                               "none in the library, so for them it adds nothing.",
    "tank.mass_method_fuel": "How the fuel tank's mass is found: per kg of propellant (only for propellants the "
                             "table covers), per cubic metre of volume, as a pressure vessel, as a fraction of the "
                             "propellant, or a mass you give.",
    "tank.mass_method_oxidizer": "How the oxidiser tank's mass is found: per kg of propellant (only for propellants "
                                 "the table covers), per cubic metre of volume, as a pressure vessel, as a fraction "
                                 "of the propellant, or a mass you give.",
    "tank.mass_fraction_fuel": "Fuel tank mass divided by fuel mass, used by the mass-fraction method.",
    "tank.mass_fraction_oxidizer": "Oxidiser tank mass divided by oxidiser mass, used by the mass-fraction method.",
    "tank.pressure_fuel_Pa": "Operating pressure of the fuel tank, used by the pressure-vessel mass method.",
    "tank.pressure_oxidizer_Pa": "Operating pressure of the oxidiser tank, used by the pressure-vessel mass method.",
    "tank.user_mass_fuel_kg": "Fuel tank mass you give, used when the fuel tank method is 'user mass'.",
    "tank.user_mass_oxidizer_kg": "Oxidiser tank mass you give, used when the oxidiser tank method is 'user mass'.",
    "tank.wall_thickness_assumed_m": "Wall thickness used to turn tank volume into outside dimensions when the wall "
                                     "is not sized as a pressure vessel.",
    # --- layout
    "layout.aft_skirt_over_D": "Length of the aft skirt (engine section) divided by the stage diameter. It is made "
                               "longer if the embedded part of the engine needs more room.",
    "layout.fwd_skirt_over_D": "Length of the forward skirt divided by the stage diameter.",
    "layout.intertank_over_D": "Length of the intertank between separate tanks divided by the stage diameter.",
    "layout.interstage_clearance_m": "Axial gap between the nozzle of the stage above and the top of this stage, "
                                     "inside the interstage.",
    "layout.interstage_min_length_m": "Shortest the interstage above this stage may be. Not used for the top stage.",
    "layout.interstage_half_angle_deg": "Steepest cone half-angle allowed where the diameter changes between this "
                                        "stage and the next.",
}

_BOOSTER = {
    "type": "Solid or liquid strap-on boosters.",
    "name": "A name for the boosters, used in drawings and reports.",
    "n_total": "Number of strap-on boosters around the core.",
    "max_length_m": "Longest one booster may be, nose included (a road or rail limit). A longer booster is refused, "
                    "offered a higher limit or a wider booster that fits. Empty means no limit.",
    "n_ground_lit": "How many boosters ignite at lift-off; the rest ignite when the first ones burn out.",
    "attach_stage": "The core stage the boosters are attached to and burn alongside.",
    "diameter_m": "Outer diameter of one booster.",
    "propellant": "Solid propellant of the boosters, from the solid propellant library.",
    "fuel": "Fuel of a liquid booster, from the propellant library.",
    "oxidizer": "Oxidiser of a liquid booster, from the propellant library.",
    "mixture_ratio_OF": "Oxidiser/fuel mass ratio of a liquid booster.",
    "propellant_mass_each_kg": "Propellant burned by one booster during the mission.",
    "burn_time_s": "Time one booster burns.",
    "thrust_mode": "What sets the boosters' thrust: the burn time (thrust = propellant flow x Isp), or a vacuum thrust "
                   "you give (the burn time then follows: propellant x g0 x vacuum Isp / thrust).",
    "thrust_vac_each_N": "Vacuum thrust of one booster. The burn time follows from it: propellant x g0 x vacuum Isp / "
                         "thrust.",
    "core_throttle_fraction": "Thrust of the core while the strap-ons burn, as a fraction of its full thrust, from the "
                              "time below until the last strap-on burns out. 1 = full thrust throughout.",
    "core_throttle_after_s": "Time after lift-off at which the core throttles down while the strap-ons burn.",
    "isp_vac_s": "Vacuum specific impulse of one booster.",
    "isp_sl_s": "Sea-level specific impulse of one booster, lower than the vacuum value because of the outside air "
                "pressure on the nozzle.",
    "isp_effective_mode": "Which Isp the delta-v calculation uses for the boosters: vacuum, a weighted mix of "
                          "sea-level and vacuum, or one you give.",
    "isp_sl_weight": "Weight given to the sea-level Isp in the weighted mix; the vacuum Isp gets the rest.",
    "inert_mass_method": "How a booster's inert mass is found: Edberg & Costa's steel or composite casing relation, a "
                         "fraction of the propellant, or a mass you give.",
    "inert_mass_fraction": "Inert mass divided by propellant mass, used by the mass-fraction method.",
    "inert_mass_each_kg": "Inert mass of one booster, used when you give the mass.",
    "inert_mass_margin_fraction": "Growth margin on a booster's inert mass.",
    "attach_hardware_mass_each_kg": "Mass of the attach and separation hardware per booster, carried on the booster.",
    "residual_fraction": "Propellant left in a booster at burnout, as a fraction of its propellant.",
    "casing_volume_factor": "Casing internal volume divided by propellant volume. It sets the booster's length (the "
                            "drawing, the drag); its mass comes from the inert mass method, not from this.",
    "dome_aspect_ratio": "Shape of the casing end domes: dome radius divided by dome height (1 = hemispherical). It "
                         "sets the booster's length (the drawing, the drag), not its mass.",
    "wall_thickness_assumed_m": "Casing wall thickness used to turn volume into outside dimensions for the drawing. "
                                "Not the booster's mass, which comes from the inert mass method.",
    "exit_diameter_m": "Nozzle exit diameter of one booster engine: the drawing and the base drag, not the mass or the "
                       "Isp.",
    "n_engines": "Engines on one booster, in a ring, each of the nozzle exit diameter: the drawings and the base drag. "
                 "The booster's thrust comes from its propellant, Isp and burn time (or its thrust), not from this.",
    "nozzle_length_m": "Length of the booster nozzle protruding below the casing: the drawing only.",
    "nose_length_over_D": "Length of the booster's nose cone divided by its diameter.",
    "radial_gap_m": "Gap between the core's outer surface and each booster's outer surface.",
    "base_z_offset_m": "Height of the booster nozzle exits above the core's nozzle exit: where the boosters are "
                       "drawn, not a mass.",
}

DESCRIPTIONS: dict = {f"stages.*.{k}": v for k, v in _STAGE.items()}
DESCRIPTIONS.update({f"boosters.{k}": v for k, v in _BOOSTER.items()})
DESCRIPTIONS.update({
    # --- mission
    "mission.payload_envelope_diameter_m": "Diameter of the payload's static envelope - the space it needs inside "
                                           "the fairing. The fairing is sized around it with the radial clearance.",
    "mission.payload_envelope_length_m": "Length of the payload's static envelope. The fairing is sized around it "
                                         "with the axial clearance.",
    "mission.orbit.perigee_altitude_km": "Altitude of the orbit's lowest point, where the payload is injected; for "
                                         "a circular orbit, its altitude.",
    "mission.orbit.apogee_altitude_km": "Altitude of the orbit's highest point. Empty for a circular orbit.",
    "mission.orbit.eccentricity": "Eccentricity of the target orbit, an alternative to giving the apogee altitude.",
    "mission.orbit.inclination_deg": "Angle between the orbit plane and the equator. It cannot be lower than the "
                                     "launch site's latitude without a turn in flight; for a sun-synchronous orbit it "
                                     "is computed.",
    "mission.launch_site.latitude_deg": "Latitude of the launch site. It sets how much of the Earth's rotation helps "
                                        "and the lowest inclination reachable directly.",
    "mission.launch_site.altitude_m": "Height of the launch site above sea level. Recorded; the performance model "
                                      "launches from sea level.",
    "mission.launch_site.azimuth_deg": "Launch direction, measured from north. Empty computes it from the "
                                       "inclination and latitude.",
    "mission.losses.gravity_mps": "Delta-v lost to gravity during the climb, used only when the loss model is your "
                                  "own estimates.",
    "mission.losses.drag_mps": "Delta-v lost to aerodynamic drag, used only when the loss model is your own "
                               "estimates.",
    "mission.losses.steering_mps": "Delta-v lost to steering (thrust not along the velocity), used only when the "
                                   "loss model is your own estimates.",
    "mission.losses.other_allowance_mps": "Any extra delta-v allowance added on top of the loss model.",
    "mission.payload_adapter_mass_kg": "Mass of the payload adapter (payload attach fitting), read when its mass method "
                                       "is 'Mass I give'.",
    "vehicle.payload_adapter_method": "How the payload adapter's mass is found: Edberg & Costa's relation "
                                      "(0.0755 x payload + 50 kg), 0.15 x payload for small payloads, the one that fits the "
                                      "payload, or a mass you give.",
    "mission.aerodynamics.cd_table": "Drag coefficient at each Mach number of the table, with the engines on. With no "
                                     "engines-off table it is used with the engines off too.",
    "mission.aerodynamics.cd_table_power_off": "Drag coefficient at each Mach number of the table with the engines off "
                                               "(a coast). Empty: the engines-on table is used throughout.",
    "mission.delta_v_override_mps": "A total delta-v that replaces the whole budget, for studies and tests. Empty "
                                    "builds the budget from the orbit and the losses.",
    "mission.air_launch.release_altitude_m": "Altitude at which the carrier aircraft releases the rocket.",
    "mission.air_launch.release_speed_mps": "Speed of the carrier aircraft at release, which the rocket keeps.",
    "mission.air_launch.flight_path_angle_deg": "Climb angle of the flight path at release (0: level flight).",
    "mission.launch_site.launched_from": "From a launch pad, or dropped from a carrier aircraft. An air launch starts at "
                                         "the release altitude and speed; the latitude above is then the release point's.",
    # --- vehicle and fairing
    "vehicle.dv_allocation_mode": "How the delta-v is shared between the stages: as fractions of the total, or a "
                                  "fixed delta-v for each stage.",
    "vehicle.dv_fixed_mps": "Delta-v for each stage when the split is fixed; the last may be left empty to take "
                            "whatever remains.",
    "vehicle.paf_length_over_D": "Height of the payload adapter divided by the upper-stage diameter.",
    "fairing.radial_clearance_m": "Gap between the payload envelope and the inside of the fairing, all round.",
    "fairing.axial_clearance_m": "Gap above the payload envelope inside the fairing, added to its length.",
    "fairing.nose_length_over_D": "Length of the fairing's nose divided by the fairing diameter.",
    "fairing.material": "Metal or composite fairing, which selects the areal mass the fairing mass relation uses.",
    "fairing.boattail": "Only matters when the fairing is wider than the stage under it. Part of the fairing: the taper is the "
                        "fairing's boattail skirt, of its material, and is dropped with it, as on Atlas V and Falcon 9. "
                        "Part of the upper stage: it is a conical adapter of the skirts' material that the stage carries "
                        "to orbit.",
    "fairing.mass_override_kg": "A fairing mass that replaces the mass relation. Empty uses the relation (areal "
                                "mass times area).",
    "fairing.jettison_at_stage_start": "The stage at whose ignition the fairing is dropped; until then its mass is "
                                       "carried.",
    "constraints.max_vehicle_length_m": "Longest the whole vehicle may be (a hangar or pad limit). A longer vehicle "
                                        "is refused. A vehicle carried in pieces has a limit per stage instead: "
                                        "Maximum stage length, under each stage's Layout, and Maximum booster "
                                        "length on the Boosters tab.",
    "constraints.max_accel_g": "Highest axial acceleration allowed at a stage's burnout (vacuum thrust over burnout mass; "
                               "constant thrust, no throttling). Exceeding it is a warning; when the thrust-to-weight is "
                               "optimised, it is a limit the search must keep to.",
    "constraints.min_tw_liftoff": "Lowest acceptable lift-off thrust-to-weight ratio, with sea-level thrust; a "
                                  "design below it is refused.",
    "convergence.max_iter": "Most passes the sizing loop may take before it gives up without converging.",
    # --- model assumptions
    "mer.avionics_small_kg": "Avionics mass of a small launcher - one whose payload is below the threshold.",
    "mer.avionics_large_kg": "Avionics mass of a large launcher - one whose payload is above the threshold.",
    "mer.composite_fairing_kg_m2": "Mass per square metre of a composite fairing.",
    "mer.engine_b": "Coefficient b of the engine mass relation m = T (a + b sqrt(eps)) + c, multiplying the square "
                    "root of the expansion ratio.",
    "mer.engine_c": "Constant c of the engine mass relation m = T (a + b sqrt(eps)) + c, added per engine.",
    "mer.gimbal_exp": "Exponent n of the gimbal mass relation m = k (T/Pc)^n.",
    "mer.paf_b": "Constant b of the payload adapter relation m = a m_PL + b.",
    "mer_scatter.avionics": "One-sigma uncertainty of the avionics mass, as a fraction, for the uncertainty "
                            "analysis.",
    "mer_scatter.isp_delivered": "One-sigma uncertainty of the specific impulse an engine actually delivers, as a "
                                 "fraction, for the uncertainty analysis.",
    "mer_scatter.residual_propellant": "One-sigma uncertainty of the residual propellant fraction, as a fraction, "
                                       "for the uncertainty analysis.",
    "mer_scatter.thrust_structure": "One-sigma uncertainty of the thrust structure mass relation, as a fraction, "
                                    "for the uncertainty analysis.",
    # --- libraries
    "propellants.*.density_kg_m3": "Density of the propellant as loaded. It turns propellant mass into tank volume.",
    "propellants.*.boiling_K": "Boiling point at one atmosphere. A propellant that boils below room temperature is "
                               "cryogenic, and its tank shrinks when loaded.",
    "propellants.*.insulation_kg_m2": "Mass per square metre of the external insulation its tank carries when "
                                      "insulated.",
    "propellants.*.tank_mer_per_kg": "Tank mass per kg of this propellant, for the propellant-mass tank relation. "
                                     "Empty means the relation does not cover this propellant.",
    "propellants.*.tank_mer_ref_density": "The propellant density the tank relation's coefficient was derived at; "
                                          "a propellant far from it is refused for that relation.",
    "propellant_combinations.*.fuel": "The fuel of this pair, a key into the propellant library.",
    "propellant_combinations.*.oxidizer": "The oxidiser of this pair, a key into the propellant library.",
    "propellant_combinations.*.of_ratio_optimum": "Oxidiser/fuel mass ratio that gives the highest theoretical Isp "
                                                  "with shifting equilibrium.",
    "propellant_combinations.*.of_ratio_optimum_frozen": "Oxidiser/fuel mass ratio that gives the highest "
                                                         "theoretical Isp with frozen flow.",
    "propellant_combinations.*.of_ratio_flight": "Oxidiser/fuel mass ratio real engines burning this pair run at; "
                                                 "it is what a stage takes when the pair is picked.",
    "propellant_combinations.*.Tc_ref_K": "Theoretical combustion chamber temperature at the reference condition.",
    "propellant_combinations.*.mw_ref_kg_kmol": "Mean molecular weight of the exhaust at the reference condition.",
    "propellant_combinations.*.isp_ref_frozen_s": "Theoretical Isp with frozen flow at the reference condition. "
                                                  "For comparison only: it is never filled into a stage.",
    "propellant_combinations.*.isp_ref_s": "Theoretical Isp with shifting equilibrium at the reference condition. "
                                           "For comparison only: it is never filled into a stage.",
    "propellant_combinations.*.cstar_ref_mps": "Theoretical characteristic velocity c* at the reference condition.",
    "propellant_combinations.*.bulk_sg": "Specific gravity of the fuel and oxidiser together at the optimum "
                                         "mixture ratio - how dense the pair is as a whole.",
    "solid_propellants.*.density_kg_m3": "Density of the cast propellant. It turns propellant mass into casing "
                                         "volume.",
    "solid_propellants.*.source": "Where the figures for this propellant come from.",
    "solid_propellants.*.isp_note": "What the Isp figures for this propellant refer to.",
    "tank_materials.*.name": "The material's full name.",
    "tank_materials.*.rho_kg_m3": "Density of the material. It turns wall volume into tank mass in the "
                                  "pressure-vessel method.",
    "tank_materials.*.E_Pa": "Young's modulus (stiffness) of the material, used by the buckling checks.",
    "tank_materials.*.poisson": "Poisson's ratio of the material, used by the buckling checks.",
    "tank_materials.*.alpha_per_K": "Coefficient of thermal expansion: how much the material shrinks per kelvin "
                                    "of cooling, which sets a cryogenic tank's shrinkage.",
    "tank_materials.*.joint_efficiency": "Strength of a welded joint as a fraction of the parent material; the "
                                         "allowable stress is reduced by it at the welds.",
    "tank_materials.*.t_min_m": "Thinnest wall the pressure-vessel method will size, however low the pressure "
                                "(a practical manufacturing gauge).",
    "tank_materials.*.yield_min_Pa": "Published minimum yield strength, recorded so the allowable stress can be "
                                     "traced to it.",
    "tank_materials.*.safety_factor": "Factor applied to the tank pressure before the wall is sized.",
    "tank_materials.*.corrosion_allowance_m": "Thickness added to the sized wall for corrosion or chemical milling.",
})

_LIBS = ("propellants", "propellant_combinations", "solid_propellants", "tank_materials", "launch_sites")
_STOP = {"the", "of", "a", "an", "s", "isp", "not", "applicable", "to", "in", "for", "per"}


#: inputs whose text in the design files no longer holds: the adapter mass was an override beside the method ("null =
#: use MER") until it became the method 'Mass I give' (2026-12-25)
_FILE_TEXT_OUTDATED = {"mission.payload_adapter_mass_kg"}


def key_of(path: str) -> str:
    """`stages[1].engine.isp_vac_s` -> `stages.*.engine.isp_vac_s`; `propellants.LOX.role` -> `propellants.*.role`."""
    t = re.sub(r"\[(\d+)\]", r".\1", str(path))
    t = re.sub(r"\.\d+(?=\.|$)", ".*", t)
    return re.sub(rf"^({'|'.join(_LIBS)})\.[^.]+\.", r"\1.*.", t)


_SAME = {"null": "empty", "blank": "empty", "oxidizer": "oxidiser", "orbits": "orbit"}


def _words(s: str) -> set:
    w = re.sub(r"[^a-z0-9 ]", " ", (s or "").lower()).split()
    return {_SAME.get(x, x[:-1] if len(x) > 3 and x.endswith("s") else x) for x in w} - _STOP


def describe(path: str, label: str, file_d: str | None) -> tuple:
    """(description, note) for one input: the table's meaning, and the file's own text when it adds to it.

    A file description that only restates the label ("Vacuum specific impulse", "Density") is dropped; one that
    says something about this value ("Circular", "Unused", "filled from the engine database entry ...") is kept as
    the note. With no entry in the table, the file's text stays the description."""
    mean = DESCRIPTIONS.get(key_of(path))
    if not mean:
        return file_d or "", None
    if key_of(path) in _FILE_TEXT_OUTDATED:
        return mean, None
    fd = (file_d or "").strip()
    w = _words(fd)
    # a note that is mostly the label or the meaning again says nothing new
    if not w or (len(w & (_words(label) | _words(mean))) >= 0.6 * len(w) and len(fd) < len(mean)):
        return mean, None
    return mean, fd
