"""Fly MERLIN's simulated ascent again in GMAT, and compare the two flights point by point.

    python tools/validate_gmat_ascent.py "C:/path/to/gmat-win-R2026a"         # falcon9 electron vega saturn5
    python tools/validate_gmat_ascent.py "C:/path/to/gmat" falcon9            # one vehicle
    python tools/validate_gmat_ascent.py --earth wgs84 "C:/path/to/gmat"      # MERLIN on a round Earth

GMAT is given MERLIN's thrust and drag, as an acceleration history (a ThrustHistoryFile), from the pitch kick on. GMAT then
works out the gravity and the motion itself. Twice: on MERLIN's Earth, which checks MERLIN's equations of motion and
integration - with the default Earth model GMAT's gravity to degree 2 and order 0, the central pull and J2 alone; with a
round one ('wgs84', 'book') the central pull alone, with MERLIN's mu - and on GMAT's Earth (gravity to degree and order 10),
which shows what MERLIN's Earth leaves out. It checks neither the thrust, the drag, the masses nor the steering: those come from MERLIN. docs/GMAT.md has the
results. Needs GMAT installed; it is not part of the test suite.

Each MERLIN step is replayed in pieces of at most 0.25 s, the acceleration in a piece taken from a cubic through both ends of
the step. Shorter pieces do worse: GMAT loses a little at every record of the file.
"""
from __future__ import annotations

import bisect
import math
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from launch_vehicle import ascent, gmat_export as gx                                      # noqa: E402
from launch_vehicle.config_io import load_design                                            # noqa: E402
from launch_vehicle.convergence import size_vehicle                                         # noqa: E402

ASSUMP = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
PIECE_S = 0.25
EPOCH = "01 Mar 2027 12:00:00.000"
GMAT_MU = 3.986004415e14

_steps, _on, _flight = [], [False], [None]
_step0, _fly0 = ascent.Flight._step, ascent.fly


def _force(f, b, dm, thr, steer, q):
    """MERLIN's thrust, drag and angle of attack at the state q = (v, gamma, h, x, m, t), as Flight._step has them."""
    v, g, h, _x, _m, t = q
    rho, p, c = f.air.at(h) if h < ascent.Air.TOP else (0.0, 0.0, 1.0)
    powered = b.powered and b.mdot_kgs > 0
    T = max(thr * b.thrust_vac_N - b.exit_area_m2 * p, 0.0) if powered else 0.0
    D = dm.cd(v / c, h, powered) * f.veh.reference_area_m2 * 0.5 * rho * v * v if rho > 0 else 0.0
    al = steer(t, g) - g if (T > 0 and steer is not None) else 0.0
    if f.qa is not None and rho > 0 and al:
        lim = f.qa / max(0.5 * rho * v * v, 1e-9)
        al = max(-lim, min(lim, al))
    return T, D, al


def _rates(f, b, dm, thr, steer, q):
    v, g, h, x, m, t = q
    T, D, al = _force(f, b, dm, thr, steer, q)
    r, cy = f.R + h, f.cyaw
    gl = f.mu / r ** 2 - f.om ** 2 * r
    at = 0.0
    if f.j2:                                                         # as Flight._step has it (M127)
        u = f.u0 + x / f.R + f.om * t
        sphi, k = f.sin_i * math.sin(u), 1.5 * f.j2 * f.mu * f.R ** 2 / r ** 4
        gl -= k * (3 * sphi * sphi - 1)
        at = -2 * k * sphi * f.sin_i * math.cos(u)
    vv = max(v, 1e-9)
    return ((T * math.cos(al) * cy - D) / m - gl * math.sin(g) + at * math.cos(g),
            T * math.sin(al) * cy / (m * vv) - (gl / vv - v / r) * math.cos(g) + 2 * f.om - at * math.sin(g) / vv,
            v * math.sin(g), v * math.cos(g) * f.R / r, -(thr * b.mdot_kgs if b.powered else 0.0), 1.0)


def _step(self, s, dt, b, dm, thr, steer, vertical, losses):
    a = (s.v, s.g, s.h, s.x, s.m, s.t)
    out = _step0(self, s, dt, b, dm, thr, steer, vertical, losses)
    if _on[0] and not self.quiet:                                     # not the coasts that only measure the orbit
        e = (s.v, s.g, s.h, s.x, s.m, s.t)
        while _steps and _steps[-1]["end"][5] > a[5] + 1e-9:          # a trial step at a cutoff that was taken back
            _steps.pop()
        n = max(1, math.ceil(dt / PIECE_S - 1e-6))
        A, E = _rates(self, b, dm, thr, steer, a), _rates(self, b, dm, thr, steer, e)
        pieces = []
        for k in range(n):
            w = (k + 0.5) / n
            q = [(2 * w ** 3 - 3 * w * w + 1) * p0 + (w ** 3 - 2 * w * w + w) * dt * A[j] + (3 * w * w - 2 * w ** 3) * p1
                 + (w ** 3 - w * w) * dt * E[j] for j, (p0, p1) in enumerate(zip(a, e))]
            T, D, al = _force(self, b, dm, thr, steer, q)
            at, an = (T * math.cos(al) * self.cyaw - D) / q[4], T * math.sin(al) * self.cyaw / q[4]
            pieces.append((a[5] + k * dt / n, at * math.cos(q[1]) - an * math.sin(q[1]), at * math.sin(q[1]) + an * math.cos(q[1]),
                           q[3] / self.R + self.om * q[5]))
        _steps.append(dict(start=a, end=e, vertical=vertical, pieces=pieces))
    return out


def _fly(f, *a, **kw):
    _flight[0] = f
    _steps.clear()
    _on[0] = True
    try:
        return _fly0(f, *a, **kw)
    finally:
        _on[0] = False


def _inertial(f, st, u0, inc):
    """Position and velocity [m, m/s] in an Earth-centred inertial frame whose x-y plane is the equator."""
    v, g, h, x, _m, t = st
    r = f.R + h
    th = u0 + x / f.R + f.om * t
    vh, vr = v * math.cos(g) + f.om * r, v * math.sin(g)
    c, s = math.cos(th), math.sin(th)
    return _tilt(r * c, r * s, inc) + _tilt(vr * c - vh * s, vr * s + vh * c, inc)


def _state(q):
    s = ascent.State()
    s.v, s.g, s.h, s.x, s.m, s.t = q
    return s


def _tilt(x, y, inc):
    return (x, y * math.cos(inc), y * math.sin(inc))


def _apses(mu, R, p):
    r, v2 = math.dist(p[:3], (0, 0, 0)), sum(c * c for c in p[3:])
    x, y, z, a, b, c = p
    h2 = (y * c - z * b) ** 2 + (z * a - x * c) ** 2 + (x * b - y * a) ** 2
    E = v2 / 2 - mu / r
    e = math.sqrt(max(0.0, 1 + 2 * E * h2 / mu ** 2))
    A = -mu / (2 * E)
    return A * (1 - e) - R, A * (1 + e) - R


def compare(case: str, gmat_bin: str, work: str, earth_model: str | None = None) -> list:
    ascent.Flight._step, ascent.fly = _step, _fly
    ov = {"vehicle.optimise_dv_split": False}
    if earth_model:
        ov["assumptions.earth_model"] = earth_model
    try:
        res = size_vehicle(load_design(os.path.join(ROOT, "validation", case + ".yaml"), ASSUMP, ov), keep_history=False)
        traj = gx.flight(res, root=ROOT)
    finally:
        ascent.Flight._step, ascent.fly = _step0, _fly0
    f = _flight[0]
    k = next(n for n, q in enumerate(_steps) if not q["vertical"])
    steps = _steps[k:]
    assert all(abs(p["end"][5] - q["start"][5]) < 1e-6 for p, q in zip(steps, steps[1:])), "the replayed steps do not join up"
    inc = math.radians(res.budget.info["inclination_deg"])
    u0 = ascent.start_angle(math.radians(res.spec.mission["site_latitude_deg"]), inc, math.radians(res.budget.info["azimuth_deg"]))
    t0, t1 = steps[0]["start"][5], steps[-1]["end"][5]
    thf = os.path.join(work, case + ".thf").replace("\\", "/")
    with open(thf, "w", encoding="ascii", newline="\n") as o:
        o.write(f"BeginThrust {{Seg}}\nStart_Epoch = {EPOCH}\nThrust_Vector_Coordinate_System = EarthMJ2000Eq\n"
                "Thrust_Vector_Interpolation_Method = None\nMass_Flow_Rate_Interpolation_Method = None\nModelAccelOnly\n")
        for st in steps:
            for t, hor, ver, th in st["pieces"]:
                c, s = math.cos(th + u0), math.sin(th + u0)
                A = _tilt(ver * c - hor * s, ver * s + hor * c, inc)
                o.write(f"{t - t0:.9f} {A[0]:.12e} {A[1]:.12e} {A[2]:.12e}\n")
        o.write(f"{t1 - t0:.9f} 0 0 0\nEndThrust {{Seg}}\n")
    times = [st["start"][5] - t0 for st in steps] + [t1 - t0]
    states = [st["start"] for st in steps] + [steps[-1]["end"]]
    start = _inertial(f, states[0], u0, inc)
    # the height over the revolution after the flight, in MERLIN's own coast: the orbit as flown, which the two-body orbit
    # through one state is not once the Earth bulges
    hp, ha = f.apses(_state(steps[-1]["end"]))
    rev = 2 * math.pi * math.sqrt((f.R + 0.5 * (hp + ha)) ** 3 / f.mu) if ha is not None and ha < 5e6 else 0.0
    own_rev = None
    if rev:
        s = _state(steps[-1]["end"])
        s.bi = len(f.veh.burns) - 1
        hs = []
        for _ in range(int(rev / 10)):
            f.coast_for(s, 10.0, 10.0)
            hs.append(s.h)
        own_rev = (min(hs), max(hs))
    rows = []
    for earth in ("MERLIN's", "GMAT's"):
        own = earth == "MERLIN's"
        tag = case + ("_merlin" if own else "_gmat")
        rep = os.path.join(work, tag + ".txt").replace("\\", "/")
        sc = [f"Earth.Mu = {f.mu / 1e9:.10f};" if own and not f.j2 else "",
              f"Create Spacecraft V;\nV.DateFormat = UTCGregorian;\nV.Epoch = '{EPOCH}';\nV.CoordinateSystem = EarthMJ2000Eq;\nV.DisplayStateType = Cartesian;"]
        sc += [f"V.{n} = {q / 1e3:.12f};" for n, q in zip(("X", "Y", "Z", "VX", "VY", "VZ"), start)]
        sc += [f"V.DryMass = 1000;\nCreate ThrustSegment Seg;\nCreate ThrustHistoryFile H;\nH.AddThrustSegment = {{Seg}};\nH.FileName = '{thf}';",
               "Create ForceModel FM;\nFM.CentralBody = Earth;\nFM.Drag = None;\nFM.SRP = Off;",
               "FM.PointMasses = {Earth};" if own and not f.j2 else
               "FM.PrimaryBodies = {Earth};\nFM.GravityField.Earth.Degree = 2;\nFM.GravityField.Earth.Order = 0;\nFM.GravityField.Earth.PotentialFile = 'JGM2.cof';" if own else
               "FM.PrimaryBodies = {Earth};\nFM.GravityField.Earth.Degree = 10;\nFM.GravityField.Earth.Order = 10;\nFM.GravityField.Earth.PotentialFile = 'JGM2.cof';",
               "Create Propagator P;\nP.FM = FM;\nP.Type = RungeKutta89;\nP.InitialStepSize = 0.25;\nP.Accuracy = 1e-12;\nP.MinStep = 0;\nP.MaxStep = 1;",
               f"Create ReportFile R;\nR.Filename = '{rep}';\nR.Precision = 16;\nR.Add = {{V.ElapsedSecs, V.X, V.Y, V.Z, V.VX, V.VY, V.VZ}};",
               f"BeginMissionSequence;\nBeginFileThrust H(V);\nPropagate P(V) {{V.ElapsedSecs = {t1 - t0:.9f}}};\nEndFileThrust H(V);",
               f"Propagate P(V) {{V.ElapsedSecs = {t1 - t0 + rev:.9f}}};" if rev else ""]
        path = os.path.join(work, tag + ".script")
        with open(path, "w", encoding="ascii", newline="\n") as o:
            o.write("\n".join(x for x in sc if x) + "\n")
        run = subprocess.run([os.path.join(gmat_bin, "GmatConsole.exe"), "--logfile", os.path.join(work, "gmat.log"), "--run", path, "--exit"],
                             cwd=gmat_bin, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=600)
        if run.returncode:
            raise RuntimeError(f"{case}: GMAT failed: " + " ".join(l for l in run.stdout.splitlines() if "rror" in l or "xception" in l)[:300])
        worst_p = worst_v = 0.0
        at_cut = None
        cut = next((e["t_s"] for e in traj.events if e["name"].endswith((" cutoff", " burnout")) and e["name"].startswith(f"stage {len(res.stages)}")),
                   None)
        last = None
        hs = []
        for line in open(rep, encoding="ascii"):
            try:
                w = [float(z) for z in line.split()]
            except ValueError:
                continue
            if w[0] > t1 - t0 + 1e-6:
                hs.append(math.dist(w[1:4], (0, 0, 0)) * 1e3 - f.R)
                continue
            j = bisect.bisect_left(times, w[0] - 1e-6)
            if j >= len(times) or abs(times[j] - w[0]) > 1e-5:
                continue
            m = _inertial(f, states[j], u0, inc)
            g = [z * 1e3 for z in w[1:]]
            dp, dv = math.dist(m[:3], g[:3]), math.dist(m[3:], g[3:])
            worst_p, worst_v = max(worst_p, dp), max(worst_v, dv)
            if cut is not None and at_cut is None and w[0] + t0 >= cut - 1e-6:
                at_cut = (dp, dv)
            last = (dp, dv, m, g)
        rows.append(dict(vehicle=res.spec.name, case=case, earth=earth, t_s=t1, cut=at_cut, end_m=last[0], end_mps=last[1],
                         merlin=_apses(f.mu, f.R, last[2]), gmat=_apses(f.mu if own and not f.j2 else GMAT_MU, f.R, last[3]),
                         model=res.spec.earth_model, merlin_rev=own_rev, gmat_rev=(min(hs), max(hs)) if hs else None))
    return rows


def _rng(p):
    return f"{p[0] / 1e3:,.2f} to {p[1] / 1e3:,.2f}" if p else "-"


def main(argv):
    earth = None
    if argv[:1] == ["--earth"]:
        earth, argv = argv[1], argv[2:]
    if not argv:
        sys.exit(__doc__)
    gmat_bin = os.path.join(argv[0], "bin") if os.path.isdir(os.path.join(argv[0], "bin")) else argv[0]
    work = tempfile.mkdtemp(prefix="merlin_gmat_")
    print(f"Earth model: {earth or 'the default'}\n")
    print("| Vehicle | Earth | Flight | At the last engine's first cutoff | At the end | Orbit, MERLIN [km] | Orbit, GMAT [km] "
          "| Height over the next revolution, MERLIN [km] | the same, GMAT [km] |")
    print("|---|---|---|---|---|---|---|---|---|")
    for case in argv[1:] or ("falcon9", "electron", "vega", "saturn5"):
        for r in compare(case, gmat_bin, work, earth):
            cut = f"{r['cut'][0]:,.1f} m, {r['cut'][1]:.3f} m/s" if r["cut"] else "-"
            print(f"| {r['case']} | {r['earth']} | {r['t_s']:,.0f} s | {cut} | {r['end_m']:,.1f} m, {r['end_mps']:.3f} m/s | "
                  f"{r['merlin'][0] / 1e3:,.2f} x {r['merlin'][1] / 1e3:,.2f} | {r['gmat'][0] / 1e3:,.2f} x {r['gmat'][1] / 1e3:,.2f} | "
                  f"{_rng(r['merlin_rev'])} | {_rng(r['gmat_rev'])} |", flush=True)
    print(f"\nGMAT's files are in {work}")


if __name__ == "__main__":
    main(sys.argv[1:])
