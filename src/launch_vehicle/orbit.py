"""Orbital-mechanics helpers: speeds, periods, energy, launch azimuth, rotation benefit.

References
----------
Eq. 3:1 circular speed, Eq. 3:2 r = R + h, Eq. 3:3/3:4 vis-viva: Edberg & Costa pp. 156-157 (verified).
Launch-site rotation velocity and SEZ-vector treatment of 'needed' speed: Edberg & Costa Example 3.9, p. 185
(verified numerically: 0.4087 km/s at 28.5 deg latitude).
Azimuth from inclination (sin(beta) = cos(i)/cos(lat)) is the standard spherical-trig result (Edberg & Costa
treat the same geometry around pp. 188-190); implemented independently here (supplementary).
SSO node-rate relation uses the J2 secular drift (supplementary).
"""
from __future__ import annotations
import math
from dataclasses import dataclass
from .units import EarthModel, SIDEREAL_YEAR_S


class OrbitError(ValueError):
    """Invalid or unsupported orbit definition. `field` is the input to change and `options` the one-click fixes,
    as the GUI spells them, so the message never leaves the user to find the field it means."""

    def __init__(self, message, field: str | None = None, options: list | None = None):
        super().__init__(message)
        self.field = field
        self.options = options


@dataclass(frozen=True)
class OrbitElements:
    perigee_alt_m: float
    apogee_alt_m: float
    a_m: float
    e: float
    r_p_m: float
    r_a_m: float
    v_perigee_ms: float
    v_apogee_ms: float
    period_s: float
    specific_energy_J_kg: float
    inclination_deg: float


def circular_speed(r: float, mu: float) -> float:
    """Eq. 3:1: v = sqrt(mu/r)."""
    if r <= 0:
        raise OrbitError("orbital radius must be positive", field="mission.orbit.perigee_altitude_km")
    return math.sqrt(mu / r)


def vis_viva(r: float, a: float, mu: float) -> float:
    """Eq. 3:4: v = sqrt(mu (2/r - 1/a))."""
    val = mu * (2.0 / r - 1.0 / a)
    if val <= 0:
        raise OrbitError("vis-viva gives non-positive v^2 (bound orbit requires r <= 2a)", field="mission.orbit.apogee_altitude_km")
    return math.sqrt(val)


def period(a: float, mu: float) -> float:
    return 2.0 * math.pi * math.sqrt(a ** 3 / mu)


def specific_energy(a: float, mu: float) -> float:
    return -mu / (2.0 * a)


def orbit_from_altitudes(earth: EarthModel, perigee_alt_m: float, apogee_alt_m: float | None = None,
                         eccentricity: float | None = None, inclination_deg: float = 0.0) -> OrbitElements:
    R = earth.radius_m
    if perigee_alt_m <= 0:
        # refused with nothing to click (review/REVIEW_33.md F4): 200 km is an ASSUMED low perigee (several shipped
        # examples use it), kept below a lower apogee where one is given
        p_fix = 200.0 if apogee_alt_m is None or apogee_alt_m >= 200e3 else max(apogee_alt_m / 1e3, 1.0)
        raise OrbitError("perigee altitude must be > 0", field="mission.orbit.perigee_altitude_km",
                         options=[{"label": f"Set the perigee to {p_fix:,.0f} km",
                                   "path": "mission.orbit.perigee_altitude_km", "value": p_fix,
                                   "note": "a low perigee above the atmosphere (assumed)"}])
    rp = R + perigee_alt_m
    if apogee_alt_m is None and eccentricity is None:
        apogee_alt_m = perigee_alt_m
    if apogee_alt_m is not None and eccentricity is not None:
        ra_chk = rp * (1 + eccentricity) / (1 - eccentricity)
        if abs(ra_chk - (R + apogee_alt_m)) > 1.0:
            raise OrbitError("apogee altitude and eccentricity are inconsistent (specify only one)",
                             field="mission.orbit.eccentricity",
                             options=[{"label": "Clear the eccentricity", "path": "mission.orbit.eccentricity", "value": None,
                                       "note": "the apogee altitude then sets the orbit on its own"}])
    if apogee_alt_m is None:
        if not (0 <= eccentricity < 1):
            circ = {"label": "Make it circular (eccentricity 0)", "path": "mission.orbit.eccentricity", "value": 0.0}
            opts = [circ]
            if eccentricity >= 1:
                # an escape request's only fix was a 400 km circle, far from what was asked (review round 68, L7).
                # MERLIN has no escape or C3 mission; a 400,000 km apogee (about the Moon's distance, ASSUMED) is the
                # nearest bound orbit it sizes
                opts = [{"label": "Use a 400,000 km apogee instead (escape is not modelled)",
                         "set": {"mission.orbit.eccentricity": None, "mission.orbit.apogee_altitude_km": 400000.0},
                         "note": "an apogee near the Moon's distance (assumed); MERLIN sizes bound orbits only"}, circ]
            raise OrbitError("eccentricity must satisfy 0 <= e < 1" + (
                ": an eccentricity of 1 or more is an escape orbit, which MERLIN does not size" if eccentricity >= 1 else ""),
                field="mission.orbit.eccentricity", options=opts)
        ra = rp * (1 + eccentricity) / (1 - eccentricity)
        apogee_alt_m = ra - R
    ra = R + apogee_alt_m
    if ra < rp:
        raise OrbitError(f"the apogee ({apogee_alt_m / 1e3:,.0f} km) is below the perigee ({perigee_alt_m / 1e3:,.0f} km)",
                         field="mission.orbit.apogee_altitude_km",
                         options=[{"label": f"Make it circular at {perigee_alt_m / 1e3:,.0f} km",
                                   "path": "mission.orbit.apogee_altitude_km", "value": None,
                                   "note": "no apogee: the orbit is circular at the perigee altitude"}])
    a = 0.5 * (ra + rp)
    e = (ra - rp) / (ra + rp)
    mu = earth.mu_m3s2
    return OrbitElements(perigee_alt_m, apogee_alt_m, a, e, rp, ra,
                         vis_viva(rp, a, mu), vis_viva(ra, a, mu), period(a, mu),
                         specific_energy(a, mu), inclination_deg)


def sso_inclination_deg(earth: EarthModel, a_m: float, e: float) -> float:
    """Inclination of a sun-synchronous orbit from the J2 secular nodal rate (supplementary).

    dOmega/dt = -1.5 J2 n (R/p)^2 cos i  =  2*pi / (tropical year)
    """
    n = math.sqrt(earth.mu_m3s2 / a_m ** 3)
    p = a_m * (1 - e * e)
    rate = 2.0 * math.pi / SIDEREAL_YEAR_S
    cos_i = -rate / (1.5 * earth.j2 * n * (earth.radius_m / p) ** 2)
    if abs(cos_i) > 1:
        raise OrbitError("no sun-synchronous inclination exists for this altitude", field="mission.orbit.perigee_altitude_km")
    return math.degrees(math.acos(cos_i))


def launch_azimuth_deg(inclination_deg: float, latitude_deg: float) -> float:
    """Inertial launch azimuth (deg from North, clockwise) for a direct ascent: sin(beta)=cos(i)/cos(lat).

    Returns the ascending-pass azimuth in [-90, 90]; negative = west of north (retrograde).
    Raises if inclination < |latitude| (would need a dog-leg: not modelled).
    """
    c = math.cos(math.radians(inclination_deg)) / math.cos(math.radians(latitude_deg))
    if abs(c) > 1.0 + 1e-12:
        lat = abs(latitude_deg)
        lo, hi = math.ceil(lat * 10) / 10, math.floor((180.0 - lat) * 10) / 10
        retro = inclination_deg > 90.0
        raise OrbitError(
            f"inclination {inclination_deg:.2f} deg cannot be reached directly from a site at "
            f"{lat:.2f} deg {'S' if latitude_deg < 0 else 'N'}: a direct ascent reaches {lo:.1f} to {hi:.1f} deg "
            "(dog-leg / plane change not modelled)",
            field="mission.orbit.inclination_deg",
            options=[{"label": f"Set the inclination to {hi if retro else lo:.1f} deg",
                      "path": "mission.orbit.inclination_deg", "value": hi if retro else lo,
                      "note": ("the most retrograde" if retro else "the lowest") + " a direct ascent from this site reaches"},
                     # an SSO works its inclination out from the orbit and does not read that input, so the fix above
                     # was refused again word for word (review/REVIEW_21.md B2): the site can move instead
                     {"label": f"Launch from {abs(math.floor(min(inclination_deg, 180.0 - inclination_deg) * 10) / 10):.1f} deg "
                               f"{'S' if latitude_deg < 0 else 'N'}",
                      "path": "mission.launch_site.latitude_deg",
                      "value": math.copysign(math.floor(min(inclination_deg, 180.0 - inclination_deg) * 10) / 10,
                                             latitude_deg),
                      "note": "the highest latitude from which a direct ascent reaches this inclination"}])
    return math.degrees(math.asin(max(-1.0, min(1.0, c))))


def site_rotation_speed(earth: EarthModel, latitude_deg: float) -> float:
    """Eastward launch-site speed from Earth rotation: omega R cos(lat) (Edberg & Costa Example 3.9: 0.4087 km/s at 28.5 deg)."""
    return earth.omega_rad_s * earth.radius_m * math.cos(math.radians(latitude_deg))


def needed_speed(earth: EarthModel, v_inj: float, azimuth_deg: float, latitude_deg: float,
                 flight_path_angle_deg: float = 0.0, include_rotation: bool = True) -> tuple[float, float]:
    """Magnitude of velocity the vehicle must add relative to the launch site (Edberg & Costa Example 3.9 method).

    Returns (v_needed, v_site_used): |v_injection - v_launch_site| with the site moving due East.
    """
    b = math.radians(azimuth_deg)
    g = math.radians(flight_path_angle_deg)
    vN = v_inj * math.cos(g) * math.cos(b)
    vE = v_inj * math.cos(g) * math.sin(b)
    vZ = v_inj * math.sin(g)
    vs = site_rotation_speed(earth, latitude_deg) if include_rotation else 0.0
    return math.sqrt(vN ** 2 + (vE - vs) ** 2 + vZ ** 2), vs
