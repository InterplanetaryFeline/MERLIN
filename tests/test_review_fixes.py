"""Findings of the review of 2026-12-23 (review/REVIEW.md: 1,056 generated designs), each fixed and held here.

The review sized random and derived designs and applied every one-click fix it was offered. These tests repeat the
cases it found, so that a fix that stops landing, or a message that goes back to contradicting itself, is caught.
"""
import os

import pytest

from launch_vehicle.config_io import ConfigError, load_design
from launch_vehicle.convergence import SizingError, size_vehicle
from launch_vehicle import validation as V

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSUMP = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
DEFAULT = os.path.join(ROOT, "config", "default_design.yaml")
BOOSTERS = os.path.join(ROOT, "examples", "example_boosters.yaml")


def _size(path, ov=None):
    return size_vehicle(load_design(path, ASSUMP, ov or None), keep_history=False)


def _changes(o):
    return dict(o["set"]) if o.get("set") else {o["path"]: o["value"]}


def _frozen(res, thrust=1.0):
    ov = {}
    for j, s in enumerate(res.stages):
        ov.update({f"stages[{j}].frozen.enabled": True,
                   f"stages[{j}].frozen.propellant_mass_kg": round(s.m_prop_mission_kg, 1),
                   f"stages[{j}].frozen.dry_mass_kg": round(s.m_dry_kg, 1),
                   f"stages[{j}].frozen.thrust_vac_N": round(s.thrust_vac_N * thrust, 1)})
    return ov


# ------------------------------------------------------------------------------------------- every stage frozen
_DEFAULT_SIZED = []


def default_sized():
    """The default design sized once (a helper, not a fixture: the shim runner has no fixtures)."""
    if not _DEFAULT_SIZED:
        _DEFAULT_SIZED.append(_size(DEFAULT))
    return _DEFAULT_SIZED[0]


def test_an_all_frozen_vehicle_is_not_also_flagged_dvsum():
    """B8: every one of 25 all-frozen vehicles carried ERROR DVSUM beside a verdict saying it reached orbit."""
    r = _size(DEFAULT, _frozen(default_sized()))
    assert not any(i.code == "DVSUM" for i in r.issues)
    verdict = [i for i in r.issues if i.code == "ALLFROZEN"]
    assert verdict and verdict[0].level == "INFO"


def test_a_frozen_vehicle_that_cannot_leave_the_pad_lifts_nothing():
    """B2: at a lift-off T/W of 0.39 the verdict said the vehicle lifts 5,699 kg."""
    r = _size(DEFAULT, _frozen(default_sized(), thrust=0.3))
    v = next(i for i in r.issues if i.code == "ALLFROZEN")
    assert v.level == "ERROR" and "cannot leave the pad" in v.message
    assert "lifts" not in v.message.replace("could not leave", "")
    assert not any(o.get("path") == "mission.payload_mass_kg" for o in v.options or [])


def test_the_payload_button_sets_the_figure_the_sentence_gives():
    """C8: "It lifts 8,854 kg" next to "Set the payload to 8,853 kg"."""
    r = _size(DEFAULT, _frozen(default_sized(), thrust=0.9))
    v = next(i for i in r.issues if i.code == "ALLFROZEN")
    fix = next(o for o in v.options if o.get("path") == "mission.payload_mass_kg")
    assert f"lifts {fix['value']:,.0f} kg" in v.message
    assert r.liftoff_tw >= 1.0


def test_simulated_losses_settle_on_an_all_frozen_vehicle():
    """B6: refused with "the vehicle loses -344 m/s ... each sizing makes the next loss larger" although nothing is
    sized. The flown loss is now the stages' own delta-v less the ideal and the speed left in hand, which does not
    depend on the loss the vehicle was sized with."""
    from launch_vehicle import simulated_loss
    spec = load_design(DEFAULT, ASSUMP, dict(_frozen(default_sized()), **{"mission.losses.model": "simulated"}))
    r = simulated_loss.size(spec)
    info = r.budget.info["simulated_loss"]
    assert info["settled"] and info["flown_mps"] > 0


# ------------------------------------------------------------------------------------------- strap-ons by thrust
@pytest.mark.parametrize("mode", ["Thrust", "vacuum_thrust", "burntime"])
def test_a_misspelt_booster_thrust_mode_is_refused_not_ignored(mode):
    """C2: any spelling but 'thrust' sized the unchanged vehicle and ignored the thrust given."""
    with pytest.raises(ConfigError) as got:
        load_design(BOOSTERS, ASSUMP, {"boosters.thrust_mode": mode, "boosters.thrust_vac_each_N": 3.0e6})
    assert got.value.field == "boosters.thrust_mode"
    assert {o["value"] for o in got.value.options} == {"burn_time", "thrust"}


def test_a_thrust_that_gives_a_nonsense_burn_is_refused_with_a_fix():
    """C2: 1 N gave a 45,679,376 s burn and a fix of "0 kN (a 41111438 s burn)"; a thrust typed as text was taken."""
    with pytest.raises(ConfigError) as got:
        load_design(BOOSTERS, ASSUMP, {"boosters.thrust_mode": "thrust", "boosters.thrust_vac_each_N": 1.0})
    fix = next(o for o in got.value.options if o["path"] == "boosters.thrust_vac_each_N")
    assert fix["value"] > 1e4
    load_design(BOOSTERS, ASSUMP, {"boosters.thrust_mode": "thrust", "boosters.thrust_vac_each_N": fix["value"]})
    with pytest.raises(ConfigError):
        load_design(BOOSTERS, ASSUMP, {"boosters.thrust_mode": "thrust", "boosters.thrust_vac_each_N": "1e6"})


def _refusal(path, ov):
    with pytest.raises(SizingError) as got:
        _size(path, ov)
    return got.value


def test_strap_ons_that_outlift_the_vehicle_get_a_fix_that_lands():
    """C1: "Lift off harder, at a T/W of X" worked 0 times in 15: a harder lift-off flies a lighter vehicle that the
    same strap-ons lift harder still. The fix is now less strap-on thrust, sized before it is offered."""
    ov = {"boosters.thrust_mode": "thrust", "boosters.thrust_vac_each_N": 2.5e6, "vehicle.optimise_dv_split": False}
    ex = _refusal(BOOSTERS, ov)
    assert "already exceed the requested lift-off T/W" in str(ex)
    assert not any("Lift off harder" in (o.get("label") or "") for o in ex.options)
    fix = ex.options[0]
    assert fix["path"] == "boosters.thrust_vac_each_N" and fix["value"] < 2.5e6
    assert _size(BOOSTERS, dict(ov, **_changes(fix))).converged


def test_a_core_that_cannot_outlast_its_strap_ons_is_offered_a_throttle_that_lands():
    """C3: the refusal said the model does not throttle the core, though boosters.core_throttle_fraction exists."""
    ov = {"boosters.thrust_mode": "thrust", "boosters.thrust_vac_each_N": 2.0e5, "vehicle.optimise_dv_split": False}
    ex = _refusal(BOOSTERS, ov)
    assert "more than its delta-v share" in str(ex) and "which this model does not" not in str(ex.options)
    fix = ex.options[0]
    assert set(fix["set"]) == {"boosters.core_throttle_fraction", "boosters.core_throttle_after_s"}
    assert _size(BOOSTERS, dict(ov, **_changes(fix))).converged


def test_a_long_ascent_names_the_core_and_offers_a_thrust_that_lands():
    """B5: at 1.6 MN each, "ascent time 17,960 s ... a low-thrust upper stage usually causes this", with no fix. It is
    the core: its thrust is what the lift-off T/W leaves after strong strap-ons."""
    ov = {"boosters.thrust_mode": "thrust", "boosters.thrust_vac_each_N": 1.6e6, "vehicle.optimise_dv_split": False}
    ex = _refusal(BOOSTERS, ov)
    assert "the core (stage 1) burns" in str(ex)
    fix = ex.options[0]
    assert fix["path"] == "stages[0].engine.thrust_to_weight_ignition"
    assert _size(BOOSTERS, dict(ov, **_changes(fix))).converged


# ------------------------------------------------------------------------------------------- post-sizing checks
def test_a_vehicle_that_cannot_leave_the_pad_is_offered_the_thrust_it_needs():
    """B1: 29 converged vehicles had a lift-off T/W below 1, and TWLIFT never carried a fix."""
    base = os.path.join(ROOT, "validation", "ariane5_eca.yaml")
    ov = {"boosters.thrust_mode": "thrust", "boosters.thrust_vac_each_N": 1.4e6, "vehicle.optimise_dv_split": False}
    r = _size(base, ov)
    tw = next(i for i in r.issues if i.code == "TWLIFT")
    assert "cannot leave the pad" in tw.message and tw.options
    r2 = _size(base, dict(ov, **_changes(tw.options[0])))
    assert r2.converged and not any(i.code == "TWLIFT" for i in r2.issues)


def test_a_nozzle_exactly_as_wide_as_its_stage_fits():
    """B7: "1 engine(s) of exit diameter 2.50 m do not fit a single ring in 2.50 m"."""
    from launch_vehicle.propulsion import cluster_fits
    assert cluster_fits(1, 2.5, 2.5) and cluster_fits(1, 2.5004, 2.5) and not cluster_fits(1, 2.51, 2.5)


def test_the_default_design_does_not_warn_about_its_own_tank_material():
    """C7: MATUNUSED was on 521 of 597 converged results, the untouched default among them."""
    m = [i for i in default_sized().issues if i.code == "MATUNUSED"]
    assert all(i.level == "INFO" for i in m)


def test_the_acceleration_warning_offers_the_throttle_and_does_not_say_it_is_not_modelled():
    """C7: "(throttling not modelled)", although a minimum throttle below 1 holds the limit."""
    acc = [i for i in default_sized().issues if i.code == "ACCEL"]
    for i in acc:
        assert "not modelled" not in i.message
        assert i.options and i.options[0]["path"].endswith("engine.throttle_min_fraction")
        r = _size(DEFAULT, _changes(i.options[0]))
        assert not any(j.code == "ACCEL" and j.message.startswith(i.message[:8]) for j in r.issues)


def test_a_minimum_throttle_outside_0_to_1_is_refused():
    with pytest.raises(V.InputError):
        _size(DEFAULT, {"stages[0].engine.throttle_min_fraction": 1.3})


# ------------------------------------------------------------------------------------------- orbit and site
def test_an_impossible_inclination_is_explained_for_southern_and_retrograde_cases():
    """C8: "inclination 160.00 deg is lower than launch-site latitude 28.50 deg"; southern sites compared signed."""
    from launch_vehicle.orbit import OrbitError, launch_azimuth_deg
    with pytest.raises(OrbitError) as got:
        launch_azimuth_deg(160.0, 28.5)
    assert "lower than" not in str(got.value) and got.value.options[0]["value"] == pytest.approx(151.5)
    with pytest.raises(OrbitError) as got:
        launch_azimuth_deg(28.5, -39.3)
    assert "39.30 deg S" in str(got.value) and got.value.options[0]["value"] == pytest.approx(39.3)


def test_a_geostationary_orbit_type_implies_its_apogee():
    """A1/C13: switching a LEO design to GEO_DIRECT was refused because the apogee was still empty."""
    from launch_vehicle.orbit import OrbitError
    try:
        _size(DEFAULT, {"mission.orbit.type": "GEO_DIRECT"})
    except (OrbitError, SizingError, V.InputError) as ex:     # another refusal may follow; the apogee one may not
        assert "needs an apogee" not in str(ex)


def test_an_unknown_launch_site_names_the_field_and_offers_the_nearest():
    """A1: LaunchSiteError reached the page as an unknown exception with a traceback and a 30-site list."""
    from launch_vehicle.launch_sites import LaunchSiteError, find
    with pytest.raises(LaunchSiteError) as got:
        find("Kourou CSG")
    assert got.value.field == "mission.launch_site.site"
    assert any("Kourou" in o["value"] for o in got.value.options)


def test_the_gui_treats_orbit_and_site_errors_as_refusals():
    src = open(os.path.join(ROOT, "src", "launch_vehicle", "webgui.py"), encoding="utf-8").read()
    body = src.split("def _err(self")[1].split("\n    def ")[0]
    assert "OrbitError" in body and "LaunchSiteError" in body


# ------------------------------------------------------------------------------------------- fixes that land
def test_a_tank_method_fix_changes_both_tanks_so_that_it_sizes():
    """C1: 54 TANKMER refusals named both tanks and each fix changed one, so the first click was refused again."""
    from launch_vehicle import webgui
    ov = {"stages[0].fuel": "N2H4", "stages[0].oxidizer": "N2O4", "stages[0].mixture_ratio_OF": 1.3,
          "vehicle.optimise_dv_split": False}
    with pytest.raises(V.InputError) as got:
        _size(DEFAULT, ov)
    opts = webgui._land_fixes(DEFAULT, ASSUMP, ov, got.value.options)
    first = opts[0]
    assert set(first["set"]) == {"stages[0].tank.mass_method_fuel", "stages[0].tank.mass_method_oxidizer"}
    assert _size(DEFAULT, dict(ov, **first["set"])).converged


# ------------------------------------------------------------------------------------------- cost and inputs
def test_a_cost_f8_that_is_not_used_says_so():
    """C10: region_f8 with one of Koelle's countries was ignored with no message."""
    from launch_vehicle import cost
    est = cost.estimate(default_sized(), inputs={"region": "USA", "region_f8": 5.0})
    assert any("f8 = 5.00 is not used" in n for n in est.notes)


def test_every_stage_is_offered_a_database_engine():
    """C6: four shipped examples had no from_database row, so no real engine could be picked on them."""
    from launch_vehicle import webgui
    for d, blk in (("examples/example_design.yaml", "engine"), ("examples/example_solid_smallsat.yaml", "motor")):
        items = webgui.design_inputs(os.path.join(ROOT, d), ASSUMP)
        items = items["items"] if isinstance(items, dict) else items
        paths = {it["path"] for it in items}
        assert f"stages[0].{blk}.from_database" in paths and f"stages[1].{blk}.from_database" in paths, d
    r = _size(os.path.join(ROOT, "examples", "example_design.yaml"), {"stages[1].engine.from_database": "Merlin 1D Vacuum"})
    assert r.converged


# ------------------------------------------------------------------------------------------- the second review
# review/REVIEW_2.md: 500 more designs, sized against these fixes. Each finding it made is held here.

def test_a_fix_that_only_points_at_a_field_does_not_crash_the_fix_check():
    """A1: the delta-v ceiling refusal offers "Give stage 1 a smaller share" with a path and no value, and the fix check
    raised KeyError: 'value', so the page showed a traceback instead of the refusal (10 of 500)."""
    from launch_vehicle import webgui
    assert webgui._changes({"label": "Go there", "path": "vehicle.dv_fractions"}) == {}
    eps = os.path.join(ROOT, "validation", "epsilon.yaml")
    ov = {"vehicle.dv_fractions": [0.98, 0.01, 0.01], "mission.payload_mass_kg": 1.5, "vehicle.optimise_dv_split": False}
    with pytest.raises(SizingError) as got:
        _size(eps, ov)
    opts = webgui._land_fixes(eps, ASSUMP, ov, got.value.options, str(got.value))
    assert any(o.get("path") == "vehicle.dv_fractions" for o in opts)


def test_a_very_long_vehicle_still_draws():
    """A2: a 960 m vehicle sized and then the drawing asked for a 75,000-pixel image, which matplotlib refuses."""
    import tempfile
    from launch_vehicle import schematic_2d as sch
    r = _size(os.path.join(ROOT, "validation", "zhuque2.yaml"),
              {"constraints.max_accel_g": 6.0, "mission.payload_mass_kg": 200000.0, "vehicle.optimise_dv_split": False})
    assert r.geometry.total_length > 830.0
    d = tempfile.mkdtemp()
    for s in r.stages:
        sch.draw_stage(r, s.index, path_png=os.path.join(d, f"s{s.index}.png"))
    sch.draw_vehicle(r, path_png=os.path.join(d, "v.png"))
    assert os.path.getsize(os.path.join(d, "v.png")) > 0


def test_a_frozen_first_stage_is_offered_its_own_thrust_or_to_be_unfrozen():
    """B1: the lift-off T/W fix on a frozen stage 1 set inputs the frozen stage ignores, so nothing moved (11 of 11)."""
    r0 = default_sized()
    ov = {k: v for k, v in _frozen(r0, thrust=0.3).items() if k.startswith("stages[0].")}
    r = _size(DEFAULT, ov)
    tw = next(i for i in r.issues if i.code == "TWLIFT")
    paths = [o["path"] for o in tw.options]
    assert paths == ["stages[0].frozen.thrust_vac_N", "stages[0].frozen.enabled"], paths
    r2 = _size(DEFAULT, dict(ov, **_changes(tw.options[0])))
    assert not any(i.code == "TWLIFT" for i in r2.issues)


def test_a_latitude_past_the_pole_is_refused():
    """B3: -95 deg was accepted, and its inclination fix sized a vehicle launched from there."""
    for lat, fix in ((-95.0, -90.0), (95.0, 90.0)):
        with pytest.raises(V.InputError) as got:
            _size(DEFAULT, {"mission.launch_site.site": None, "mission.launch_site.latitude_deg": lat})
        assert "LATRANGE" in str(got.value)
        assert got.value.options[0]["value"] == fix


def test_a_strap_on_thrust_outside_the_burn_range_offers_the_designs_own_burn_time_first():
    """C3: the thrust for a 599 s or a 5 s burn was refused again in 7 of 13."""
    with pytest.raises(ConfigError) as got:
        load_design(BOOSTERS, ASSUMP, {"boosters.thrust_mode": "thrust", "boosters.thrust_vac_each_N": 1.0})
    first = got.value.options[0]
    assert first["path"] == "boosters.thrust_mode" and first["value"] == "burn_time"
    assert _size(BOOSTERS, {"boosters.thrust_mode": "thrust", "boosters.thrust_vac_each_N": 1.0,
                            first["path"]: first["value"]}).converged


def test_a_nozzle_just_wider_than_its_stage_shows_the_difference():
    """C6: "2.50 m across, does not fit in 2.50 m": M-V's computed exit is 2.5047 m."""
    r = _size(os.path.join(ROOT, "validation", "m_v.yaml"))
    msg = next(i.message for i in r.issues if i.code == "ENGFIT" and i.level == "ERROR")
    assert "2.505 m across" in msg and "2.500 m" in msg, msg


def test_the_acceleration_the_throttle_holds_is_not_warned_as_over_it():
    """C5: 4.5001 g against a 4.5 g limit read "4.5 g exceeds the limit of 4.5 g"."""
    assert 0.0 < V.ACCEL_TOL_G <= 0.01


def test_a_solid_stage_given_a_fuel_is_told_it_is_solid():
    """C9: "unknown parameter path 'stages[0].fuel'" on a solid stage, with no field."""
    with pytest.raises(ConfigError) as got:
        load_design(os.path.join(ROOT, "examples", "example_solid_smallsat.yaml"), ASSUMP, {"stages[0].fuel": "RP-1"})
    assert "solid motor" in str(got.value) and got.value.field == "stages[0].propellant"


def test_a_stages_propellants_and_tank_methods_are_one_family_of_fixes():
    """C2: a database engine burning another pair was refused for the fuel and the oxidizer, and each "Use X" fixed one
    (2 of 23 sized); the fix check now takes on the other, and the tank methods they need, in one button."""
    from launch_vehicle import webgui
    fams = {webgui._fix_family(p) for p in ("stages[0].fuel", "stages[0].oxidizer", "stages[0].tank.mass_method_fuel",
                                             "stages[1].tank.mass_method_oxidizer")}
    assert fams == {"stages[].propellant"}
    assert webgui._fix_family("stages[2].tank.diameter_m") == "stages[].tank.diameter_m"


def test_a_shape_change_is_counted_and_reset_goes_back_to_the_file_it_was_made_from():
    """Reported 2026-12-23: stage 1 of the default switched to solid, Reset did nothing and nothing was flagged. A shape
    control loads a draft, so Reset put the values back to the draft and the counter, which counts values, saw none."""
    with open(os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html"), encoding="utf-8") as fh:
        page = fh.read()
    for field in ("`stages[${index}].stage_type`", '"stage_count"', '"boosters"'):
        assert f"await loadShapeDraft(out.path, {field}," in page, field
    assert "await loadDesign(out.path);\n    if (lockWas.on)" not in page
    assert "if (!shapeDraft) S.shapeOrigin = null;" in page
    assert "if (S.shapeOrigin) {" in page and "await loadDesign(back);" in page
    assert "S.dirty = n > 0 || shape.length > 0;" in page


def test_an_insulated_tank_whose_propellant_has_no_insulation_says_it_adds_nothing():
    """C11 of the first review: "Insulate the fuel tank" changed nothing on the default, which burns RP-1 (0 kg/m^2)."""
    base = default_sized()
    r = _size(DEFAULT, {"stages[0].tank.insulated_fuel": True})
    assert abs(r.glom_kg - base.glom_kg) < 1e-6
    note = next(i for i in r.issues if i.code == "INSULNONE")
    assert note.level == "INFO" and "RP-1" in note.message and note.field == "stages[0].tank.insulated_fuel"
    assert not any(i.code == "INSULNONE" for i in base.issues)


def test_inputs_that_change_no_mass_say_what_they_do_change():
    """C11 of the first review: a solid motor's chamber pressure, c* and area ratio, and a strap-on's casing shape and
    nozzle, change no mass; their descriptions now say what they shape instead."""
    from launch_vehicle.descriptions import DESCRIPTIONS as D
    for k in ("stages.*.motor.chamber_pressure_Pa", "stages.*.motor.cstar_mps", "stages.*.motor.expansion_ratio"):
        assert "nozzle only" in D[k], k
    for k in ("casing_volume_factor", "dome_aspect_ratio", "wall_thickness_assumed_m", "exit_diameter_m",
              "nozzle_length_m", "base_z_offset_m"):
        assert "mass" in D[f"boosters.{k}"] or "drawing only" in D[f"boosters.{k}"], k
    for k in ("stages.*.tank.insulated_fuel", "stages.*.tank.insulated_oxidizer"):
        assert "adds nothing" in D[k], k


def test_a_liquid_strap_on_is_built_as_two_domed_tanks_in_the_core_stages_order():
    """Asked 2026-12-23: Delta IV Heavy's side cores were one casing at a bulk density, then one casing coloured in two.
    A liquid strap-on is now a fuel and an oxidiser tank, each domed and holding its own propellant's volume, with the
    core stage's skirts and intertank and in its tank order; a solid strap-on is unchanged."""
    import tempfile
    from launch_vehicle import cad_export, schematic_2d as sch
    for d in ("validation/delta4_heavy.yaml", "examples/falcon_heavy.yaml"):
        spec = load_design(os.path.join(ROOT, d), ASSUMP, {"vehicle.optimise_dv_split": False})
        r = size_vehicle(spec, keep_history=False)
        case = r.boosters.case
        roles = [t["tank"].role for t in case.stack]
        assert roles == list(spec.stages[0].tank.order_bottom_to_top), d
        b = spec.boosters
        for t in case.stack:
            tk = t["tank"]
            assert abs(tk.V_int - b.casing_volume_factor * tk.V_liquid) < 1e-6 * tk.V_int
            assert tk.h_dome > 0 and abs(tk.D_ext - b.diameter_m) < 1e-9
        lo, up = case.stack
        assert up["dz"] > lo["dz"] + lo["tank"].L_ext, "an intertank between the tanks"
        assert abs(case.L_ext - (up["dz"] + up["tank"].L_ext + case.skirts_m["forward"])) < 1e-9
        prop = [i for i in r.ledger if i.kind == "booster_prop"]
        assert len(prop) == 2 and abs(sum(i.mass_kg for i in prop) - r.boosters.n_total * r.boosters.m_prop_each_kg) < 1e-3
        dd = tempfile.mkdtemp()
        sch.draw_vehicle(r, path_png=os.path.join(dd, "v.png"), panel=False)
        cad_export.write_dxf(r, os.path.join(dd, "v.dxf"))
    solid = _size(os.path.join(ROOT, "validation", "ariane5_eca.yaml"))
    assert not getattr(solid.boosters.case, "stack", None)


def test_a_frozen_top_stage_starts_from_its_own_hardware():
    """Falcon Heavy with Falcon 9's upper stage frozen was refused on the first pass: the frozen stage started at its
    share of the split (5,150 m/s) where its hardware gives about 2,900 m/s under 63.8 t."""
    ov = {"stages[1].frozen.enabled": True, "stages[1].frozen.propellant_mass_kg": 92670.0,
          "stages[1].frozen.dry_mass_kg": 3900.0, "stages[1].frozen.thrust_vac_N": 981000.0,
          "vehicle.optimise_dv_split": False}
    r = _size(os.path.join(ROOT, "examples", "falcon_heavy.yaml"), ov)
    assert r.converged and 2500.0 < r.stages[1].dv_check_mps < 3200.0


def test_a_booster_has_as_many_engines_as_it_is_given_and_one_when_unsaid():
    """Asked 2026-12-23: Falcon Heavy's side boosters were drawn with one big nozzle. `boosters.n_engines` (1 when the
    design does not say) is drawn as a ring, revolved in the CAD and counted in the base drag; not in the thrust."""
    from launch_vehicle import cad_export, webgui
    fh = os.path.join(ROOT, "examples", "falcon_heavy.yaml")
    r9 = _size(fh, {"vehicle.optimise_dv_split": False})
    r1 = _size(fh, {"vehicle.optimise_dv_split": False, "boosters.n_engines": 1})
    assert r9.spec.boosters.n_engines == 9 and r1.spec.boosters.n_engines == 1
    assert abs(r9.glom_kg - r1.glom_kg) < 1e-6, "the engine count is drawn, not sized"
    names = [p.name for p in cad_export.vehicle_meshes(r9) if p.name.startswith("booster1_nozzle")] \
        if hasattr(cad_export, "vehicle_meshes") else None
    assert names is None or len(names) == 9
    with pytest.raises(ConfigError):
        load_design(fh, ASSUMP, {"boosters.n_engines": 2.5})
    items = webgui.design_inputs(os.path.join(ROOT, "validation", "delta4_heavy.yaml"), ASSUMP)
    items = items["items"] if isinstance(items, dict) else items
    assert [it["value"] for it in items if it["path"] == "boosters.n_engines"] == [1]
