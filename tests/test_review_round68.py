"""Review round 68 (review/REVIEW_68.md): booster counts, the workbook's de-orbit, Sensitivity and Uncertainty content,
the order of orbit-type and thrust undos, the report's transfer-orbit summary, GEO_VIA_GTO and escape eccentricities."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from launch_vehicle.config_io import load_design, ConfigError   # noqa: E402
from launch_vehicle.convergence import size_vehicle               # noqa: E402

D, A, B = "config/default_design.yaml", "config/engineering_assumptions.yaml", "examples/example_boosters.yaml"


def _refusal(path, ov):
    try:
        load_design(path, A, ov)
    except ConfigError as e:
        return e
    return None


def test_fractional_booster_counts_are_refused_with_the_nearest_counts():
    e = _refusal(B, {"boosters.n_total": 2.5})
    assert e is not None and e.field == "boosters.n_total"
    assert [o["value"] for o in e.options] == [2, 3]
    e = _refusal(B, {"boosters.n_ground_lit": 1.5})
    assert e is not None and [o["value"] for o in e.options] == [1, 2]
    s = load_design(B, A, {"boosters.n_total": "4", "boosters.n_ground_lit": 0})
    assert (s.boosters.n_total, s.boosters.n_ground_lit) == (4, 0)


def test_an_escape_eccentricity_offers_a_bound_orbit_first():
    try:
        size_vehicle(load_design(D, A, {"mission.orbit.type": "CUSTOM", "mission.orbit.eccentricity": 1.2}), keep_history=False)
        raise AssertionError("an eccentricity of 1.2 sized")
    except AssertionError:
        raise
    except Exception as e:                                          # noqa: BLE001 - the OrbitError the sizing raises
        assert "escape" in str(e)
        first = e.options[0]
        assert first["set"] == {"mission.orbit.eccentricity": None, "mission.orbit.apogee_altitude_km": 400000.0}
        assert e.options[1]["label"].startswith("Make it circular")


def test_geo_via_gto_says_the_spacecraft_makes_its_own_burn():
    r = size_vehicle(load_design(D, A, {"mission.orbit.type": "GEO_VIA_GTO", "mission.orbit.apogee_altitude_km": 35786.0,
                                        "mission.payload_mass_kg": 3000.0}), keep_history=False)
    msg = [i.message for i in r.issues if i.code == "GEOVIAGTO"]
    assert len(msg) == 1 and "km/s" in msg[0] and "GEO_DIRECT" in msg[0]


def test_the_report_summary_gives_a_transfer_orbits_apogee():
    from launch_vehicle import report
    s = load_design(D, A, {"mission.orbit.type": "GTO", "mission.orbit.apogee_altitude_km": 35786.0})
    assert abs(report._apogee_km(s) - 35786.0) < 1.0
    assert abs(report._apogee_km(load_design(D, A)) - 400.0) < 1.0


def test_orbit_type_changes_and_thrust_undos_come_after_the_fixes_that_keep_them():
    from launch_vehicle import webgui
    opts = [{"label": "Change the orbit type to LEO", "path": "mission.orbit.type", "value": "LEO"},
            {"label": "Set the apogee to 35,786 km", "path": "mission.orbit.apogee_altitude_km", "value": 35786}]
    assert [o["label"] for o in webgui._mission_undo_last(opts)][0].startswith("Set the apogee")
    opts = [{"label": "Undo your change to stages[0].engine",
             "set": {"stages[0].engine.thrust_to_weight_ignition": 1.3, "stages[0].engine.thrust_vac_per_engine_N": None}},
            {"label": "Raise each stage-1 engine to 1,422 kN", "path": "stages[0].engine.thrust_vac_per_engine_N", "value": 1.422e6}]
    assert [o["label"] for o in webgui._mission_undo_last(opts)][0].startswith("Raise")
    # a case-only orbit fix stays where it is
    opts = [{"label": "Use GTO", "path": "mission.orbit.type", "value": "GTO"},
            {"label": "Use a low Earth orbit (LEO)", "path": "mission.orbit.type", "value": "LEO"}]
    assert webgui._mission_undo_last(opts)[0]["label"] == "Use GTO"


def test_the_workbook_carries_the_deorbit_propellant_and_the_monte_carlo_percentiles():
    import openpyxl
    from launch_vehicle.reporting import write_workbook
    r = size_vehicle(load_design(D, A, {"mission.deorbit_last_stage": True}), keep_history=False)
    kept = r.stages[-1].m_deorbit_prop_kg
    assert kept > 0
    mc = {"nominal_glom_kg": 1.0, "p05": 2.0, "p50": 3.0, "p95": 4.0, "sd_glom_kg": 0.5,
          "n_requested": 5, "n_converged": 5, "n_failed": 0}
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "wb.xlsx")
        write_workbook(r, p, uncertainty=mc)
        wb = openpyxl.load_workbook(p)
        ws = wb["Results_Dashboard"]
        rows = {ws.cell(row=i, column=1).value: ws.cell(row=i, column=2).value for i in range(1, ws.max_row + 1)}
        assert abs(rows[f"Stage {len(r.stages)} de-orbit propellant kept [kg]"] - kept) < 1e-6
        assert wb.sheetnames.index("Uncertainty") == wb.sheetnames.index("Engineering_References") - 1
        vals = {c.value: wb["Uncertainty"].cell(row=c.row, column=2).value for c in wb["Uncertainty"]["A"] if c.value}
        assert vals["Median of the samples [kg]"] == 3.0
        assert wb["Sensitivity"]["A4"].value.startswith("Not run for this workbook")
        write_workbook(r, p)
        assert "Uncertainty" not in openpyxl.load_workbook(p).sheetnames
