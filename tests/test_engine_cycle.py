"""The power cycle, flow separation and chamber size behind the engine estimate (engine_cycle.py, M117-M119): the worked
figures of their sources, the engines they were measured on, what they refuse, and that the dialog reaches them."""
import json
import math
import os
import sys

import pytest
from helpers import *                                        # noqa: F401,F403
from launch_vehicle import cea_engine as ce, engine_cycle as ec, method_register, webgui
from launch_vehicle.config_io import load_design

DEFAULT = os.path.join(ROOT, "config", "default_design.yaml")
ASSUMP = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
MERLIN = ("LOX", "RP-1", 2.34, 9.7e6, 16.0)
RHO = (1140.0, 820.0)


def _needs_cea():
    if not ce.available():
        pytest.skip("the optional package `cea` is not installed")


def test_the_turbine_of_the_published_worked_example():
    """de Iaco Veris pp.292-294: LOX/RP-1 gas at 1,033 K, 4.413 to 0.1862 MPa, gives 8.325e5 J/kg ideally."""
    g = ec.turbine_gas("LOX", "RP-1", 1033.0)
    assert (g["cp"], g["k"], g["of"], g["basis"]) == (2734, 1.124, 0.408, "table")
    assert ec.turbine_work(1033.0, g["cp"], g["k"], 4.413 / 0.1862, 1.0) == pytest.approx(8.325e5, rel=0.002)


def test_the_whole_engines_mixture_ratio_and_flow_shares():
    """Sutton & Biblarz Ch. 10 problem 5 prints an engine O/F of 3.07 for a chamber at 3.25 and a gas generator at 0.39;
    Fig. 6-9a gives the RS-68's chamber as 6.74 where the engine is 6.0, and 415 s where the engine is 409."""
    power = (580 + 50) * 745.7 / (0.58 * 180 * 2326.0)                      # kg/s of turbine gas
    chamber = 40200 * 0.45359237 / 210.2
    assert ec.chamber_of(3.07, power / (power + chamber), 0.39) == pytest.approx(3.25, abs=0.01)
    g = ec.gas_generator("LOX", "LH2", 6.0, 97.2e5, 1140.0, 71.0)
    real = 1 - (732400 / 415) / (751000 / 409)
    assert 0.5 * real < g["turbine_share"] < real, "known to be low for this engine: docs/CEA.md says so"
    assert 6.3 < g["chamber_of"] < 6.74


def test_equilibrium_fits_hydrogen_turbine_gas_and_not_kerosene():
    """Why the turbine gas comes from a table: CEA agrees with it for LOX/LH2 and is far too hot for LOX/RP-1."""
    _needs_cea()
    for of, T in ((0.903, 922.0), (1.273, 1255.0)):
        assert ce.ideal("LOX", "LH2", of, 7e6, 2.0)["Tc_K"] == pytest.approx(T, rel=0.05)
    assert ce.ideal("LOX", "RP-1", 0.303, 7e6, 2.0)["Tc_K"] > 1.3 * 866.5
    assert ec.turbine_gas("LOX", "LCH4", None)["basis"] == "equilibrium", "no table: the dialog warns"


def test_merlin_comes_out_at_its_published_isp_with_its_cycle_stated():
    _needs_cea()
    r = ec.estimate(*MERLIN, cycle="gas_generator", densities=RHO)
    assert r["isp_vac_s"] == pytest.approx(311, abs=2) and r["isp_sl_s"] == pytest.approx(282, abs=2)
    g, eta = r["gas_generator"], r["efficiency"]
    assert r["isp_vac_s"] == pytest.approx((1 - g["turbine_share"]) * eta * r["ideal"]["isp_vac_s"] + g["turbine_share"] * g["exhaust_isp_vac_s"])
    ox = (1 - g["turbine_share"]) * g["chamber_of"] / (1 + g["chamber_of"]) + g["turbine_share"] * g["turbine_of"] / (1 + g["turbine_of"])
    assert ox / (1 - ox) == pytest.approx(2.34), "the tanks still supply the stage's own mixture ratio"
    ps = r["pressure_sweep"]
    k = ps["isp_vac_s"].index(max(ps["isp_vac_s"]))
    assert 0 < k < len(ps["isp_vac_s"]) - 1, "more pressure stops paying once the turbine takes too much"
    assert all(a < b for a, b in zip(ps["isp_vac_s"], ps["without_turbine_s"]))


def test_without_a_cycle_the_estimate_is_the_plain_one():
    _needs_cea()
    a, b = ec.estimate(*MERLIN), ce.estimate(*MERLIN)
    for k in ("isp_vac_s", "isp_sl_s", "cstar_mps"):
        assert a[k] == pytest.approx(b[k])
    assert a["gas_generator"] is None and a["efficiency"] == 0.94
    assert ec.estimate(*MERLIN, cycle="staged_combustion")["efficiency"] == 0.95


def test_the_measurements_the_dialog_and_the_assumptions_quote():
    _needs_cea()
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import validate_cea
    rows = validate_cea.measure_cycle()
    s = validate_cea.summary_cycle(rows)
    mer = load_design(DEFAULT, ASSUMP).mer
    assert ec.chamber_efficiency_of(mer) == pytest.approx(s["eta_median"], abs=0.005)
    assert abs(s["eta_gg"] - s["eta_closed"]) < 0.01, "one efficiency serves both once the turbine is taken out"
    assert s["err_median_abs"] < 4.5 and s["err_max_abs"] < 16
    assert s["n_d"] == 13 and s["d_max_abs"] < 0.085
    assert not [r["name"] for r in rows if r["sea_level"] and r["sep"]["state"] == "separates"], "engines that do fire there"
    assert ec.FLOWN_MARGIN < s["margin_fired"] < ec.FLOWN_MARGIN + 0.05


def test_flow_separation():
    _needs_cea()
    assert ec.separation_ratio(4.5) == pytest.approx(0.28, abs=0.005), "Schmucker's own SSME figure, TM-77396 appendix"
    assert ec.separation_ratio(9.0) == ec.separation_ratio(5.0), "his data end at Mach 5"
    sep = lambda eps: ec.separation("LOX", "RP-1", 2.5, 7.0e6, eps)                         # noqa: E731
    assert sep(16.0)["state"] == "full" and sep(16.0)["full_from_altitude_m"] == 0
    big = sep(120.0)
    assert big["state"] == "separates" and 8e3 < big["full_from_altitude_m"] < 20e3
    assert sep(big["full_flow_expansion_ratio"])["state"] == "full"
    assert sep(big["full_flow_expansion_ratio"] + 0.3)["state"] == "may_separate"
    r = ec.estimate("LOX", "RP-1", 2.5, 7.0e6, 120.0)
    assert r["isp_sl_s"] is None and 200 < r["separation"]["separated_isp_sl_s"] < 290, "shown, not offered as an input"


def test_chamber_and_nozzle_size():
    d = ec.dimensions(100.0, 1800.0, 7.0e6, 25.0, 2.0, 1.15)
    At = 100.0 * 1800.0 / 7.0e6
    Rt = d["throat_diameter_m"] / 2
    assert math.pi * Rt ** 2 == pytest.approx(At)
    assert d["nozzle_length_m"] / Rt == pytest.approx(11.94, rel=0.002), "80 % bell, area ratio 25: Sutton & Biblarz Table 3-3"
    Rc, Lv = d["chamber_diameter_m"] / 2, d["chamber_length_m"] - d["cylinder_length_m"]
    vol = math.pi * Rc ** 2 * d["cylinder_length_m"] + math.pi * Lv * (Rc ** 2 + Rc * Rt + Rt ** 2) / 3
    assert vol == pytest.approx(1.15 * At)
    wall = d["contour"]
    assert wall[-1][0] == pytest.approx(d["nozzle_length_m"]) and wall[-1][1] == pytest.approx(d["exit_diameter_m"] / 2)
    assert all(b[0] > a[0] for a, b in zip(wall, wall[1:])) and all(b[1] >= a[1] for a, b in zip(wall[2:], wall[3:]))
    with pytest.raises(ce.CeaError) as ex:
        ec.dimensions(100.0, 1800.0, 7.0e6, 25.0, 10.0, 0.3)
    assert ex.value.field == "lstar_m" and "at least" in str(ex.value)


def test_what_it_refuses_names_the_input():
    _needs_cea()
    for body, field in (({"turbine_temperature_K": 300}, "turbine_temperature_K"), ({"turbine_temperature_K": 1300}, "turbine_temperature_K"),
                        ({"pump_efficiency": 2}, "pump_efficiency"), ({"thrust_vac_N": -5}, "thrust_vac_N"),
                        ({"thrust_vac_N": 1e6, "bell_fraction": "x"}, "bell_fraction")):
        with pytest.raises(ce.CeaError) as ex:
            ec.estimate(*MERLIN, cycle="gas_generator", densities=RHO, body=body)
        assert ex.value.field == field, body
    with pytest.raises(ce.CeaError) as ex:
        ec.estimate("LOX", "LH2", 5.0, 5.0e7, 100.0, cycle="gas_generator", densities=(1140.0, 71.0),
                    body={"turbine_efficiency": 0.2, "pump_efficiency": 0.2, "pump_pressure_ratio": 4})
    assert ex.value.field == "chamber_pressure_Pa"


def test_the_gui_route_takes_the_cycle_and_the_page_shows_it():
    _needs_cea()
    from test_webgui import _post
    body = dict(zip(("oxidizer", "fuel", "of_ratio", "chamber_pressure_Pa", "expansion_ratio"), MERLIN),
                cycle="gas_generator", thrust_vac_N=981e3)
    r = _post("/api/cea", body)
    assert r["efficiency"] == 0.95 and r["dimensions"]["exit_diameter_m"] > 0.8 and r["pump_power_W"] > 1e6
    with open(os.path.join(webgui.STATIC, "index.html"), encoding="utf-8") as fh:
        page = fh.read()
    for needle in ('id: "cea_cycle"', "ceaDrawing(d)", "ps.without_turbine_s", 'id: "ceaFull"', 'id: "ceaSize"', "On 13 real engines"):
        assert needle in page, needle


def test_every_liquid_stage_offers_its_power_cycle():
    items = {i["path"]: i for i in webgui.design_inputs(DEFAULT, ASSUMP, describe=True)["items"]}
    for k in (0, 1):
        it = items[f"stages[{k}].engine.cycle"]
        assert it["value"] is None and "solid" not in json.dumps(it["choices"]) and "gas_generator" in json.dumps(it["choices"])


def test_the_methods_are_registered():
    for m in ("M117", "M118", "M119"):
        assert m in str(method_register.REGISTER)


def test_the_turbine_gas_can_come_from_the_table_or_from_cea():
    """Asked for 2026-12-22: a choice between de Iaco Veris' table and CEA for the turbine gas. With CEA the kerosene
    gas does twice the work, so the turbine takes about half the flow and the Isp comes out higher (docs/CEA.md)."""
    _needs_cea()
    t = ec.estimate(*MERLIN, cycle="gas_generator", densities=RHO)
    c = ec.estimate(*MERLIN, cycle="gas_generator", densities=RHO, body={"turbine_gas_source": "cea"})
    assert t["gas_generator"]["turbine_gas_basis"] == "table" and c["gas_generator"]["turbine_gas_basis"] == "cea"
    assert t["used"]["turbine_gas_source"] == "table" and c["used"]["turbine_gas_source"] == "cea"
    assert c["gas_generator"]["turbine_share"] < 0.6 * t["gas_generator"]["turbine_share"]
    assert c["isp_vac_s"] > t["isp_vac_s"] + 3
    assert t["gas_generator"]["turbine_table"] and c["gas_generator"]["turbine_table"], "the dialog offers the table back"
    lh2 = [ec.turbine_gas("LOX", "LH2", 1033.0, s) for s in ("table", "cea")]
    assert lh2[1]["basis"] == "cea" and lh2[1]["cp"] == pytest.approx(lh2[0]["cp"], rel=0.03), "for hydrogen they agree"
    m = ec.estimate("LOX", "LCH4", 3.4, 1.0e7, 30.0, cycle="gas_generator", densities=(1140.0, 422.0))
    assert m["gas_generator"]["turbine_gas_basis"] == "equilibrium" and not m["gas_generator"]["turbine_table"]
    with pytest.raises(ce.CeaError) as ex:
        ec.estimate(*MERLIN, cycle="gas_generator", densities=RHO, body={"turbine_gas_source": "guess"})
    assert ex.value.field == "turbine_gas_source"


def test_the_dialog_offers_the_turbine_gas_choice():
    with open(os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html"), encoding="utf-8") as fh:
        page = fh.read()
    assert '["turbine_gas_source", "Turbine gas from", "", ["gas_generator"]]' in page
    assert '"Published table (de Iaco Veris)"' in page and 'text: "NASA CEA"' in page
    assert 'gg.turbine_gas_basis === "cea"' in page and "Use the published table" in page
