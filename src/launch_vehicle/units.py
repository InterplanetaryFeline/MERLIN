"""Physical constants and unit helpers (SI internally).

Earth model
-----------
Three models, chosen with the `earth_model` assumption:

    "wgs84_j2" (default)  WGS-84 constants, and the pull of the Earth's equatorial bulge (J2) in the simulated
                          ascent (ascent.py, M127). Supplementary, not from Edberg & Costa.
    "wgs84"               WGS-84 constants, round Earth with only its central pull.
    "book"                Edberg & Costa's: mu = g0 * R^2 with g0 = 9.80665 m/s^2 and R = 6378 km (Edberg & Costa
                          p. 156, Eq. 3:1 and the text following it, quoted as 398,924 km^3/s^2), round Earth.

The delta-v budget is Keplerian under all three: J2 enters only the simulated ascent, which is where the orbit the
vehicle actually reaches is worked out. Heights are above a sphere of the model's radius under all three, as published
orbits are usually quoted. Launch-site rotation speed is added as a vector (see orbit.py).
"""
from __future__ import annotations
import math
from dataclasses import dataclass

G0 = 9.80665                  # m/s^2, standard gravity (Edberg & Costa p. 225, text after Eq. 4:19)
PI = math.pi


@dataclass(frozen=True)
class EarthModel:
    name: str
    radius_m: float
    mu_m3s2: float
    omega_rad_s: float
    j2: float
    source: str
    j2_in_ascent: bool = False      # the simulated ascent feels the equatorial bulge (M127)


EARTH_BOOK = EarthModel(
    name="book",
    radius_m=6378.0e3,
    mu_m3s2=G0 * (6378.0e3) ** 2,
    omega_rad_s=7.2921159e-5,   # sidereal rotation rate, supplementary (reproduces Edberg & Costa's 0.4087 km/s at 28.5 deg)
    j2=1.08263e-3,              # supplementary (used only for SSO inclination)
    source="mu=g0*R^2, R=6378 km: Edberg & Costa p.156; omega, J2: supplementary standard values",
)
EARTH_WGS84 = EarthModel(
    name="wgs84",
    radius_m=6378.137e3,
    mu_m3s2=3.986004418e14,
    omega_rad_s=7.2921151467e-5,
    j2=1.08262668e-3,
    source="WGS-84 / EGM96 standard constants (supplementary, not from Edberg & Costa)",
)
EARTH_WGS84_J2 = EarthModel(
    name="wgs84_j2",
    radius_m=EARTH_WGS84.radius_m,
    mu_m3s2=EARTH_WGS84.mu_m3s2,
    omega_rad_s=EARTH_WGS84.omega_rad_s,
    j2=EARTH_WGS84.j2,
    source="WGS-84 / EGM96 standard constants, with J2 in the simulated ascent (supplementary, not from Edberg & Costa)",
    j2_in_ascent=True,
)
EARTH_MODELS = {"wgs84_j2": EARTH_WGS84_J2, "wgs84": EARTH_WGS84, "book": EARTH_BOOK}
DEFAULT_EARTH_MODEL = "wgs84_j2"

SIDEREAL_YEAR_S = 365.2421897 * 86400.0   # tropical year, for sun-synchronous node rate (supplementary)
