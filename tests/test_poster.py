"""The vehicle poster (launch_vehicle/poster, the GUI's Vehicle Poster tab).

The poster is an engineering document, so these check that what it prints is the model's: the geometry, the
propulsion, the capability curves and the trajectory come from the sized result and its analyses, missing data
does not break it, the exported PDF is a real one-page A4 vector file with nothing off the page or out of its
block, and the poster's own text never reaches the design.
"""
from __future__ import annotations

import copy
import functools
import os

import matplotlib
import pytest

from launch_vehicle import __version__, poster, webgui
from launch_vehicle.config_io import load_design
from launch_vehicle.convergence import size_vehicle
from launch_vehicle.optimization import apply_optimum
from launch_vehicle.paths import ROOT
from launch_vehicle.poster import data as pdata, export, illustration, layout, text as ptext

ASSUMP = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
DEFAULT = os.path.join(ROOT, "config", "default_design.yaml")
ELECTRON = os.path.join(ROOT, "validation", "electron.yaml")
ARIANE = os.path.join(ROOT, "validation", "ariane64.yaml")


@functools.lru_cache(maxsize=None)
def _sized(path, payload=None):
    ov = {"mission.payload_mass_kg": payload} if payload else None
    return size_vehicle(apply_optimum(load_design(path, ASSUMP, ov))[0], keep_history=False)


@functools.lru_cache(maxsize=None)
def _flown(path):
    """A run with the two analyses the poster plots, through the GUI's own code path (main._studies)."""
    from launch_vehicle.main import _studies
    res = _sized(path)
    out = os.path.join(ROOT, "outputs", "poster_test", os.path.basename(path).split(".")[0])
    ex = _studies(path, ASSUMP, res.spec, res, out, {}, {"trajectory", "performance"}, 50, False)
    return res, ex


def _build(res, extras=None, path=None, options=None, overrides=None):
    return poster.build(res, extras or {}, path, overrides, options, version=__version__)


# ------------------------------------------------------------------ 1. the selected design
def test_the_poster_describes_the_design_it_was_given():
    a, b = _sized(DEFAULT), _sized(ELECTRON)
    da, db = pdata.collect(a, {}, DEFAULT), pdata.collect(b, {}, ELECTRON)
    assert da.name == a.spec.name and db.name == b.spec.name and da.name != db.name
    assert da.masses["glom_kg"] == a.glom_kg and db.masses["glom_kg"] == b.glom_kg
    assert da.config_id != db.config_id


def test_the_gui_route_draws_the_run_its_token_names():
    tok_a, tok_b = "poster-a", "poster-b"
    wd = os.path.join(ROOT, "outputs", "poster_test", "gui")
    webgui.run_sizing(DEFAULT, webgui.DEFAULT_ASSUMPTIONS, {}, wd, tok_a)
    webgui.run_sizing(ELECTRON, webgui.DEFAULT_ASSUMPTIONS, {}, wd, tok_b)
    ia, ib = webgui.poster_info(webgui._STATE[tok_a]), webgui.poster_info(webgui._STATE[tok_b])
    assert ia["title"] == webgui._STATE[tok_a]["res"].spec.name
    assert ib["title"] == webgui._STATE[tok_b]["res"].spec.name
    assert ia["title"] != ib["title"]
    svg = webgui.poster_bytes(webgui._STATE[tok_a], {}, "svg")
    assert svg.lstrip().startswith(b"<?xml") and b"<svg" in svg[:2000]


# ------------------------------------------------------------------ 2. geometry
def test_the_dimensions_printed_are_the_models():
    res = _sized(ARIANE)
    d = pdata.collect(res, {}, ARIANE)
    g = res.geometry
    assert d.geometry["height_m"] == g.total_length
    assert d.geometry["max_diameter_m"] == g.max_diameter
    assert d.geometry["span_m"] == g.max_span_m                    # strap-ons: the span is printed
    for row, st in zip(d.geometry["stages"], res.spec.stages):
        assert row["diameter_m"] == st.diameter_m
    assert [r["length_m"] for r in d.geometry["stages"]] == [s.length_m for s in res.stages]
    assert pdata.collect(_sized(DEFAULT), {}, DEFAULT).geometry["span_m"] is None


def test_the_elevation_is_to_scale_and_is_the_drawings_outline():
    """One metre is the same number of millimetres across and along the vehicle, the whole vehicle is inside the
    view, and the hardware is the outline schematic_2d draws for the Drawings tab."""
    from matplotlib.figure import Figure
    from launch_vehicle import schematic_2d as s2
    for path in (DEFAULT, ARIANE):
        res = _sized(path)
        w_mm, h_mm = 63.0, 170.0
        fig = Figure(figsize=(w_mm / 25.4, h_mm / 25.4))
        ax = fig.add_axes([0, 0, 1, 1])
        info = illustration.draw(ax, res, w_mm, h_mm, layout.THEMES["navy"], annotate=True)
        (x0, x1), (y0, y1) = ax.get_xlim(), ax.get_ylim()
        assert w_mm / (x1 - x0) == pytest.approx(h_mm / (y1 - y0), rel=1e-9)
        assert w_mm / (x1 - x0) == pytest.approx(info["mm_per_m"], rel=1e-9)
        lo, hi = illustration.z_extent(res)
        assert y0 < lo and y1 > hi
        assert x0 < -illustration.half_width(res) and x1 > illustration.half_width(res)
        ref = Figure().add_subplot()
        s2.draw_hardware(ref, res, envelope=True)
        assert len(ref.patches) == len(ax.patches) - len([p for p in ax.patches if p.get_zorder() >= 9])


# ------------------------------------------------------------------ 3. propulsion
def test_the_propulsion_table_is_the_stages():
    res = _sized(ARIANE)
    d = pdata.collect(res, {}, ARIANE)
    stages = [r for r in d.propulsion if r["label"] != "Boosters"]
    assert len(stages) == len(res.stages)
    for row, sr, st in zip(stages, res.stages, res.spec.stages):
        assert row["thrust_vac_N"] == sr.thrust_vac_N and row["thrust_sl_N"] == sr.thrust_sl_N
        assert row["isp_vac_s"] == st.prop_system.isp_vac_s and row["isp_sl_s"] == st.prop_system.isp_sl_s
        assert row["n"] == st.engine.n_engines
        assert row["thrust_vac_each_N"] == pytest.approx(sr.thrust_vac_N / st.engine.n_engines)
        assert row["burn_s"] == sr.burn_time_s and row["of_ratio"] == st.of_ratio
        assert row["propellant"] == f"{st.oxidizer}/{st.fuel}"
    b = next(r for r in d.propulsion if r["label"] == "Boosters")
    assert b["n"] == res.boosters.n_total
    assert b["thrust_vac_N"] == pytest.approx(res.boosters.thrust_vac_each_N * res.boosters.n_total)
    assert b["of_ratio"] is None                                   # solid strap-ons: no mixture ratio


def test_a_solid_stage_has_no_mixture_ratio_and_keeps_its_motor_name():
    res = _sized(os.path.join(ROOT, "validation", "scout_g1.yaml"))
    rows = pdata.collect(res, {}).propulsion
    for row, st in zip(rows, res.spec.stages):
        assert row["kind"] == "solid" and row["of_ratio"] is None
        assert row["engine"] == (st.motor.db_entry or st.motor.name)


def test_the_mass_breakdown_adds_up_to_the_lift_off_mass():
    for path in (DEFAULT, ARIANE):
        res = _sized(path)
        rows = pdata.collect(res, {}).mass_rows
        assert sum(r["total_kg"] for r in rows) == pytest.approx(res.glom_kg, rel=1e-9)


# ------------------------------------------------------------------ 4./5. the plots are the analyses
def _lines(fig, block):
    return [ln for ax in fig.axes if getattr(ax, "_poster_block", ("",))[0] == block and ax.axison
            for ln in ax.get_lines()]


def test_the_capability_plot_draws_the_capability_analysis():
    res, ex = _flown(ELECTRON)
    fig, _ = _build(res, ex, ELECTRON, {"capability": "both"})
    drawn = {(tuple(ln.get_xdata()), tuple(ln.get_ydata())) for ln in _lines(fig, "capability")}
    for c in ex["performance"]["vs_altitude"]["curves"]:
        pts = [p for p in c["points"] if p["payload_kg"] is not None]
        if pts:
            assert (tuple(p["altitude_km"] for p in pts), tuple(p["payload_kg"] for p in pts)) in drawn
    vi = [p for p in ex["performance"]["vs_inclination"]["points"] if p["payload_kg"] is not None]
    assert (tuple(p["inclination_deg"] for p in vi), tuple(p["payload_kg"] for p in vi)) in drawn


def test_the_trajectory_plot_draws_the_flown_ascent():
    from launch_vehicle import charts
    res, ex = _flown(ELECTRON)
    tr = ex["trajectory"]
    n = charts.ascent_samples(tr)
    fig, d = _build(res, ex, ELECTRON, {"trajectory": "both"})
    drawn = [(list(ln.get_xdata()), list(ln.get_ydata())) for ln in _lines(fig, "trajectory")]
    assert ([x / 1e3 for x in tr.x_m[:n]], [h / 1e3 for h in tr.h_m[:n]]) in drawn          # downrange
    assert (list(tr.t_s[:n]), [h / 1e3 for h in tr.h_m[:n]]) in drawn                      # against time
    assert d.flight["max_q_kPa"] == pytest.approx(tr.max_q_Pa / 1e3)
    assert d.flight["max_accel_g"] == tr.max_accel_g


# ------------------------------------------------------------------ 6. missing data
def test_missing_analyses_are_said_not_faked():
    res = _sized(DEFAULT)
    fig, d = _build(res, {}, DEFAULT)
    assert d.capability is None and d.trajectory is None and d.flight == {}
    assert "not computed" in d.capability_note and "not flown" in d.trajectory_note
    assert not _lines(fig, "capability") and not _lines(fig, "trajectory")
    assert export.check_layout(fig) == []
    text = " ".join(t.get_text() for ax in fig.axes for t in ax.texts)
    assert "Not available" in text


def test_an_ascent_that_was_not_attempted_is_treated_as_missing():
    class NotTried:
        attempted, t_s, status = False, [], "Ascent not attempted. The vehicle cannot lift off."
    d = pdata.collect(_sized(DEFAULT), {"trajectory": NotTried()})
    assert d.trajectory is None and "not attempted" in d.trajectory_note and d.flight == {}


def test_no_design_file_and_no_overrides_still_draws():
    fig, d = _build(_sized(DEFAULT), {}, None)
    assert d.design_file is None and d.config_id is None and d.yaml_description is None
    assert export.check_layout(fig) == []


# ------------------------------------------------------------------ 7./8. the exported PDF
def test_the_pdf_is_one_a4_portrait_page_with_vector_content_and_embedded_fonts():
    res, ex = _flown(ELECTRON)
    pdf = poster.render(res, "pdf", extras=ex, design_path=ELECTRON, version=__version__)
    assert pdf.startswith(b"%PDF-")
    assert export.pdf_page_count(pdf) == 1
    (w, h), = export.pdf_page_sizes(pdf)
    assert w == pytest.approx(210.0, abs=0.01) and h == pytest.approx(297.0, abs=0.01)
    assert b"/FontFile2" in pdf                     # TrueType embedded, not referenced
    assert b"/Subtype /Image" not in pdf            # nothing rasterised: text, drawing and plots are vectors
    assert b"MERLIN " + __version__.encode() in pdf  # who made it, in the document information


def test_nothing_runs_off_the_page_or_out_of_its_block():
    """Every word on the page is inside the page and inside the block it belongs to, for vehicles of different
    shapes and every combination of the poster's choices that changes the layout."""
    res_e, ex_e = _flown(ELECTRON)
    cases = [(res_e, ex_e, ELECTRON, {}),
             (res_e, ex_e, ELECTRON, {"capability": "both", "trajectory": "both", "theme": "graphite"}),
             (res_e, ex_e, ELECTRON, {"capability": "inclination", "trajectory": "time", "annotations": False}),
             (res_e, ex_e, ELECTRON, {"blocks": {"specs": False, "mass": False}}),
             (res_e, ex_e, ELECTRON, {"blocks": {"capability": False, "trajectory": False, "flight": False}}),
             (res_e, ex_e, ELECTRON, {"title": "An extremely long poster title that would never fit in the band",
                                      "description": "word " * 400, "theme": "light"}),
             (_sized(ARIANE), {}, ARIANE, {}),
             (_sized(os.path.join(ROOT, "validation", "scout_g1.yaml")), {}, None, {})]
    for res, ex, path, opts in cases:
        fig, _ = _build(res, ex, path, opts)
        assert export.check_layout(fig) == [], (res.spec.name, opts)


def test_the_layout_check_catches_lettering_off_the_page():
    fig, _ = _build(_sized(DEFAULT), {}, DEFAULT)
    fig.axes[0].text(-50, 5, "outside", fontsize=8)
    assert any("outside" in p for p in export.check_layout(fig))


# ------------------------------------------------------------------ 9. a changed vehicle changes the poster
def test_a_changed_configuration_changes_the_poster():
    a, b = _sized(DEFAULT), _sized(DEFAULT, payload=6000.0)
    da, db = pdata.collect(a, {}, DEFAULT), pdata.collect(b, {}, DEFAULT, {"mission.payload_mass_kg": 6000.0})
    assert db.mission["payload_kg"] == 6000.0 and da.mission["payload_kg"] == 10000.0
    assert db.masses["glom_kg"] < da.masses["glom_kg"]
    assert "6,000 kg payload" in ptext.mission_paragraph(db)
    assert da.config_id != db.config_id                  # the overrides are part of the fingerprint


# ------------------------------------------------------------------ 10. poster text never reaches the design
def test_poster_text_and_options_change_the_page_only():
    tok = "poster-text"
    wd = os.path.join(ROOT, "outputs", "poster_test", "gui")
    webgui.run_sizing(DEFAULT, webgui.DEFAULT_ASSUMPTIONS, {"mission.payload_mass_kg": 9000.0}, wd, tok)
    st = webgui._STATE[tok]
    with open(DEFAULT, "rb") as f:
        file_before = f.read()
    spec_before = copy.deepcopy((st["res"].spec.name, st["res"].spec.mission, st["res"].glom_kg))
    over_before = copy.deepcopy(st["overrides"])
    opts = {"title": "My Rocket", "description": "Written by hand.", "theme": "graphite",
            "blocks": {"mass": False}, "annotations": False}
    webgui.poster_bytes(st, opts, "svg")
    webgui.poster_bytes(st, opts, "pdf")
    with open(DEFAULT, "rb") as f:
        assert f.read() == file_before
    assert (st["res"].spec.name, st["res"].spec.mission, st["res"].glom_kg) == spec_before
    assert st["overrides"] == over_before
    fig, d = _build(st["res"], {}, DEFAULT, opts)
    texts = [t.get_text() for ax in fig.axes for t in ax.texts]
    assert "My Rocket" in texts and "Written by hand." in texts
    assert d.name == st["res"].spec.name                 # the data keeps the design's own name


def test_unknown_options_fall_back_to_the_defaults():
    o = layout.options({"theme": "neon", "capability": "pie", "blocks": {"specs": False, "bogus": True},
                        "title": "  T  ", "page": "Letter"})
    assert o["theme"] == "navy" and o["capability"] == "altitude" and o["page"] == "A4"
    assert o["blocks"]["specs"] is False and "bogus" not in o["blocks"] and o["title"] == "T"


# ------------------------------------------------------------------ formatting
def test_numbers_are_quoted_to_sensible_figures():
    assert ptext.sig(397246.3) == "397,200"
    assert ptext.kg(85.97) == "86 kg" and ptext.kg(494.2) == "494 kg" and ptext.kg(4.31) == "4.3 kg"
    assert ptext.entered(10000.0) == "10,000" and ptext.entered(1234.5) == "1,234.5"
    assert ptext.sig(None) == ptext.DASH
    lines = ptext.wrap("alpha beta gamma delta epsilon zeta eta theta", 20.0, 7.0)
    assert all(ptext.text_width_mm(ln, 7.0) <= 20.0 for ln in lines) and len(lines) > 1


def test_the_page_offers_the_tab_and_reaches_the_routes():
    """GUI first: the tab is listed, drawn, and calls routes the server serves."""
    with open(os.path.join(os.path.dirname(webgui.__file__), "gui_static", "index.html"), encoding="utf-8") as f:
        page = f.read()
    with open(webgui.__file__, encoding="utf-8") as f:
        server = f.read()
    assert '["poster", "Vehicle Poster"]' in page and 'S.tab === "poster"' in page
    for route in ("/api/poster", "/api/poster_info", "/api/poster_run"):
        assert route in page and f'u.path == "{route}"' in server
    assert matplotlib.get_backend()                                  # nothing switched the backend globally


def test_lettering_is_measured_as_wide_as_it_is_printed():
    """The layout check draws with the screen renderer. Hinted, matplotlib 3.11 widened a line by up to 7 % there and the
    check called a page wrong that prints right, so the poster's settings switch hinting off."""
    import matplotlib
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from launch_vehicle.poster.text import text_width_mm
    with matplotlib.rc_context(export.RC):
        fig = Figure(figsize=(8, 2))
        r = FigureCanvasAgg(fig).get_renderer()
        for size in (4.8, 5.7, 6.4, 6.9, 7.2):
            s = "orbit inclined at 97.4°, launched from a"
            drawn = fig.text(0, 0, s, fontsize=size).get_window_extent(r).width / fig.dpi * 25.4
            assert 0.96 < drawn / text_width_mm(s, size) < 1.0, size
