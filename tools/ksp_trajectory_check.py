"""MERLIN's flight against the same vehicle flown in Kerbal Space Program (Real Solar System, FAR), from the same pad,
to the same orbit.

    python tools/ksp_trajectory_check.py site [<craft>]           KSP running, at the Space Centre: put a craft on
                                                                   the pad and read the pad's latitude, longitude
                                                                   and altitude
    python tools/ksp_trajectory_check.py export <design.yaml>      size the design FROM that pad and install the
                                                                   export into the save (then restart KSP: it reads
                                                                   parts only at start-up)
    python tools/ksp_trajectory_check.py fly <design.yaml> [--revolution]
                                                                   KSP running the save: fly MERLIN's flight and
                                                                   KSP's, record both. The flight file is written
                                                                   when the orbit is reached; --revolution then
                                                                   records one more revolution for the ground track
                                                                   (about 20 minutes of stepped time warp) and
                                                                   writes it again
    python tools/ksp_trajectory_check.py report [<flight.json>]    plots and docs/KSP_TRAJECTORY_CHECK.md

The vehicle is the one Size vehicle sizes - the split (and T/W, if the design asks) optimised first - from the pad
KSP launches from, so the Earth's rotation and the inclination are the same in both. MERLIN flies in the 1976
standard atmosphere (`mission.atmosphere_model: us76`), the closer of its two to Real Solar System's; with Edberg & Costa's
loss method the atmosphere does not enter the sizing, so it is the same vehicle. And on a round Earth (`earth_model: wgs84`),
since KSP's planets are spheres: MERLIN's default Earth has the bulge (J2) in the ascent, and KSP does not.

KSP flies MERLIN's flight profile: open-loop along MERLIN's thrust direction (flight-path angle plus angle of attack,
against time) to the cutoff of the burn that reaches orbit, which it makes when its orbit has the energy of the orbit
MERLIN cut off on (MERLIN's own cutoff rule); then, where MERLIN coasts to a second burn, KSP coasts to apoapsis on
time warp and burns prograde until the orbit is circular, as MERLIN does. Without --revolution, KSP's ground track
after that is drawn from its final orbit (two-body), as MERLIN's is.

Overrides after the design are dotted paths as in load_design. Files go to outputs/ksp_export/.
"""
from __future__ import annotations

import bisect
import json
import math
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
OUT = os.path.join(ROOT, "outputs", "ksp_export")
SITE = os.path.join(OUT, "ksp_site.json")
ASSUMP = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
G0 = 9.80665
OMEGA_E = 7.2921159e-05


def _value(text):
    low = text.lower()
    if low in ("true", "false"):
        return low == "true"
    try:
        return float(text)
    except ValueError:
        return text


def _at(series, ts, t):
    if t <= ts[0]:
        return series[0]
    if t >= ts[-1]:
        return series[-1]
    i = bisect.bisect_right(ts, t) - 1
    if ts[i + 1] == ts[i]:
        return series[i + 1]
    f = (t - ts[i]) / (ts[i + 1] - ts[i])
    return series[i] * (1 - f) + series[i + 1] * f


def _connect():
    import krpc
    return krpc.connect(name="MERLIN trajectory check", address="127.0.0.1", rpc_port=50000, stream_port=50001)


def apses(r, vh, vr, mu):
    """(periapsis radius, apoapsis radius, semi-major axis, eccentricity) of the orbit through a state; apoapsis
    and semi-major axis None when unbound."""
    eps = 0.5 * (vh * vh + vr * vr) - mu / r
    L = r * vh
    e = math.sqrt(max(0.0, 1.0 + 2.0 * eps * L * L / (mu * mu)))
    p = L * L / mu
    if eps >= 0:
        return p / (1 + e), None, None, e
    return p / (1 + e), p / (1 - e), -mu / (2 * eps), e


def kepler(r0, vh, vr, mu, dts):
    """Two-body motion from an in-plane state (radius, inertial horizontal and radial speed): the central angle
    travelled and the radius after each time in `dts`."""
    h = r0 * vh
    p = h * h / mu
    ec, es = p / r0 - 1.0, vr * h / mu
    e = math.hypot(ec, es)
    nu0 = math.atan2(es, ec)
    a = p / (1.0 - e * e)
    n = math.sqrt(mu / a ** 3)
    beta = e / (1.0 + math.sqrt(1.0 - e * e))
    nu_of = lambda E: E + 2.0 * math.atan2(beta * math.sin(E), 1.0 - beta * math.cos(E))   # continuous in E
    E0 = 2.0 * math.atan2(math.sqrt(1 - e) * math.sin(nu0 / 2), math.sqrt(1 + e) * math.cos(nu0 / 2))
    M0 = E0 - e * math.sin(E0)
    ang, rad = [], []
    for dt in dts:
        M = M0 + n * dt
        E = M
        for _ in range(30):
            E -= (E - e * math.sin(E) - M) / (1.0 - e * math.cos(E))
        ang.append(nu_of(E) - nu_of(E0))
        rad.append(a * (1.0 - e * math.cos(E)))
    return ang, rad


def ground_track(lat0_deg, lon0_deg, az_deg, angle_rad, t_s):
    """Latitude and longitude over the turning Earth of a point that has travelled `angle_rad` (inertial central
    angle) along the orbit plane leaving (lat0, lon0) on azimuth az, `t_s` after leaving it."""
    p0, az = math.radians(lat0_deg), math.radians(az_deg)
    inc = math.acos(max(-1.0, min(1.0, math.cos(p0) * math.sin(az))))
    u0 = math.atan2(math.sin(p0), math.cos(p0) * math.cos(az))
    node = math.radians(lon0_deg) - math.atan2(math.cos(inc) * math.sin(u0), math.cos(u0))
    lat, lon = [], []
    for a, t in zip(angle_rad, t_s):
        u = u0 + a
        lat.append(math.degrees(math.asin(math.sin(inc) * math.sin(u))))
        lo = math.degrees(node + math.atan2(math.cos(inc) * math.sin(u), math.cos(u)) - OMEGA_E * t)
        lon.append((lo + 180.0) % 360.0 - 180.0)
    return lat, lon


# ------------------------------------------------------------------------------------------------- the pad
def read_site(craft=None):
    """The launch pad as KSP has it: put a vessel on the pad (the given craft, or keep the active one) and read where
    it stands."""
    conn = _connect()
    sc = conn.space_center
    if craft:
        sc.launch_vessel("VAB", craft, "LaunchPad", [], True, "")
        time.sleep(8)
    v = sc.active_vessel
    fl = v.flight(v.orbit.body.reference_frame)
    site = dict(latitude_deg=fl.latitude, longitude_deg=fl.longitude, altitude_m=fl.mean_altitude,
                surface_altitude_m=fl.surface_altitude, body=v.orbit.body.name,
                body_radius_m=v.orbit.body.equatorial_radius, body_mu=v.orbit.body.gravitational_parameter,
                rotation_period_s=v.orbit.body.rotational_period, read_from=v.name)
    os.makedirs(OUT, exist_ok=True)
    with open(SITE, "w", encoding="utf-8") as fh:
        json.dump(site, fh, indent=1)
    return site


def site_overrides():
    if not os.path.exists(SITE):
        raise SystemExit(f"no {SITE}: run `site` first, with KSP running")
    s = json.load(open(SITE, encoding="utf-8"))
    # KSP is flown due east (heading 90), which puts the orbit at the pad's latitude; MERLIN is sized for the same
    # inclination, since it refuses one below the site's latitude (it does not model a dog-leg). MERLIN flies in the
    # 1976 standard atmosphere, the closer of its two to Real Solar System's. KSP's planets are spheres with no J2, so
    # MERLIN flies a round Earth too, with WGS-84's constants
    return s, {"assumptions.earth_model": "wgs84", "mission.launch_site.site": None, "mission.launch_site.latitude_deg": round(s["latitude_deg"], 6),
               "mission.launch_site.longitude_deg": round(s["longitude_deg"], 6),
               "mission.orbit.inclination_deg": round(abs(s["latitude_deg"]), 6),
               "mission.atmosphere_model": "us76"}


# ------------------------------------------------------------------------------------------------- MERLIN
def merlin(design, overrides):
    """Size as Size vehicle does (optimum first), from KSP's pad, and fly MERLIN's own flight."""
    from launch_vehicle.config_io import load_design
    from launch_vehicle.convergence import size_vehicle
    from launch_vehicle.optimization import apply_optimum
    from launch_vehicle.units import EARTH_MODELS
    from launch_vehicle import trajectory as tr, aerodynamics, ksp_export as kx
    spec = load_design(design, ASSUMP, overrides)
    spec, _note = apply_optimum(spec)
    res = size_vehicle(spec, keep_history=False)
    drag = aerodynamics.model_from_config(spec.mission.get("aerodynamics"), root=os.path.dirname(design))
    t = tr.fly_design(res, drag=drag, **tr.flight_options(spec))
    veh = tr.ascent_vehicle_from_result(res)
    earth = EARTH_MODELS[spec.earth_model]
    info = res.budget.info
    az = info.get("azimuth_deg", 90.0)
    lat = spec.mission["site_latitude_deg"]
    om = earth.omega_rad_s * math.cos(math.radians(lat)) * math.sin(math.radians(az))   # ascent.flight_for's frame
    qa = [q * abs(a) for q, a in zip(t.q_Pa, t.alpha_deg)]
    M = dict(t=list(t.t_s), gamma=list(t.gamma_deg), alpha=list(t.alpha_deg), h=list(t.h_m), v=list(t.v_mps),
             x=list(t.x_m), m=list(t.m_kg), q=list(t.q_Pa), mach=list(t.mach), drag=list(t.drag_N),
             thrust=list(t.thrust_N), qalpha=qa,
             # the acceleration an accelerometer on board reads (g-load): thrust and drag, not gravity
             accel_g=[math.hypot(T * math.cos(math.radians(a)) - D, T * math.sin(math.radians(a))) / (m * G0)
                      for T, D, a, m in zip(t.thrust_N, t.drag_N, t.alpha_deg, t.m_kg)],
             coasts=[b.duration_s for b in veh.burns if not b.powered], n_stages=len(res.stages),
             glom_kg=res.glom_kg, max_q_Pa=t.max_q_Pa, max_q_t_s=t.max_q_t_s,
             outcome=t.outcome, profile=t.profile, profile_why=t.profile_why, ideal_dv_mps=t.ideal_dv_mps,
             losses=dict(gravity=t.gravity_loss_mps, drag=t.drag_loss_mps, steering=t.steering_loss_mps,
                         propulsion=t.propulsion_loss_mps),
             events=[{k: v for k, v in e.items() if isinstance(v, (int, float, str))} for e in t.events],
             insertion={k: v for k, v in (t.insertion or {}).items() if isinstance(v, (int, float, str, bool))},
             propellant_left_kg=t.propellant_left_kg, margin_mps=t.margin_mps,
             earth=dict(name=earth.name, radius_m=earth.radius_m, mu=earth.mu_m3s2, omega=earth.omega_rad_s),
             frame_omega=om, azimuth_deg=az, site_lat_deg=lat, site_lon_deg=spec.mission.get("site_longitude_deg"),
             atmosphere=spec.mission.get("atmosphere_model"),
             cd_table=[dict(mach=r["mach"], cd=r["total"], cd_power_off=r.get("total_power_off"))
                       for r in (t.drag_table or {}).get("rows", [])],
             cd_ref_area_m2=(t.drag_table or {}).get("reference_area_m2"))
    # the coast before each stage lights, from MERLIN's own events: a solid profile coasts to the top of the climb
    # before its last stage (Scout's 368 s), which the vehicle's fixed separation coasts do not show
    import re
    starts = {int(e["name"].split()[1]): e["t_s"] for e in t.events if re.fullmatch(r"stage \d+ start", e["name"])}
    outs = {int(e["name"].split()[1]): e["t_s"] for e in t.events if re.fullmatch(r"stage \d+ burnout", e["name"])}
    if all(k in outs and k + 1 in starts for k in range(1, len(res.stages))):
        M["coasts"] = [starts[k + 1] - outs[k] for k in range(1, len(res.stages))]
    # osculating periapsis and apoapsis along the flight, from MERLIN's own inertial speed (ascent.Flight.inertial)
    R, mu = earth.radius_m, earth.mu_m3s2
    pe, ap = [], []
    for v, g, h in zip(M["v"], M["gamma"], M["h"]):
        r = R + h
        vh, vr = v * math.cos(math.radians(g)) + om * r, v * math.sin(math.radians(g))
        rp, ra, _a, _e = apses(r, vh, vr, mu)
        pe.append(rp - R)
        ap.append(ra - R if ra else float("nan"))
    M["periapsis"], M["apoapsis"] = pe, ap
    # each stage's delta-v three ways: as sized (effective Isp, the burn's own propellant), and the two KSP's
    # readout gives - every kilogram the export makes burnable (mission + start-up; residual and loading margin are
    # dry mass in the export, as MERLIN carries them to burnout) burnt from ignition, at vacuum and sea-level Isp
    M["stages"] = []
    for s in res.stages:
        isp_v = s.thrust_vac_N / (s.mdot_kgs * G0) if s.mdot_kgs else s.isp_eff_s
        isp_sl = s.thrust_sl_N / (s.mdot_kgs * G0) if (s.mdot_kgs and s.thrust_sl_N) else None
        m0, m1 = s.m_ignition_kg, s.m_ignition_kg - s.m_prop_mission_kg - s.m_startup_kg
        M["stages"].append(dict(index=s.index, dv_sized_mps=s.dv_check_mps, isp_eff_s=s.isp_eff_s, isp_vac_s=isp_v,
                                startup_kg=s.m_startup_kg,
                                isp_sl_s=isp_sl, m_ignition_kg=m0, m_empty_kg=m1, prop_usable_kg=m0 - m1,
                                dv_loaded_vac_mps=G0 * isp_v * math.log(m0 / m1),
                                dv_loaded_sl_mps=G0 * isp_sl * math.log(m0 / m1) if isp_sl else None))
    # the orbit MERLIN cuts off on, for KSP's cutoff: its semi-major axis, as a height above MERLIN's Earth
    cut = next((e for e in t.events if e["name"].endswith("cutoff") and "second" not in e["name"]), None)
    if cut:
        k = min(range(len(M["t"])), key=lambda i: abs(M["t"][i] - cut["t_s"]))
        r = R + M["h"][k]
        _rp, _ra, a, _e = apses(r, M["v"][k] * math.cos(math.radians(M["gamma"][k])) + om * r,
                                M["v"][k] * math.sin(math.radians(M["gamma"][k])), mu)
        M["cutoff"] = dict(t_s=cut["t_s"], a_height_m=(a - R) if a else None, periapsis_m=M["periapsis"][k],
                           apoapsis_m=M["apoapsis"][k])
    # MERLIN's design q-alpha in the design's winds, from the Loads analysis - reported, not compared (KSP has no wind)
    try:
        from launch_vehicle import loads, wind
        prof = wind.load(spec.mission.get("wind"), root=os.path.dirname(design))
        k = loads._state_index(t, "max_q_alpha", prof[0])
        M["wind_qalpha_Pa_deg"] = t.q_Pa[k] * math.degrees(loads.gust_alpha_rad(t.v_mps[k], t.h_m[k], prof[0]))
        M["wind_qalpha_t_s"] = t.t_s[k]
    except Exception as ex:                                   # noqa: BLE001
        M["wind_qalpha_Pa_deg"], M["wind_qalpha_note"] = None, f"{type(ex).__name__}: {ex}"
    return res, kx._tag(spec.name), M


def export(design, overrides):
    from launch_vehicle import ksp_export as kx
    site, ov = site_overrides()
    res, tag, M = merlin(design, {**ov, **overrides})
    ex = kx.export(res, os.path.join(OUT, tag))
    kdir = kx.find_ksp()
    done = kx.install(ex, kdir, "MERLIN_test") if kdir else None
    return res, ex, done


# ------------------------------------------------------------------------------------------------- KSP
def ksp_delta_v(v):
    """KSP's own delta-v readout (the stock VesselDeltaV the staging stack shows), per stage and in all."""
    out = dict(total=v.delta_v, total_vac=v.vacuum_delta_v, total_sl=v.sea_level_delta_v, stages=[])
    for s in v.stages:
        if s.vacuum_delta_v <= 0 and s.delta_v <= 0:
            continue                                   # decoupler-only stages
        out["stages"].append(dict(number=s.number, dv=s.delta_v, dv_vac=s.vacuum_delta_v, dv_sl=s.sea_level_delta_v,
                                  start_mass=s.start_mass, end_mass=s.end_mass, isp_vac=s.vacuum_specific_impulse,
                                  isp_sl=s.sea_level_specific_impulse, burn_time=s.burn_time,
                                  twr_sl=s.sea_level_twr))
    out["stages"].sort(key=lambda r: -r["number"])     # KSP counts down; first to fire first
    return out


def _sample(v, body, t, stage, pitch_cmd, phase):
    fl = v.flight(body.reference_frame)
    o = v.orbit
    return dict(t=t, h=fl.mean_altitude, v=fl.speed, vs=fl.vertical_speed, m=v.mass, thrust=v.thrust,
                q=fl.dynamic_pressure, alpha_far=fl.angle_of_attack, mach=fl.mach,
                drag=math.sqrt(sum(c * c for c in fl.drag)), pitch_cmd=pitch_cmd,
                pitch=v.flight(v.surface_reference_frame).pitch, stage=stage, lat=fl.latitude, lon=fl.longitude,
                apoapsis=o.apoapsis_altitude, periapsis=o.periapsis_altitude, inclination=math.degrees(o.inclination),
                orbital_speed=o.speed, g_force=fl.g_force, phase=phase)


def _launch(craft, tries=2, settle_s=10.0, wait_s=120.0):
    """Put the craft on the pad. kRPC can drop the connection while KSP loads the flight scene (seen on a machine
    short of memory), with the game itself still running: reconnect, wait (bounded) for the scene to settle, and
    try once more if the craft is not on the pad."""
    last = None
    for _k in range(tries):
        try:
            conn = _connect()
            sc = conn.space_center
            sc.launch_vessel("VAB", craft, "LaunchPad", [], True, "")
            time.sleep(settle_s)
            v = sc.active_vessel
            if v is not None and v.situation.name == "pre_launch":
                return conn, sc, v
        except (ConnectionError, OSError) as ex:
            last = ex
        t_end = time.time() + wait_s
        while time.time() < t_end:                        # the game settles back at the Space Centre or the pad
            try:
                conn = _connect()
                v = conn.space_center.active_vessel
                if v is not None and v.situation.name == "pre_launch" and craft.split("_")[0] in v.name.replace("-", ""):
                    return conn, conn.space_center, v
                if conn.krpc.current_game_scene.name == "space_center":
                    break
            except (ConnectionError, OSError) as ex:
                last = ex
            time.sleep(5)
    raise RuntimeError(f"could not put {craft} on the pad after {tries} tries: {last}")


def plane_heading(lat0_deg, lon0_deg, lat_deg, lon_deg, t_s, az0_deg=90.0):
    """Compass heading of the orbit plane that left (lat0, lon0) on azimuth az0 at t = 0, where it passes the
    point (lat, lon) over the turning Earth at time t: the direction to steer to stay in that one plane, as MERLIN
    flies. Due east at the pad; south of east further on, once past the top of the track."""
    p0, az = math.radians(lat0_deg), math.radians(az0_deg)
    inc = math.acos(max(-1.0, min(1.0, math.cos(p0) * math.sin(az))))
    u0 = math.atan2(math.sin(p0), math.cos(p0) * math.cos(az))
    node = math.radians(lon0_deg) - math.atan2(math.cos(inc) * math.sin(u0), math.cos(u0))
    p, lam = math.radians(lat_deg), math.radians(lon_deg) + OMEGA_E * t_s
    u = math.atan2(math.sin(p) / max(math.sin(inc), 1e-9), math.cos(p) * math.cos(lam - node))
    return math.degrees(math.atan2(math.cos(inc), math.sin(inc) * math.cos(u))) % 360.0


def fly_ksp(M, craft, kick_time_s=10.0, timeout_s=1500.0, every_s=0.5, revolution=False, save=None,
            hold_plane=False):
    """Fly it in KSP. `save(hist, events, orbit, dv_pad)` is called as soon as the orbit is reached, and again
    after the optional revolution, so stopping the revolution loses nothing. `hold_plane` steers along the orbit
    plane the pad's due-east launch starts in, as MERLIN does, instead of KSP's compass heading 90 deg, which
    turns the thrust off the track as the vehicle goes downrange."""
    conn, sc, v = _launch(craft)
    try:
        dv_pad = ksp_delta_v(v)
    except Exception as ex:                                   # noqa: BLE001
        dv_pad = dict(error=f"{type(ex).__name__}: {ex}")
    T = M["t"]
    pitch = [g + a for g, a in zip(M["gamma"], M["alpha"])]
    a_cut = (M.get("cutoff") or {}).get("a_height_m")
    second_burn = M.get("profile") in ("transfer", "parking") and a_cut is not None
    ap = v.auto_pilot
    ap.reference_frame = v.surface_reference_frame
    ap.target_pitch_and_heading(90, 90)
    ap.target_roll = float("nan")
    ap.engaged = True
    v.control.sas = False
    v.control.throttle = 1.0
    ut = conn.add_stream(getattr, sc, "ut")
    t0 = ut()
    v.control.activate_next_stage()
    stage, out_at, hist, events, last = 1, None, [], [], -1e9
    body = v.orbit.body
    R = body.equatorial_radius
    cut_at = None
    fl0 = v.flight(body.reference_frame)
    lat0, lon0 = fl0.latitude, fl0.longitude
    # ---- the ascent, to the cutoff of the burn that reaches orbit
    while True:
        t = ut() - t0
        v = sc.active_vessel
        ap = v.auto_pilot
        if t > kick_time_s:
            hdg = 90.0
            if hold_plane:
                fl_ = v.flight(body.reference_frame)
                hdg = plane_heading(lat0, lon0, fl_.latitude, fl_.longitude, t)
            ap.target_pitch_and_heading(max(_at(pitch, T, t), -20.0), hdg)
        if stage == M["n_stages"] and a_cut is not None and t > 60:
            h_a = v.orbit.semi_major_axis - R
            if h_a >= a_cut:                                  # MERLIN's cutoff: the orbit's energy reached
                v.control.throttle = 0.0
                cut_at = t
                events.append((t, f"stage {stage} cutoff (orbit's mean height {h_a / 1e3:.1f} km)"))
                hist.append(_sample(v, body, t, stage, _at(pitch, T, t), "ascent"))
                break
            if h_a >= a_cut - 15e3:
                v.control.throttle = 0.1                       # close in on it without overshooting
        burning = [e for e in v.parts.engines if e.active]
        if out_at is None and burning and all(not e.has_fuel for e in burning):
            out_at = t
            events.append((t, f"stage {stage} burnout"))
            hist.append(_sample(v, body, t, stage, _at(pitch, T, t), "ascent"))     # the burn's end, sampled
            if stage == M["n_stages"]:
                break
            v.control.activate_next_stage()
            events.append((t, f"stage {stage} separation"))
        if out_at is not None and t >= out_at + (M["coasts"][stage - 1] if stage - 1 < len(M["coasts"]) else 0.0):
            stage += 1
            sc.active_vessel.control.activate_next_stage()
            sc.active_vessel.control.throttle = 1.0
            events.append((t, f"stage {stage} ignition"))
            out_at = None
        if t - last >= every_s:
            hist.append(_sample(v, body, t, stage, _at(pitch, T, t), "ascent"))
            last = t
        if t > timeout_s or (v.situation.name in ("splashed", "landed") and t > 30):
            events.append((t, f"stopped: {v.situation.name}"))
            break
        time.sleep(0.02)
    v = sc.active_vessel
    v.control.throttle = 0.0
    transfer = dict(apoapsis_m=v.orbit.apoapsis_altitude, periapsis_m=v.orbit.periapsis_altitude)

    def warp_logging(t_end, step):
        nonlocal v
        while ut() - t0 < t_end - 1.0:
            sc.warp_to(min(t0 + t_end, ut() + step))
            v = sc.active_vessel
            hist.append(_sample(v, body, ut() - t0, stage, float("nan"), "coast"))

    # ---- coast to apoapsis and circularise, as MERLIN does
    if second_burn and cut_at is not None:
        ap = v.auto_pilot
        ap.reference_frame = v.orbital_reference_frame
        ap.target_direction = (0.0, 1.0, 0.0)              # prograde
        t_apo = ut() - t0 + v.orbit.time_to_apoapsis
        warp_logging(t_apo - 60.0, 120.0)
        v = sc.active_vessel
        ap = v.auto_pilot
        ap.reference_frame = v.orbital_reference_frame
        ap.target_direction = (0.0, 1.0, 0.0)
        ap.engaged = True
        ap.wait()
        while v.orbit.time_to_apoapsis > 1.0 and v.orbit.time_to_apoapsis < v.orbit.period / 2:
            time.sleep(0.05)
        t_b = ut() - t0
        events.append((t_b, f"stage {stage} second burn start, at {v.orbit.apoapsis_altitude / 1e3:.1f} km"))
        v.control.throttle = 1.0
        best = v.orbit.eccentricity
        while True:
            e = v.orbit.eccentricity
            if e > best + 1e-5 or v.orbit.periapsis_altitude >= v.orbit.apoapsis_altitude - 500.0:
                break
            best = min(best, e)
            if not any(x.has_fuel for x in v.parts.engines if x.active):
                events.append((ut() - t0, "out of propellant during the second burn"))
                break
            if ut() - t0 - last >= 0.1:
                hist.append(_sample(v, body, ut() - t0, stage, float("nan"), "burn 2"))
                last = ut() - t0
            time.sleep(0.01)
        v.control.throttle = 0.0
        events.append((ut() - t0, f"stage {stage} second cutoff"))
        hist.append(_sample(v, body, ut() - t0, stage, float("nan"), "orbit"))
    else:
        hist.append(_sample(v, body, ut() - t0, stage, float("nan"), "orbit"))   # the ascent's end state
    v = sc.active_vessel
    o = v.orbit
    orbit = dict(apoapsis_m=o.apoapsis_altitude, periapsis_m=o.periapsis_altitude, inclination_deg=math.degrees(
        o.inclination), period_s=o.period, eccentricity=o.eccentricity, semi_major_axis_m=o.semi_major_axis,
        propellant_left_kg=v.mass - v.dry_mass, mass_kg=v.mass, transfer=transfer)
    ap = v.auto_pilot
    ap.engaged = False
    if save:
        save(hist, events, orbit, dv_pad)
    # ---- one revolution on the final orbit, for the ground track (opt-in: it is long and changes nothing else)
    if revolution:
        warp_logging(ut() - t0 + o.period, 120.0)
        if save:
            save(hist, events, orbit, dv_pad)
    return hist, events, orbit, dv_pad


def fly(design, overrides, revolution=False, hold_plane=False, suffix=""):
    site, ov = site_overrides()
    res, tag, M = merlin(design, {**ov, **overrides})
    out = os.path.join(OUT, f"{tag}{suffix}_trajectory_check.json")

    def save(hist, events, orbit, dv_pad):
        K = {k: [r[k] for r in hist] for k in hist[0]}
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(dict(design=design, overrides={**ov, **overrides}, site=site, merlin=M, ksp=K, events=events,
                           orbit=orbit, ksp_delta_v=dv_pad, hold_plane=hold_plane), fh)
        print("written", out, "(with the revolution)" if len(hist) and hist[-1]["phase"] == "coast" else "", flush=True)
    fly_ksp(M, f"{tag}_MERLIN", revolution=revolution, save=save, hold_plane=hold_plane)
    return out


# ------------------------------------------------------------------------------------------------- sums
def peaks(series_t, series, label):
    k = max(range(len(series)), key=lambda i: series[i] if series[i] == series[i] else -1e300)
    return dict(name=label, value=series[k], t=series_t[k])


def ksp_derived(K):
    """KSP's angle of attack as MERLIN defines it - pitch above the horizon less the flight-path angle of the
    surface-relative velocity; kRPC's own angle_of_attack (FAR's) does not agree with that geometry and is kept only
    as alpha_far - and the quantities that follow from it."""
    K["gamma"] = [math.degrees(math.asin(max(-1.0, min(1.0, vs / sp)))) if sp > 1.0 else 90.0
                  for vs, sp in zip(K["vs"], K["v"])]
    K["alpha"] = [p - g for p, g in zip(K["pitch"], K["gamma"])]
    K["qalpha"] = [q * abs(a) for q, a in zip(K["q"], K["alpha"])]
    K["drag"] = [0.0 if (x is None or x != x) else x for x in K["drag"]]      # FAR: NaN where there is no air
    K["accel_g"] = list(K["g_force"])                                         # KSP's own g-load readout
    return K


def flight_budget(D, mu, R, ends=None, starts=None):
    """Delta-v delivered and lost, from a flight's own record, the same sums for both flights over powered flight:
    integral of T/m (delivered), of g sin(gamma) (gravity loss) and of T/m (1 - cos alpha) (steering loss). gamma is
    the surface-relative flight-path angle - MERLIN's own, or KSP's from vertical speed over speed."""
    t, m, T, h, v = D["t"], D["m"], D["thrust"], D["h"], D["v"]
    if "gamma" in D:
        sg = [math.sin(math.radians(g)) for g in D["gamma"]]
    else:
        sg = [max(-1.0, min(1.0, vs / sp)) if sp > 1e-3 else 1.0 for vs, sp in zip(D["vs"], v)]
    ca = [math.cos(math.radians(a)) for a in D["alpha"]]
    out = dict(delivered=0.0, gravity=0.0, steering=0.0, burn_s=0.0)
    for i in range(1, len(t)):
        dt = t[i] - t[i - 1]
        if dt <= 0 or dt > 5.0 or T[i] <= 0 or T[i - 1] <= 0:
            continue
        f = lambda k: (T[k] / m[k], mu / (R + h[k]) ** 2 * sg[k], T[k] / m[k] * (1 - ca[k]))
        a, b = f(i - 1), f(i)
        out["delivered"] += 0.5 * (a[0] + b[0]) * dt
        out["gravity"] += 0.5 * (a[1] + b[1]) * dt
        out["steering"] += 0.5 * (a[2] + b[2]) * dt
        out["burn_s"] += dt
    # a burn that ends between two samples: add the piece from the last sample with thrust to the recorded burnout,
    # at that sample's acceleration (KSP is sampled every 0.5 s; a solid ending at 20 g gains 100 m/s in 0.5 s)
    for t_end in ends or []:
        i = max((j for j in range(len(t)) if t[j] <= t_end and T[j] > 0), default=None)
        if i is not None and t_end - t[i] < 1.5:
            dt = t_end - t[i]
            out["delivered"] += dt * T[i] / m[i]
            out["gravity"] += dt * mu / (R + h[i]) ** 2 * sg[i]
            out["steering"] += dt * T[i] / m[i] * (1 - ca[i])
            out["burn_s"] += dt
    # and one that starts between two samples: from the recorded ignition to the first sample with thrust
    for t_on in starts or []:
        i = min((j for j in range(len(t)) if t[j] >= t_on and T[j] > 0), default=None)
        if i is not None and t[i] - t_on < 1.5:
            dt = t[i] - t_on
            out["delivered"] += dt * T[i] / m[i]
            out["gravity"] += dt * mu / (R + h[i]) ** 2 * sg[i]
            out["steering"] += dt * T[i] / m[i] * (1 - ca[i])
            out["burn_s"] += dt
    return out


def dv_section(d):
    M, kd = d["merlin"], d.get("ksp_delta_v") or {}
    lines = ["| Stage | MERLIN as sized (effective Isp, the burn's propellant) [m/s] | MERLIN, KSP's way, vacuum Isp [m/s] "
             "| KSP vacuum [m/s] | KSP vs MERLIN (vacuum) | MERLIN, KSP's way, sea-level Isp [m/s] | KSP sea level [m/s] |",
             "|---|---|---|---|---|---|---|"]
    ks = kd.get("stages", [])
    for i, s in enumerate(M.get("stages", [])):
        k = ks[i] if i < len(ks) else None
        sl = f"{s['dv_loaded_sl_mps']:,.0f}" if s.get("dv_loaded_sl_mps") else "-"
        if k:
            lines.append(f"| {s['index']} | {s['dv_sized_mps']:,.0f} | {s['dv_loaded_vac_mps']:,.0f} | {k['dv_vac']:,.0f} | "
                         f"{100 * (k['dv_vac'] / s['dv_loaded_vac_mps'] - 1):+.1f} % | {sl} | {k['dv_sl']:,.0f} |")
        else:
            lines.append(f"| {s['index']} | {s['dv_sized_mps']:,.0f} | {s['dv_loaded_vac_mps']:,.0f} | - | - | {sl} | - |")
    tot_m = sum(s["dv_loaded_vac_mps"] for s in M.get("stages", []))
    tot_sized = sum(s["dv_sized_mps"] for s in M.get("stages", []))
    if "total_vac" in kd:
        lines.append(f"| all | {tot_sized:,.0f} | {tot_m:,.0f} | {kd['total_vac']:,.0f} | "
                     f"{100 * (kd['total_vac'] / tot_m - 1):+.1f} % | | {kd['total_sl']:,.0f} |")
    detail = []
    for i, s in enumerate(M.get("stages", [])):
        k = ks[i] if i < len(ks) else None
        if k:
            detail.append(f"| {s['index']} | {s['m_ignition_kg'] / 1e3:,.2f} / {k['start_mass'] / 1e3:,.2f} | "
                          f"{s['m_empty_kg'] / 1e3:,.2f} / {k['end_mass'] / 1e3:,.2f} | "
                          f"{s['isp_vac_s']:.1f} / {k['isp_vac']:.1f} | "
                          f"{(s['isp_sl_s'] or 0):.1f} / {k['isp_sl']:.1f} |")
    return "\n".join(lines), "\n".join(detail), kd.get("error")


def merlin_track(M, revolution_s=0.0):
    """MERLIN's flight as a ground track, and its central angle and radius in the orbit plane, then
    `revolution_s` more on its final orbit (two-body, from its final state)."""
    R, mu, om = M["earth"]["radius_m"], M["earth"]["mu"], M["frame_omega"]
    t = list(M["t"])
    ang = [x / R + om * tt for x, tt in zip(M["x"], t)]          # inertial central angle: x is in a frame turning at om
    rad = [R + h for h in M["h"]]
    if revolution_s > 0:
        r, g, v = rad[-1], math.radians(M["gamma"][-1]), M["v"][-1]
        dts = [revolution_s * k / 360 for k in range(1, 361)]
        da, rr = kepler(r, v * math.cos(g) + om * r, v * math.sin(g), mu, dts)
        t_end, a_end = t[-1], ang[-1]
        t += [t_end + dt for dt in dts]
        ang += [a_end + x for x in da]
        rad += rr
    lat, lon = ground_track(M["site_lat_deg"], M["site_lon_deg"], M["azimuth_deg"], ang, t)
    return dict(t=t, angle=ang, r=rad, lat=lat, lon=lon, R=R)


def ksp_plane(K, site):
    """KSP's flight as central angle (inertial) and radius in the orbit plane, from its latitude and longitude."""
    R = site["body_radius_m"]
    p0, l0 = math.radians(site["latitude_deg"]), math.radians(site["longitude_deg"])
    e1 = (math.cos(p0) * math.cos(l0), math.cos(p0) * math.sin(l0), math.sin(p0))   # the pad at lift-off
    e2 = (-math.sin(l0), math.cos(l0), 0.0)                                          # due east from it
    out, prev, base = [], 0.0, 0.0
    for la, lo, tt in zip(K["lat"], K["lon"], K["t"]):
        p, lam = math.radians(la), math.radians(lo) + OMEGA_E * tt                  # inertial longitude
        r = (math.cos(p) * math.cos(lam), math.cos(p) * math.sin(lam), math.sin(p))
        a = math.atan2(sum(x * y for x, y in zip(r, e2)), sum(x * y for x, y in zip(r, e1)))
        if a + base < prev - math.pi:                                                # once round: keep counting
            base += 2 * math.pi
        out.append(a + base)
        prev = a + base
    return dict(angle=out, r=[R + h for h in K["h"]], R=R)


# ------------------------------------------------------------------------------------------------- report
def _book_max_q(d, path):
    """MERLIN's maximum dynamic pressure with its default Edberg & Costa atmosphere, for one sentence of the report."""
    if "book_atmosphere_max_q" not in d and d.get("design"):
        ov = {**d.get("overrides", {}), "mission.atmosphere_model": "book_exponential"}
        _res, _tag, Mb = merlin(d["design"], ov)
        d["book_atmosphere_max_q"] = dict(max_q_Pa=Mb["max_q_Pa"], t_s=Mb["max_q_t_s"])
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(d, fh)
    return d.get("book_atmosphere_max_q")


def report(path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    d = json.load(open(path, encoding="utf-8"))
    M, K, s = d["merlin"], ksp_derived(d["ksp"]), d["site"]
    # MERLIN's g-load from its recorded thrust, drag and angle of attack (older flight files stored T/m)
    M["accel_g"] = [math.hypot(T * math.cos(math.radians(al)) - D, T * math.sin(math.radians(al))) / (m * G0)
                    for T, D, al, m in zip(M["thrust"], M["drag"], M["alpha"], M["m"])]
    mu, R = s.get("body_mu", 3.986004418e14), s.get("body_radius_m", 6371e3)
    bq = _book_max_q(d, path)
    img = os.path.join(ROOT, "docs", "ksp_trajectory")
    os.makedirs(img, exist_ok=True)
    tag = os.path.basename(path).replace("_trajectory_check.json", "")
    asc = [i for i, ph in enumerate(K.get("phase", ["ascent"] * len(K["t"]))) if ph == "ascent"]
    KA = {k: [K[k][i] for i in asc] for k in K if isinstance(K[k], list) and len(K[k]) == len(K["t"])}
    t_cut = (M.get("cutoff") or {}).get("t_s") or M["t"][-1]
    t_end = min(t_cut + 20, KA["t"][-1] + 20)
    mlab, klab = "MERLIN (US76 atmosphere)", "KSP (RSS + FAR)"
    rel = lambda p: os.path.relpath(p, img).replace(os.sep, "/")       # the vehicle's page sits beside its plots

    # ---- figure 1: the ascent
    panels = [("h", "Altitude [km]", 1e-3, t_end), ("v", "Speed, surface-relative [m/s]", 1.0, t_end),
              ("gamma", "Flight-path angle [deg]", 1.0, t_end), ("alpha", "Angle of attack [deg]", 1.0, t_end),
              ("q", "Dynamic pressure [kPa]", 1e-3, 200), ("qalpha", "q x alpha [kPa deg]", 1e-3, 200),
              ("thrust", "Thrust [kN]", 1e-3, t_end), ("accel_g", "Acceleration felt on board (g-load) [g]", 1.0, t_end),
              ("m", "Mass [t]", 1e-3, t_end), ("mach", "Mach", 1.0, 200)]
    fig, axs = plt.subplots(5, 2, figsize=(12, 16))
    for ax, (k, lab, f, xm) in zip(axs.flat, panels):
        ax.plot(M["t"], [x * f for x in M[k]], label=mlab, lw=1.6)
        ax.plot(KA["t"], [x * f for x in KA[k]], label=klab, lw=1.2, ls="--")
        ax.set_xlim(0, xm)
        if k == "mach":
            ax.set_ylim(0, 10)
        ax.set_ylabel(lab)
        ax.set_xlabel("time from lift-off [s]")
        ax.grid(alpha=0.3)
    axs.flat[0].legend()
    fig.suptitle(f"{tag}: the ascent, MERLIN and KSP - same vehicle, same pad, same steering")
    fig.tight_layout()
    png1 = os.path.join(img, f"{tag}_ascent.png")
    fig.savefig(png1, dpi=110)
    plt.close(fig)

    # ---- figure 2: the orbit
    Mtr = merlin_track(M, revolution_s=d["orbit"].get("period_s", 0.0))
    Kpl = ksp_plane(K, s)
    k_lat, k_lon = list(K["lat"]), list(K["lon"])
    if K.get("phase", [""])[-1] == "orbit" and d["orbit"].get("semi_major_axis_m"):
        # no revolution recorded: carry KSP on round its final orbit, two-body, as MERLIN is carried. The track
        # continues from KSP's last recorded point, in the plane of the flight so far
        t_end, a_end, per = K["t"][-1], Kpl["angle"][-1], d["orbit"]["period_s"]
        r0, vr0 = s["body_radius_m"] + K["h"][-1], K["vs"][-1]
        vh0 = math.sqrt(max(K["orbital_speed"][-1] ** 2 - vr0 ** 2, 0.0))
        dts = [per * k / 360 for k in range(1, 361)]
        da, rr = kepler(r0, vh0, vr0, s["body_mu"], dts)
        ts = [t_end + dt for dt in dts]
        angs = [a_end + x for x in da]
        la, lo = ground_track(s["latitude_deg"], s["longitude_deg"], 90.0, angs, ts)
        k_lat += la
        k_lon += lo
        Kpl["angle"] += angs
        Kpl["r"] += rr
    fig, axs = plt.subplots(2, 2, figsize=(12, 11))
    ax = axs[0, 0]                                           # altitude against downrange, the ascent
    ax.plot([x / 1e3 for x in M["x"]], [h / 1e3 for h in M["h"]], label=mlab, lw=1.6)
    k_dr_rot = [(a - OMEGA_E * math.cos(math.radians(abs(s["latitude_deg"]))) * tt) * s["body_radius_m"] / 1e3
                for a, tt in zip(Kpl["angle"], K["t"])]
    ax.plot([k_dr_rot[i] for i in asc], [K["h"][i] / 1e3 for i in asc], "--", label=klab, lw=1.2)
    xm = max(x for x, tt in zip(M["x"], M["t"]) if tt <= t_cut) / 1e3 * 1.05
    ax.set_xlim(0, xm)
    ax.set_xlabel("downrange over the turning Earth [km]")
    ax.set_ylabel("altitude [km]")
    ax.set_title("The ascent, to the cutoff", fontsize=10)
    ax.grid(alpha=0.3)
    ax.legend()
    ax = axs[0, 1]                                           # inertial speed against altitude, the whole flight
    Rm, mum, om = M["earth"]["radius_m"], M["earth"]["mu"], M["frame_omega"]
    m_vin = [math.hypot(v * math.cos(math.radians(g)) + om * (Rm + h), v * math.sin(math.radians(g)))
             for v, g, h in zip(M["v"], M["gamma"], M["h"])]
    ax.plot([h / 1e3 for h in M["h"]], m_vin, label=mlab, lw=1.6)
    ax.plot([h / 1e3 for h in K["h"]], K["orbital_speed"], "--", label=klab, lw=1.2)
    hs = [k * 10e3 for k in range(0, 101)]
    ax.plot([h / 1e3 for h in hs], [math.sqrt(mu / (R + h)) for h in hs], ":", color="0.5", lw=1.0,
            label="circular orbit speed at that height (KSP's Earth)")
    ax.set_xlim(0, max(max(M["h"]), max(K["h"])) / 1e3 * 1.05)
    ax.set_ylim(0, 8500)
    ax.set_xlabel("altitude [km]")
    ax.set_ylabel("inertial speed [m/s]")
    ax.set_title("Speed against altitude: lift-off to the final orbit", fontsize=10)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8, loc="lower right")
    ax = axs[1, 0]                                           # ground track
    def brk(lon, lat):
        xs, ys = [], []
        for i, (a, b) in enumerate(zip(lon, lat)):
            if i and abs(a - lon[i - 1]) > 180:
                xs.append(float("nan"))
                ys.append(float("nan"))
            xs.append(a)
            ys.append(b)
        return xs, ys
    ax.plot(*brk(Mtr["lon"], Mtr["lat"]), label=mlab + ", then one revolution", lw=1.6)
    ax.plot(*brk(k_lon, k_lat), "--", label=klab + ", then one revolution", lw=1.2)
    ax.plot([s["longitude_deg"]], [s["latitude_deg"]], "k^", label="the pad")
    ax.set_xlim(-180, 180)
    ax.set_ylim(-60, 60)
    ax.set_xlabel("longitude [deg]")
    ax.set_ylabel("latitude [deg]")
    ax.set_title("Ground track", fontsize=10)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8, loc="lower left")
    ax = axs[1, 1]                                           # the flight in its orbit plane, altitude x 10
    th = [2 * math.pi * k / 360 for k in range(361)]
    ax.fill([math.cos(a) * 6371 for a in th], [math.sin(a) * 6371 for a in th], color="0.88")
    for tr_, lab, st, R in ((Mtr, mlab, "-", Mtr["R"]), (Kpl, klab, "--", Kpl["R"])):
        rr = [(R + 10 * (r - R)) / 1e3 for r in tr_["r"]]
        ax.plot([r * math.sin(a) for r, a in zip(rr, tr_["angle"])], [r * math.cos(a) for r, a in zip(rr, tr_["angle"])],
                st, lw=1.3, label=lab)
    ax.plot([0], [6371], "k^")
    ax.set_aspect("equal")
    ax.set_title("The flight in its orbit plane, heights x 10 (inertial; the pad at the top)", fontsize=10)
    ax.set_xlabel("km")
    ax.legend(fontsize=8, loc="lower left")
    fig.suptitle(f"{tag}: to orbit and once round, MERLIN and KSP")
    fig.tight_layout()
    png2 = os.path.join(img, f"{tag}_orbit.png")
    fig.savefig(png2, dpi=110)
    plt.close(fig)

    # ---- figure 3: drag coefficient against Mach
    A = M.get("cd_ref_area_m2") or 1.0
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot([r["mach"] for r in M["cd_table"]], [r["cd"] for r in M["cd_table"]], "-o", ms=3,
            label="MERLIN, geometry build-up (power on)")
    pts = sorted((mc, dr / (q * A)) for mc, dr, q in zip(KA["mach"], KA["drag"], KA["q"]) if q > 2000)
    ax.plot([p[0] for p in pts], [p[1] for p in pts], "--", label="KSP, FAR's drag readout over q x A")
    ax.set_xlabel("Mach")
    ax.set_ylabel(f"Cd (reference area {A:.2f} m2, MERLIN's)")
    ax.set_title("Drag coefficient of the vehicle at lift-off configuration, where q > 2 kPa", fontsize=10)
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    png3 = os.path.join(img, f"{tag}_cd.png")
    fig.savefig(png3, dpi=110)
    plt.close(fig)

    # ---- tables
    def cell(D, k, unit, f):
        a = peaks(D["t"], D[k], "")
        return a, f"{a['value'] * f:,.2f} {unit} at {a['t']:.0f} s, {_at(D['h'], D['t'], a['t']) / 1e3:.1f} km"
    pk = []
    for k, lab, unit, f in (("q", "Maximum dynamic pressure", "kPa", 1e-3),
                            ("qalpha", "Maximum q x alpha (still air)", "kPa deg", 1e-3),
                            ("accel_g", "Maximum acceleration felt on board (g-load)", "g", 1.0),
                            ("thrust", "Maximum thrust", "kN", 1e-3)):
        # loads from the ascent; thrust and acceleration from every burn, as MERLIN's record has them
        (a, ca), (b, cb) = cell(M, k, unit, f), cell(KA if k in ("q", "qalpha") else K, k, unit, f)
        pk.append(f"| {lab} | {ca} | {cb} | {100 * (b['value'] / a['value'] - 1):+.1f} % |")
    mu, R = s.get("body_mu", 3.986004418e14), s.get("body_radius_m", 6371e3)
    ends = [t for t, n in d["events"] if "burnout" in n or "cutoff" in n]
    m_ends = [e["t_s"] for e in M["events"] if e["name"].endswith(("burnout", "cutoff"))]
    m_starts = [e["t_s"] for e in M["events"] if e["name"].endswith((" start", "second burn start"))
                and e["name"].startswith("stage")]
    bm, bk = flight_budget(M, M["earth"]["mu"], M["earth"]["radius_m"], m_ends, m_starts), flight_budget(K, mu, R, ends, [t for t, n in d["events"] if "ignition" in n or "second burn start" in n])
    bud = "\n".join(f"| {lab} | {bm[k]:,.0f} | {bk[k]:,.0f} | {bk[k] - bm[k]:+,.0f} |" for k, lab in (
        ("delivered", "Delta-v delivered, integral of T/m [m/s]"),
        ("gravity", "Gravity loss, integral of g sin(gamma) [m/s]"),
        ("steering", "Steering loss, integral of T/m (1 - cos alpha) [m/s]"), ("burn_s", "Powered time [s]")))
    dv_tab, dv_det, dv_err = dv_section(d)
    ev_m = [e for e in M["events"] if not e["name"].startswith(("coast", "pitch kick", "linear tangent"))]
    ev_m_txt = "\n".join(f"| {e['t_s']:,.1f} | {e['name']} | {e['h_m'] / 1e3:,.1f} | {e['v_mps']:,.0f} | "
                         f"{e['mass_kg'] / 1e3:,.2f} |" for e in ev_m)
    def before(k, t):                                        # the last sample at or before t: never across a staging
        i = max(bisect.bisect_right(K["t"], t) - 1, 0)
        return K[k][i]
    ev_k_txt = "\n".join(f"| {t:,.1f} | {n} | {before('h', t) / 1e3:,.1f} | {before('v', t):,.0f} | "
                         f"{before('m', t) / 1e3:,.2f} |" for t, n in d["events"])
    # why KSP's inclination and coast differ
    i_cut = (K["inclination"][asc[-1]] if asc and "inclination" in K else None)
    i_s1 = next((K["inclination"][i] for i in asc if K["stage"][i] == M["n_stages"]), None)
    hold = bool(d.get("hold_plane"))
    # the ground track's heading when the last stage lit, from consecutive positions: the thrust points at 90 deg
    k_last = next((i for i in asc if K["stage"][i] == M["n_stages"]), None)
    track_hdg = None
    if k_last is not None and k_last + 1 < len(K["t"]):
        p1, p2 = math.radians(K["lat"][k_last]), math.radians(K["lat"][k_last + 1])
        dl = math.radians(K["lon"][k_last + 1] - K["lon"][k_last])
        track_hdg = math.degrees(math.atan2(math.sin(dl) * math.cos(p2), math.cos(p1) * math.sin(p2)
                                            - math.sin(p1) * math.cos(p2) * math.cos(dl))) % 360
    th = f"{track_hdg:.1f}" if track_hdg is not None else "?"
    if hold:
        steer_note = (f"KSP was steered along the orbit plane the pad's due-east launch starts in (`--hold-plane`), as "
                      f"MERLIN flies; when the last stage lit, its ground track was heading {th} deg.")
    else:
        steer_note = (f"The autopilot held compass heading 90 deg, due east wherever the vehicle was, so as it travelled "
                      f"downrange it steered across the plane it started in; MERLIN flies in one plane. When the last "
                      f"stage lit, KSP's ground track was heading {th} deg, so its thrust was about "
                      f"{(track_hdg - 90.0) if track_hdg is not None else float('nan'):.1f} deg off the track in yaw; "
                      f"thrust off the track adds less speed along it.")
    k_cut_t = next((t for t, n in d["events"] if "cutoff" in n and "second" not in n), None)
    k_b2_t = next((t for t, n in d["events"] if "second burn start" in n), None)
    m_b2_t = next((e["t_s"] for e in M["events"] if e["name"].endswith("second burn start")
                   and not e["name"].startswith("coast")), None)
    k_cut_h = before("h", k_cut_t) if k_cut_t else None
    o, ins, cut = d["orbit"], M.get("insertion", {}), M.get("cutoff", {})
    tro = o.get("transfer", {})
    period_m = 2 * math.pi * math.sqrt(ins["semi_major_axis_m"] ** 3 / M["earth"]["mu"]) if ins.get(
        "semi_major_axis_m") else None
    # the state the last burn ends in, both flights: KSP's from its first sample after that burn
    ko = [i for i, ph in enumerate(K.get('phase', [])) if ph == 'orbit']
    if ko:
        i = ko[0]
        k_end = (K['h'][i], K['orbital_speed'][i], math.degrees(math.asin(max(-1.0, min(1.0, K['vs'][i] / K['orbital_speed'][i])))))
        end_row = (f"| End of the last burn: altitude [km], inertial speed [m/s], flight-path angle [deg] | "
                   f"{ins.get('burnout_alt_m', float('nan')) / 1e3:,.1f}, {ins.get('inertial_speed_mps', float('nan')):,.0f}, "
                   f"{ins.get('inertial_gamma_deg', float('nan')):.2f} | {k_end[0] / 1e3:,.1f}, {k_end[1]:,.0f}, {k_end[2]:.2f} |\n")
    else:
        end_row = ''
    cut_row = (f"| Orbit after the first cutoff, periapsis x apoapsis [km] | {cut['periapsis_m'] / 1e3:,.1f} x "
               f"{cut['apoapsis_m'] / 1e3:,.1f} | {tro.get('periapsis_m', 0) / 1e3:,.1f} x "
               f"{tro.get('apoapsis_m', 0) / 1e3:,.1f} |\n") if cut else ""
    orb = f"""| | MERLIN | KSP |
|---|---|---|
{cut_row}{end_row}| Final orbit, periapsis x apoapsis [km] | {ins.get('perigee_alt_m', 0) / 1e3:,.1f} x {ins.get('apogee_alt_m', 0) / 1e3:,.1f} | {o['periapsis_m'] / 1e3:,.1f} x {o['apoapsis_m'] / 1e3:,.1f} |
| Eccentricity | {ins.get('eccentricity', float('nan')):.5f} | {o.get('eccentricity', float('nan')):.5f} |
| Inclination [deg] | {abs(M['site_lat_deg']):.2f} (sized for) | {o['inclination_deg']:.2f} |
| Period [min] | {(period_m or 0) / 60:,.2f} | {o.get('period_s', 0) / 60:,.2f} |
| Burnable propellant left [kg] | {M['propellant_left_kg']:,.0f} | {o.get('propellant_left_kg', float('nan')):,.0f} |
| Speed in hand at the end [m/s] | {M['margin_mps']:,.0f} | - |"""
    rows = []
    for t in range(20, int(t_cut) + 1, 40):
        rows.append(f"| {t} | {_at(M['h'], M['t'], t) / 1e3:.1f} / {_at(KA['h'], KA['t'], t) / 1e3:.1f} | "
                    f"{_at(M['v'], M['t'], t):,.0f} / {_at(KA['v'], KA['t'], t):,.0f} | "
                    f"{_at(M['gamma'], M['t'], t):.2f} / {_at(KA['gamma'], KA['t'], t):.2f} | "
                    f"{_at(M['q'], M['t'], t) / 1e3:.1f} / {_at(KA['q'], KA['t'], t) / 1e3:.1f} | "
                    f"{_at(M['alpha'], M['t'], t):.2f} / {_at(KA['alpha'], KA['t'], t):.2f} | "
                    f"{_at(M['m'], M['t'], t) / 1e3:.1f} / {_at(KA['m'], KA['t'], t) / 1e3:.1f} |")
    kmax = max(range(len(KA["t"])), key=lambda i: KA["qalpha"][i])
    mmax = max(range(len(M["t"])), key=lambda i: M["qalpha"][i])
    dense = [abs(a) for t, a in zip(KA["t"], KA["alpha"]) if 15 < t < 120]
    wq = M.get("wind_qalpha_Pa_deg")
    q_m, q_k = max(M["q"]), max(KA["q"])
    md = os.path.join(img, f"{tag}.md")
    coast_note = (f"""* **The coast.** KSP cut off at {(k_cut_h or 0) / 1e3:,.1f} km, its periapsis being
  {tro.get('periapsis_m', 0) / 1e3:,.1f} km; MERLIN cut off at its periapsis. So KSP lit the second burn
  {abs((m_b2_t or 0) - (k_b2_t or 0)):,.0f} s {"earlier" if (k_b2_t or 0) < (m_b2_t or 0) else "later"}, at
  {(k_b2_t or 0):,.0f} s against {(m_b2_t or 0):,.0f} s.
""") if (k_b2_t and m_b2_t) else ""
    text = f"""# MERLIN's flight against Kerbal Space Program's

Generated by `tools/ksp_trajectory_check.py report` from `{os.path.relpath(path, ROOT).replace(os.sep, '/')}`.

The same vehicle - {tag}, sized as *Size vehicle* sizes it ({M['glom_kg']:,.0f} kg at lift-off), exported with
`ksp_export.py` - flown twice from the same pad to the same orbit: by MERLIN, and by KSP 1.12 with Real Solar System
and Ferram Aerospace Research. Pad, as KSP has it: {s['latitude_deg']:.5f} deg, {s['longitude_deg']:.5f} deg,
{s['altitude_m']:.0f} m; MERLIN was sized and flown from that latitude and longitude, for an orbit inclined at the
pad's latitude, which is where a due-east launch goes.

MERLIN flies {M['profile']} ({M['profile_why']}). KSP flies the same profile:
* to the first cutoff, open-loop along MERLIN's thrust direction (flight-path angle plus angle of attack) against
  time;
* it cuts off by MERLIN's rule, when its orbit has the energy of the orbit MERLIN cut off on (a mean height of
  {(cut.get('a_height_m') or 0) / 1e3:,.1f} km);
* it coasts to apoapsis on time warp and burns prograde until the orbit is circular;
* it then keeps recording for one revolution.

**The models differ** as follows:
* Atmosphere: MERLIN uses the 1976 standard (`mission.atmosphere_model: us76`, the closer of its two to Real Solar
  System's), KSP uses Real Solar System's.
* Earth: MERLIN uses the {M['earth']['name']} model, R = {M['earth']['radius_m'] / 1e3:,.0f} km and
  mu = {M['earth']['mu'] / 1e9:,.0f} km3/s2; KSP uses R = {R / 1e3:,.0f} km and mu = {mu / 1e9:,.0f} km3/s2.
  Altitudes are each above its own sphere.
* Drag: MERLIN builds it up from the geometry, KSP uses FAR's.

With MERLIN's default atmosphere, Edberg & Costa's exponential one, the maximum dynamic pressure is
{(bq or {}).get('max_q_Pa', float('nan')) / 1e3:,.2f} kPa, {100 * ((bq or {}).get('max_q_Pa', float('nan')) / q_m - 1):+.1f} % against the
US76 flight's {q_m / 1e3:,.2f} kPa.

![ascent]({rel(png1)})

## Peaks

| | MERLIN | KSP | KSP vs MERLIN |
|---|---|---|---|
{chr(10).join(pk)}

MERLIN's design q-alpha, in the design's winds (the Loads analysis), is {f"{wq / 1e3:,.0f} kPa deg at {M['wind_qalpha_t_s']:.0f} s" if wq else "not computed"}.
Both flights are in still air, so neither peak above is comparable with it. They are not comparable with each other
either:
* MERLIN flies a gravity turn with no angle of attack in the air (Edberg & Costa Sec. 6.4.7). Its peak is at
  {M['t'][mmax]:.0f} s and {M['h'][mmax] / 1e3:.0f} km, after the hand-over to linear tangent steering, at
  {M['alpha'][mmax]:.1f} deg in thin air.
* KSP's peak, at {KA['t'][kmax]:.0f} s, is {KA['alpha'][kmax]:.2f} deg at {KA['q'][kmax] / 1e3:.1f} kPa (between 15
  and 120 s the angle averaged {sum(dense) / max(len(dense), 1):.2f} deg). It is steered to MERLIN's pitch against
  time, so the small drift between the two flight paths and the autopilot's tracking error show as angle of attack.

KSP's angle of attack here is its pitch above the horizon less the flight-path angle of its surface-relative
velocity, as MERLIN defines it. kRPC's own angle_of_attack readout (FAR's) does not agree with that geometry and is
not used.

## Events

MERLIN:

| t [s] | event | altitude [km] | speed [m/s] | mass [t] |
|---|---|---|---|---|
{ev_m_txt}

KSP:

| t [s] | event | altitude [km] | speed [m/s] | mass [t] |
|---|---|---|---|---|
{ev_k_txt}

## The orbit

![orbit]({rel(png2)})

{orb}

* **Inclination.** KSP's orbit is inclined at {o['inclination_deg']:.2f} deg against the pad's {abs(s['latitude_deg']):.2f} deg.
  KSP's inclination was {i_s1 if i_s1 is not None else float('nan'):.3f} deg when the last stage lit and
  {i_cut if i_cut is not None else float('nan'):.3f} deg at the end of the ascent. {steer_note}
{coast_note}
MERLIN's "speed in hand" is the delta-v the burnable propellant left would still give. The ground tracks follow
each flight over the turning Earth. MERLIN's comes from its downrange distance and the two-body orbit after its
last burn; KSP's comes from KSP's own latitude and longitude.

## Delta-v

KSP's own delta-v readout (the staging stack's, read through kRPC on the pad before lift-off) against MERLIN's.
KSP burns every kilogram of burnable propellant from ignition mass to empty, at one Isp. The export makes MERLIN's
mission and start-up propellant burnable, and counts residual and loading-margin propellant as tank dry mass, since
MERLIN carries it to burnout. So the like-for-like column is MERLIN's delta-v worked out KSP's way. The *as sized*
column is the burn's mission propellant at the effective Isp (a sea-level and vacuum blend for stage 1).
{"KSP's readout could not be read: " + dv_err if dv_err else ""}

{dv_tab}

Masses and Isp behind it (MERLIN / KSP):

| Stage | ignition mass [t] | empty mass [t] | vacuum Isp [s] | sea-level Isp [s] |
|---|---|---|---|---|
{dv_det}

Spent in flight, the same sums over each flight's own record, every burn:

| | MERLIN | KSP | KSP - MERLIN |
|---|---|---|---|
{bud}

## Drag coefficient

![cd]({rel(png3)})

MERLIN's drag coefficient is built up from the vehicle's geometry (`docs/DRAG.md`). KSP's here is FAR's drag
readout divided by q and MERLIN's reference area. FAR's readout is close to nothing at subsonic speed, which the
vehicle's motion does not bear out, so its curve shows FAR's number, not a check on MERLIN's.

## Every 40 s of the ascent

| t [s] | altitude MERLIN / KSP [km] | speed MERLIN / KSP [m/s] | flight-path angle MERLIN / KSP [deg] | q MERLIN / KSP [kPa] | alpha MERLIN / KSP [deg] | mass MERLIN / KSP [t] |
|---|---|---|---|---|---|---|
{chr(10).join(rows)}

## What this does and does not show

It shows whether two independent simulations of the same vehicle, given the same steering and the same cutoff rule,
fly the same flight to the same orbit. They share the mass flow, thrust and Isp, which the export checks. They
differ in the atmosphere, drag, gravity model and autopilot. Agreement means the two agree; it does not show that
either matches a real flight.
"""
    with open(md, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    write_index()
    return md, png1, png2, png3


def write_index():
    """docs/KSP_TRAJECTORY_CHECK.md: one line per vehicle flown, linking to each vehicle's page."""
    import glob
    rows = []
    for path in sorted(glob.glob(os.path.join(OUT, "*_trajectory_check.json"))):
        tag = os.path.basename(path).replace("_trajectory_check.json", "")
        page = os.path.join(ROOT, "docs", "ksp_trajectory", f"{tag}.md")
        if not os.path.exists(page):
            continue
        d = json.load(open(path, encoding="utf-8"))
        M, K, o = d["merlin"], ksp_derived(d["ksp"]), d["orbit"]
        ins = M.get("insertion", {})
        kd = d.get("ksp_delta_v") or {}
        dvm = sum(s["dv_loaded_vac_mps"] for s in M.get("stages", []))
        rows.append(
            f"| [{tag}](ksp_trajectory/{tag}.md) | `{d['design']}` | {M['glom_kg']:,.1f} / "
            f"{(kd.get('stages') or [{}])[0].get('start_mass', float('nan')):,.1f} | {M['n_stages']} | "
            f"{M['profile']} | {max(M['q']) / 1e3:,.1f} / {max(K['q']) / 1e3:,.1f} | "
            f"{ins.get('perigee_alt_m', 0) / 1e3:,.0f} x {ins.get('apogee_alt_m', 0) / 1e3:,.0f} / "
            f"{o['periapsis_m'] / 1e3:,.0f} x {o['apoapsis_m'] / 1e3:,.0f} | {o['inclination_deg']:.2f} | "
            f"{M['propellant_left_kg']:,.0f} / {o.get('propellant_left_kg', float('nan')):,.0f} | "
            f"{dvm:,.0f} / {kd.get('total_vac', float('nan')):,.0f} |")
    text = f"""# MERLIN's flights against Kerbal Space Program's

Each vehicle is sized by MERLIN from KSP's own launch pad, exported to KSP 1.12 (Real Solar System, Ferram Aerospace
Research) and flown twice to the same orbit: by MERLIN, in the US76 atmosphere, and by KSP on MERLIN's profile -
MERLIN's steering against time, MERLIN's cutoff rule, MERLIN's coasts and burns. Generated by
`tools/ksp_trajectory_check.py report`; each vehicle's page has the plots, the tables and what each difference comes
from.

| Vehicle | design | lift-off mass MERLIN / KSP readout [kg] | stages | MERLIN's profile | max q MERLIN / KSP [kPa] | final orbit MERLIN / KSP [km] | KSP inclination [deg] | burnable propellant left MERLIN / KSP [kg] | delta-v, KSP's way, MERLIN / KSP readout [m/s] |
|---|---|---|---|---|---|---|---|---|---|
{chr(10).join(rows)}

The pad is at {abs(json.load(open(SITE, encoding="utf-8"))["latitude_deg"]):.2f} deg, so every orbit is sized for that inclination;
KSP's comes out a little lower because its autopilot holds compass heading 90 deg rather than one plane (see each
page). The validation cases are sized here for KSP's pad and this inclination, not for their own sites and inclinations,
so their masses are not the published ones.
"""
    with open(os.path.join(ROOT, "docs", "KSP_TRAJECTORY_CHECK.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    cmd = sys.argv[1]
    args = [a for a in sys.argv[2:] if not a.startswith("--")]
    design = args[0] if args and not args[0].count("=") else None
    ov = {k: _value(v) for k, v in (a.split("=", 1) for a in args[1 if design else 0:])}
    if cmd == "site":
        print(json.dumps(read_site(design), indent=1))
    elif cmd == "export":
        res, ex, done = export(design, ov)
        print(f"exported {ex['ship']}: {res.glom_kg:,.0f} kg, check {ex['check']['export_glom_kg']:,.0f} kg; "
              f"installed: {done}")
    elif cmd == "fly":
        hold = "--hold-plane" in sys.argv
        fly(design, ov, revolution="--revolution" in sys.argv, hold_plane=hold, suffix="_plane" if hold else "")
    elif cmd == "report":
        import glob
        path = design or max(glob.glob(os.path.join(OUT, "*_trajectory_check.json")), key=os.path.getmtime)
        print("written", *report(path))
    else:
        raise SystemExit(__doc__)
