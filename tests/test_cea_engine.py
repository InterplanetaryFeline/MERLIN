"""The Isp estimate from NASA CEA (cea_engine.py, M116): the physics against published figures, what it refuses, that it
stays optional, and the warning for an Isp above the ideal.

The package is optional, so the tests that need it are skipped where it is not installed."""
import json
import os
import sys

import pytest
from helpers import *                                        # noqa: F401,F403
from launch_vehicle import cea_engine as ce, method_register, webgui
from launch_vehicle.config_io import load_design
from launch_vehicle.validation import validate_spec

DEFAULT = os.path.join(ROOT, "config", "default_design.yaml")
ASSUMP = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
KEROLOX = ("LOX", "RP-1", 2.5, 7.0e6, 20.0)


def _needs_cea():
    if not ce.available():
        pytest.skip("the optional package `cea` is not installed")


def _warnings(overrides):
    return [i for i in validate_spec(load_design(DEFAULT, ASSUMP, overrides)) if i.code == "CEAISP"]


def test_published_theoretical_values_are_reproduced():
    """Krishnan's 98 % peroxide / RP-1 at 8 MPa and area ratio 190 (the propellant library's own source): 347.4 s in
    equilibrium, 333.2 s frozen. And c* of Edberg & Costa Table 4.10 (p.240, 1,000 psia). Its LOX/hydrazine row, 1,992 m/s, is left
    out because CEA gives 1,892 (docs/CEA.md); its ethanol row is for 75 % ethanol, which the library is not."""
    _needs_cea()
    k = ("HTP-98", "RP-1", 7.38, 8.0e6, 190.0)
    assert ce.ideal(*k)["isp_vac_s"] == pytest.approx(347.4, rel=0.005)
    assert ce.ideal(*k, frozen=True)["isp_vac_s"] == pytest.approx(333.2, rel=0.005)
    for ox, fu, of, cstar in (("LOX", "LH2", 4.02, 2432), ("LOX", "RP-1", 2.56, 1804), ("LOX", "UDMH", 1.65, 1864),
                              ("N2O4", "N2H4", 1.34, 1782), ("N2O4", "A-50", 2.00, 1745)):
        assert ce.ideal(ox, fu, of, 6.895e6, 10.0)["cstar_mps"] == pytest.approx(cstar, rel=0.01), (ox, fu)


def test_the_efficiency_shipped_is_the_one_measured_on_the_engine_database():
    _needs_cea()
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import validate_cea
    s = validate_cea.summary(validate_cea.measure()[0])
    eta = ce.efficiency_of(load_design(DEFAULT, ASSUMP).mer)
    assert eta == pytest.approx(s["eta_median"], abs=0.005)
    assert s["n"] == 24 and s["err_median_abs"] < 4.5 and s["err_max_abs"] < 15.5, "what the dialog tells the user"
    assert s["eta_max"] < 1.0, "no real engine beats the ideal, so the CEAISP warning fires on none of them"


def test_every_propellant_it_lists_solves_and_every_library_propellant_is_listed():
    _needs_cea()
    spec = load_design(DEFAULT, ASSUMP)
    assert set(spec.propellants) <= set(ce.SPECIES) , "a new library propellant needs a CEA species, or to be left out on purpose"
    for name in ce.SPECIES:
        ox, fu = (name, "RP-1") if name in ("LOX", "N2O4", "HTP-90", "HTP-98") else ("LOX", name)
        sw = ce.of_sweep(ox, fu, 7.0e6, 20.0)
        assert len(sw["of"]) >= 30 and 150 < sw["best_isp_vac_s"] < 480, name


def test_the_estimate_is_the_ideal_times_the_efficiency_less_back_pressure_at_sea_level():
    _needs_cea()
    a, r = ce.ideal(*KEROLOX), ce.estimate(*KEROLOX, 0.9)
    assert r["isp_vac_s"] == pytest.approx(0.9 * a["isp_vac_s"])
    back = 101325.0 * 20.0 * a["cstar_mps"] / (7.0e6 * 9.80665)
    assert r["isp_sl_s"] == pytest.approx(r["isp_vac_s"] - back)
    assert ce.estimate("LOX", "RP-1", 2.5, 7.0e6, 300.0)["isp_sl_s"] is None, "no thrust at sea level is no Isp, not a negative one"


def test_the_best_mixture_ratio_is_a_maximum():
    _needs_cea()
    sw = ce.of_sweep("LOX", "LCH4", 1.0e7, 30.0)
    f = lambda of: 0.94 * ce.ideal("LOX", "LCH4", of, 1.0e7, 30.0)["isp_vac_s"]                  # noqa: E731
    assert f(sw["best_of"]) >= max(f(sw["best_of"] - 0.1), f(sw["best_of"] + 0.1))
    wide = ce.of_sweep("LOX", "LCH4", 1.0e7, 30.0, around=8.0)
    assert max(wide["of"]) > 8.0, "the plot takes in the stage's own ratio"


def test_what_it_cannot_answer_it_refuses_naming_the_input():
    _needs_cea()
    for args, field in ((("LOX", "Unobtainium", 2.5, 7e6, 20), "fuel"), (("RFNA", "RP-1", 2.5, 7e6, 20), "oxidizer"),
                        (("LOX", "RP-1", 0, 7e6, 20), "of_ratio"), (("LOX", "RP-1", 2.5, None, 20), "chamber_pressure_Pa"),
                        (("LOX", "RP-1", 2.5, 7e6, 0.5), "expansion_ratio"), (("LOX", "RP-1", 2.5, 7e6, 20, 1.2), "efficiency"),
                        (("LOX", "RP-1", float("nan"), 7e6, 20), "of_ratio")):
        with pytest.raises(ce.CeaError) as ex:
            ce.estimate(*args)
        assert ex.value.field == field, args
    with pytest.raises(ce.CeaError) as ex:
        ce.estimate("LOX", "RP-1", 2.5, 6.0e7, 20)
    assert "between 1 and 500 bar, not 600" in str(ex.value), "pressures are in bar, as the inputs show them"


def test_an_isp_above_the_ideal_is_warned_about_with_a_fix_that_clears_it():
    _needs_cea()
    assert not _warnings(None)
    w = _warnings({"stages[0].engine.isp_vac_s": 380.0})
    assert len(w) == 1 and w[0].level == "WARNING" and w[0].field == "stages[0].engine.isp_vac_s"
    fix = w[0].options[0]["set"]
    assert set(fix) == {"stages[0].engine.isp_vac_s", "stages[0].engine.isp_sl_s"}
    assert not _warnings(fix)


def test_without_the_package_designs_still_validate_and_the_estimate_says_what_to_install():
    real = ce._load
    ce._load = lambda: (None, "ModuleNotFoundError: No module named 'cea'")
    try:
        assert not ce.available() and "pip install cea" in ce.status()["reason"]
        assert not _warnings({"stages[0].engine.isp_vac_s": 380.0})
    finally:
        ce._load = real


def test_the_gui_route_answers_and_refuses():
    _needs_cea()
    import urllib.error
    from test_webgui import _post
    body = dict(zip(("oxidizer", "fuel", "of_ratio", "chamber_pressure_Pa", "expansion_ratio"), KEROLOX))
    r = _post("/api/cea", body)
    assert r["efficiency"] == 0.94, "left out, it is the assumptions file's"
    assert r["isp_vac_s"] == pytest.approx(0.94 * r["ideal"]["isp_vac_s"]) and len(r["sweep"]["of"]) == len(r["sweep"]["isp_vac_s"])
    with pytest.raises(urllib.error.HTTPError) as ex:
        _post("/api/cea", dict(body, fuel="Unobtainium"))
    assert ex.value.code == 400 and json.loads(ex.value.read())["field"] == "fuel"


def test_the_page_offers_the_estimate_as_a_row_of_its_own_and_beside_the_vacuum_isp():
    with open(os.path.join(webgui.STATIC, "index.html"), encoding="utf-8") as fh:
        page = fh.read()
    assert 'id="dlgCea"' in page and "/api/cea" in page and "openCea(Number(cm[1]))" in page
    assert "if (est && k === pick) t.append(est);" in page, "the row stands under Pick a real engine"
    assert 'text: "Set: " + set.map(' in page and page.count("S.ceaDone = {}") == 2, "it says what it set, until a reset or a load"


def test_the_method_is_registered_and_the_app_bundles_it():
    assert "M116" in str(method_register.REGISTER)
    with open(os.path.join(ROOT, "tools", "build_app.py"), encoding="utf-8") as fh:
        src = fh.read()
    assert '"--collect-all", "cea"' in src and '"webview", "cea"]' in src


def test_the_frozen_expansion_is_a_choice_with_its_own_measured_efficiency():
    """Asked for 2026-12-21: a frozen-at-the-throat option in the estimate. Frozen is CEA's lower bound and shifting its
    upper, so each has its own efficiency, measured on the same engines the same way (tools/validate_cea.py)."""
    _needs_cea()
    from launch_vehicle import engine_cycle as ec
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import validate_cea
    mer = load_design(DEFAULT, ASSUMP).mer
    s = validate_cea.summary(validate_cea.measure(frozen=True)[0])
    c = validate_cea.summary_cycle(validate_cea.measure_cycle(frozen=True))
    assert ce.efficiency_of(mer, frozen=True) == pytest.approx(s["eta_median"], abs=0.005)
    assert ec.chamber_efficiency_of(mer, frozen=True) == pytest.approx(c["eta_median"], abs=0.005)
    assert s["n"] == 24 and s["err_median_abs"] < 6.5 and s["err_max_abs"] < 16.0, "what the dialog tells the user"
    sh, fz = ec.estimate(*KEROLOX, mer=mer), ec.estimate(*KEROLOX, mer=mer, chemistry="frozen")
    assert sh["chemistry"] == "shifting" and fz["chemistry"] == "frozen"
    assert fz["ideal"]["isp_vac_s"] == pytest.approx(ce.ideal(*KEROLOX, frozen=True)["isp_vac_s"])
    assert fz["ideal"]["isp_vac_s"] < sh["ideal"]["isp_vac_s"], "frozen is the lower bound"
    assert fz["efficiency"] == ce.efficiency_of(mer, frozen=True)
    assert fz["isp_vac_s"] == pytest.approx(fz["efficiency"] * fz["ideal"]["isp_vac_s"])
    assert fz["ideal_shifting_isp_vac_s"] == pytest.approx(sh["ideal"]["isp_vac_s"])
    gg = ec.estimate(*KEROLOX, mer=mer, chemistry="frozen", cycle="gas_generator", densities=(1141.0, 810.0))
    assert gg["efficiency"] == ec.chamber_efficiency_of(mer, frozen=True)
    with pytest.raises(ce.CeaError) as ex:
        ec.estimate(*KEROLOX, mer=mer, chemistry="melted")
    assert ex.value.field == "chemistry"


def test_the_dialog_offers_the_expansion_choice():
    with open(os.path.join(webgui.STATIC, "index.html"), encoding="utf-8") as fh:
        page = fh.read()
    assert 'id: "cea_chemistry"' in page and '"Frozen at the throat"' in page
    assert '(v.chemistry === "frozen" ? "_frozen" : "")' in page, "a blank efficiency is the frozen one when frozen is chosen"
    with open(ASSUMP, encoding="utf-8") as fh:
        text = fh.read()
    assert "cea_isp_efficiency_frozen:" in text and "cea_chamber_efficiency_frozen:" in text
