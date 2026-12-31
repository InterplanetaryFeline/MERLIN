"""Review round 41 (review/REVIEW_41.md), the whole program: a loss model that runs away, text where a number belongs, the
Open dialog before its list arrives, orbit refusals whose fixes were not checked, fixes on a vehicle short of orbit, the
trust box's wording and the library dialog's title."""
import os
import re
import tempfile

from launch_vehicle import staging, webgui
from launch_vehicle.config_io import ConfigError, load_design
from launch_vehicle.convergence import SizingError, _ran_away, size_vehicle

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
DEFAULT = os.path.join(ROOT, "config", "default_design.yaml")
PAGE = os.path.join(webgui.STATIC, "index.html")


def _page():
    with open(PAGE, encoding="utf-8") as fh:
        return fh.read()


def test_c1_a_runaway_mass_ratio_is_a_refusal_not_an_overflow():
    try:
        staging.mass_ratio_from_dv(7_833_973.0, 341.5)
        assert False, "7.8 million m/s from one stage must be refused"
    except staging.StagingError as ex:
        assert "mass ratio above" in str(ex) and "7,833,973 m/s" in str(ex)
    assert staging._mu(8.7e142) == "8.7e+142" and staging._mu(43.9) == "43.900"
    assert _ran_away([966, 1164, 1366, 1616, 1907]) and not _ran_away([966, 992, 1020, 1046, 1074]) and not _ran_away([966, 970, 968, 969, 970, 969])


def test_c1_the_simple_loss_form_on_cz12_says_it_runs_away_and_offers_the_formula():
    spec = load_design(os.path.join(ROOT, "validation", "cz12.yaml"), A,
                       {"mission.losses.model": "book_simple", "vehicle.optimise_dv_split": False})
    try:
        size_vehicle(spec, keep_history=False)
        assert False, "CZ-12 on the simple loss form ran away when this was written"
    except SizingError as ex:
        assert "run away" in str(ex) and "e+" not in str(ex), str(ex)[:300]
        labels = [o.get("label") for o in ex.options or []]
        assert "Use Edberg & Costa's loss formula" in labels, labels


def test_c2_text_where_a_number_belongs_is_refused_by_name():
    try:
        load_design(DEFAULT, A, {"stages[0].diameter_m": "abc"})
        assert False
    except ConfigError as ex:
        assert ex.field == "stages[0].diameter_m" and "'abc'" in str(ex) and "it is a number, in m" in str(ex)
        assert ex.options and ex.options[0]["path"] == "stages[0].diameter_m"
        body = webgui.error_body(ex)
        assert body["trace"] is None and body["field"] == "stages[0].diameter_m"
    assert load_design(DEFAULT, A, {"stages.0.diameter_m": "3.1"}).stages[0].diameter_m == 3.1
    try:
        load_design(DEFAULT, A, {"stages[0].diameter_m": "3,1"})
        assert False, "a decimal comma is refused with the number offered, not guessed"
    except ConfigError as ex:
        assert ex.options[0]["value"] == 3.1 and ex.options[0]["label"] == "Set it to 3.1"
    with open(DEFAULT, encoding="utf-8") as fh:
        text = re.sub(r"(diameter_m:\s*\n\s*v:\s*)([0-9.]+)", r"\1abc", fh.read(), count=1)
    d = tempfile.mkdtemp()
    p = os.path.join(d, "text_diameter.yaml")
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(text)
    for call in (lambda: load_design(p, A), lambda: webgui.design_inputs(p, A)):
        try:
            call()
            assert False
        except ConfigError as ex:
            assert "'abc' in text_diameter.yaml" in str(ex) and ex.field


def test_g1_the_open_dialog_waits_for_the_design_list():
    page = _page()
    pick = page[page.index("function renderPick"):page.index("function renderStudyHints")]
    assert "S.designsLoaded" in pick and "Loading the designs" in pick
    assert 'f ? "Nothing matches."' in pick
    init = page[page.index("async function init()"):page.index("async function init()") + 600]
    assert "S.designsLoaded = true" in init and 'if ($("#dlgOpen").open) renderPick()' in init


def test_f1_the_fixes_of_an_orbit_refusal_are_sized_and_flown():
    wd = tempfile.mkdtemp()
    try:
        webgui.run_sizing(os.path.join(ROOT, "validation", "falcon9.yaml"), webgui.DEFAULT_ASSUMPTIONS,
                          {"mission.orbit.inclination_deg": 10.0}, wd, "r41-f1")
        assert False, "an inclination below the site's latitude is refused"
    except Exception as ex:                                       # noqa: BLE001 - OrbitError
        assert type(ex).__name__ == "OrbitError"
        notes = [o.get("note") or "" for o in ex.options or []]
        assert notes and all("checked:" in n for n in notes), notes
        assert any("flown with it" in n for n in notes), notes


def test_f2_fixes_on_a_vehicle_short_of_orbit_say_so():
    issues = [{"code": "ORBITMISS", "level": "WARNING", "options": []},
              {"code": "VEHLEN", "level": "ERROR", "options": [
                  {"label": "Raise the limit to 141.3 m", "path": "constraints.max_vehicle_length_m", "value": 141.3}]},
              {"code": "ENGFIT", "level": "ERROR", "options": [
                  {"label": "Widen stage 1 to 10.00 m", "path": "stages[0].diameter_m", "value": 10.0,
                   "note": "wide enough for the nozzles"},
                  {"label": "Go to the field", "field": "stages[0].diameter_m"}]}]
    webgui._say_still_misses(issues)
    assert "moves the limit only" in issues[1]["options"][0]["note"]
    assert issues[2]["options"][0]["note"].startswith("wide enough for the nozzles; the vehicle as it is misses its orbit")
    assert "note" not in issues[2]["options"][1]
    fine = [{"code": "VEHLEN", "options": [{"label": "x", "path": "constraints.max_vehicle_length_m", "value": 1}]}]
    webgui._say_still_misses(fine)
    assert "note" not in fine[0]["options"][0]


def test_t2_and_l1_wording():
    page = _page()
    assert 't.same_losses === false ? ", with the same method. "' in page
    assert "<h3>My library: your own propellants, tank materials and countries</h3>" in page
