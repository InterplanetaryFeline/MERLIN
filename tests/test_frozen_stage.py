"""A frozen stage: its hardware is held and the other stages are sized around it.

Asked for 2026-12-12: "lets say we have a fixed design of 1st stage that we want to utilize and want to optimize 2nd and
3rd that are yet to be developed. ... whole stage design should be then freezed, with its number of engines, mass etc".
`stages[N].frozen` holds the stage's mission propellant, dry mass and vacuum thrust; its engines, diameter, propellants
and fractions are its own inputs, unchanged. Its delta-v is what that hardware gives under the stack above it, and the
open stages share the rest of the requirement.
"""
import os
import tempfile

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
DEFAULT = os.path.join(ROOT, "config", "default_design.yaml")
TRI = os.path.join(ROOT, "examples", "example_3stage_leo.yaml")
H2A = os.path.join(ROOT, "validation", "h2a_202.yaml")
OWN = {"vehicle.optimise_dv_split": False}


def _size(path, overrides=None):
    from launch_vehicle.config_io import load_design
    from launch_vehicle.convergence import size_vehicle
    return size_vehicle(load_design(path, A, dict(OWN, **(overrides or {}))), keep_history=False)


def _freeze(res, j, scale=1.0):
    """The stage as sized; `scale` multiplies its propellant and thrust (a bigger stage of the same make)."""
    s = res.stages[j]
    return {f"stages[{j}].frozen.enabled": True, f"stages[{j}].frozen.propellant_mass_kg": s.m_prop_mission_kg * scale,
            f"stages[{j}].frozen.dry_mass_kg": s.m_dry_kg, f"stages[{j}].frozen.thrust_vac_N": s.thrust_vac_N * scale}


def test_freezing_a_stage_at_its_own_sizing_reproduces_the_vehicle():
    for path in (DEFAULT, TRI, H2A):                    # two stages, three stages, a core with strap-ons
        base = _size(path)
        for j in (0, 1):
            again = _size(path, _freeze(base, j))
            assert again.converged, (path, j, again.status)
            assert abs(again.glom_kg - base.glom_kg) / base.glom_kg < 1e-6, (path, j)
            for a, b in zip(base.stages, again.stages):
                assert abs(b.m_prop_loaded_kg - a.m_prop_loaded_kg) / a.m_prop_loaded_kg < 1e-6, (path, j, a.index)


def test_the_frozen_hardware_is_held_and_the_open_stages_are_resized():
    base = _size(DEFAULT)
    fz = _freeze(base, 0)
    light = _size(DEFAULT, dict(fz, **{"mission.payload_mass_kg": 0.8 * base.payload_mass_kg}))
    s0, b0 = light.stages[0], base.stages[0]
    assert abs(s0.m_prop_mission_kg - b0.m_prop_mission_kg) < 1e-6
    assert abs(s0.m_dry_kg - b0.m_dry_kg) < 1e-6
    assert abs(s0.thrust_vac_N - b0.thrust_vac_N) < 1e-3
    assert light.stages[1].m_prop_loaded_kg < base.stages[1].m_prop_loaded_kg      # the open stage shrinks
    assert s0.dv_mps > b0.dv_mps                       # and the frozen one gives more under a lighter stack
    assert abs(sum(s.dv_mps for s in light.stages) - light.dv_required_mps) < 1.0
    # its delta-v is the rocket equation on its fixed masses
    import math
    from launch_vehicle.units import G0
    assert abs(s0.dv_mps - G0 * s0.isp_eff_s * math.log(s0.m_burn_start_kg / s0.m_burnout_kg)) < 0.5


def test_the_optimiser_splits_only_the_open_stages():
    from launch_vehicle.config_io import load_design
    from launch_vehicle.convergence import size_vehicle
    from launch_vehicle.optimization import apply_optimum, tw_stages
    base = _size(TRI)
    fz = _freeze(base, 0)
    spec = load_design(TRI, A, fz)
    assert 0 not in tw_stages(spec)                    # the frozen stage's thrust is not a variable
    s, note = apply_optimum(spec)
    r = size_vehicle(s, keep_history=False)
    assert abs(r.stages[0].m_prop_mission_kg - base.stages[0].m_prop_mission_kg) < 1e-6
    tot = sum(x.dv_mps for x in r.stages)
    assert abs(s.dv_fractions[0] - r.stages[0].dv_mps / tot) < 1e-3      # the split shown is the split flown
    # two stages, one frozen: nothing is left to choose
    base2 = _size(DEFAULT)
    s2, note2 = apply_optimum(load_design(DEFAULT, A, _freeze(base2, 0)))
    assert note2["applied"] is False and "no split to optimise" in note2["why"]


def test_a_frozen_stage_that_already_covers_the_mission_is_refused_with_fixes():
    from launch_vehicle.convergence import SizingError
    base = _size(DEFAULT)
    try:
        _size(DEFAULT, _freeze(base, 0, scale=10.0))   # 10,246 m/s from stage 1 against 9,216 needed
    except SizingError as ex:
        assert "already deliver" in str(ex)
        assert any(o.get("path") == "stages[0].frozen.enabled" and o.get("value") is False for o in ex.options)
    else:
        raise AssertionError("a stage frozen with ten times its propellant should leave nothing for stage 2")


def _verdict(res):
    return next(i for i in res.issues if i.code == "ALLFROZEN")


def test_every_stage_frozen_flies_the_vehicle_as_built_and_finds_its_payload():
    """Refused until 2026-12-22; now the hardware is flown and its payload capability reported."""
    base = _size(DEFAULT)
    both = dict(_freeze(base, 0), **_freeze(base, 1))
    same = _size(DEFAULT, both)
    assert same.converged and abs(same.glom_kg - base.glom_kg) < 1e-6 * base.glom_kg
    v = _verdict(same)
    assert v.level == "INFO" and "asked for to this orbit, and no more" in v.message and not v.options
    heavy = _size(DEFAULT, dict(both, **{"mission.payload_mass_kg": base.payload_mass_kg + 2000.0}))
    v = _verdict(heavy)
    assert v.level == "ERROR" and "short" in v.message
    fix = v.options[0]
    assert fix["path"] == "mission.payload_mass_kg"
    assert abs(fix["value"] - base.payload_mass_kg) < 5.0
    assert [o["path"] for o in v.options[1:]] == ["stages[0].frozen.enabled", "stages[1].frozen.enabled"]


def test_strap_ons_on_frozen_stages_raise_the_payload_and_the_payload_found_flies():
    from launch_vehicle.config_io import _Loader
    from launch_vehicle.webgui import apply_overrides
    from launch_vehicle import strap_ons
    base = _size(DEFAULT)
    with open(DEFAULT, encoding="utf-8") as fh:
        doc = yaml.load(fh, Loader=_Loader)
    apply_overrides(doc, dict(_freeze(base, 0), **_freeze(base, 1)), what="test")
    strap_ons.set_boosters(doc, "solid")
    path = os.path.join(tempfile.mkdtemp(), "frozen_boosted.yaml")
    with open(path, "w", encoding="utf-8") as fh:
        yaml.safe_dump(doc, fh)
    boosted = _size(path)
    v = _verdict(boosted)
    assert v.level == "INFO" and boosted.dv_achieved_mps > boosted.dv_required_mps + 100.0
    cap = v.options[0]["value"]
    assert cap > base.payload_mass_kg + 1000.0
    at_cap = _size(path, {"mission.payload_mass_kg": cap})
    assert abs(at_cap.dv_achieved_mps - at_cap.dv_required_mps) < 1.0


def test_the_checks_refuse_an_impossible_freeze_and_offer_the_way_out():
    from launch_vehicle.config_io import load_design
    from launch_vehicle.validation import validate_spec, InputError
    base = _size(DEFAULT)
    bad = dict(_freeze(base, 0), **{"stages[0].frozen.propellant_mass_kg": 0.0})
    try:
        validate_spec(load_design(DEFAULT, A, bad))
    except InputError as ex:
        assert "FROZEN" in str(ex)
    else:
        raise AssertionError("a frozen stage with no propellant should be refused")
    clash = dict(_freeze(base, 0), **{"stages[0].engine.use_upper_stage_engine": True})
    try:
        validate_spec(load_design(DEFAULT, A, clash))
    except InputError as ex:
        assert "FROZENMATCH" in str(ex)
    else:
        raise AssertionError("a frozen stage 1 cannot also re-choose its engine count")


def test_a_frozen_stage_is_saved_and_read_back():
    from launch_vehicle import webgui
    from launch_vehicle.config_io import _Loader, load_design
    base = _size(TRI)
    fz = _freeze(base, 0)
    with open(TRI, encoding="utf-8") as fh:
        raw = yaml.load(fh, Loader=_Loader)
    webgui.apply_overrides(raw, fz)
    path = os.path.join(tempfile.mkdtemp(), "frozen.yaml")
    with open(path, "w", encoding="utf-8") as fh:
        yaml.safe_dump(raw, fh, sort_keys=False)
    spec = load_design(path, A)
    assert spec.stages[0].frozen and spec.stages[1].frozen is None
    assert abs(spec.stages[0].frozen["m_dry_kg"] - base.stages[0].m_dry_kg) < 1e-6
    items = {i["path"]: i for i in webgui.design_inputs(path, A, describe=True)["items"]}
    assert items["stages[0].frozen.enabled"]["value"] is True


def test_every_stage_is_offered_the_freeze_fields_and_the_page_has_the_switch():
    from launch_vehicle import webgui
    items = {i["path"] for i in webgui.design_inputs(TRI, A, describe=True)["items"]}
    for j in range(3):
        for key in ("enabled", "propellant_mass_kg", "dry_mass_kg", "thrust_vac_N"):
            assert f"stages[{j}].frozen.{key}" in items
    with open(os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html"), encoding="utf-8") as fh:
        page = fh.read()
    assert "function freezeCell(j)" in page and "function setFrozen(j, on)" in page
    assert "|| frozenStageOf(path) !== null" in page            # a frozen stage's inputs are greyed
    assert "frozenStageOf(i.path) === null" in page              # and Lock all diameters leaves its diameter alone
    assert "for (const sec of stages) frow.append(freezeCell(" in page


def test_a_stage_can_be_frozen_before_any_sizing_with_typed_values():
    """Asked for 2026-12-12 ("make them typeable"): a stage that exists is frozen from its own data, with no Size first.
    Typed values are held exactly; an empty one is refused with a go-to for it and an unfreeze button."""
    from launch_vehicle.config_io import ConfigError, load_design
    typed = {"stages[0].frozen.enabled": True, "stages[0].frozen.propellant_mass_kg": 200000.0,
             "stages[0].frozen.dry_mass_kg": 11300.0, "stages[0].frozen.thrust_vac_N": 5.034e6}
    r = _size(TRI, typed)
    s0 = r.stages[0]
    assert (s0.m_prop_mission_kg, s0.m_dry_kg) == (200000.0, 11300.0)
    assert abs(s0.thrust_vac_N - 5.034e6) < 1e-3
    try:
        load_design(TRI, A, {"stages[0].frozen.enabled": True})
    except ConfigError as ex:
        assert "stage 1 is frozen but its mission propellant is empty" in str(ex)
        assert ex.field == "stages[0].frozen.propellant_mass_kg"
        assert ex.options == [{"label": "Unfreeze the stage", "path": "stages[0].frozen.enabled", "value": False}]
    else:
        raise AssertionError("a frozen stage with no values should be refused")


def test_the_freeze_switch_is_never_greyed_and_its_values_are_fields():
    with open(os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html"), encoding="utf-8") as fh:
        page = fh.read()
    assert "if (!on && !sized) cb.disabled = true;" not in page      # clickable before a Size
    assert 'el("div", {class: "frozenval"' in page                    # the three values, editable, under the switch
    # the inputs are redrawn after every Size, or the switch kept a stale state (reported 2026-12-12)
    assert "Freeze switches greyed after a Size of a design that does not optimise" in page
    from launch_vehicle import gui_meta
    assert gui_meta.display_unit("stages[0].frozen.thrust_vac_N")[0] == "kN"
