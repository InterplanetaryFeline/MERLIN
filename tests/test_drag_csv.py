"""A drag table loaded from a CSV file (asked 2026-12-24): Mach in one column, Cd or Cx in another."""
import json
import os
import threading
import urllib.error
import urllib.request

import pytest

from launch_vehicle import drag_csv
from launch_vehicle.config_io import load_design
from launch_vehicle.convergence import size_vehicle

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSUMP = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
DEFAULT = os.path.join(ROOT, "config", "default_design.yaml")
INDEX = os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html")


def test_a_headed_comma_file():
    t = drag_csv.parse("Mach,Cd\n0,0.30\n0.8,0.35\n1.2,0.55\n3,0.30\n")
    assert t["mach"] == [0.0, 0.8, 1.2, 3.0] and t["cd"] == [0.30, 0.35, 0.55, 0.30] and t["notes"] == []


def test_a_cx_column_found_by_name_among_others():
    t = drag_csv.parse("alpha,Cx,Mach [-]\n0,0.3,0.2\n0,0.5,1.1\n0,0.25,4\n")
    assert t["mach"] == [0.2, 1.1, 4.0] and t["cd"] == [0.3, 0.5, 0.25]
    assert any("other columns ignored" in n for n in t["notes"])


def test_semicolons_with_decimal_commas_and_no_header():
    t = drag_csv.parse("\ufeff# from the tunnel\n0,5;0,32\n\n1,0;0,61\n2,0;0,40\n")
    assert t["mach"] == [0.5, 1.0, 2.0] and t["cd"] == [0.32, 0.61, 0.40]
    assert any("starts at Mach 0.5" in n for n in t["notes"]) and any("ends at Mach 2" in n for n in t["notes"])


def test_tabs_and_unsorted_rows_are_sorted_and_said():
    t = drag_csv.parse("M\tCD\n2\t0.4\n0\t0.3\n1\t0.6\n")
    assert t["mach"] == [0.0, 1.0, 2.0] and t["cd"] == [0.3, 0.6, 0.4]
    assert any("sorted" in n for n in t["notes"])


@pytest.mark.parametrize("text, said", [
    ("", "empty"),
    ("# only a comment\n", "no rows"),
    ("speed,drag force\n1,2\n2,3\n", "no row names a Mach column"),
    ("Mach,Cd\n0,0.3\n", "at least 2"),
    ("Mach,Cd\n0,0.3\n1,x\n", "not both numbers"),
    ("Mach,Cd\n0,0.3\n1,-0.2\n", "not negative"),
    ("Mach,Cd\n0,0.3\n1,0.4\n1,0.5\n", "both at Mach 1"),
    ("Mach,Cd\n0,0.3\n1\n", "column"),
    ("Mach,Cd\n0,0.3\n1,1e10\n", "above 10"),
    ("0,5,0,3\n1,5,0,6\n2,5,0,4\n", "decimal commas"),
    ("Mach,Cd\n0,5,0,3\n1,5,0,6\n", "decimal commas"),
])
def test_a_file_it_cannot_read_is_refused_with_the_reason(text, said):
    with pytest.raises(drag_csv.DragCsvError) as ex:
        drag_csv.parse(text)
    assert said in str(ex.value)


def test_the_table_read_sizes_as_the_table_drag_model():
    t = drag_csv.parse("Mach,Cd\n0,0.30\n0.8,0.35\n1.2,0.55\n3,0.30\n6,0.20\n")
    sp = load_design(DEFAULT, ASSUMP, {"mission.aerodynamics.drag_model": "table",
                                       "mission.aerodynamics.mach_table": t["mach"],
                                       "mission.aerodynamics.cd_table": t["cd"], "vehicle.optimise_dv_split": False})
    res = size_vehicle(sp, keep_history=False)
    assert res.converged


def test_the_endpoint_reads_and_refuses():
    from http.server import ThreadingHTTPServer
    from launch_vehicle import webgui
    srv = ThreadingHTTPServer(("127.0.0.1", 0), webgui.Handler)      # the drag endpoint writes nothing
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/api/drag_csv"

        def post(text):
            req = urllib.request.Request(url, data=json.dumps({"text": text}).encode(),
                                         headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())
        ok = post("Mach,Cx\n0,0.3\n2,0.4\n")
        assert ok[0] == 200 and ok[1]["mach"] == [0.0, 2.0]
        bad = post("Mach,Cd\n0,0.3\n")
        assert bad[0] == 400 and "could not be read" in bad[1]["error"]
    finally:
        srv.shutdown()


def test_the_page_offers_the_csv_button_and_folds_the_geometry_details():
    """The loader is a choice in the drag-model dropdown, with a row that loads the file (asked 2026-12-25), not a
    link beside the dropdown."""
    page = open(INDEX, encoding="utf-8").read()
    assert "Load a CSV file" in page and "/api/drag_csv" in page and "load a CSV table" not in page
    assert 'setVal(A + "drag_model", "csv");' in page and 'csv_file: ["csv"]' in page
    assert "surface_roughness_m|nose_shape|nose_bluntness" in page
    assert 'it.path === "mission.aerodynamics.drag_model" && !isLocked(it.path) ? dragCsvButton()' not in page


def test_the_csv_drag_model_is_a_choice_and_flies_the_table_it_read():
    from launch_vehicle import aerodynamics as aero, gui_meta, webgui
    assert "csv" in {v for v, _ in gui_meta.STATIC_CHOICES["mission.aerodynamics.drag_model"]}
    m = aero.model_from_config({"drag_model": "csv", "csv_file": "wind_tunnel.csv",
                                "mach_table": [0.0, 1.0, 5.0], "cd_table": [0.2, 0.6, 0.25]})
    t = aero.model_from_config({"drag_model": "table", "mach_table": [0.0, 1.0, 5.0], "cd_table": [0.2, 0.6, 0.25]})
    assert m.kind == "table" and "wind_tunnel.csv" in m.source
    assert [m.cd(x, 0.0) for x in (0.5, 1.0, 3.0)] == [t.cd(x, 0.0) for x in (0.5, 1.0, 3.0)]
    rows = webgui.design_inputs(DEFAULT, ASSUMP)
    rows = rows["items"] if isinstance(rows, dict) else rows
    assert any(r["path"] == "mission.aerodynamics.csv_file" for r in rows)


def test_the_csv_drag_model_with_no_table_is_refused_at_the_load_row():
    """With no table at all it is refused at the load row; a table in a design file is flown, file or not (asked
    2026-12-25). No shipped design carries a placeholder table any more, so choosing the CSV model is refused until a
    file is loaded (asked 2026-12-25 again: the fields must not already hold something)."""
    from launch_vehicle.validation import InputError, validate_spec
    with pytest.raises(InputError) as ei:
        validate_spec(load_design(DEFAULT, ASSUMP, {"mission.aerodynamics.drag_model": "csv"}))
    assert ei.value.field == "mission.aerodynamics.csv_file"
    with pytest.raises(InputError) as ei:
        validate_spec(load_design(DEFAULT, ASSUMP, {"mission.aerodynamics.drag_model": "table"}))
    assert ei.value.field == "mission.aerodynamics.mach_table" and "it is empty" in str(ei.value)
    sp = load_design(DEFAULT, ASSUMP, {"mission.aerodynamics.drag_model": "csv", "mission.aerodynamics.mach_table": None,
                                       "mission.aerodynamics.cd_table": None})
    with pytest.raises(InputError) as ei:
        validate_spec(sp)
    assert "there is no table yet" in str(ei.value)
    assert ei.value.field == "mission.aerodynamics.csv_file"
    sp = load_design(DEFAULT, ASSUMP, {"mission.aerodynamics.drag_model": "csv", "mission.aerodynamics.csv_file": "a.csv",
                                       "mission.aerodynamics.mach_table": [0.0, 2.0],
                                       "mission.aerodynamics.cd_table": [0.3, 0.4]})
    validate_spec(sp)


# ---- after the first review of the reader (review/REVIEW_9.md A2, B3-B5)
@pytest.mark.parametrize("head", ["M_inf,Cd", "M\u221e,Cd", "Mach No.,Cd", "Mach,cw", "Mach,CA", "Mach,Drag coeff.",
                                  '"Mach, free stream","Cd, total"'])
def test_more_header_spellings_are_read(head):
    t = drag_csv.parse(head + "\n0,0.3\n2,0.4\n")
    assert t["mach"] == [0.0, 2.0] and t["cd"] == [0.3, 0.4]


def test_a_power_on_and_off_pair_fills_both_tables():
    t = drag_csv.parse("Mach,Cd power on,Cd power off\n0,0.30,0.35\n2,0.40,0.48\n")
    assert t["cd"] == [0.30, 0.40] and t["cd_off"] == [0.35, 0.48]


def test_excel_lines_are_skipped_and_said():
    t = drag_csv.parse("sep=;\nDrag table, Falcon-like\nMach;Cd\n-;-\n0,0;0,30\n2,0;0,40\n")
    assert t["mach"] == [0.0, 2.0] and t["cd"] == [0.30, 0.40] and t["cd_off"] is None
    assert any("above the header" in n for n in t["notes"]) and any("units" in n for n in t["notes"])


# ---- review/REVIEW_10.md B2, B3
def test_an_exact_mach_column_wins_and_a_speed_is_not_mach():
    t = drag_csv.parse("time,m/s,Mach,Cd\n0,0,0,0.3\n10,400,1.2,0.6\n")
    assert t["mach"] == [0.0, 1.2] and t["cd"] == [0.3, 0.6]


def test_a_total_cd_is_preferred_to_its_parts():
    t = drag_csv.parse("Mach,Cd_friction,Cd_wave,Cd_total\n0,0.1,0,0.3\n2,0.1,0.2,0.5\n")
    assert t["cd"] == [0.3, 0.5]


def test_a_lone_power_off_column_is_said_and_a_blank_power_off_cell_drops_that_table():
    t = drag_csv.parse("Mach,Cd off\n0,0.3\n2,0.4\n")
    assert t["cd"] == [0.3, 0.4] and any("named power-off" in n for n in t["notes"])
    t = drag_csv.parse("Mach,Cd,Cd off\n0,0.3,\n2,0.4,\n")
    assert t["cd"] == [0.3, 0.4] and t["cd_off"] is None and any("no power-off" in n for n in t["notes"])


def test_headerless_decimal_commas_are_refused_with_that_reason():
    with pytest.raises(drag_csv.DragCsvError) as ex:
        drag_csv.parse("0,5,0,35\n1,0,0,6\n2,0,0,4\n")
    assert "decimal commas" in str(ex.value)


# ---- 2026-12-25: no placeholder table, and the table window
def test_no_shipped_design_carries_a_drag_table_the_user_did_not_give():
    import glob
    import yaml
    for path in glob.glob(os.path.join(ROOT, "config", "default_design.yaml")) + \
            glob.glob(os.path.join(ROOT, "examples", "*.yaml")) + glob.glob(os.path.join(ROOT, "validation", "*.yaml")):
        with open(path, encoding="utf-8") as fh:
            aero = ((yaml.safe_load(fh) or {}).get("mission") or {}).get("aerodynamics") or {}
        model = (aero.get("drag_model") or {}).get("v") if isinstance(aero.get("drag_model"), dict) else aero.get("drag_model")
        if model in ("table", "csv"):
            continue                                   # a design that flies its own table keeps it
        for key in ("mach_table", "cd_table"):
            leaf = aero.get(key)
            assert not (isinstance(leaf, dict) and leaf.get("v")), (path, key)


def test_the_page_has_the_table_window_and_the_csv_clears_a_typed_table():
    page = open(os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html"), encoding="utf-8").read()
    assert '<dialog id="dlgDrag"' in page and "function openDragTable(readOnly)" in page
    assert '"Type the table…"' in page and '"Edit the table…"' in page and '"View the table…"' in page
    assert '"Edit it as my own table"' in page and 'lineChart(s, "Mach number", "Cd", 0, true, {W: 980, H: 560, font: 1.6})' in page
    assert 'html[data-theme="dark"] #dlgDrag svg' in page      # no white chart in dark mode (asked 2026-12-25)
    assert 'value === "csv" && !valueOf("mission.aerodynamics.csv_file")' in page
