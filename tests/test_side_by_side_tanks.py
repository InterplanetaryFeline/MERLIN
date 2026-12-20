"""Tanks side by side in a ring (tank_sizing.size_tank_ring, M124): the ring's geometry, the masses and inertia that follow,
the outputs that draw or export the tanks, and the folded legs and fins drawn on a stage that lands."""
import math
import os
import re
import tempfile

import pytest
from helpers import *                                        # noqa: F401,F403
from launch_vehicle import cad_export, geometry as geo, ksp_export, mass_properties as mp, method_register, recovery, tank_sizing as ts, webgui
from launch_vehicle.config_io import load_design
from launch_vehicle.convergence import size_vehicle
from launch_vehicle.validation import InputError

ASSUMP = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
VEGA = os.path.join(ROOT, "validation", "vega.yaml")
T = "stages[3].tank."


def sized(path=VEGA, **ov):
    return size_vehicle(load_design(path, ASSUMP, {"vehicle.optimise_dv_split": False, **{k.replace("__", "."): v for k, v in ov.items()}}),
                        keep_history=False)


def test_ring_of_touching_tanks():
    for n in (4, 6, 8):
        r = ts.ring_tank_radius(1.0, n)
        c = [((1 - r) * math.cos(2 * math.pi * k / n), (1 - r) * math.sin(2 * math.pi * k / n)) for k in range(n)]
        assert math.dist(c[0], c[1]) == pytest.approx(2 * r) and max(math.hypot(*p) for p in c) + r == pytest.approx(1.0)
    assert ts.ring_tank_radius(1.0, 4) == pytest.approx(math.sqrt(2) - 1)


def _ring(V, each=2, limit=None, AR=1.0):
    t = [dict(role=r, propellant="x", V_int=V, V_liquid=0.95 * V, m_liquid=1000.0 * V) for r in ("fuel", "oxidizer")]
    return ts.size_tank_ring(2.0, t, AR, {"fuel": 0.003, "oxidizer": 0.003}, each, limit)


def test_each_tank_holds_its_share_and_small_ones_become_spheres():
    small, big = _ring(0.2)[0], _ring(3.0)[0]
    assert small.h_cyl == 0.0 and small.L_ext == pytest.approx(small.D_ext) and small.D_ext < 2 * ts.ring_tank_radius(1.0, 4)
    assert big.h_cyl > 0 and big.D_ext == pytest.approx(2 * ts.ring_tank_radius(1.0, 4))
    for g, V in ((small, 0.2), (big, 3.0)):
        assert g.count == 2 and g.count * g.V_int == pytest.approx(V)
        assert g.volume_check() == pytest.approx(0.0, abs=1e-9)
        assert g.volume_numeric() == pytest.approx(g.V_int, rel=1e-5)
    assert _ring(3.0, limit=0.6)[0].D_ext == pytest.approx(0.6)
    assert _ring(3.0, each=3)[0].D_ext < big.D_ext


def test_vega_s_avum_is_as_tall_as_the_real_one():
    r = sized()
    s = r.stages[3]
    own = s.envelope.protrusion_m + sum(x.length for x in s.layout if x.kind != "fwd_adapter")
    assert own == pytest.approx(1.74, rel=0.10), "1.74 m published"
    stacked = sized(**{T + "arrangement": "separate", T + "diameter_m": 0.7})
    assert r.geometry.total_length < stacked.geometry.total_length - 0.8
    assert {"Skin over the tanks"} <= set(s.components) and "Intertank" not in s.components
    assert s.components["Skin over the tanks"] == pytest.approx(13.3 * math.pi * 1.9 * s.layout[1].length, rel=1e-3)


def test_masses_add_up_and_the_tanks_stand_off_the_axis():
    r = sized()
    assert mp.liftoff_total(r) == pytest.approx(r.glom_kg, rel=1e-9)
    s = r.stages[3]
    assert sum(t.m_liquid_loaded for t in s.tanks) == pytest.approx(s.m_prop_loaded_kg)
    liquid = [i for i in r.ledger if i.stage == 4 and i.kind == "prop_loaded"]
    assert len(liquid) == 2
    for i, t in zip(sorted(liquid, key=lambda i: "oxid" in i.name), sorted(s.tanks, key=lambda t: t.role != "fuel")):
        assert i.ext_roll == pytest.approx(t.m_liquid_loaded * t.ring_r ** 2) and i.ext_pitch == pytest.approx(i.ext_roll / 2)
        a, b = r.geometry.stage_base_z[4], r.geometry.stage_top_z[4]
        assert a < i.z_m < b


def test_refusals_offer_a_way_out():
    with pytest.raises(InputError) as e:
        sized(**{T + "diameter_m": 1.2})
    i = next(i for i in e.value.issues if i.code == "TANKARR")
    assert "0.79 m" in i.message and i.options[0]["path"] == T + "diameter_m" and i.options[0]["value"] is None
    with pytest.raises(InputError) as e:
        sized(**{T + "tanks_per_propellant": 1})
    assert next(i for i in e.value.issues if i.code == "TANKARR").options[0]["value"] == 2
    assert sized(**{T + "tanks_per_propellant": 3}).converged


def test_every_output_has_the_tanks():
    r = sized()
    bay = next(s for s in r.geometry.segments if s.kind == "tank_bay")
    seen = geo.bay_view(bay)
    assert len(seen) == 3, "cut through the first tank: one at each side and one behind"
    assert sorted(round(x, 3) for x, _ in seen)[1] == 0.0
    dxf = open(cad_export.write_dxf(r, os.path.join(tempfile.mkdtemp(), "v.dxf")), encoding="ascii").read()
    assert "Tank bay 4" in dxf
    parts, _res = ksp_export.build_parts(r, "t")
    p = next(p for p in parts if p.key == "s4_tank_bay")
    assert len(p.resources) == 2
    pv = webgui.preview_geometry(VEGA, {"vehicle.optimise_dv_split": False}, ASSUMP)
    assert [t["count"] for s in pv["segments"] if s["tanks"] for t in s["tanks"]] == [2, 2, 2]


def test_the_page_offers_them():
    items = {i["path"]: i for i in webgui.design_inputs("validation/electron.yaml", ASSUMP, describe=True)["items"]}
    a = items["stages[1].tank.arrangement"]
    assert "side_by_side" in {c["value"] for c in a["choices"]}
    assert items["stages[1].tank.tanks_per_propellant"]["shown_when"]["values"] == ["side_by_side"]
    assert "side_by_side" not in items["stages[1].tank.order_bottom_to_top"]["shown_when"]["values"]
    assert "M124" in str(method_register.REGISTER)


def test_legs_and_fins_are_drawn_only_on_a_stage_that_lands():
    f9 = os.path.join(ROOT, "validation", "falcon9.yaml")
    assert recovery.drawn(sized(f9)) is None
    r = sized(f9, **{"stages[0].recovery.mode": "ship", "stages[0].recovery.propellant_method": "fraction"})
    d, g = recovery.drawn(r), r.geometry
    assert d["stage"] == 1 and d["fins"]["n"] == 4
    assert g.stage_base_z[1] == d["legs"]["z0"] < d["legs"]["z1"] < d["fins"]["z0"] < d["fins"]["z1"] <= g.stage_top_z[1]
    assert recovery.drawn(sized(f9, **{"stages[0].recovery.mode": "ship", "stages[0].recovery.propellant_method": "fraction",
                                       "stages[0].recovery.grid_fins": 0}))["fins"] is None
    page = open(os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html"), encoding="utf-8").read()
    assert re.search(r"if \(pv\.recovery\)", page)
