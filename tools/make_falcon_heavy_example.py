"""Write examples/falcon_heavy.yaml: SpaceX Falcon Heavy, fully expendable, as an example of liquid strap-ons, and
examples/falcon_heavy_boosters_land.yaml: the same vehicle as it flew Jupiter 3, its side boosters flying back to land.
Both are built from Falcon 9's stages, frozen at their published figures, with the core throttled as SpaceX's timeline
implies: the result is what that hardware delivers, not a vehicle sized to the payload.

    python tools/make_falcon_heavy_example.py

Built from validation/falcon9.yaml (its core and upper stage are Falcon 9's) with the boosters block laid out as
validation/delta4_heavy.yaml's. Every input is from a source or marked assumed; none was moved to make a result
agree. An example, not a check case: it is not scored by tools/run_validation.py.
"""
import copy
import os
import sys

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from launch_vehicle.config_io import _Loader                                     # noqa: E402

FH = "SpaceX Falcon Heavy page (spacex.com/vehicles/falcon-heavy)"
F9 = ("wevolver Falcon 9 Block 5: stage 1 propellant 395,700 kg, empty 25,600 kg, vacuum thrust 8,227 kN (9 Merlin 1D); "
      "orbitcodex: Isp 285 s sea level, 313 s vacuum; NASA: diameter 3.7 m (the figures of validation/falcon9.yaml)")


def S(d, path, v, s, t="reference", u=None, desc=None):
    keys, cur = path.split("."), d
    for k in keys[:-1]:
        cur = cur[int(k)] if isinstance(cur, list) else cur.setdefault(k, {})
    old = cur.get(keys[-1]) or {}
    cur[keys[-1]] = dict(v=v, u=old.get("u", u or "-"), d=old.get("d", desc or keys[-1]), s=s, t=t)


def load(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return copy.deepcopy(yaml.load(f, Loader=_Loader))


r = load("validation/falcon9.yaml")
r["boosters"] = load("validation/delta4_heavy.yaml")["boosters"]      # the layout of a liquid boosters block
b = "boosters"
S(r, "mission.payload_mass_kg", 63800.0, FH + ": 63,800 kg to LEO, fully expendable; NASASpaceflight (2018-02) gives it "
                                         "at 28.5 deg")
S(r["stages"][0], "engine.thrust_to_weight_ignition", None, "Fixed thrust: the core is a Falcon 9 first stage, whose "
  "lift-off T/W of 1.413 in validation/falcon9.yaml is Falcon 9's own and would ask a far stronger core of this heavier vehicle",
  "user")
S(r["stages"][0], "engine.thrust_vac_per_engine_N", round(8227000.0 / 9), F9 + ": 8,227 kN over 9 engines", u="N")
S(r, "constraints.max_vehicle_length_m", 120.0, "User (lenient: Falcon Heavy is 70 m)", "user")
S(r, b + ".name", "Falcon 9 first stage (side booster)", FH + ": the side boosters are Falcon 9 first stages")
S(r, b + ".type", "liquid", FH)
S(r, b + ".n_total", 2, FH + ": two side boosters")
S(r, b + ".n_ground_lit", 2, FH + ": all 27 engines light on the pad")
S(r, b + ".fuel", "RP-1", F9)
S(r, b + ".oxidizer", "LOX", F9)
S(r, b + ".mixture_ratio_OF", 2.4, "Assumed LOX/RP-1 O/F, as validation/falcon9.yaml's stages (not in the sources)", "assumed")
S(r, b + ".isp_vac_s", 313.0, F9)
S(r, b + ".isp_sl_s", 285.0, F9)
S(r, b + ".propellant_mass_each_kg", 395700.0, F9)
S(r, b + ".thrust_mode", "thrust", "The published vacuum thrust is given; the burn time follows from it", "user",
  desc="What sets the boosters' thrust: burn_time | thrust")
S(r, b + ".thrust_vac_each_N", 8227000.0, F9, u="N", desc="Vacuum thrust of one booster")
S(r, b + ".burn_time_s", round(395700.0 * 9.80665 * 313.0 / 8227000.0, 1),
  "DERIVED from the vacuum thrust: 395,700 kg x g0 x 313 s / 8,227 kN (not read while thrust_mode is thrust)", "reference")
S(r, b + ".inert_mass_method", "user_mass", "The published empty mass of a Falcon 9 first stage", "reference")
S(r, b + ".inert_mass_each_kg", 25600.0, F9 + ". A side booster also carries a nose cone and attach fittings, which "
                                         "this figure does not include", "reference")
S(r, b + ".diameter_m", 3.7, F9)
S(r, b + ".dome_aspect_ratio", 1.41421356, "As the core stage's tanks (validation/falcon9.yaml): Edberg & Costa p.476")
S(r, b + ".casing_volume_factor", 1.03, "Assumed: 3 % ullage, as the core stage's tanks (validation/falcon9.yaml)", "assumed")
S(r, b + ".wall_thickness_assumed_m", 0.004, "As the core stage's tanks (validation/falcon9.yaml)", "assumed")
S(r, b + ".n_engines", 9, FH + ": each side booster has nine Merlin 1D engines, as the core", u="-",
  desc="Engines on one booster")
S(r, b + ".exit_diameter_m", 0.92, "Merlin 1D nozzle exit, as validation/falcon9.yaml's stage 1 (one engine)", "assumed")
S(r, b + ".nozzle_length_m", 1.45, "Assumed: half of the 2.9 m Merlin 1D protrudes, as validation/falcon9.yaml's stage 1 "
                                   "(embedded fraction 0.5)", "assumed")
S(r, b + ".nose_length_over_D", 1.0, "Assumed (the side boosters' nose cones)", "assumed")
S(r, b + ".radial_gap_m", 0.3, "Assumed", "assumed")
S(r, b + ".base_z_offset_m", 0.0, "Assumed: the three cores' engines in one plane", "assumed")
S(r, b + ".attach_hardware_mass_each_kg", 0.0, "Assumed (not published)", "assumed")
S(r, b + ".inert_mass_margin_fraction", 0.0, "0: the published empty mass is flight hardware", "assumed")
S(r, b + ".residual_fraction", 0.0, "Assumed, as validation/delta4_heavy.yaml", "assumed")
for k in ("core_throttle_fraction", "core_throttle_after_s"):
    r[b].pop(k, None)
S(r, "vehicle.optimise_dv_split", False, "Off: every stage is frozen, so there is no split to choose", "user")
# Falcon Heavy is built, not sized: the core and upper stage are Falcon 9's, frozen at its published figures, and the result
# is what that hardware delivers against what the mission asks. Both examples, from 2026-12-26: sized, the expendable one
# grew to 1,730 t to carry 63.8 t, and the landing one's core came out so small beside its fixed boosters that they were
# dropped far too fast to fly back
F9S2 = "wevolver Falcon 9 Block 5: stage 2 propellant 92,670 kg, empty 3,900 kg, vacuum thrust 981 kN (the figures of tools/run_validation.py)"
for i, (mp, md, ft, src) in enumerate(((395700.0, 25600.0, 8227000.0, F9 + ". A Falcon Heavy core is a strengthened stage, "
                                        "heavier than this (not published)"), (92670.0, 3900.0, 981000.0, F9S2))):
    r["stages"][i]["frozen"] = {
        "enabled": dict(v=True, u="-", d="Freeze the stage: its hardware is given, not sized", s="Falcon Heavy is built hardware", t="user"),
        "propellant_mass_kg": dict(v=mp, u="kg", d="Mission propellant of the frozen stage", s=src, t="reference"),
        "dry_mass_kg": dict(v=md, u="kg", d="Dry mass of the frozen stage", s=src, t="reference"),
        "thrust_vac_N": dict(v=ft, u="N", d="Vacuum thrust of the frozen stage", s=src, t="reference")}
# the core throttles down while the side boosters burn (SpaceX does not say how far): worked out from SpaceX's timeline for the
# Roman launch, the side boosters' cutoff at 2:24 and the core's at 3:51. At full flow the core's 395,700 kg lasts
# 395,700 x g0 x 313 s / 8,227 kN = 147.6 s; after the boosters go it burns 87 s at full flow, so from 10 s after lift-off to
# 144 s it averages (147.6 - 87 - 10) / (144 - 10) = 0.378 of full
ROMAN = "SpaceX, 'Roman Space Telescope Mission' (spacex.com/launches/roman, read 2026-12-26): side booster engine cutoff 00:02:24, 1st stage main engine cutoff 00:03:51"
t_full = 395700.0 * 9.80665 * 313.0 / 8227000.0
S(r, b + ".core_throttle_fraction", round((t_full - (231.0 - 144.0) - 10.0) / (144.0 - 10.0), 3),
  "DERIVED from " + ROMAN + ": the core's 395,700 kg lasts 147.6 s at full flow; 87 s of it after the boosters go leaves "
  "(147.6 - 87 - 10) / (144 - 10) of full flow from 10 s to 144 s. SpaceX says only that the centre core throttles down "
  "shortly after lift-off (spacex.com/vehicles/falcon-heavy); a flight to another orbit, and Falcon 9's figures for the core",
  "reference", desc="Thrust of the core stage while the strap-ons burn, as a fraction of its full thrust")
S(r, b + ".core_throttle_after_s", 10.0, "Assumed: MERLIN's own throttle fix waits 10 s (convergence.THROTTLE_FIX_AFTER_S); "
  "SpaceX says 'shortly after liftoff'", "assumed", u="s", desc="Time after lift-off at which the core throttles down")
r["meta"] = dict(name="Falcon Heavy (expendable)",
                 description="SpaceX Falcon Heavy, fully expendable (LOX/RP-1), built from Falcon 9's stages: a Falcon 9 core and "
                             "upper stage with two Falcon 9 first stages as liquid strap-ons, asked for SpaceX's 63.8 t to LEO "
                             "(docs/RECOVERY.md says what this hardware lifts)")


def write(name, doc):
    with open(os.path.join(ROOT, "examples", name), "w", encoding="utf-8", newline="\n") as f:
        f.write("# AUTO-GENERATED by tools/make_falcon_heavy_example.py. Sources are in each leaf's 's' field.\n")
        yaml.safe_dump(doc, f, sort_keys=False, width=220)
    print("wrote examples/" + name)


write("falcon_heavy.yaml", r)

# ------------------------------------------------------------------ the side boosters fly back: Jupiter 3 (EchoStar 24)
# Falcon Heavy as it flew most often: the side boosters back to the launch site, the centre core thrown away. Jupiter 3,
# 29 July 2023, is the heaviest payload it has flown that way that has a published mass and orbit.
EA = "Everyday Astronaut, 'EchoStar 24 | Falcon Heavy' (everydayastronaut.com/echostar-24-falcon-heavy-2, read 2026-12-26)"
j = copy.deepcopy(r)
S(j, "mission.payload_mass_kg", 9200.0, EA + ": payload mass 9,200 kg; Wikipedia 'Jupiter 3' (read 2026-12-26): launch mass "
                                       "9,200 kg")
S(j, "mission.orbit.type", "GTO", "Assumed: a standard transfer orbit. The flight went to GTO-1000, ~8,500 x 35,500 km at 10 deg "
  "(" + EA + "), a perigee raised and a plane changed by burns MERLIN does not model (it injects at perigee, from the site's "
  "latitude). This asks LESS of the vehicle than the flight did: about 800 m/s short of the 1,000 m/s-to-GEO orbit flown", "assumed")
S(j, "mission.orbit.perigee_altitude_km", 185.0, "Assumed: the perigee of a standard transfer orbit (see the orbit type)",
  "assumed", u="km")
S(j, "mission.orbit.apogee_altitude_km", 35786.0, "Assumed: geostationary altitude (the flight's apogee was ~35,500 km, " + EA + ")",
  "assumed", u="km")
S(j, "mission.orbit.inclination_deg", 28.5, "Assumed: the launch site's latitude, the lowest MERLIN can inject into from there "
  "(the flight reached 10 deg with burns it does not model)", "assumed", u="deg")
REC = {"mode": ("rtls", "-", EA + ": the side boosters touched down on Landing Zones 1 and 2 at Cape Canaveral", "reference"),
       "propellant_method": ("simulated", "-", "The ascent is flown and each booster flown down from where it is dropped", "user"),
       "reserve_fraction": (0.14, "-", "MERLIN's default (De Zaiacomo et al., FAR 2022: RETALT1's 7 t on 50 t)", "assumed"),
       "legs_fraction": (0.09, "-", "MERLIN's default (Goldyn et al., 2025, Table D1)", "assumed"),
       "grid_fins": (4, "-", "Falcon 9 first stages carry four grid fins (SpaceX); each sized from the diameter by Goldyn et al.", "assumed"),
       "other_hardware_kg": (0.0, "kg", "Assumed: nothing else counted", "assumed")}
j["boosters"]["recovery"] = {k: dict(v=v, u=u, d=k.replace("_", " "), s=s, t=t) for k, (v, u, s, t) in REC.items()}
j["stages"][0].setdefault("recovery", {})["mode"] = dict(v="expendable", u="-", d="What happens to the stage after separation",
                                                          s=EA + ": the center core was expended", t="reference")
j["meta"] = dict(name="Falcon Heavy, side boosters land (Jupiter 3)",
                 description="Falcon Heavy as it flew Jupiter 3 in 2023, built from Falcon 9's stages: both side boosters fly "
                             "back to the launch site, the centre core is thrown away; 9.2 t to a standard GTO (the flight's "
                             "orbit was harder)")
write("falcon_heavy_boosters_land.yaml", j)
