"""Dropdowns that contradict each other are neither offered by the page nor accepted by the engine.

choice_rules.py holds each rule once; the page asks it which options to disable, and validation refuses a design
that breaks one anyway (hand-written, or older than the rule). Both halves are tested here, and so is the other
direction: a combination that is valid must not be restricted.
"""
import os

import pytest
from helpers import *                                        # noqa: F401,F403
from launch_vehicle import webgui, choice_rules as cr
from launch_vehicle.config_io import assumptions_doc
from launch_vehicle.validation import InputError

DESIGN = os.path.join(ROOT, "config", "default_design.yaml")


def _ctx():
    return cr.Ctx.from_assumptions(assumptions_doc(ASSUMP, DESIGN))


def _values(**over):
    vals = {i["path"]: i["value"] for i in webgui.design_inputs(DESIGN, ASSUMP)["items"]}
    vals.update({k.replace("__", "."): v for k, v in over.items()})
    return vals


def _state(over):
    vals = _values()
    vals.update(over)
    return cr.options_state(vals, _ctx())


def _refused(over):
    with pytest.raises(InputError) as e:
        size_vehicle(load_design(DESIGN, ASSUMP, over))
    return e.value


def test_the_simple_loss_form_is_not_offered_for_a_transfer_orbit():
    st = _state({"mission.orbit.type": "GTO", "mission.orbit.apogee_altitude_km": 35786.0})
    assert "book_simple" in st["disabled"]["mission.losses.model"]
    assert "circular" in st["disabled"]["mission.losses.model"]["book_simple"]
    # and it is offered for a circular orbit
    assert "book_simple" not in _state({"mission.orbit.type": "LEO"})["disabled"].get("mission.losses.model", {})


def test_a_transfer_orbit_with_the_simple_loss_form_is_refused():
    ex = _refused({"mission.orbit.type": "GTO", "mission.orbit.apogee_altitude_km": 35786.0,
                   "mission.losses.model": "book_simple"})
    assert "circular" in str(ex)


def test_an_oxidiser_is_not_offered_as_a_fuel_and_the_reverse():
    st = _state({})
    assert "LOX" in st["disabled"]["stages[0].fuel"] and "RP-1" in st["disabled"]["stages[0].oxidizer"]
    assert "LH2" not in st["disabled"]["stages[0].fuel"], "another fuel stays available"


def test_an_oxidiser_in_the_fuel_box_is_refused():
    ex = _refused({"stages.0.fuel": "LOX"})
    assert "LOX is not a fuel" in str(ex)


def test_a_named_combination_fixes_the_pair():
    st = _state({"stages[0].propellant_combination": "LOX/LH2", "stages[0].fuel": "LH2"})
    d = st["disabled"]["stages[0].fuel"]
    assert "RP-1" in d and "LH2" not in d and "combination" in d["RP-1"]
    # a combination that disagrees with the stage is flagged on the page...
    clash = _state({"stages[0].propellant_combination": "LOX/LH2", "stages[0].fuel": "RP-1"})
    assert any(c["field"] == "stages[0].fuel" for c in clash["conflicts"])
    # ...and refused by the engine, with the fix offered
    ex = _refused({"stages.0.propellant_combination": "LOX/LH2", "stages.0.fuel": "RP-1"})
    assert ex.options and any(o["value"] == "LH2" for o in ex.options)


def test_a_named_engine_fixes_the_propellants():
    st = _state({"stages[1].engine.from_database": "RL10C-1"})
    assert "RP-1" in st["disabled"]["stages[1].fuel"] and "LH2" not in st["disabled"]["stages[1].fuel"]
    ex = _refused({"stages.1.engine.from_database": "RL10C-1", "stages.1.fuel": "RP-1"})
    assert "RL10C-1" in str(ex) and "LH2" in str(ex)


def test_a_combination_rules_out_engines_that_burn_something_else():
    st = _state({"stages[1].propellant_combination": "LOX/RP-1"})
    eng = st["disabled"].get("stages[1].engine.from_database", {})
    assert "RL10C-1" in eng and "Merlin 1D" not in eng


def test_optimising_a_fixed_split_is_not_offered_but_still_sizes():
    """Not a contradiction the engine must refuse: the optimiser does not apply and the fixed values are used as
    written - Edberg & Costa's Example 1 is sized exactly this way. The page disables the tick; validation warns."""
    st = _state({"vehicle.dv_allocation_mode": "fixed"})
    assert "true" in st["disabled"]["vehicle.optimise_dv_split"]
    clash = _state({"vehicle.dv_allocation_mode": "fixed", "vehicle.optimise_dv_split": True})["conflicts"]
    assert clash and clash[0]["severity"] == "warning"
    res = size_vehicle(load_design(DESIGN, ASSUMP, {"vehicle.dv_allocation_mode": "fixed", "vehicle.optimise_dv_split": True,
                                                    "vehicle.dv_fixed_mps": [3500.0, 6000.0],
                                                    "mission.delta_v_override_mps": 9500.0}))
    assert any(i.code == "CHOICE" and i.level == "WARNING" for i in res.issues)


def test_a_consistent_design_has_no_conflicts_and_every_shipped_design_is_consistent():
    import glob
    assert _state({})["conflicts"] == []
    for p in glob.glob(os.path.join(ROOT, "validation", "*.yaml")) + glob.glob(os.path.join(ROOT, "examples", "*.yaml")):
        if "trade" in p:
            continue
        assert cr.spec_conflicts(load_design(p, ASSUMP)) == [], p


def test_a_solid_stage_has_no_propellant_rules():
    st = _state({"stages[0].stage_type": "solid"})
    assert not any(c["field"].startswith("stages[0].") for c in st["conflicts"])


def test_the_page_asks_after_every_change_and_refuses_to_size_a_conflict():
    page = open(os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html"), encoding="utf-8").read()
    assert "/api/choices" in page and "function refreshChoices()" in page
    assert 'const clash = (S.choiceState.conflicts || []).filter(c => c.severity !== "warning")[0];' in page
    assert 'o.disabled = true' in page and 'ctl.disabled = true; ctl.title = "Not available: "' in page


def test_a_tank_method_the_propellant_has_no_coefficient_for_is_not_offered():
    """HTP-90 has no Table 8.6 coefficient: picking HTP/RP-1 left the oxidiser tank on that relation, and the error
    arrived with no way to fix it in the preview. Now the option is greyed with the reason, the clash carries the two
    fixes, and validation's own refusal (TANKMER) still stands without a second, duplicate error."""
    over = {"stages[1].propellant_combination": "HTP-90/RP-1", "stages[1].oxidizer": "HTP-90"}
    st = _state(over)
    assert "akin_propellant_mass" in st["disabled"]["stages[1].tank.mass_method_oxidizer"]
    c = [c for c in st["conflicts"] if c["field"] == "stages[1].tank.mass_method_oxidizer"]
    assert c and {o["value"] for o in c[0]["options"]} == {"akin_volume", "pressure_vessel"}
    ex = _refused({"stages.1.propellant_combination": "HTP-90/RP-1", "stages.1.oxidizer": "HTP-90"})
    assert "TANKMER" in str(ex) and "CHOICE" not in str(ex) and ex.options
    assert "akin_propellant_mass" not in _state({}).get("disabled", {}).get("stages[1].tank.mass_method_oxidizer", {})


def test_the_preview_and_the_field_note_carry_the_fixes():
    pv = webgui.preview_geometry(DESIGN, {"stages[1].propellant_combination": "HTP-90/RP-1", "stages[1].oxidizer": "HTP-90"})
    assert pv["ok"] is False and pv["field"] == "stages[1].tank.mass_method_oxidizer" and pv["options"]
    page = open(os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html"), encoding="utf-8").read()
    assert 'host.append(errorBox({message: pv.error, field: pv.field, options: pv.options || []},' in page
    assert "field: e.field || null, options: e.options || []" in page, "a refused preview keeps its field and fixes"
    assert "function errorBox(e, lead)" in page and '$("#view").append(errorBox(e, "That did not run. "));' in page
    assert "ways.map(o => el(\"button\"" in page, "the note under a field offers its fixes"
