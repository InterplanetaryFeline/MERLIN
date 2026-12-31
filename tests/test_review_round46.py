"""Review round 46 (review/REVIEW_46.md): control rules of thumb told as such, boosters that land in the report and the
workbook, a fix's label naming the value it sets, an adapter many times its payload, and the split's unit."""
import os
import tempfile

from launch_vehicle import webgui

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(webgui.STATIC, "index.html")


def test_c1_control_checks_are_notes_that_say_they_are_rules_of_thumb():
    class C:
        checks = [dict(rule="Controllability ratio M_delta / M_A", source="Edberg & Costa Sec. 12.3.6 rule 1",
                       limit=">= 2.0", value="0.63", at="t = 54 s", passed=False)]
    (i,) = webgui.control_issues(C())
    assert i["level"] == "INFO" and "rule of thumb" in i["message"] and "not a verdict" in i["message"]
    assert "core's gimbal alone" in i["message"]
    page = open(PAGE, encoding="utf-8").read()
    assert "Edberg & Costa's control rules of thumb, as most real vehicles are in this model" in page


def test_r3_w5_boosters_that_land_are_in_the_report_and_the_workbook():
    from launch_vehicle import report
    wd = tempfile.mkdtemp()
    webgui.run_sizing(os.path.join(ROOT, "examples", "falcon_heavy_boosters_land.yaml"), webgui.DEFAULT_ASSUMPTIONS, {},
                      wd, "r46")
    st = webgui._STATE["r46"]
    q = st["res"].booster_recovery
    html = report.build_html(st["res"], st["figs"], "examples/falcon_heavy_boosters_land.yaml",
                             "config/engineering_assumptions.yaml", st["extras"])
    assert "Recovery of the strap-on boosters" in html and f"{q['descent_propellant_each_kg']:,.0f} kg" in html
    src = open(os.path.join(ROOT, "src", "launch_vehicle", "reporting.py"), encoding="utf-8").read()
    assert '"Descent propellant kept per booster [kg]"' in src and '"Descent propellant kept for landing [kg]"' in src
    assert "Loss terms (gravity/drag/steering) are user estimates" not in src


def test_n7_n8_a3_wording():
    src = open(os.path.join(ROOT, "src", "launch_vehicle", "validation.py"), encoding="utf-8").read()
    assert 'f"Widen the fairing to {wide:.2f} m"' in src and '"value": round(wide, 2)' in src
    assert "times the {res.payload_mass_kg:g} kg payload" in src
    page = open(PAGE, encoding="utf-8").read()
    assert 'it.path === "vehicle.dv_fractions" ? "%"' in page
