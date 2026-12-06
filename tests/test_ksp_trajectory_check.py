"""tools/ksp_trajectory_check.py: the sums its report rests on, checked on flights whose answers are known, and the
pad it sizes from. The KSP half needs the game and is not run here."""
import json
import math
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import ksp_trajectory_check as T  # noqa: E402

G0, MU, R = 9.80665, 3.986004418e14, 6371e3


def _vertical_burn(drag_N=0.0, n=401):
    """A vertical burn at constant thrust and mass flow, held at the surface's gravity. Its speed is known in
    closed form when there is no drag: v = ve ln(m0/m) - g t."""
    isp, m0, mdot, burn = 300.0, 100e3, 300.0, 200.0
    ve, g = isp * G0, MU / R ** 2
    t = [burn * i / (n - 1) for i in range(n)]
    m = [m0 - mdot * x for x in t]
    v = [ve * math.log(m0 / mm) - g * x - (drag_N / mdot) * math.log(m0 / mm) for x, mm in zip(t, m)]
    return dict(t=t, m=m, v=v, h=[0.0] * n, thrust=[mdot * ve] * (n - 1) + [0.0], drag=[drag_N] * n,
                gamma=[90.0] * n, alpha=[0.0] * n), ve * math.log(m0 / m[-2]), g * t[-2]


def test_delivered_delta_v_and_gravity_loss_are_the_rocket_equation_and_g_t():
    D, dv, grav = _vertical_burn()
    b = T.flight_budget(D, MU, R)
    assert abs(b["delivered"] - dv) < 0.5
    assert abs(b["gravity"] - grav) < 0.5
    assert b["steering"] == 0.0


def test_the_steering_loss_is_the_thrust_off_the_velocity():
    D, dv, _g = _vertical_burn()
    D["alpha"] = [10.0] * len(D["t"])
    b = T.flight_budget(D, MU, R)
    assert abs(b["steering"] - dv * (1 - math.cos(math.radians(10.0)))) < 0.5


def test_the_ground_track_starts_at_the_pad_and_a_due_east_orbit_tops_out_at_its_latitude():
    lat, lon = T.ground_track(28.6, -80.6, 90.0, [0.0, math.pi / 2, math.pi], [0.0, 0.0, 0.0])
    assert abs(lat[0] - 28.6) < 1e-9 and abs(lon[0] + 80.6) < 1e-9
    assert abs(lat[1]) < 1e-9 and abs(lat[2] + 28.6) < 1e-9


def test_apses_of_a_circular_and_an_escaping_state():
    r = R + 400e3
    v = math.sqrt(MU / r)
    rp, ra, a, e = T.apses(r, v, 0.0, MU)
    assert abs(rp - r) < 1e-3 and abs(ra - r) < 1e-3 and e < 1e-9
    assert T.apses(r, v * 1.5, 0.0, MU)[1] is None


def test_the_pad_sets_latitude_longitude_and_an_inclination_ksp_can_fly_due_east():
    d = tempfile.mkdtemp()
    old = T.SITE
    try:
        T.SITE = os.path.join(d, "site.json")
        with open(T.SITE, "w", encoding="utf-8") as fh:
            json.dump(dict(latitude_deg=28.6083893, longitude_deg=-80.5997501), fh)
        _s, ov = T.site_overrides()
    finally:
        T.SITE = old
    assert ov["mission.launch_site.site"] is None
    assert ov["mission.launch_site.latitude_deg"] == 28.608389
    assert ov["mission.launch_site.longitude_deg"] == -80.59975
    assert ov["mission.orbit.inclination_deg"] == 28.608389


def test_the_delta_v_table_puts_ksp_beside_merlin_worked_out_the_same_way():
    st = dict(index=1, dv_sized_mps=3304.0, dv_loaded_vac_mps=3433.0, dv_loaded_sl_mps=3089.0, m_ignition_kg=397e3,
              m_empty_kg=123.7e3, isp_vac_s=300.0, isp_sl_s=270.0)
    k = dict(number=1, dv=3090.0, dv_vac=3433.0, dv_sl=3089.0, start_mass=397e3, end_mass=123.7e3, isp_vac=300.0,
             isp_sl=270.0)
    tab, det, err = T.dv_section(dict(merlin=dict(stages=[st]),
                                      ksp_delta_v=dict(stages=[k], total_vac=3433.0, total_sl=3089.0)))
    assert err is None
    assert "| 1 | 3,304 | 3,433 | 3,433 | +0.0 % | 3,089 | 3,089 |" in tab
    assert "397.00 / 397.00" in det


def test_kepler_goes_once_round_in_a_period_between_the_apses():
    rp, ra = R + 555e3, R + 763e3
    a = (rp + ra) / 2
    vp = math.sqrt(MU * (2 / rp - 1 / a))
    period = 2 * math.pi * math.sqrt(a ** 3 / MU)
    ang, rad = T.kepler(rp, vp, 0.0, MU, [period / 2, period])
    assert abs(ang[0] - math.pi) < 1e-6 and abs(rad[0] - ra) < 1.0
    assert abs(ang[1] - 2 * math.pi) < 1e-6 and abs(rad[1] - rp) < 1.0


def test_holding_the_plane_starts_due_east_and_crosses_the_equator_at_the_inclination():
    assert abs(T.plane_heading(28.6, -80.6, 28.6, -80.6, 0.0) - 90.0) < 1e-6
    lat, lon = T.ground_track(28.6, -80.6, 90.0, [math.pi / 2], [0.0])       # a quarter round: the descending node
    assert abs(lat[0]) < 1e-9
    assert abs(T.plane_heading(28.6, -80.6, lat[0], lon[0], 0.0) - (90.0 + 28.6)) < 1e-6
