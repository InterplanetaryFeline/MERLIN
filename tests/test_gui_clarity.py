"""The page says what each field is, offers a closed choice as a dropdown, and lays out and draws what it shows.

Each test is one thing the owner found unclear: "Used as" typed as free text, the Earth constants called just
"Edberg & Costa", descriptions that repeated the label, a narrow tank hiding the stage's own diameter in the drawing, a tab of
small panels stacked down one side, and stage drawings several screens tall.
"""
import glob
import os
import re

from helpers import *                                        # noqa: F401,F403
from launch_vehicle import webgui, descriptions as D, gui_meta

PAGE = os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html")


def _rows(design="config/default_design.yaml"):
    return {r["path"]: r for r in webgui.design_inputs(os.path.join(ROOT, design), ASSUMP, describe=True)["items"]}


def test_used_as_is_a_dropdown_of_fuel_and_oxidiser():
    rows = _rows()
    roles = [r for p, r in rows.items() if re.fullmatch(r"propellants\.[^.]+\.role", p)]
    assert len(roles) >= 10
    for r in roles:
        assert [c["value"] for c in r["choices"]] == ["fuel", "oxidizer"], r["path"]
        assert r["value"] in ("fuel", "oxidizer")


def test_the_earth_model_says_which_constants_each_choice_is():
    r = _rows()["earth_model"]
    assert "radius" in r["label"].lower() and "gravitational" in r["label"].lower()
    labels = {c["value"]: c["label"] for c in r["choices"]}
    assert "6,378 km" in labels["book"] and "398,924" in labels["book"] and "Edberg" in labels["book"]
    assert "6,378.137" in labels["wgs84"]
    # and the numbers are the model's own (units.EARTH_MODELS), not a second copy that could drift
    from launch_vehicle.units import EARTH_MODELS
    assert round(EARTH_MODELS["book"].mu_m3s2 / 1e9) == 398924
    assert round(EARTH_MODELS["wgs84"].mu_m3s2 / 1e8) == 3986004
    assert "Eq. 3:1" in r["source"]


def test_a_description_says_what_the_field_is_not_its_name_again():
    """Across every shipped design, no field whose meaning the table holds is described by its own label, and the
    two the owner named - vacuum and sea-level Isp - explain what specific impulse is."""
    files = [os.path.join("config", "default_design.yaml")] + \
        [os.path.relpath(p, ROOT) for p in glob.glob(os.path.join(ROOT, "validation", "*.yaml"))] + \
        [os.path.relpath(p, ROOT) for p in glob.glob(os.path.join(ROOT, "examples", "*.yaml"))]
    seen = 0
    for f in files:
        try:
            rows = _rows(f)
        except Exception:
            continue                                         # a trade-study file, not a design
        for p, r in rows.items():
            if D.key_of(p) in D.DESCRIPTIONS:
                seen += 1
                assert r["description"] == D.DESCRIPTIONS[D.key_of(p)], p
                assert r["description"].lower().rstrip(".") != r["label"].lower(), p
    assert seen > 500
    isp = _rows()["stages[0].engine.isp_vac_s"]["description"]
    assert "vacuum" in isp and "per unit weight of propellant" in isp


def test_the_file_note_is_kept_only_when_it_adds_something():
    rows = _rows("validation/ariane62.yaml")
    assert rows["stages[0].tank.diameter_m"]["note"] == "Tank diameter inside the 5.4 m stage"
    assert "Kourou" in rows["mission.launch_site.latitude_deg"]["note"]
    assert "note" not in rows["stages[0].engine.isp_vac_s"], "'Vacuum specific impulse' adds nothing"
    assert "note" not in rows["mission.orbit.apogee_altitude_km"], "'Apogee altitude (null for circular)' neither"


def test_the_table_of_meanings_cites_nothing():
    """Values and citations live in the files and the method register; a page number here could go stale or be
    invented, so the table states meanings only."""
    for k, v in D.DESCRIPTIONS.items():
        assert not re.search(r"\bp\.\s?\d|\bpp\.|Table \d|Fig\. \d", v), k


def test_small_sections_share_one_flow_and_the_drawings_fit_the_window():
    page = open(PAGE, encoding="utf-8").read()
    assert 'mine.every(([, tops]) => tops.size <= 2)' in page and '.cardflow{column-width:430px' in page
    assert 'card(has("vehicle_drawing_png") ? "vehicle_drawing_png" : "vehicle_png", "The vehicle, to scale")' in page
    assert "has(`stage${s.index}_screen_png`)" in page, "the stages use their screen versions"
    assert "let k = Math.min(1, Math.max(520, window.innerHeight - 170) / all[0].naturalHeight);" in page
    assert "if (kw < k && kw >= 0.85 * k) k = kw;" in page
    assert "fig(`stage${s.index}_png`)" not in page, "the stage drawings are no longer stacked at full width"


def test_a_tank_narrower_than_its_stage_is_drawn_inside_the_stage_outline():
    page = open(PAGE, encoding="utf-8").read()
    assert 'sg.kind !== "tank" || !(sg.d_bot < D - 1e-3)' in page and 'stroke-dasharray="5 3"' in page
    pv = webgui.preview_geometry(os.path.join(ROOT, "validation", "ariane62.yaml"), {})
    narrow = [s for s in pv["segments"] if s["kind"] == "tank" and s["d_bot"] < 5.4 - 1e-3]
    assert narrow, "Ariane 62's tanks are narrower than its 5.4 m core (validation case, documented)"
    # the report's drawing outlines it too, and still draws
    from launch_vehicle import schematic_2d
    import tempfile
    res = size_vehicle(load_design(os.path.join(ROOT, "validation", "ariane62.yaml"), ASSUMP))
    with tempfile.TemporaryDirectory() as d:
        schematic_2d.draw_vehicle(res, os.path.join(d, "v.png"), None)
        assert os.path.getsize(os.path.join(d, "v.png")) > 10000


def test_a_combination_picks_its_fuel_and_oxidiser_from_the_library():
    rows = _rows()
    fuel = [r for p, r in rows.items() if re.fullmatch(r"propellant_combinations\.[^.]+\.fuel", p)]
    ox = [r for p, r in rows.items() if re.fullmatch(r"propellant_combinations\.[^.]+\.oxidizer", p)]
    assert fuel and ox
    fuels = {c["value"] for c in fuel[0]["choices"]}
    oxes = {c["value"] for c in ox[0]["choices"]}
    assert "RP-1" in fuels and "LOX" not in fuels and "LOX" in oxes and "RP-1" not in oxes
    # every shipped combination's own fuel and oxidiser are in its lists
    for r in fuel:
        assert r["value"] in {c["value"] for c in r["choices"]}, r["path"]
    for r in ox:
        assert r["value"] in {c["value"] for c in r["choices"]}, r["path"]


def test_a_field_whose_answer_is_a_stage_lists_the_stages():
    """Each list is exactly what validation accepts: jettison at stage 2..N or kept to N+1, strap-ons on stage 1."""
    two = _rows("config/default_design.yaml")
    assert [c["value"] for c in two["fairing.jettison_at_stage_start"]["choices"]] == [2, 3]
    assert [c["value"] for c in two["mission.last_ascent_stage"]["choices"]] == ["", 1]
    three = _rows("examples/example_3stage_leo.yaml")
    assert [c["value"] for c in three["fairing.jettison_at_stage_start"]["choices"]] == [2, 3, 4]
    boost = _rows("validation/ariane62.yaml")
    assert [c["value"] for c in boost["boosters.attach_stage"]["choices"]] == [1]


def test_no_closed_choice_is_left_as_free_text():
    """The only free-text fields left are names and notes: anything described as 'a | b', or named mode, method,
    model, kind, type, shape or arrangement, offers its choices."""
    left = set()
    for f in ["config/default_design.yaml", "validation/ariane62.yaml", "validation/pegasus_xl.yaml",
              "examples/example_boosters.yaml"]:
        for p, r in _rows(f).items():
            if r.get("choices") or p.startswith("mission.wind."):          # the wind lives on the Loads tab
                continue
            leaf = p.rsplit(".", 1)[-1]
            if re.search(r"\w+ \| \w+", r["description"]) or \
                    re.search(r"(mode|method|model|kind|type|shape|arrangement)$", leaf):
                left.add(p)
    assert not left, sorted(left)


def test_the_drawings_tab_draws_the_vehicle_without_the_data_panel():
    from launch_vehicle import schematic_2d
    from PIL import Image
    import tempfile
    res = size_vehicle(load_design(os.path.join(ROOT, "validation", "ariane62.yaml"), ASSUMP))
    with tempfile.TemporaryDirectory() as d:
        a, b = os.path.join(d, "a.png"), os.path.join(d, "b.png")
        schematic_2d.draw_vehicle(res, a, None)
        schematic_2d.draw_vehicle(res, b, None, panel=False)
        wa, wb = Image.open(a).size[0], Image.open(b).size[0]
        assert wb < 0.75 * wa, "without the panel the vehicle is most of the picture"


def test_the_number_of_stages_and_the_strap_ons_head_the_vehicle_tab():
    page = open(PAGE, encoding="utf-8").read()
    assert "#shape{display:none}" in page
    assert 'if (S.cfgTab === "Vehicle") grid.append(shapeCard());' in page
    assert 'else { S.cfgTab = "Vehicle";' in page, "Go to on the stage count or the boosters opens that tab"
    assert "const shapeHit = searching && !only && /stage|booster|strap/.test(f);" in page


def test_the_screen_drawings_are_lettered_to_be_read_at_window_height():
    """The page versions' 6.5-8 pt lettering, shown at a window's height, was unreadable without opening the
    picture. The screen version of a stage enlarges every piece of text by its factor."""
    from launch_vehicle import schematic_2d
    from matplotlib.text import Text
    import matplotlib.pyplot as plt
    res = size_vehicle(load_design(os.path.join(ROOT, "validation", "ariane62.yaml"), ASSUMP))

    def smallest(**kw):
        fig = schematic_2d.draw_stage_page(res, 1, None, None, fig_height_in=9.0, **kw)
        s = min(t.get_fontsize() for t in fig.findobj(Text) if t.get_text().strip())
        plt.close("all")
        return s
    assert smallest(text_scale=1.25) >= 1.2 * smallest()
    src = open(os.path.join(ROOT, "src", "launch_vehicle", "webgui.py"), encoding="utf-8").read()
    assert "panel=False, fig_h=9.0, text_scale=1.35" in src and "fig_height_in=9.0, text_scale=1.25" in src


def test_a_short_segment_keeps_its_name_inside_rather_than_over_its_neighbour():
    src = open(os.path.join(ROOT, "src", "launch_vehicle", "schematic_2d.py"), encoding="utf-8").read()
    assert 'if printed(lab) > 0.95 * s.length:' in src and 'lab = f"{s.length:.2f} m"' in src
    assert 'ax.text(0.0, 0.5 * (s.z0 + s.z1), name, ha="center", va="center"' in src


def test_lock_all_diameters_sits_beside_stage_diameter():
    page = open(PAGE, encoding="utf-8").read()
    assert 'if (k === "diameter_m") lbl.append(lockPanel());' in page
    assert "host.append(lockPanel());" not in page, "no longer under the preview"
    assert "on the Stages tab beside Stage diameter" in page


def test_reset_and_revert_take_the_notes_with_the_values():
    """Reset put an engine's values back and left "The database entry 'RS-68A' does not give this" under them (reported
    2026-12-19). Both ways back go through one function each, which clears the notes, the locks and the sources too."""
    import re
    with open(os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html"), encoding="utf-8") as fh:
        page = fh.read()
    # a shape change (a draft) goes back to its file; otherwise everything goes through resetInputs()
    handler = page[page.index('$("#reset").onclick'):]
    handler = handler[:handler.index("\n};") + 3]
    assert "resetInputs(); renderInputs(); countOverrides();" in handler and "await loadDesign(back);" in handler
    body = page[page.index("function resetInputs()"):page.index("function restoreShare()")]
    for state in ("S.overrides = {}", "S.overrideSources = {}", "S.pickNotes = {}", "S.diaLock = {on: false", "S.share = {saved: {}}", "delete S.rowNotes[p]"):
        assert state in body, state
    assert page.count("onclick: () => { revertField(") == 2 and "onclick: () => { delete S.overrides[" not in page
