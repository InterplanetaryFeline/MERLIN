"""The way back of a first stage that lands on its engines (method register M121). SUPPLEMENTARY.

Flown from the state the ascent leaves the stage in, engines first, in the plane of the ascent over a round turning
Earth. Up to three burns, all of them found, none of them assumed:

* boostback (return to the launch site only): thrust against the horizontal motion right after separation, for as long as
  makes the stage come down at the pad;
* entry burn: thrust against the velocity, just long enough that the fall after it stays under the dynamic pressure the
  stage can take, started where that costs least;
* landing burn: started as late as it can be and still stop at the ground.

The stage falls base first. Its drag coefficient is the one Goldyn et al. (J. Spacecraft and Rockets, 2025, doi
10.2514/1.A36174) flew a Falcon 9 with, read back from their Fig. 9: about 1.6 supersonic. While an engine burns into the
flow the drag is taken as zero, which their figure also shows. The heat flux is their Eq. 58.

Checked against their Table 5, the propellant a Falcon 9 first stage burns for four dynamic-pressure limits
(tests/test_recovery.py, docs/RECOVERY.md).
"""
from __future__ import annotations

import math

from .ascent import Air
from .units import G0

CD_SUPERSONIC = 1.6
CD_SUBSONIC = 0.9               # ASSUMED: a blunt cylinder end-on below Mach 0.8
TURN_S = 10.0                   # ASSUMED: from separation to boostback ignition, the turn round
ENTRY_ALTITUDES_M = (80e3, 70e3, 60e3, 52e3, 45e3, 39e3, 33e3)
LANDING_TW = 3.0                # the landing burn's thrust-to-weight where the engines allow a choice
MAX_LANDING_TW = 5.0
TOP_M = 70e3                    # above this the fall is a ballistic arc


class DescentError(ValueError):
    def __init__(self, message, field=None, options=None):
        super().__init__(message)
        self.field, self.options = field, list(options or ())


def cd_base_first(mach: float) -> float:
    if mach <= 0.8:
        return CD_SUBSONIC
    if mach >= 1.2:
        return CD_SUPERSONIC
    return CD_SUBSONIC + (CD_SUPERSONIC - CD_SUBSONIC) * (mach - 0.8) / 0.4


def heat_flux_W_m2(rho, v, nose_radius_m):
    """Stagnation-point heat flux, Goldyn et al. Eq. 58."""
    return 5.1564e-5 * math.sqrt(rho / nose_radius_m) * v ** 3.15 if rho > 0 else 0.0


class Fall:
    """The stage in the plane of its ascent: x ground range [m], h altitude, u horizontal and w vertical speed relative to
    the turning Earth, m mass, t time."""

    def __init__(self, mu, radius, omega, atmosphere, area_m2, isp_vac_s, thrust_vac_N, exit_area_m2):
        self.mu, self.R, self.om = mu, radius, omega
        self.air, self.S = Air(atmosphere), area_m2
        self.isp, self.T1, self.ae = isp_vac_s, thrust_vac_N, exit_area_m2       # of ONE engine
        self.nose = math.sqrt(area_m2 / math.pi)

    def step(self, s, dt, engines=0.0, throttle=1.0, horizontal=False):
        """One RK4 step in place; `engines` burning against the velocity (or against the horizontal motion)."""
        mu, R, om, S, at = self.mu, self.R, self.om, self.S, self.air.at
        Tv, ae = engines * throttle * self.T1, engines * self.ae
        md = Tv / (G0 * self.isp)

        def rates(h, u, w, m):
            r = R + h
            rho, p, a = at(h) if h < Air.TOP else (0.0, 0.0, 300.0)
            v = math.hypot(u, w)
            if Tv > 0:
                T = max(0.0, Tv - ae * p)
                if horizontal:
                    fx, fz = -math.copysign(T, u) / m if horizontal is True else horizontal * T / m, 0.0
                else:
                    fx, fz = (-T * u / (m * v), -T * w / (m * v)) if v > 1e-9 else (0.0, T / m)
            elif rho > 0.0 and v > 0.0:
                D = 0.5 * rho * v * S * cd_base_first(v / a) / m
                fx, fz = -D * u, -D * w
            else:
                fx = fz = 0.0
            g = mu / (r * r) - om * om * r
            return u * R / r, w, -u * w / r - 2 * om * w + fx, u * u / r - g + 2 * om * u + fz

        h2 = 0.5 * dt
        m = s["m"]
        k1 = rates(s["h"], s["u"], s["w"], m)
        k2 = rates(s["h"] + h2 * k1[1], s["u"] + h2 * k1[2], s["w"] + h2 * k1[3], m - md * h2)
        k3 = rates(s["h"] + h2 * k2[1], s["u"] + h2 * k2[2], s["w"] + h2 * k2[3], m - md * h2)
        k4 = rates(s["h"] + dt * k3[1], s["u"] + dt * k3[2], s["w"] + dt * k3[3], m - md * dt)
        k = [(a + 2 * b + 2 * c + d) * dt / 6 for a, b, c, d in zip(k1, k2, k3, k4)]
        s["x"] += k[0]; s["h"] += k[1]; s["u"] += k[2]; s["w"] += k[3]                        # noqa: E702
        s["m"] = m - md * dt
        s["t"] += dt

    def state(self, s):
        rho, _p, a = self.air.at(s["h"])
        v = math.hypot(s["u"], s["w"])
        return 0.5 * rho * v * v, heat_flux_W_m2(rho, v, self.nose), v, v / a

    # -------------------------------------------------------------------------------------------------- pieces
    def coast(self, s, until_h, rec=None, ceiling=True):
        """Fall (over the top first, if still climbing) to `until_h`. Returns the highest q met."""
        q = 0.0
        while s["w"] > 0 or s["h"] > until_h:
            high = s["h"] > TOP_M
            dt = 2.0 if high else 0.5
            if s["w"] < 0 and not high:
                dt = min(dt, max(0.02, (s["h"] - until_h) / max(-s["w"], 1.0)))
            self.step(s, dt)
            q = max(q, self.state(s)[0]) if not high else q
            if rec:
                rec(s, "fall")
            if s["t"] > 5000 or s["h"] <= 0:
                break
        return q

    def burn(self, s, seconds, engines, throttle=1.0, horizontal=False, rec=None, name="burn"):
        q, left = 0.0, seconds
        while left > 1e-9 and s["h"] > 0:
            dt = min(0.25, left)
            self.step(s, dt, engines, throttle, horizontal)
            left -= dt
            q = max(q, self.state(s)[0])
            if rec:
                rec(s, name)
        return q

    def land(self, s, engines, throttle, rec=None):
        """(propellant, ignition altitude) of the latest burn that stops at the ground, from a state below the entry
        burn. Moves `s` to the ground."""
        def stop(h_ign, keep=None):
            z = dict(s)
            self.coast(z, h_ign)
            m0 = z["m"]
            while z["h"] > 0:
                v = math.hypot(z["u"], z["w"])
                a = max(engines * throttle * self.T1 / z["m"] - G0, 0.5)
                dt = min(0.2, max(0.01, v / a / 10))
                before = z["w"]
                self.step(z, dt, engines, throttle)
                if keep:
                    keep(z, "landing burn")
                if z["w"] >= 0 or (math.hypot(z["u"], z["w"]) < 2.0 and before < 0):
                    break
            return z, m0 - z["m"]
        # from the ground up: the lowest ignition that stops in time. A burn from high up can fail where a later one works,
        # because the air does the braking in between
        lo, hi = 0.0, 400.0
        while True:
            z, _ = stop(hi)
            if z["h"] > 1.0:
                break
            if hi >= min(s["h"], 12e3):
                raise DescentError("the landing burn cannot stop the stage: its engines are too weak for it",
                                   "stages[0].recovery.landing_engines")
            lo, hi = hi, min(hi * 1.35, s["h"], 12e3)
        for _ in range(22):
            mid = 0.5 * (lo + hi)
            z, _ = stop(mid)
            if z["h"] > 1.0:
                hi = mid
            else:
                lo = mid
        z = dict(s)
        if rec:
            self.coast(dict(s), hi, rec)
        z, used = stop(hi, rec)
        s.update(z)
        return used, hi


def engines_for(n_available, thrust_each_N, throttle_min, mass_kg, wanted=None):
    """(engines, throttle, thrust-to-weight) of the landing burn: the fewest engines that can stop the stage, throttled
    towards LANDING_TW as far as they allow."""
    w = mass_kg * G0
    n = int(wanted) if wanted else next((k for k in range(1, n_available + 1) if k * thrust_each_N > 1.4 * w), n_available)
    full = n * thrust_each_N / w
    f = min(1.0, max(throttle_min, LANDING_TW / full))
    return n, f, f * full


def fly(sep: dict, landed_kg: float, *, mode: str, q_limit_Pa: float, n_engines: int, thrust_vac_each_N: float,
        isp_vac_s: float, exit_area_each_m2: float, throttle_min: float, diameter_m: float, mu: float, radius: float,
        omega: float = 0.0, atmosphere: str = "us76", entry_engines=None, landing_engines=None, start_mass_kg=None,
        record: bool = True, ratio_guess=None) -> dict:
    """The descent from `sep` ({h, v, gamma_rad, x, t} at separation) to the ground of a stage that weighs `landed_kg` when
    it stands there (dry, with what it does not burn). With `start_mass_kg` that is given instead, and what lands follows."""
    f = Fall(mu, radius, omega, atmosphere, math.pi * diameter_m ** 2 / 4, isp_vac_s, thrust_vac_each_N, exit_area_each_m2)
    n_entry = int(entry_engines) if entry_engines else max(1, min(n_engines, round(n_engines / 3)))
    n_land, thr, tw = engines_for(n_engines, thrust_vac_each_N, throttle_min, landed_kg or 0.6 * start_mass_kg, landing_engines)
    if landed_kg and n_land * thrust_vac_each_N < 1.1 * landed_kg * G0:
        raise DescentError("the engines cannot hold the stage up at landing", "stages[0].recovery.landing_engines")

    def start(m):
        return {"x": sep["x"], "h": sep["h"], "u": sep["v"] * math.cos(sep["gamma_rad"]),
                "w": sep["v"] * math.sin(sep["gamma_rad"]), "m": m, "t": sep.get("t", 0.0)}

    def entry(s, h_start, secs):
        """(state at 12 km or below, peak q after the burn) with this entry burn."""
        z = dict(s)
        q0 = f.coast(z, h_start)
        q1 = f.burn(z, secs, n_entry)
        q2 = f.coast(z, 2500.0) if z["h"] > 2500.0 and z["w"] < 0 else 0.0
        return z, max(q0, q1, q2)

    def best_entry(s):
        """The entry burn that costs least and keeps the fall under the limit: (seconds, altitude)."""
        z, q = entry(s, 1000.0 if s["h"] < 2500 else 2500.0, 0.0)
        if q <= q_limit_Pa:
            return 0.0, 0.0
        best = None
        full = s["m"] * 0.75 / (n_entry * f.T1 / (G0 * f.isp))            # three quarters of the mass burned: hopeless
        for h0 in ENTRY_ALTITUDES_M:
            if best and entry(s, h0, best[0])[1] > q_limit_Pa:
                continue                                                  # no better than what we have
            if best:
                lo, hi = 0.0, best[0]
            else:                                                     # upwards in steps: a burn long enough to stop the stage in
                for k in range(1, 13):                                # mid-air drops it from there, which can be worse again
                    if entry(s, h0, full * k / 12)[1] <= q_limit_Pa:
                        lo, hi = full * (k - 1) / 12, full * k / 12
                        break
                else:
                    continue
            for _ in range(9):
                mid = 0.5 * (lo + hi)
                lo, hi = (lo, mid) if entry(s, h0, mid)[1] <= q_limit_Pa else (mid, hi)
            best = (hi, h0)
        if best is None:
            raise DescentError(f"no entry burn keeps the stage under {q_limit_Pa / 1e3:.0f} kPa on its way down",
                               "stages[0].recovery.q_limit_Pa",
                               [{"label": f"Allow {1.5 * q_limit_Pa / 1e3:.0f} kPa", "path": "stages[0].recovery.q_limit_Pa",
                                 "value": 1.5 * q_limit_Pa}])
        return best

    def whole(m0, rec=None, plan=None, carried=None):
        """One descent from a start mass. `plan` repeats a solved one, recording it. `carried` [kg]: the propellant on
        board, when it is known; a landing that would burn more than is left is not one the stage can make, and the next
        engine count is tried, as where the first choice cannot stop it."""
        s = start(m0)
        bb = 0.0
        if mode == "rtls":
            for _ in range(int(TURN_S / 0.5)):
                f.step(s, 0.5)
                if rec:
                    rec(s, "turn")
            bb = plan["boostback_s"] if plan else _boostback(s)
            f.burn(s, bb, n_entry, horizontal=-1.0, rec=rec, name="boostback burn")
        m1 = s["m"]
        secs, h0 = (plan["entry_s"], plan["entry_h"]) if plan else best_entry(s)
        if secs > 0:
            f.coast(s, h0, rec)
            f.burn(s, secs, n_entry, rec=rec, name="entry burn")
        m2 = s["m"]
        top = min(s["h"], 12e3)
        f.coast(s, top, rec)
        tries = [plan["landing"]] if plan else [(n_land, thr), (n_land, 1.0)] + \
            ([] if landing_engines else [(n, 1.0) for n in range(n_land + 1, min(n_land + 3, n_engines + 1))])
        for i, (n, th) in enumerate(tries):                  # full thrust, then more engines, where the first choice cannot stop it
            z = dict(s)
            try:
                used, h_ign = f.land(z, n, th, rec)
            except DescentError:
                if i == len(tries) - 1:
                    raise
                continue
            if carried is not None and m0 - m2 + used > carried and i < len(tries) - 1:
                continue                                     # runs dry on this many engines: more engines burn less
            s = z
            break
        return dict(landing=(n, th), boostback_s=bb, entry_s=secs, entry_h=h0, landing_h=h_ign, boostback_kg=m0 - m1, entry_kg=m1 - m2,
                    landing_kg=used, total_kg=m0 - m1 + m1 - m2 + used, landed_kg=m2 - used, x_m=s["x"], t_s=s["t"],
                    end_h_m=s["h"], end_v_mps=math.hypot(s["u"], s["w"]))

    def _boostback(s):
        """Seconds of boostback that bring the stage down at the launch site: drag and the entry burn only shorten the
        range a little, so the vacuum arc is aimed first and corrected by flying the rest."""
        def lands_at(sec):
            z = dict(s)
            f.burn(z, sec, n_entry, horizontal=-1.0)
            f.coast(z, 1000.0)
            return z["x"]
        lo, hi = 0.0, s["m"] * 0.85 / (n_entry * f.T1 / (G0 * f.isp))
        if lands_at(hi) > 0:
            raise DescentError("the stage is too fast and too far to fly back to the launch site",
                               "stages[0].recovery.mode", [{"label": "Land on a ship instead", "path": "stages[0].recovery.mode",
                                                            "value": "ship"}])
        for _ in range(14):
            mid = 0.5 * (lo + hi)
            lo, hi = (mid, hi) if lands_at(mid) > 0 else (lo, mid)
        return hi

    if start_mass_kg:
        m0, out = start_mass_kg, whole(start_mass_kg)
    else:
        k = ratio_guess or (0.8 if mode == "ship" else 1.6)              # propellant over landed mass
        for _ in range(7):
            m0 = landed_kg * (1 + k)
            # With what it carries known, a landing it has not the propellant for is not taken: RETALT1 carrying 0.30 t a
            # tonne landed would land on one engine burning 0.354, and this step went back and forth between that and
            # two engines burning 0.29, never settling (2026-12-22)
            out = whole(m0, carried=m0 - landed_kg)
            new = out["total_kg"] / out["landed_kg"]                      # nearly independent of the mass itself
            if abs(new - k) < 2e-3 * (1 + k):
                break
            k = new
    n_land, thr = out["landing"]
    out.update(start_kg=m0, ratio=out["total_kg"] / out["landed_kg"], n_entry=n_entry, n_landing=n_land, throttle=thr, mode=mode,
               landing_tw=thr * n_land * thrust_vac_each_N / (out["landed_kg"] * G0), q_limit_Pa=q_limit_Pa)
    if record:
        t, peak = {k: [] for k in ("t_s", "h_m", "v_mps", "x_m", "q_Pa", "phase")}, {"q": 0.0, "heat": 0.0, "accel": 0.0}
        last = [-9.0, None]

        def rec(s, phase):
            q, heat, v, _ma = f.state(s)
            peak["q"], peak["heat"] = max(peak["q"], q), max(peak["heat"], heat)
            if s["t"] - last[0] >= 1.0 or phase != last[1]:
                last[:] = [s["t"], phase]
                for key, val in zip(t, (s["t"], s["h"], v, s["x"], q, phase)):
                    t[key].append(val)
        whole(m0, rec, out)
        for key, val in zip(t, (out["t_s"], max(out["end_h_m"], 0.0), out["end_v_mps"], out["x_m"], 0.0, t["phase"][-1])):
            t[key].append(val)                                   # the instant it stands
        out.update(history=t, max_q_Pa=peak["q"], max_heat_W_m2=peak["heat"])
    return out
