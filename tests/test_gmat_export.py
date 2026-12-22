"""The GMAT export (gmat_export.py, M126). GMAT itself was run by hand on the files; docs/GMAT.md has what it gave."""
import datetime
import math
import os
import re
from unittest import mock

import pytest
from helpers import *                                        # noqa: F401,F403
from launch_vehicle import gmat_export as gx, method_register
from launch_vehicle.config_io import load_design
from launch_vehicle.convergence import size_vehicle

ASSUMP = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
_CACHE = {}


def flown(case="falcon9", **ov):
    key = (case, tuple(sorted(ov.items())))
    if key not in _CACHE:
        r = size_vehicle(load_design(os.path.join(ROOT, "validation", case + ".yaml"), ASSUMP, {"vehicle.optimise_dv_split": False, **ov}),
                         keep_history=False)
        _CACHE[key] = r, gx.flight(r, root=ROOT)
    return _CACHE[key]


DOWN = {"mission.deorbit_last_stage": True}


def value(text, name):
    return re.search(rf"^{re.escape(name)} = (.*);$", text, re.M).group(1)


def test_sidereal_time_at_j2000():
    assert gx.sidereal_deg(datetime.datetime(2000, 1, 1, 12)) == pytest.approx(280.4606, abs=1e-3)
    a = gx.sidereal_deg(datetime.datetime(2027, 3, 1))
    assert (gx.sidereal_deg(datetime.datetime(2027, 3, 2)) - a) % 360 == pytest.approx(0.98565, abs=1e-4)


def test_the_orbit_is_the_one_the_flight_ended_on():
    """GMAT is handed the state itself: the two-body orbit through it with the true mu, which GMAT then flies in its own
    gravity. With the Earth's bulge (M127) that orbit is not the one flown (this one: 199.9 x 209.4 km, flown between 199
    and 201), so it is not compared with the Trajectory tab's, which judges with the local pull."""
    r, t = flown(**DOWN)
    o = gx.orbit_elements(r, t)
    fs = t.final_state
    rr, vh, vr, mu = fs["r_planet_m"] + fs["h_m"], fs["horizontal_mps"], fs["vertical_mps"], fs["mu"]
    eps, L = 0.5 * (vh * vh + vr * vr) - mu / rr, rr * vh
    a, e = -mu / (2 * eps), math.sqrt(1 + 2 * eps * L * L / mu ** 2)
    assert o["perigee_m"] == pytest.approx(a * (1 - e) - fs["r_planet_m"], abs=1e-3)
    assert o["apogee_m"] == pytest.approx(a * (1 + e) - fs["r_planet_m"], abs=1e-3)
    rad = o["sma_m"] * (1 - o["ecc"] ** 2) / (1 + o["ecc"] * math.cos(math.radians(o["ta_deg"])))
    assert rad == pytest.approx(t.final_state["r_planet_m"] + t.final_state["h_m"], abs=0.1)


def test_the_orbit_leaves_from_the_launch_site():
    """Turn the ground under the orbit: the point over the Earth at insertion is the flown distance from the pad, downrange."""
    r, t = flown("electron")
    _s, i = gx.script(r, t, "2027-03-01T12:00", 177.9, 1)
    u, inc = math.radians(i["aop_deg"] + i["ta_deg"]), math.radians(i["inc_deg"])
    lat = math.asin(math.sin(inc) * math.sin(u))
    ra = math.radians(i["raan_deg"]) + math.atan2(math.cos(inc) * math.sin(u), math.cos(u))
    lon = ra - math.radians(gx.sidereal_deg(gx.parse_launch("2027-03-01T12:00") + datetime.timedelta(seconds=i["t_s"])))
    la0, lo0 = math.radians(r.spec.mission["site_latitude_deg"]), math.radians(177.9)
    ang = math.acos(math.sin(lat) * math.sin(la0) + math.cos(lat) * math.cos(la0) * math.cos(lon - lo0))
    flown_ang = (t.final_state["x_m"] / t.final_state["r_planet_m"]) % (2 * math.pi)
    assert min(flown_ang, 2 * math.pi - flown_ang) == pytest.approx(ang, abs=0.06), "the rest is the Earth turning across the path"


def test_masses_add_up_to_what_reached_orbit():
    r, t = flown(**DOWN)
    c = gx.spacecraft(r, t)
    assert c["payload_kg"] + c["stage_dry_kg"] + c["tank_kg"] == pytest.approx(t.final_state["m_kg"])
    assert c["deorbit_kg"] == pytest.approx(r.stages[-1].m_deorbit_prop_kg) and c["tank_kg"] >= c["brake_kg"] >= c["deorbit_kg"]
    m = c["stage_dry_kg"] + c["tank_kg"]
    assert 9.80665 * c["isp_s"] * math.log(m / (m - c["brake_kg"])) == pytest.approx(r.deorbit["dv_mps"], rel=1e-9)


def test_the_script():
    r, t = flown(**DOWN)
    s, i = gx.script(r, t, "2027-03-01T12:00", -80.6, 3)
    s.encode("ascii")
    made = re.findall(r"^Create \w+ (\w+);", s, re.M)
    assert len(made) == len(set(made)) and {"Payload", "LastStage", "StageTank", "StageEngine", "Brake", "Forces", "Fly"} <= set(made)
    assert value(s, "Payload.DateFormat") == "UTCGregorian" and value(s, "Payload.Epoch") == f"'{i['insertion']}'"
    assert float(value(s, "LastStage.SMA")) == pytest.approx(i["sma_m"] / 1e3) and float(value(s, "Payload.DryMass")) == pytest.approx(r.payload_mass_kg)
    assert value(s, "StageEngine.ThrustDirection1") == "-1"
    body = s[s.index("BeginMissionSequence"):]
    assert body.index("BeginFiniteBurn") < body.index("EndFiniteBurn") < body.index("Payload in orbit")
    assert s.index("Create GroundTrackPlot") > s.index("Create ReportFile LastStageReport"), "GMAT's console skips every output after the map"


def test_without_a_burn_and_with_a_solid_last_stage():
    s, _ = gx.script(*flown("electron"), "2027-03-01T12:00")
    assert "BeginFiniteBurn" not in s and "has no longitude" in s
    s, i = gx.script(*flown("minotaur1"), "2027-03-01T12:00")
    assert i["tank_kg"] == 0 and "ChemicalTank" not in s and "Create Spacecraft LastStage;" in s


def test_refusals_say_why():
    r, t = flown(**DOWN)
    for kw, word in ((dict(launch="soon"), "date"), (dict(launch="1900-01-01T00:00"), "1961"), (dict(days=0), "days"), (dict(longitude_deg=900), "longitude")):
        with pytest.raises(gx.GmatExportError) as e:
            gx.script(r, t, **kw)
        assert word in str(e.value)
    with mock.patch.object(t, "converged", False), pytest.raises(gx.GmatExportError):
        gx.script(r, t)
    with mock.patch.dict(r.spec.mission, {"last_ascent_stage": 1}), pytest.raises(gx.GmatExportError) as e:
        gx.flight(r, t)
    assert "stops after stage 1" in str(e.value)


def test_the_page_offers_it():
    page = open(os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html"), encoding="utf-8").read()
    assert "Export to GMAT" in page and "/api/gmat_info?" in page and "/api/gmat?" in page
    assert "M126" in str(method_register.REGISTER)
