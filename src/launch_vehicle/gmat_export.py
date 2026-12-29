"""Hand a sized vehicle over to GMAT, NASA's General Mission Analysis Tool, at the end of its simulated ascent (M126).

MERLIN flies the vehicle to orbit (`trajectory.fly_design`) and this writes a GMAT script that starts where that flight ends:
the payload and the last stage as two spacecraft, with their masses, drag areas and the stage's engine and propellant, then the
de-orbit burn if the design has one. Nothing here flies an ascent in GMAT.

The orbit is handed over as its shape and orientation, not as a velocity: MERLIN's Earth (Edberg & Costa's, a sphere with
g0 R^2) and GMAT's differ by 0.08 % in gravity, which at the same speed would move the far side of a low orbit by several
kilometres.

Orientation. At lift-off the site lies in the orbit plane, at argument of latitude u0 with sin u0 = sin(lat)/sin(i). The ascent
is flown in that plane on a frame turning at w = omega cos(i), so t seconds later the vehicle is at u = u0 + x/R + w t. The node
is at the site's right ascension (Greenwich sidereal time + longitude) less atan2(cos i sin u0, cos u0).
"""
from __future__ import annotations

import datetime
import math
import re

from .units import EARTH_MODELS, G0

#: ASSUMED: the usual value for a satellite whose shape is not known
DRAG_COEFFICIENT = 2.2
#: a craft that gets this low is coming down, and GMAT stops following it (ASSUMED: the conventional edge of space)
ENTRY_KM = 100.0
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
#: the GMAT this was run in
TESTED_WITH = "R2026a"


class GmatExportError(ValueError):
    pass


def sidereal_deg(utc: datetime.datetime) -> float:
    """Greenwich mean sidereal time [deg], IAU 1982, taking UT1 as UTC (under a second apart, 0.004 deg)."""
    d = (utc - datetime.datetime(2000, 1, 1, 12)).total_seconds() / 86400.0
    T = d / 36525.0
    return (280.46061837 + 360.98564736629 * d + 0.000387933 * T * T - T ** 3 / 38710000.0) % 360.0


def parse_launch(text) -> datetime.datetime:
    """The lift-off time [UTC] from '2027-03-01T12:00' (what a date field gives); nothing: today at noon."""
    if not text:
        return datetime.datetime.combine(datetime.date.today(), datetime.time(12))
    try:
        t = datetime.datetime.fromisoformat(str(text).strip().replace("Z", ""))
    except ValueError:
        raise GmatExportError(f"the lift-off time {text!r} is not a date and time such as 2027-03-01T12:00") from None
    if not 1961 <= t.year <= 2049:
        raise GmatExportError("GMAT's time and planet files cover lift-off from 1961 to 2049")
    return t.replace(tzinfo=None)


def gmat_time(t: datetime.datetime) -> str:
    return f"{t.day:02d} {MONTHS[t.month - 1]} {t.year} {t:%H:%M:%S}.{t.microsecond // 1000:03d}"


def orbit_elements(res, traj) -> dict:
    """The orbit the flight ends on, and where on it the vehicle is, from MERLIN's own state and gravity [m, deg]."""
    fin = getattr(traj, "final_state", None)
    if not getattr(traj, "converged", False) or not fin:
        raise GmatExportError("the simulated ascent does not reach orbit, so there is no orbit to hand over: "
                              + (getattr(traj, "status", "") or "it was not flown"))
    mu, R = fin["mu"], fin["r_planet_m"]
    r, vh, vr = R + fin["h_m"], fin["horizontal_mps"], fin["vertical_mps"]
    eps = 0.5 * (vh * vh + vr * vr) - mu / r
    if eps >= 0:
        raise GmatExportError("the flight ends faster than escape speed, so it is on no orbit around the Earth")
    a, h = -mu / (2 * eps), r * vh
    ex, ey = h * h / (mu * r) - 1.0, h * vr / mu                     # e cos(nu), e sin(nu)
    e = math.hypot(ex, ey)
    ins_p = (getattr(traj, "insertion", None) or {}).get("perigee_alt_m")
    if a * (1 - e) - R < 100e3 or (ins_p is not None and ins_p < 100e3):
        # the number the orbit check quotes, from the local pull with the bulge: "comes down to 90 km" here against
        # "82 x 185 km" in the verdict for the same flight (review/REVIEW_35.md N2)
        hp = (ins_p if ins_p is not None else a * (1 - e) - R) / 1e3
        # "comes down to -520 km" read oddly for a perigee under the ground (review/REVIEW_19.md B7)
        raise GmatExportError((f"the flight ends on a path whose lowest point is {-hp:,.0f} km below the ground, so it falls back"
                               if hp < 0 else f"the flight ends on a path that comes down to {hp:,.0f} km, below GMAT's "
                               "air model") + ": it is not in orbit")
    m, info = res.spec.mission, res.budget.info
    inc, lat = math.radians(info["inclination_deg"]), math.radians(m["site_latitude_deg"])
    s = math.sin(lat) / math.sin(inc) if abs(math.sin(inc)) > 1e-9 else 0.0
    u0 = math.asin(max(-1.0, min(1.0, s)))
    if math.cos(math.radians(float(info.get("azimuth_deg") or 90.0))) < -1e-9:       # launched towards the south
        u0 = math.pi - u0
    earth = EARTH_MODELS[res.spec.earth_model]
    turn = earth.omega_rad_s * math.cos(inc) * fin["t_s"] if m.get("include_earth_rotation", True) else 0.0
    u = u0 + fin["x_m"] / R + turn
    nu = math.atan2(ey, ex)
    return {"sma_m": a, "ecc": e, "inc_deg": math.degrees(inc), "aop_deg": math.degrees(u - nu) % 360.0, "ta_deg": math.degrees(nu) % 360.0,
            "site_to_node_deg": math.degrees(math.atan2(math.cos(inc) * math.sin(u0), math.cos(u0))), "t_s": fin["t_s"], "m_kg": fin["m_kg"],
            "perigee_m": a * (1 - e) - R, "apogee_m": a * (1 + e) - R}


def _tumbling_area(D: float, L: float) -> float:
    """Average shadow of a tumbling cylinder: a quarter of its surface (Cauchy), as for any convex body."""
    return (math.pi * D * L + math.pi * D * D / 2.0) / 4.0


def spacecraft(res, traj) -> dict:
    """Masses [kg], drag areas [m^2] and the engine of what reaches orbit."""
    sr, st = res.stages[-1], res.spec.stages[-1]
    pay = res.payload_mass_kg
    m_stage = traj.final_state["m_kg"] - pay
    down = sr.m_deorbit_prop_kg
    left = max(traj.propellant_left_kg, 0.0)
    tank = 0.0 if st.is_solid else down + left
    f = res.spec.fairing
    out = {"payload_kg": pay, "payload_area_m2": _tumbling_area(f.envelope_diameter_m, f.envelope_length_m),
           "stage_dry_kg": m_stage - tank, "tank_kg": tank, "deorbit_kg": down, "left_kg": left, "stage": sr.index,
           "stage_area_m2": _tumbling_area(st.diameter_m, sr.length_m), "thrust_N": sr.thrust_vac_N,
           "isp_s": (st.motor if st.is_solid else st.engine).isp_vac_s, "solid": st.is_solid}
    if down > 0:
        # the sizing brakes an empty stage. What the ascent leaves over makes it heavier, so the same speed takes more, and
        # the leftover pays for it
        from .deorbit import delta_v_mps
        ve = G0 * out["isp_s"]
        out["brake_mps"] = delta_v_mps(res.spec)
        out["brake_kg"] = min(m_stage * -math.expm1(-out["brake_mps"] / ve), tank)
        out["brake_s"] = out["brake_kg"] * ve / out["thrust_N"]
    if out["stage_dry_kg"] <= 0:
        raise GmatExportError("the flight ends lighter than the payload and the empty stage together; please report this design")
    return out


def flight(res, traj=None, root: str = ""):
    """The ascent to hand over: the trajectory analysis's when it ran, otherwise flown here (a few seconds)."""
    from . import aerodynamics as aero, trajectory as tj
    if res.spec.mission.get("last_ascent_stage"):
        raise GmatExportError(f"this design's simulated ascent stops after stage {res.spec.mission['last_ascent_stage']}, before the burn "
                              "that completes the orbit, so MERLIN has no orbit to hand over")
    if traj is not None and getattr(traj, "final_state", None):
        return traj
    drag = aero.model_from_config(res.spec.mission.get("aerodynamics"), root=root)
    return tj.fly_design(res, drag=drag, **tj.flight_options(res.spec))


def _name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9 ,.()+/-]+", " ", text or "vehicle").strip()


def script(res, traj, launch=None, longitude_deg=None, days: float = 7.0) -> tuple:
    """(the GMAT script, what it holds). `days`: how long to follow the payload."""
    t0 = launch if isinstance(launch, datetime.datetime) else parse_launch(launch)
    if not 0.0 < float(days) <= 3650.0:
        raise GmatExportError("follow the payload for more than 0 and at most 3,650 days")
    lon = longitude_deg if longitude_deg is not None else res.spec.mission.get("site_longitude_deg")
    lon_known, lon = lon is not None, float(lon or 0.0)
    if not -360.0 <= lon <= 360.0:
        raise GmatExportError("the launch site's longitude must be between -360 and 360 degrees")
    o, sc = orbit_elements(res, traj), spacecraft(res, traj)
    raan = (sidereal_deg(t0) + lon - o["site_to_node_deg"]) % 360.0
    t1 = t0 + datetime.timedelta(seconds=o["t_s"])
    burn = sc["deorbit_kg"] > 0
    L = []
    w = L.append
    w(f"% {_name(res.spec.name)}: from orbit insertion on")
    w(f"% Written by MERLIN for GMAT {TESTED_WITH}. Open it in GMAT and press Run.")
    w(f"% Lift-off {gmat_time(t0)} UTC, orbit reached {o['t_s']:.0f} s later on {o['perigee_m'] / 1e3:.1f} x {o['apogee_m'] / 1e3:.1f} km at {o['inc_deg']:.2f} deg")
    if not lon_known:
        w("% The launch site has no longitude in this design, so 0 deg was used: the orbit's shape is right, its place over the Earth is not")
    w("% Assumed by MERLIN: drag coefficient 2.2, and drag areas of a tumbling cylinder the size of each body\n")
    w("Create CoordinateSystem EarthOfDate;\nEarthOfDate.Origin = Earth;\nEarthOfDate.Axes = TODEq;\n")

    def craft(name, dry, area, colour):
        w(f"Create Spacecraft {name};")
        for k, v in (("DateFormat", "UTCGregorian"), ("Epoch", f"'{gmat_time(t1)}'"), ("CoordinateSystem", "EarthOfDate"), ("DisplayStateType", "Keplerian"),
                     ("SMA", f"{o['sma_m'] / 1e3:.6f}"), ("ECC", f"{o['ecc']:.9f}"), ("INC", f"{o['inc_deg']:.6f}"), ("RAAN", f"{raan:.6f}"),
                     ("AOP", f"{o['aop_deg']:.6f}"), ("TA", f"{o['ta_deg']:.6f}"), ("DryMass", f"{dry:.3f}"), ("Cd", f"{DRAG_COEFFICIENT}"),
                     ("Cr", "1.8"), ("DragArea", f"{area:.3f}"), ("SRPArea", f"{area:.3f}"), ("OrbitColor", colour)):
            w(f"{name}.{k} = {v};")
    craft("Payload", sc["payload_kg"], sc["payload_area_m2"], "Yellow")
    w("")
    craft("LastStage", sc["stage_dry_kg"], sc["stage_area_m2"], "Red")
    if sc["tank_kg"] > 0:
        w("LastStage.Tanks = {StageTank};\nLastStage.Thrusters = {StageEngine};\n")
        w(f"% {sc['deorbit_kg']:.1f} kg kept for the de-orbit burn and {sc['left_kg']:.1f} kg left over from the ascent, at one density")
        w(f"Create ChemicalTank StageTank;\nStageTank.FuelMass = {sc['tank_kg']:.4f};\nStageTank.FuelDensity = 1000;\n"
          f"StageTank.Volume = {sc['tank_kg'] / 1000.0 * 1.1 + 0.01:.4f};\nStageTank.PressureModel = PressureRegulated;\n")
        w("% All the stage's engines as one. GMAT's thrust is in N and its Isp in s; it points along the velocity, or against it to brake")
        w("Create ChemicalThruster StageEngine;\nStageEngine.CoordinateSystem = Local;\nStageEngine.Origin = Earth;\nStageEngine.Axes = VNB;\n"
          "StageEngine.ThrustDirection1 = -1;\nStageEngine.ThrustDirection2 = 0;\nStageEngine.ThrustDirection3 = 0;\n"
          f"StageEngine.DecrementMass = true;\nStageEngine.Tank = {{StageTank}};\nStageEngine.GravitationalAccel = 9.80665;\n"
          f"StageEngine.C1 = {sc['thrust_N']:.3f};\nStageEngine.K1 = {sc['isp_s']:.4f};\n")
        w("Create FiniteBurn Brake;\nBrake.Thrusters = {StageEngine};")
    w("\n% Earth's uneven gravity, the Moon and Sun, and air drag\nCreate ForceModel Forces;\nForces.CentralBody = Earth;\nForces.PrimaryBodies = {Earth};\n"
      "Forces.PointMasses = {Luna, Sun};\nForces.GravityField.Earth.Degree = 10;\nForces.GravityField.Earth.Order = 10;\n"
      "Forces.GravityField.Earth.PotentialFile = 'JGM2.cof';\nForces.Drag.AtmosphereModel = MSISE90;\nForces.SRP = On;\n")
    w("Create Propagator Fly;\nFly.FM = Forces;\nFly.Type = RungeKutta89;\nFly.InitialStepSize = 10;\nFly.Accuracy = 1e-11;\nFly.MinStep = 0;\nFly.MaxStep = 120;\n")
    if burn:
        dur = sc["brake_s"]
        w(f"% Steps short enough for a {dur:.2f} s burn\nCreate Propagator FlyBurn;\nFlyBurn.FM = Forces;\nFlyBurn.Type = RungeKutta89;\n"
          f"FlyBurn.InitialStepSize = {dur / 20:.6f};\nFlyBurn.Accuracy = 1e-11;\nFlyBurn.MinStep = 0;\nFlyBurn.MaxStep = {dur / 10:.6f};\n")
    w("Create OpenFramesView ViewFromAbove;\nViewFromAbove.ViewFrame = CoordinateSystem;\nViewFromAbove.SetDefaultLocation = On;\nViewFromAbove.DefaultEye = [ 0 -20000 12000 ];\n"
      "Create OpenFramesInterface View3D;\nView3D.Add = {Payload, LastStage, Earth};\nView3D.View = {ViewFromAbove};\n"
      "View3D.CoordinateSystem = EarthMJ2000Eq;\nView3D.UpperLeft = [ 0 0 ];\nView3D.Size = [ 0.49 0.9 ];\n")
    for n in ("Payload", "LastStage"):
        w(f"Create ReportFile {n}Report;\n{n}Report.Filename = 'MERLIN_{n}.txt';\n{n}Report.Add = {{{n}.UTCGregorian, {n}.ElapsedDays, {n}.Earth.Altitude, "
          f"{n}.Earth.RadPer, {n}.Earth.RadApo, {n}.EarthOfDate.INC, {n}.Earth.Latitude, {n}.Earth.Longitude, {n}.TotalMass}};\n")
    # last: GMAT's console cannot draw the map, and leaves out every output listed after it
    w("Create GroundTrackPlot GroundTrack;\nGroundTrack.Add = {Payload, LastStage};\nGroundTrack.CentralBody = Earth;\nGroundTrack.UpperLeft = [ 0.5 0 ];\nGroundTrack.Size = [ 0.49 0.6 ];\n")
    w("BeginMissionSequence;\n")
    if burn:
        w(f"% The last stage coasts to the top of the orbit, brakes by {sc['brake_mps']:.1f} m/s ({sc['brake_kg']:.1f} kg in {dur:.2f} s) and falls to {ENTRY_KM:.0f} km; the payload flies on beside it")
        w("Propagate 'To the top of the orbit' Fly(LastStage, Payload) {LastStage.Earth.Apoapsis, LastStage.ElapsedDays = 1};")
        w("BeginFiniteBurn 'Brake' Brake(LastStage);")
        w(f"Propagate 'Braking' FlyBurn(LastStage) {{LastStage.ElapsedSecs = {dur:.6f}}};")
        w("EndFiniteBurn 'Engine off' Brake(LastStage);")
        w(f"Propagate 'Payload meanwhile' Fly(Payload) {{Payload.ElapsedSecs = {dur:.6f}}};")
        w(f"Propagate 'Falling' Fly(LastStage, Payload) {{LastStage.Earth.Altitude = {ENTRY_KM:.0f}, LastStage.ElapsedDays = 1}};\n")
        w(f"% The payload alone, for {float(days):g} days more or until it comes down")
        w(f"Propagate 'Payload in orbit' Fly(Payload) {{Payload.ElapsedDays = {float(days):g}, Payload.Earth.Altitude = {ENTRY_KM:.0f}}};")
    else:
        w(f"% Payload and last stage together for {float(days):g} days, or until one of them comes down")
        w(f"Propagate 'In orbit' Fly(Payload, LastStage) {{Payload.ElapsedDays = {float(days):g}, Payload.Earth.Altitude = {ENTRY_KM:.0f}, "
          f"LastStage.Earth.Altitude = {ENTRY_KM:.0f}}};")
        w(f"If LastStage.Earth.Altitude < {ENTRY_KM + 1:.0f}\n   Propagate 'Payload alone' Fly(Payload) {{Payload.ElapsedDays = {float(days):g}, "
          f"Payload.Earth.Altitude = {ENTRY_KM:.0f}}};\nEndIf;")
    info = dict(o, raan_deg=raan, launch=gmat_time(t0), insertion=gmat_time(t1), longitude_deg=lon, longitude_known=lon_known, days=float(days), **sc)
    return "\n".join(L) + "\n", info
