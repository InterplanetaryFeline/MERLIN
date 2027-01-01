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
@pytest.mark.parametrize("mode", ["thrusts", "vacuum_thrust", "burntime"])
def test_a_misspelt_booster_thrust_mode_is_refused_not_ignored(mode):
    """C2: any spelling but 'thrust' sized the unchanged vehicle and ignored the thrust given. Capitals are no longer a
    misspelling: "Thrust" is the thrust mode since REVIEW_8 (REVIEW_3 C7), as test_a_booster_thrust_mode_in_capitals_*
    holds."""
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
    # the refusal body is built by error_body, which _err and the background sizing both use (2026-12-29)
    assert "self._send(code, error_body(ex))" in src.split("def _err(self")[1].split("\n    def ")[0]
    body = src.split("def error_body(")[1].split("\ndef ")[0]
    from launch_vehicle import webgui
    from launch_vehicle.orbit import OrbitError
    from launch_vehicle.launch_sites import LaunchSiteError
    assert "OrbitError" in body and "LaunchSiteError" in body
    assert webgui.error_body(OrbitError("bad orbit"))["trace"] is None
    assert webgui.error_body(LaunchSiteError("bad site"))["trace"] is None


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
    # since review round 45 (F4) the fix is the highest latitude that reaches the default's 28.5 deg orbit, not the pole
    for lat, fix in ((-95.0, -28.5), (95.0, 28.5)):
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
    """C6: "2.50 m across, does not fit in 2.50 m": M-V's computed exit is 2.5047 m. That is with its adapter cone kept on the
    upper stage (fairing.boattail = stage, the model until 2026-12-24); with the default boattail M-V is 2.2 % lighter and its
    nozzle fits, so the cone is put back here to keep the message's case. The split is pinned at the one the case had when
    this was written (0.205 / 0.315 / 0.480; re-derived since by tools/derive_splits.py), which is what makes the nozzle 2.5047 m."""
    r = _size(os.path.join(ROOT, "validation", "m_v.yaml"), {"fairing.boattail": "stage",
                                                             "vehicle.dv_fractions": [0.205, 0.315, 0.480]})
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
    assert "if (!shapeDraft) { S.shapeOrigin = null; S.shapeBack = []; }" in page   # round 44 added the put-back list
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


# ------------------------------------------------------------------------------------------- the third review
# review/REVIEW_3.md: 200 more designs. B1 and C3/C4 are held in tests/test_fairing_boattail.py.

def test_a_fix_taken_further_that_does_not_size_is_labelled_with_the_value_it_sets():
    """B2: "Shorten the booster burn to 108 s (taken further)" set 144 s: the label was the first step's."""
    from unittest import mock
    from launch_vehicle import webgui
    path = "boosters.burn_time_s"
    calls = []

    def fake_size(spec, keep_history=False):
        calls.append(spec)
        if len(calls) == 1:
            raise SizingError("booster burn too long", field=path,
                              options=[{"label": "Shorten the booster burn to 144 s", "path": path, "value": 144.0}])
        raise SizingError("something else entirely, later in the sizing")

    with mock.patch.object(webgui, "load_design", side_effect=lambda d, a, ov: ov), \
            mock.patch.object(webgui, "size_vehicle", side_effect=fake_size):
        out = webgui._land_fixes("d", "a", {}, [{"label": "Shorten the booster burn to 108 s", "path": path,
                                                 "value": 108.0}], "booster burn too long")
    assert out[0]["set"] == {path: 144.0}
    assert out[0]["label"].startswith("Shorten the booster burn to 144 s"), out[0]["label"]


def test_the_fix_check_sizes_with_the_split_optimiser_when_the_fix_turns_it_on():
    """C2: "Let MERLIN find a split that lands" was marked as not clearing the refusal: the check sized the design's own
    split, and run_sizing sizes the optimiser's."""
    from unittest import mock
    from launch_vehicle import webgui, optimization
    key = "vehicle.optimise_dv_split"

    def fake_size(spec, keep_history=False):
        if spec.get("optimised"):
            return None
        raise SizingError("stage 2 cannot close")

    with mock.patch.object(webgui, "load_design", side_effect=lambda d, a, ov: dict(ov)), \
            mock.patch.object(webgui, "size_vehicle", side_effect=fake_size), \
            mock.patch.object(optimization, "apply_optimum",
                              side_effect=lambda sp: (dict(sp, optimised=bool(sp.get(key))), None)):
        out = webgui._land_fixes("d", "a", {}, [{"label": "Let MERLIN find a split that lands", "path": key,
                                                 "value": True}], "stage 2 cannot close")
    assert not out[0].get("unlanded")
    assert "does not clear" not in (out[0].get("note") or "")


def test_a_vehicle_that_misses_orbit_when_flown_says_so_on_the_checks_tab():
    """C8: shipped Epsilon sized and fell short of orbit in the orbit check, and its issue list had no line for it."""
    from types import SimpleNamespace as NS
    from launch_vehicle import webgui
    one = [NS(index=1, tw_ignition=1.3, burn_time_s=150.0)]
    res = NS(issues=[], liftoff_tw=1.3, stages=one, spec=NS(mission={"loss_model": "edberg_costa"}))
    assert webgui.orbit_issue({"reached": True, "verdict": "reached"}, res) == []
    assert webgui.orbit_issue(None, res) == []
    short, = webgui.orbit_issue({"reached": False, "verdict": "short", "headline": "In orbit, but short."}, res)
    assert short["level"] == "WARNING" and short["code"] == "ORBITMISS" and "short" in short["message"]
    assert short["options"][0]["set"]["mission.losses.model"] == "simulated"
    sub, = webgui.orbit_issue({"reached": False, "verdict": "suborbital", "headline": "Not in orbit."}, res)
    assert sub["level"] == "ERROR"
    flown = NS(issues=[], liftoff_tw=1.3, stages=one, spec=NS(mission={"loss_model": "simulated"}))
    assert webgui.orbit_issue({"reached": False, "verdict": "suborbital", "headline": "x"}, flown)[0]["options"] is None


# ------------------------------------------------------------------------------------------- the fourth review
# review/REVIEW_4.md: 100 more designs.

def test_a_fix_that_flies_every_split_is_offered_unchecked_and_says_so():
    """B3: landing "optimise the split on the simulated flight" took 148 s and 217 s and used up the budget."""
    from types import SimpleNamespace as NS
    from unittest import mock
    from launch_vehicle import webgui
    spec = NS(optimise_dv=True, mission={"loss_model": "simulated"})
    o = {"label": "Optimise the split on losses from the simulated flight",
         "set": {"vehicle.optimise_dv_split": True, "mission.losses.model": "simulated"}}
    with mock.patch.object(webgui, "load_design", return_value=spec), \
            mock.patch.object(webgui, "size_vehicle", side_effect=AssertionError("sized")):
        out = webgui._land_fixes("d", "a", {}, [o], "refused")
    assert "not checked" in out[0]["note"]


def test_a_fix_past_the_checking_budget_says_it_was_not_checked():
    """B3: "Make the stage expendable" went out unchecked after the budget, with no note, and was refused."""
    from unittest import mock
    from launch_vehicle import webgui
    with mock.patch.object(webgui, "LAND_FIXES_BUDGET_S", -1.0), \
            mock.patch.object(webgui, "size_vehicle", side_effect=AssertionError("sized")):
        out = webgui._land_fixes("d", "a", {}, [{"label": "Make the stage expendable", "path": "x", "value": 1}], "r")
    assert "time for checking fixes ran out" in out[0]["note"]


def test_a_stage_too_weak_to_fly_is_offered_thrust_not_a_new_split():
    """B4: ORBITMISS offered the split optimiser on the simulated flight where stage 2 lit at a T/W of 0.17-0.28;
    it was refused in 7 of 7."""
    from types import SimpleNamespace as NS
    from launch_vehicle import webgui
    st2 = NS(index=2, is_solid=False, frozen=None, engine=NS(tw_ignition=0.2, thrust_vac_per_engine_N=None))
    res = NS(issues=[], liftoff_tw=1.3,
             stages=[NS(index=1, tw_ignition=1.3, burn_time_s=150.0), NS(index=2, tw_ignition=0.2, burn_time_s=1800.0)],
             spec=NS(mission={"loss_model": "edberg_costa"}, stages=[NS(index=1), st2]))
    oc = {"reached": False, "verdict": "no_ascent", "headline": "The ascent did not close: no steering brings it level",
          "diagnosis": ["why it did not close: stage 2 ignites at a thrust-to-weight of 0.20"]}
    iss, = webgui.orbit_issue(oc, res)
    assert [o["path"] for o in iss["options"]] == ["stages[1].engine.thrust_to_weight_ignition"]
    assert iss["field"] == "stages[1].engine.thrust_to_weight_ignition"
    assert "Why it did not close" in iss["message"]


def test_the_orbit_miss_message_starts_its_sentences_in_capitals():
    """C2 (REVIEW_4): "...does not reach orbit. no steering brings..." """
    from types import SimpleNamespace as NS
    from launch_vehicle import webgui
    res = NS(issues=[], liftoff_tw=1.3, stages=[NS(index=1, tw_ignition=1.3, burn_time_s=150.0)],
             spec=NS(mission={"loss_model": "edberg_costa"}, stages=[NS(index=1)]))
    iss, = webgui.orbit_issue({"reached": False, "verdict": "no_ascent", "headline": "",
                               "status": "no steering brings the vehicle level"}, res)
    assert "orbit. No steering" in iss["message"]


# ------------------------------------------------------------------------------------------- the fifth review
# review/REVIEW_5.md: 100 more designs. A2's drag table is held in tests/test_error_fixes.py (DRAGMODEL).

def test_an_override_under_a_block_the_design_does_not_have_is_refused_not_a_key_error():
    """A1: mission.wind.kind on a design with no wind block raised KeyError: 'wind' through run_sizing (2 of 2). The wind
    block is created since 2026-12-26 (review/REVIEW_20.md B3); an unknown leaf under it is still refused, not a KeyError."""
    with pytest.raises(ConfigError, match="unknown parameter path 'mission.wind.speed'"):
        load_design(os.path.join(ROOT, "examples", "example_solid_smallsat.yaml"), ASSUMP, {"mission.wind.speed": "x"})


def test_a_switch_to_pressure_feed_is_cleared_by_one_button():
    """C1: two FEED refusals (the tank method, the tank pressure), each fix clearing one: 0 of 10 sized in 5 of 5."""
    ov = {"stages[1].engine.feed_system": "pressure_fed"}
    with pytest.raises(V.InputError) as got:
        V.validate_spec(load_design(DEFAULT, ASSUMP, ov))
    feed = [o for o in got.value.options if "pressure_vessel" in str(o.get("set"))]
    assert feed and all(any("pressure_" in k and k.endswith("_Pa") for k in o["set"]) for o in feed), feed
    try:
        V.validate_spec(load_design(DEFAULT, ASSUMP, dict(ov, **feed[0]["set"])))
        left = ""
    except V.InputError as ex:
        left = str(ex)
    assert "FEED" not in left, left


def test_a_frozen_upper_stage_too_weak_to_fly_is_offered_its_own_thrust_or_to_be_unfrozen():
    """B2: only stage-1 fixes were offered when the frozen stage 2 was the one named as too weak."""
    from types import SimpleNamespace as NS
    from launch_vehicle import webgui
    st2 = NS(index=2, is_solid=False, frozen={"thrust_vac_N": 100e3}, engine=NS(tw_ignition=None))
    res = NS(issues=[], liftoff_tw=1.3,
             stages=[NS(index=1, tw_ignition=1.3, burn_time_s=150.0), NS(index=2, tw_ignition=0.25, burn_time_s=900.0)],
             spec=NS(mission={"loss_model": "edberg_costa"}, stages=[NS(index=1), st2]))
    iss, = webgui.orbit_issue({"reached": False, "verdict": "suborbital", "headline": "Not in orbit."}, res)
    paths = [o["path"] for o in iss["options"]]
    assert paths == ["stages[1].frozen.thrust_vac_N", "stages[1].frozen.enabled"]
    assert iss["options"][0]["value"] == 200e3


# ------------------------------------------------------------------------------------------- the sixth review
# review/REVIEW_6.md: 100 more designs. A1's drag inputs are held in tests/test_error_fixes.py (DRAGMODEL).

def test_a_fix_whose_sizing_does_not_converge_says_so():
    """C2: a fix that sized to a diverged result (204,633 m long, T/W 0.00) was shown as landing, with no note."""
    from types import SimpleNamespace as NS
    from unittest import mock
    from launch_vehicle import webgui
    with mock.patch.object(webgui, "load_design", side_effect=lambda d, a, ov: dict(ov)), \
            mock.patch.object(webgui, "size_vehicle", return_value=NS(converged=False, status="diverged")):
        out = webgui._land_fixes("d", "a", {}, [{"label": "Pressure-fed tanks", "path": "x", "value": 1}], "refused")
    assert "does not converge" in out[0]["note"]


def test_unfreezing_a_stage_too_weak_to_fly_also_gives_it_thrust():
    """B2: "Unfreeze stage 2" sized the stage back to its own low ignition T/W, and stayed no_ascent in 3 of 3."""
    from types import SimpleNamespace as NS
    from launch_vehicle import webgui
    st2 = NS(index=2, is_solid=False, frozen={"thrust_vac_N": 100e3}, engine=NS(tw_ignition=0.25))
    fixes = webgui._upper_thrust_fix(st2, NS(index=2, tw_ignition=0.25, burn_time_s=900.0))
    un = fixes[-1]["set"]
    assert un == {"stages[1].frozen.enabled": False,
                  "stages[1].engine.thrust_to_weight_ignition": webgui.UPPER_TW_FIX}


def test_beside_the_split_search_the_weakest_upper_stage_is_offered_thrust():
    """B1: where the split search is refused (every split leaves stage 2 too weak, CZ-12), it was the only offer."""
    from types import SimpleNamespace as NS
    from launch_vehicle import webgui
    st2 = NS(index=2, is_solid=False, frozen=None, engine=NS(tw_ignition=0.4, thrust_vac_per_engine_N=None))
    res = NS(issues=[], liftoff_tw=1.3,
             stages=[NS(index=1, tw_ignition=1.3, burn_time_s=150.0), NS(index=2, tw_ignition=0.4, burn_time_s=400.0)],
             spec=NS(mission={"loss_model": "edberg_costa"}, stages=[NS(index=1), st2]))
    from unittest import mock
    # stage 1 sized by its T/W: the split search goes with the T/W search (round 30); with a typed stage-1 thrust it is
    # not offered beside a thrust fix, test_r30_the_split_search_is_offered_with_the_thrust_to_weight_only_...
    with mock.patch("launch_vehicle.optimization.tw_stages", return_value=[0]):
        iss, = webgui.orbit_issue({"reached": False, "verdict": "suborbital", "headline": "Not in orbit."}, res)
    assert [o.get("path") or sorted(o["set"]) for o in iss["options"]] == [
        "stages[1].engine.thrust_to_weight_ignition",
        ["mission.losses.model", "vehicle.optimise_dv_split", "vehicle.optimise_thrust_to_weight"]]


def test_an_unknown_stage_is_named_as_the_input_register_spells_it():
    """C3 (REVIEW_6): stages[5] was written 'stages.5' and called a block."""
    with pytest.raises(ConfigError) as got:
        load_design(DEFAULT, ASSUMP, {"stages[5].engine.isp_vac_s": 300.0})
    assert "no stages[5]" in str(got.value) and "block" not in str(got.value)


def test_no_shipped_engine_is_named_for_propellants_it_does_not_burn():
    """C1 (REVIEW_6): 33 stages in 19 shipped designs were labelled "Generic LOX/RP-1 ... engine" on LH2, A-50, UDMH
    and methane stages, into the reports and the KSP part names."""
    import glob
    import yaml
    bad = []
    for f in sorted(glob.glob(os.path.join(ROOT, "validation", "*.yaml")) + glob.glob(os.path.join(ROOT, "examples", "*.yaml"))):
        with open(f, encoding="utf-8") as fh:
            doc = yaml.safe_load(fh)
        for i, st in enumerate(doc.get("stages") or []):
            leaf = lambda x: x.get("v") if isinstance(x, dict) else x          # noqa: E731
            nm = str(leaf((st.get("engine") or {}).get("name")) or "")
            fu = str(leaf(st.get("fuel")) or "")
            if nm.startswith("Generic LOX/RP-1") and fu != "RP-1":
                bad.append((os.path.basename(f), i, nm, fu))
    assert not bad, bad


# ------------------------------------------------------------------------------------------- the seventh review
def test_unfreezing_a_weak_stage_that_sets_its_thrust_per_engine_raises_each_engine():
    """B1 (REVIEW_7): the combined unfreeze appeared only for a stage set by its T/W; all four frozen cases set their
    thrust per engine and got the plain unfreeze, which reached orbit 0 times in 4."""
    from types import SimpleNamespace as NS
    from launch_vehicle import webgui
    st2 = NS(index=2, is_solid=False, frozen={"thrust_vac_N": 100e3},
             engine=NS(tw_ignition=None, thrust_vac_per_engine_N=50e3, n_engines=2))
    fixes = webgui._upper_thrust_fix(st2, NS(index=2, tw_ignition=0.25, burn_time_s=900.0))
    assert fixes[-1]["set"] == {"stages[1].frozen.enabled": False, "stages[1].engine.thrust_vac_per_engine_N": 100e3}


# ------------------------------------------------------------------------------------------- the eighth review
def test_the_delta_v_ceiling_refusal_offers_a_split_that_sizes():
    """REVIEW_3 C5, open to REVIEW_8: "Give stage 1 a smaller share" named the field and set nothing."""
    ov = {"vehicle.dv_fractions": [0.97, 0.03], "vehicle.optimise_dv_split": False}
    with pytest.raises(SizingError) as got:
        _size(DEFAULT, ov)
    o = next(o for o in got.value.options if o.get("path") == "vehicle.dv_fractions")
    assert abs(sum(o["value"]) - 1.0) < 1e-9 and o["value"][0] < 0.97
    assert _size(DEFAULT, dict(ov, **{"vehicle.dv_fractions": o["value"]})).converged


def test_a_booster_thrust_mode_in_capitals_is_the_mode_it_names():
    """REVIEW_3 C7, open to REVIEW_8: "Thrust" was refused, and its fix switched to the burn-time mode."""
    from launch_vehicle.config_io import _booster_thrust_mode
    assert _booster_thrust_mode({"thrust_mode": " Thrust "}) == "thrust"
    assert _booster_thrust_mode({"thrust_mode": "BURN_TIME"}) == "burn_time"
    assert _booster_thrust_mode({}) == "burn_time"


def test_two_weak_causes_get_one_button_for_both():
    """REVIEW_8: a weak upper stage and a weak lift-off got separate buttons, neither reaching orbit alone."""
    from types import SimpleNamespace as NS
    from unittest import mock
    from launch_vehicle import webgui, validation
    st2 = NS(index=2, is_solid=False, frozen=None, engine=NS(tw_ignition=0.2, thrust_vac_per_engine_N=None))
    res = NS(issues=[], liftoff_tw=0.9,
             stages=[NS(index=1, tw_ignition=0.9, burn_time_s=150.0), NS(index=2, tw_ignition=0.2, burn_time_s=1800.0)],
             spec=NS(mission={"loss_model": "edberg_costa"},
                     stages=[NS(index=1, is_solid=False, engine=NS(tw_ignition=0.9)), st2]))
    lift = [{"label": "Lift off at a T/W of 1.20", "path": "stages[0].engine.thrust_to_weight_ignition", "value": 1.2}]
    with mock.patch.object(validation, "_twlift_fixes", return_value=lift):
        iss, = webgui.orbit_issue({"reached": False, "verdict": "no_ascent", "headline": "x"}, res)
    assert iss["options"][0]["set"] == {"stages[1].engine.thrust_to_weight_ignition": webgui.UPPER_TW_FIX,
                                        "stages[0].engine.thrust_to_weight_ignition": 1.2}

def test_electric_pump_is_not_a_power_cycle_choice():
    """Electric pumps were removed at the owner's request: their battery is not in Edberg & Costa."""
    from launch_vehicle import gui_meta, engine_db
    lib = gui_meta.library_choices()
    names = [c for c, _ in lib["stages.*.engine.cycle"]]
    assert "electric_pump" not in names and "gas_generator" in names
    assert "electric_pump" not in engine_db.cycles()
    assert all(r.get("cycle") != "electric_pump" for r in engine_db.entries())


# ---------------------------------------------------------------- review/REVIEW_9.md
def test_r9_a_booster_length_limit_does_not_stop_the_split_optimiser():
    """B1: every split broke the booster limit, none was feasible, and Delta II grew from 222.5 to 281.4 t."""
    from launch_vehicle import optimization as O
    from types import SimpleNamespace as N
    res = N(issues=[N(level="ERROR", code="BOOSTLEN"), N(level="WARNING", code="X"), N(level="ERROR", code="VEHLEN")])
    assert [i.code for i in O._split_errors(res)] == ["VEHLEN"]


def test_r9_a_design_without_aerodynamics_gets_the_drag_rows_and_they_size():
    """B2: four shipped examples had no aerodynamics block, so no drag model to change and no CSV link."""
    from launch_vehicle import webgui
    d = os.path.join(ROOT, "examples", "example_design.yaml")
    rows = {i["path"]: i for i in webgui.design_inputs(d, ASSUMP, describe=True)["items"]}
    assert rows["mission.aerodynamics.drag_model"]["value"] == "geometry"
    assert rows["mission.aerodynamics.mach_table"]["type"] == "list"
    ov = {"mission.aerodynamics.drag_model": "table", "mission.aerodynamics.mach_table": [0.0, 1.2, 4.0],
          "mission.aerodynamics.cd_table": [0.3, 0.6, 0.3], "vehicle.optimise_dv_split": False}
    sp = load_design(d, ASSUMP, ov)
    assert sp.mission["aerodynamics"]["drag_model"] == "table"


def test_r9_a_database_engine_has_one_cycle_row():
    """B6: stages.0.engine.cycle from the database beside an empty stages[0].engine.cycle."""
    from launch_vehicle import webgui
    items = webgui.design_inputs(os.path.join(ROOT, "examples", "example_htp_kerolox.yaml"), ASSUMP)["items"]
    paths = [i["path"] for i in items]
    assert len(paths) == len(set(paths)) and not any(p.startswith("stages.") for p in paths)
    assert [i["value"] for i in items if i["path"] == "stages[0].engine.cycle"] == ["staged_combustion"]


def test_r9_two_unknown_cycles_give_two_distinct_fixes():
    """B9: "No power cycle (and 1 more like it)" twice, the first setting stage 2 to a gas generator."""
    from launch_vehicle import webgui
    ov = {"stages[0].engine.cycle": "electric_pump", "stages[1].engine.cycle": "electric_pump",
          "vehicle.optimise_dv_split": False}
    with pytest.raises(V.InputError) as ex:
        size_vehicle(load_design(DEFAULT, ASSUMP, ov), keep_history=False)
    opts = webgui._land_fixes(DEFAULT, ASSUMP, ov, ex.value.options, str(ex.value))
    got = [webgui._changes(o) for o in opts]
    assert {"stages[0].engine.cycle": None, "stages[1].engine.cycle": None} in got
    assert {"stages[0].engine.cycle": "gas_generator", "stages[1].engine.cycle": "gas_generator"} in got
    assert len(got) == 2


def test_r9_when_no_width_fits_the_refusal_says_why():
    """B8: "Widen" was missing with no word why; a wider solid stage here is longer, its skirts growing."""
    import tempfile
    from launch_vehicle import webgui
    out = webgui.run_sizing(os.path.join(ROOT, "examples", "example_solid_smallsat.yaml"), ASSUMP,
                            {"stages[0].max_length_m": 5.0, "vehicle.optimise_dv_split": False}, tempfile.mkdtemp(), "r9")
    i = next(i for i in out["issues"] if i["code"] == "STAGELEN")
    assert "No wider stage was found that fits" in i["message"] and "shortest was" in i["message"]


def test_r9_database_override_messages_print_the_values():
    """Found while fixing REVIEW_9: a second _num (a finiteness test) shadowed the formatter, so ENGDBOVR read 'True'."""
    from launch_vehicle import validation as V
    assert V._num(1234.5) == "1,234" or V._num(1234.5) == "1,235"
    assert V._num("LOX") == "'LOX'"


# ---------------------------------------------------------------- review/REVIEW_10.md
def test_r10_a_library_density_typed_as_text_is_refused_not_a_type_error():
    """A1: RP-1 density 'abc' gave a raw TypeError; the fix puts the shipped 820 kg/m^3 back."""
    with pytest.raises(V.InputError) as ex:
        size_vehicle(load_design(DEFAULT, ASSUMP, {"propellants.RP-1.density_kg_m3": "abc",
                                                   "vehicle.optimise_dv_split": False}), keep_history=False)
    assert "LIBVAL" in str(ex.value) and ex.value.options[0]["value"] == 820.0


def test_r10_input_refusals_are_checked_with_the_optimiser_on():
    """B1: with the optimiser on (36 of 38 shipped designs) the fixes went out unchecked: two unknown cycles gave four
    buttons, none of which passed."""
    import tempfile
    from launch_vehicle import webgui
    ov = {"stages[0].engine.cycle": "electric_pump", "stages[1].engine.cycle": "electric_pump"}
    with pytest.raises(V.InputError) as ex:
        webgui.run_sizing(DEFAULT, ASSUMP, ov, tempfile.mkdtemp(), "r10")
    got = [webgui._changes(o) for o in ex.value.options]
    assert len(got) == 2 and all(len(c) == 2 for c in got)
    assert all("passes the input checks" in o["note"] for o in ex.value.options)


def test_r10_the_power_off_drag_row_is_there_on_a_shipped_design():
    """B4: no shipped design had cd_table_power_off, so the CSV's power-off column never reached a sizing."""
    from launch_vehicle import webgui
    rows = {i["path"]: i for i in webgui.design_inputs(DEFAULT, ASSUMP)["items"]}
    assert rows["mission.aerodynamics.cd_table_power_off"]["type"] == "list"
    sp = load_design(DEFAULT, ASSUMP, {"mission.aerodynamics.drag_model": "table",
                                       "mission.aerodynamics.mach_table": [0.0, 2.0],
                                       "mission.aerodynamics.cd_table": [0.3, 0.4],
                                       "mission.aerodynamics.cd_table_power_off": [0.35, 0.45]})
    assert sp.mission["aerodynamics"]["cd_table_power_off"] == [0.35, 0.45]


def test_r10_the_tank_method_refusal_names_the_tank_and_the_methods():
    """B6: 'unknown tank mass method user', twice, without saying which tank or that user_mass is the name."""
    with pytest.raises(V.InputError) as ex:
        size_vehicle(load_design(DEFAULT, ASSUMP, {"stages[0].tank.mass_method_fuel": "user",
                                                   "vehicle.optimise_dv_split": False}), keep_history=False)
    assert "stage 1 fuel tank" in str(ex.value) and "user_mass" in str(ex.value)


# ---------------------------------------------------------------- review/REVIEW_11.md
def test_r11_strap_on_mass_fraction_without_a_fraction_is_refused_with_a_value():
    """A2: a raw ValueError naming casing_mass_fraction, which is not the input."""
    d = os.path.join(ROOT, "examples", "example_boosters.yaml")
    with pytest.raises(V.InputError) as ex:
        load_design(d, ASSUMP, {"boosters.inert_mass_method": "mass_fraction", "boosters.inert_mass_fraction": None,
                                "vehicle.optimise_dv_split": False}) and size_vehicle(
            load_design(d, ASSUMP, {"boosters.inert_mass_method": "mass_fraction", "boosters.inert_mass_fraction": None,
                                    "vehicle.optimise_dv_split": False}), keep_history=False)
    assert ex.value.field == "boosters.inert_mass_fraction" and ex.value.options[0]["value"] == 0.12


def test_r11_fixed_delta_v_that_does_not_add_up_is_a_refusal_with_fixes():
    """A3: a raw StagingError; the need follows the losses, so the fixes are ones that hold whatever it comes to."""
    ov = {"vehicle.dv_allocation_mode": "fixed", "vehicle.dv_fixed_mps": [5000.0, 5000.0],
          "vehicle.optimise_dv_split": False}
    with pytest.raises(SizingError) as ex:
        size_vehicle(load_design(DEFAULT, ASSUMP, ov), keep_history=False)
    assert "add up to 10,000.0 m/s" in str(ex.value)
    labels = [o["label"] for o in ex.value.options]
    assert "Give stage 2 what the others leave" in labels and any("fractions" in x for x in labels)
    rest = next(o for o in ex.value.options if o.get("path") == "vehicle.dv_fixed_mps")
    assert rest["value"] == [5000.0, None]


def test_r11_a_result_that_did_not_converge_gets_no_orbit_verdict():
    """B1: a 19,351 t M-V that did not converge was called "reached"."""
    from types import SimpleNamespace as N
    from launch_vehicle import trajectory as T
    oc = T.orbit_check(N(converged=False))
    assert oc["reached"] is False and oc["verdict"] == "not_checked"


def test_r11_designs_missing_the_atmosphere_and_max_q_rows_get_them():
    """B3: example_3stage_leo had no atmosphere row, example_boosters no max dynamic pressure row."""
    from launch_vehicle import webgui
    for name in ("example_3stage_leo.yaml", "example_boosters.yaml"):
        paths = {i["path"] for i in webgui.design_inputs(os.path.join(ROOT, "examples", name), ASSUMP)["items"]}
        assert {"mission.atmosphere_model", "constraints.max_dynamic_pressure_Pa"} <= paths, name
    sp = load_design(os.path.join(ROOT, "examples", "example_boosters.yaml"), ASSUMP,
                     {"constraints.max_dynamic_pressure_Pa": 40000.0, "mission.atmosphere_model": "us76"})
    assert sp.constraints["max_dynamic_pressure_Pa"] == 40000.0 and sp.mission["atmosphere_model"] == "us76"


# ---------------------------------------------------------------- review/REVIEW_12.md
def test_r12_fixed_values_replaced_by_the_optimiser_are_said():
    """B1: one value for two stages, and 200 km/s on Electron, were accepted and silently not used."""
    import tempfile
    from launch_vehicle import webgui
    out = webgui.run_sizing(os.path.join(ROOT, "validation", "electron.yaml"), ASSUMP,
                            {"vehicle.dv_allocation_mode": "fixed", "vehicle.dv_fixed_mps": [200000.0, 1.0]},
                            tempfile.mkdtemp(), "r12")
    i = next(i for i in out["issues"] if i["code"] == "OPTFIXED")
    assert "fixed stage delta-v values were not used" in out["optimised"]["why"]    # REVIEW_13 B1: said where it is read
    assert i["options"][0]["path"] == "vehicle.optimise_dv_split" and i["options"][0]["value"] is False


def test_r12_the_strap_on_fraction_fix_sets_a_fraction_too():
    """B4: 'Inert mass as a fraction instead' set the method and no fraction, and the fraction check refused it."""
    d = os.path.join(ROOT, "examples", "example_boosters.yaml")
    ov = {"boosters.inert_mass_method": "user_mass", "boosters.inert_mass_each_kg": None,
          "vehicle.optimise_dv_split": False}
    with pytest.raises(V.InputError) as ex:
        size_vehicle(load_design(d, ASSUMP, ov), keep_history=False)
    o = next(o for o in ex.value.options if "fraction instead" in o["label"])
    assert o["set"]["boosters.inert_mass_method"] == "mass_fraction" and 0 < o["set"]["boosters.inert_mass_fraction"] < 1
    size_vehicle(load_design(d, ASSUMP, dict(ov, **o["set"])), keep_history=False)


# ---------------------------------------------------------------- review/REVIEW_13.md
def test_r13_a_tank_wider_than_its_stage_is_offered_both_plain_fixes():
    """B3: a 3.4 m tank on a 2.5 m stage was refused with no fix."""
    ov = {"stages[0].tank.diameter_m": 3.4, "stages[0].diameter_m": 2.5, "vehicle.optimise_dv_split": False}
    with pytest.raises(SizingError) as ex:
        size_vehicle(load_design(DEFAULT, ASSUMP, ov), keep_history=False)
    got = {o["path"]: o["value"] for o in ex.value.options}
    assert got.get("stages[0].tank.diameter_m", "x") is None and got.get("stages[0].diameter_m") == 3.4


def test_the_landing_search_starts_from_the_split_its_refusal_offers():
    """REVIEW_12 B3: a core with strap-ons whose own split cannot land started the search from the first guess, 2.7
    times the landing propellant its core burns, and every split was refused though a typed 28 % landed (measured
    2026-12-25 on examples/example_boosters.yaml, RTLS: with the seed the search lands at 29.1 %, 534.7 t). The seed is
    the landing flown at the offered split; a refusal with no split to offer leaves the first guess."""
    from unittest import mock
    from launch_vehicle import recovery as R
    from launch_vehicle.convergence import SizingError
    spec = mock.Mock(dv_fractions=[0.44, 0.56])
    ex = SizingError("no vehicle closes", options=[{"label": "Land on a ship instead", "path": "x", "value": "ship"},
                                                   {"label": "Give stage 1 28 %", "set": {"vehicle.dv_fractions": [0.28, 0.72]}}])
    flown = mock.Mock(converged=True)
    with mock.patch.object(R, "size", return_value=flown) as sz, mock.patch.object(R, "wide", return_value="ratio") as wd:
        assert R._seed_from_offer(spec, ex) == "ratio"
        assert sz.call_args[0][0].dv_fractions == [0.28, 0.72]
        wd.assert_called_once_with(flown)
    with mock.patch.object(R, "size") as sz:
        assert R._seed_from_offer(spec, SizingError("no split", options=[])) is None
        sz.assert_not_called()


# ---- REVIEW_14
def test_r14_a_cd_off_header_is_the_power_off_column():
    from launch_vehicle import drag_csv
    t = drag_csv.parse("Mach\tCd_on\tCd_off\n0\t0.30\t0.35\n2\t0.40\t0.45\n")
    assert t["cd"] == [0.30, 0.40] and t["cd_off"] == [0.35, 0.45]


def test_r14_csv_drag_with_no_file_flies_the_table_and_says_so():
    from launch_vehicle.validation import validate_spec
    # a design FILE with a table and the csv model but no file name (no shipped design carries a table since 2026-12-25)
    tab = {"mission.aerodynamics.mach_table": [0.0, 2.0], "mission.aerodynamics.cd_table": [0.3, 0.4]}
    sp = load_design(DEFAULT, ASSUMP, {"mission.aerodynamics.drag_model": "csv", **tab})
    issues = validate_spec(sp) or []
    assert any(getattr(i, "code", "") == "DRAGCSV" for i in issues)
    sp = load_design(DEFAULT, ASSUMP, {"mission.aerodynamics.drag_model": "csv", "mission.aerodynamics.csv_file": "a.csv", **tab})
    assert not any(getattr(i, "code", "") == "DRAGCSV" for i in (validate_spec(sp) or []))


def test_r14_the_adapter_method_has_a_row_on_a_design_without_one():
    import os as _os
    from launch_vehicle import webgui
    path = _os.path.join(ROOT, "examples", "example_3stage_leo.yaml")
    rows = webgui.design_inputs(path, ASSUMP)
    rows = rows["items"] if isinstance(rows, dict) else rows
    row = next(r for r in rows if r["path"] == "vehicle.payload_adapter_method")
    assert row["value"] == "mer"
    sp = load_design(path, ASSUMP, {"vehicle.payload_adapter_method": "user", "mission.payload_adapter_mass_kg": 300.0})
    assert sp.paf_method == "user"


def test_r14_a_landing_refusal_with_no_values_is_given_the_landing_ways_out():
    """REVIEW_14 B5: an unburned fraction leaving no usable propellant, on a core landing back at the site, had no fix."""
    from unittest import mock
    from launch_vehicle import recovery as R
    from launch_vehicle.convergence import SizingError
    sp = load_design(DEFAULT, ASSUMP, {"stages[0].recovery.mode": "rtls",
                                       "stages[0].recovery.propellant_method": "simulated"})
    with mock.patch("launch_vehicle.convergence.size_vehicle",
                    side_effect=SizingError("infeasible: unburned-propellant fraction 0.225 leaves no usable propellant")):
        with pytest.raises(SizingError) as ei:
            R.size(sp, False)
    labels = [o["label"] for o in ei.value.options]
    assert "Land on a ship instead" in labels and "Make the stage expendable" in labels
    assert ei.value.field == "stages[0].recovery.mode"


# ---- REVIEW_15
def test_r15_an_upper_stage_tw_of_zero_is_refused_at_its_field():
    from launch_vehicle.validation import InputError, validate_spec
    with pytest.raises(InputError) as ei:
        validate_spec(load_design(DEFAULT, ASSUMP, {"stages[1].engine.thrust_to_weight_ignition": 0.0}))
    assert "TWZERO" in str(ei.value) or "above 0" in str(ei.value)
    assert any(o.get("path") == "stages[1].engine.thrust_to_weight_ignition" and o.get("value") == 0.8
               for o in ei.value.options or [])


def test_r15_an_unknown_engine_name_and_compare_id_are_refused_cleanly():
    import json as _json, threading, urllib.request, urllib.error
    from launch_vehicle import webgui
    from http.server import ThreadingHTTPServer
    srv = ThreadingHTTPServer(("127.0.0.1", 0), webgui.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def post(route, body):
        req = urllib.request.Request(f"http://127.0.0.1:{port}{route}", data=_json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return r.status, _json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, _json.loads(e.read())
    try:
        code, out = post("/api/size", {"path": "config/default_design.yaml",
                                       "overrides": {"stages[0].engine.from_database": "NoSuchEngine-9"}})
        assert "Traceback" not in str(out) and not str(out.get("error", "")).startswith("EngineDBError")
        code, out = post("/api/compare_designs", {"designs": ["config/default_design.yaml"], "parameters": ["nope"]})
        assert code == 400 and "unknown parameter id" in out["error"]
    finally:
        srv.shutdown()


# ---- REVIEW_16
def test_r16_an_unknown_engine_name_points_at_its_row_with_the_nearest_names():
    from launch_vehicle.engine_db import EngineDBError
    with pytest.raises(Exception) as ei:
        load_design(DEFAULT, ASSUMP, {"stages[0].engine.from_database": "Merlin 1Dx"})
    ex = ei.value
    assert getattr(ex, "field", None) == "stages[0].engine.from_database"
    labels = [o["label"] for o in ex.options]
    assert labels[-1] == "Name no engine (type the values)" and len(labels) >= 2


def test_r16_a_negative_solid_tw_is_refused():
    from launch_vehicle.validation import InputError, validate_spec
    path = os.path.join(ROOT, "examples", "example_solid_smallsat.yaml")
    with pytest.raises(InputError) as ei:
        validate_spec(load_design(path, ASSUMP, {"stages[0].motor.thrust_mode": "tw_ignition",
                                                 "stages[0].motor.thrust_to_weight_ignition": -1.0}))
    assert "above 0" in str(ei.value)


def test_r16_air_launch_release_is_range_checked():
    import glob
    from launch_vehicle.validation import InputError, validate_spec
    path = next(p for p in sorted(glob.glob(os.path.join(ROOT, "validation", "*.yaml")))
                if "air_launch:" in open(p, encoding="utf-8").read())
    validate_spec(load_design(path, ASSUMP))                                        # as shipped: accepted
    for k, v in (("release_altitude_m", 0.0), ("release_altitude_m", 60_000.0), ("release_speed_mps", -5.0)):
        with pytest.raises(InputError) as ei:
            validate_spec(load_design(path, ASSUMP, {f"mission.air_launch.{k}": v}))
        assert ei.value.field == f"mission.air_launch.{k}", (k, v)


def test_r16_no_split_search_is_offered_when_one_stage_is_left_open():
    from unittest import mock
    from launch_vehicle import webgui
    from types import SimpleNamespace as NS
    res = NS(issues=[], liftoff_tw=1.3, stages=[],
             spec=NS(stages=[NS(frozen={"a": 1}), NS(frozen=None)], mission={"loss_model": "book_penalty"}))
    with mock.patch("launch_vehicle.trajectory.underpowered_stages", return_value=[]):
        out = webgui.orbit_issue({"reached": False, "verdict": "suborbital", "headline": "x"}, res)
    labels = [o["label"] for o in (out[0]["options"] or [])]
    assert "Optimise the split on losses from the simulated flight" not in labels



# ---- REVIEW_17
def test_r17_recovery_fixes_and_bounds():
    from launch_vehicle import recovery as R
    with pytest.raises(R.RecoveryError) as ei:
        R.read({"mode": "ship", "propellant_method": "user", "propellant_kg": -5.0}, "stages[0]")
    assert ei.value.options[0]["value"] == "simulated"
    with pytest.raises(R.RecoveryError):
        R.read({"mode": "ship", "propellant_method": "fraction", "propellant_fraction": 1.0}, "stages[0]")
    assert R.read({"mode": "ship", "propellant_method": "fraction", "propellant_fraction": 0.2}, "stages[0]")


def test_r17_an_unread_solid_thrust_input_is_not_checked():
    from launch_vehicle.validation import validate_spec
    path = os.path.join(ROOT, "examples", "example_solid_smallsat.yaml")
    sp = load_design(path, ASSUMP, {"stages[0].motor.thrust_mode": "burn_time", "stages[0].motor.burn_time_s": 60.0,
                                    "stages[0].motor.thrust_vac_total_N": 0.0})
    validate_spec(sp)


def test_r18_an_unread_recovery_input_is_not_checked_and_huge_masses_diverge():
    from launch_vehicle import recovery as R, convergence as C
    assert R.read({"mode": "ship", "propellant_method": "simulated", "propellant_kg": -5.0}, "stages[0]")
    assert C.GLOM_DIVERGED_KG <= 1e8


# ----------------------------------------------------------------------------------- ground or air launch (2026-12-25)
def test_launched_from_is_in_the_launch_site_fold_with_the_release_point_under_it():
    from launch_vehicle import webgui
    for design, how in (("config/default_design.yaml", "ground"), ("validation/pegasus_xl.yaml", "air")):
        rows = webgui.design_inputs(os.path.join(ROOT, design), ASSUMP, describe=True)["items"]
        fold = [r for r in rows if r.get("topic") == "Launch site"]
        paths = [r["path"] for r in fold]
        assert "mission.launch_site.launched_from" in paths, design
        assert next(r for r in fold if r["path"] == "mission.launch_site.launched_from")["value"] == how
        i = paths.index("mission.launch_site.launched_from")
        assert sorted(paths[i + 1:i + 4]) == sorted(f"mission.air_launch.{k}" for k in
                                                  ("release_altitude_m", "release_speed_mps", "flight_path_angle_deg"))
        assert all(r["shown_when"]["values"] == ["air"] for r in fold if r["path"].startswith("mission.air_launch."))
        assert not [r for r in rows if r["path"].startswith("mission.air_launch.") and r.get("topic") != "Launch site"]


def test_launched_from_decides_whether_the_release_point_is_read():
    peg = os.path.join(ROOT, "validation", "pegasus_xl.yaml")
    assert load_design(peg, ASSUMP).mission["air_launch"]["release_speed_mps"] == 242.0      # Mach 0.82 at 11,900 m
    assert load_design(peg, ASSUMP, {"mission.launch_site.launched_from": "ground"}).mission["air_launch"] is None
    s = load_design(os.path.join(ROOT, "config", "default_design.yaml"), ASSUMP,
                    {"mission.launch_site.launched_from": "air", "mission.losses.model": "simulated"})
    with pytest.raises(V.InputError) as ei:
        V.validate_spec(s)
    asks = [i for i in ei.value.issues if i.code == "AIRLAUNCH"]
    assert sorted(i.field for i in asks) == ["mission.air_launch.release_altitude_m", "mission.air_launch.release_speed_mps"]
    for i in asks:
        labels = [o["label"] for o in i.options]
        assert any(l.startswith("Use ") for l in labels) and "Launch from the ground instead" in labels
    s = load_design(os.path.join(ROOT, "config", "default_design.yaml"), ASSUMP,
                    {"mission.launch_site.launched_from": "air", "mission.losses.model": "simulated",
                     "mission.air_launch.release_speed_mps": 240.0, "mission.air_launch.release_altitude_m": 11900.0})
    assert s.mission["air_launch"] == {"release_altitude_m": 11900.0, "release_speed_mps": 240.0}
    assert not [i for i in V.validate_spec(s) if i.level == "ERROR"]


def test_launched_from_heads_the_launch_site_fold():
    """Asked 2026-12-25: it governs the rest of the fold, so it is the first field, its release point under it."""
    from launch_vehicle import webgui
    for design in ("config/default_design.yaml", "validation/pegasus_xl.yaml"):
        rows = webgui.design_inputs(os.path.join(ROOT, design), ASSUMP, describe=True)["items"]
        fold = [r["path"] for r in rows if r.get("topic") == "Launch site"]
        assert fold[0] == "mission.launch_site.launched_from", (design, fold)
        assert all(p.startswith("mission.air_launch.") for p in fold[1:4]), (design, fold)


def test_every_results_tab_has_a_theme():
    """The results come in themes, a row of them and the chosen theme's tabs under it (asked 2026-12-25); a tab with no
    theme would land in "Other"."""
    import re as _re
    page = open(os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html"), encoding="utf-8").read()
    groups = page[page.index("const TAB_GROUPS = ["):page.index("];", page.index("const TAB_GROUPS = ["))]
    themed = set(_re.findall(r'"([a-z_]+)"', groups.split("\n", 1)[1]))
    study = page[page.index("const STUDY_TABS = {"):page.index("};", page.index("const STUDY_TABS = {"))]
    tabs = set(_re.findall(r"^\s+([a-z_]+): \[", study, _re.M))
    base = page[page.index("function TABS() {"):page.index("return base;", page.index("function TABS() {"))]
    tabs |= set(_re.findall(r'\["([a-z_]+)", "', base)) - {"architecture", "model"}      # the two hidden tabs
    assert tabs <= themed, tabs - themed
    assert '["Programme", ["cost"]]' in groups and '<nav id="subtabs" class="sub"></nav>' in page


# ---------------------------------------------------------------------------------------------- round 19 (2026-12-26)
def test_r19_launched_from_takes_ground_or_air_only():
    with pytest.raises(V.InputError) as ei:
        V.validate_spec(load_design(DEFAULT, ASSUMP, {"mission.launch_site.launched_from": "Air"}))
    i = next(i for i in ei.value.issues if i.code == "LAUNCHFROM")
    assert i.field == "mission.launch_site.launched_from" and i.options[0]["set"]["mission.launch_site.launched_from"] == "air"


def test_r19_one_click_for_a_whole_air_launch():
    with pytest.raises(V.InputError) as ei:
        V.validate_spec(load_design(DEFAULT, ASSUMP, {"mission.launch_site.launched_from": "air"}))
    whole = [o for i in ei.value.issues for o in (i.options or []) if "set" in o]
    assert whole and whole[0]["set"] == {"mission.losses.model": "simulated", "mission.air_launch.release_altitude_m": 11900.0,
                                        "mission.air_launch.release_speed_mps": 242.0}
    s = load_design(DEFAULT, ASSUMP, dict({"mission.launch_site.launched_from": "air"}, **whole[0]["set"]))
    assert not [i for i in V.validate_spec(s) if i.level == "ERROR"]
    labels = [o["label"] for i in ei.value.issues for o in (i.options or [])]
    assert "Use 242 m/s" in labels and "Use 240 m/s" not in labels


def test_r19_release_angle_and_fairing_clearance_are_range_checked():
    peg = os.path.join(ROOT, "validation", "pegasus_xl.yaml")
    for ov, field in (({"mission.air_launch.flight_path_angle_deg": 95.0}, "mission.air_launch.flight_path_angle_deg"),
                      ({"mission.air_launch.flight_path_angle_deg": -30.0}, "mission.air_launch.flight_path_angle_deg"),
                      ({"fairing.radial_clearance_m": -0.0585}, "fairing.radial_clearance_m")):
        with pytest.raises(V.InputError) as ei:
            V.validate_spec(load_design(peg, ASSUMP, ov))
        assert ei.value.field == field, ov


def test_r19_a_drag_table_of_zeros_is_said():
    s = load_design(DEFAULT, ASSUMP, {"mission.aerodynamics.drag_model": "table", "mission.aerodynamics.mach_table": [0.0, 2.0],
                                      "mission.aerodynamics.cd_table": [0.0, 0.0]})
    assert any(i.code == "DRAGZERO" for i in V.validate_spec(s))


def test_r19_a_landing_with_no_propellant_kept_is_refused():
    from launch_vehicle import recovery as R
    with pytest.raises(R.RecoveryError) as ei:
        R.read({"mode": "ship", "propellant_method": "fraction", "propellant_fraction": 0.0}, "stages[0]")
    assert ei.value.field == "stages[0].recovery.propellant_fraction"


def test_r19_the_divergence_limit_is_20000_t():
    from launch_vehicle import convergence
    assert convergence.GLOM_DIVERGED_KG == 2e7 and convergence.GLOM_RUNAWAY_KG == 1e8


# ---------------------------------------------------------------------------------------------- round 20 (2026-12-26)
def test_r20_air_for_launched_from_is_offered_whole_and_sizes():
    with pytest.raises(V.InputError) as ei:
        V.validate_spec(load_design(DEFAULT, ASSUMP, {"mission.launch_site.launched_from": "Air"}))
    o = ei.value.options[0]
    assert o["label"] == "Use 'air'" and o["set"]["mission.launch_site.launched_from"] == "air"
    s = load_design(DEFAULT, ASSUMP, o["set"])
    assert s.mission["air_launch"] and not [i for i in V.validate_spec(s) if i.level == "ERROR"]


def test_r20_an_engines_off_table_of_zeros_is_said_too():
    s = load_design(DEFAULT, ASSUMP, {"mission.aerodynamics.drag_model": "table", "mission.aerodynamics.mach_table": [0.0, 2.0],
                                      "mission.aerodynamics.cd_table": [0.3, 0.4],
                                      "mission.aerodynamics.cd_table_power_off": [0.0, 0.0]})
    assert any(i.code == "DRAGZERO" and "engines off" in i.message for i in V.validate_spec(s))


def test_r20_lox_as_a_fuel_offers_fuels():
    from launch_vehicle import choice_rules
    s = load_design(DEFAULT, ASSUMP, {"stages[0].fuel": "LOX"})
    with pytest.raises(V.InputError) as ei:
        V.validate_spec(s)
    opts = [o for i in ei.value.issues for o in (i.options or []) if o.get("path") == "stages[0].fuel"]
    assert opts and opts[0]["value"] == "RP-1"


def test_r20_a_wind_setting_creates_the_block():
    s = load_design(os.path.join(ROOT, "examples", "example_boosters.yaml"), ASSUMP, {"mission.wind.kind": "steady",
                                                                                        "mission.wind.gust_increment_mps": 9.0})
    assert s.mission["wind"] == {"kind": "steady", "gust_increment_mps": 9.0}


def test_r20_a_payload_fraction_under_a_tenth_of_a_per_cent_is_diverged():
    from launch_vehicle import convergence
    assert convergence.PAYLOAD_FRACTION_DIVERGED == 1e-3
    assert "PAYLOAD_FRACTION_DIVERGED" in open(os.path.join(ROOT, "src", "launch_vehicle", "convergence.py"),
                                               encoding="utf-8").read().split("if resid < cv.tol:", 1)[1][:900]


# ---------------------------------------------------------------------------------------------- round 21 (2026-12-26)
def test_r21_an_unknown_propellant_combination_is_refused_at_its_field():
    from launch_vehicle.propellant_db import PropellantDBError
    with pytest.raises(PropellantDBError) as ei:
        load_design(DEFAULT, ASSUMP, {"stages[1].propellant_combination": "LOX/NoSuchFuel"})
    assert ei.value.field == "stages[1].propellant_combination"
    assert ei.value.options and ei.value.options[0]["label"].startswith("Use ")
    load_design(DEFAULT, ASSUMP, {"stages[1].propellant_combination": ei.value.options[0]["value"]})
    page = open(os.path.join(ROOT, "src", "launch_vehicle", "webgui.py"), encoding="utf-8").read()
    assert "EngineDBError, PropellantDBError))" in page


def test_r21_a_tank_mass_fraction_over_a_half_is_refused():
    ov = {"stages[1].tank.mass_method_fuel": "mass_fraction", "stages[1].tank.mass_fraction_fuel": 1.5}
    with pytest.raises(V.InputError) as ei:
        V.validate_spec(load_design(DEFAULT, ASSUMP, ov))
    assert any(i.field == "stages[1].tank.mass_fraction_fuel" for i in ei.value.issues)


def test_r21_the_wind_kind_and_gust_unread_by_the_built_in_profile_are_said():
    s = load_design(DEFAULT, ASSUMP, {"mission.wind.kind": "steady", "mission.wind.gust_increment_mps": 20.0})
    assert any(i.code == "WINDUNREAD" for i in V.validate_spec(s))


def test_r21_cost_year_can_be_set_on_a_design_without_one_and_a_kerosene_boils_hot():
    from launch_vehicle import user_library
    load_design(os.path.join(ROOT, "examples", "example_boosters.yaml"), ASSUMP, {"mission.cost_year": 2020})
    f = next(f for f in user_library.FIELDS["propellant"] if f["key"] == "boiling_K") \
        if hasattr(user_library, "FIELDS") else None
    src = open(os.path.join(ROOT, "src", "launch_vehicle", "user_library.py"), encoding="utf-8").read()
    assert "range=(1.0, 1000.0)" in src


def test_r21_a_site_too_far_north_for_the_inclination_offers_a_latitude():
    from launch_vehicle import orbit
    with pytest.raises(orbit.OrbitError) as ei:
        orbit.launch_azimuth_deg(97.4, 90.0)
    lat = [o for o in ei.value.options if o["path"] == "mission.launch_site.latitude_deg"]
    assert lat and lat[0]["value"] == 82.6


# ---------------------------------------------------------------------------------------------- round 22 (2026-12-26)
def test_r22_a_missing_wind_profile_file_is_refused():
    with pytest.raises(V.InputError) as ei:
        V.validate_spec(load_design(DEFAULT, ASSUMP, {"mission.wind.profile": "no_such_profile.csv"}))
    assert ei.value.field == "mission.wind.profile" and ei.value.options[0]["value"] == "book_amr_95"


def test_r22_the_combination_matching_the_stage_comes_first():
    from launch_vehicle.propellant_db import PropellantDBError
    with pytest.raises(PropellantDBError) as ei:
        load_design(DEFAULT, ASSUMP, {"stages[1].propellant_combination": "LOX/NoSuchFuel"})
    assert ei.value.options[0]["value"] == "LOX/RP-1"


def test_r22_the_fraction_fix_sets_the_fraction_and_two_boosters_are_lit():
    src = open(os.path.join(ROOT, "src", "launch_vehicle", "recovery.py"), encoding="utf-8").read()
    assert '"set": {f"{ctx}.recovery.propellant_method": "fraction",' in src
    sp = load_design(os.path.join(ROOT, "validation", "sls_block1.yaml"), ASSUMP, {"boosters.n_total": 0})
    with pytest.raises(V.InputError) as ei:
        V.validate_spec(sp)
    two = [o for i in ei.value.issues for o in (i.options or []) if o.get("set", {}).get("boosters.n_total") == 2]
    assert two and two[0]["set"]["boosters.n_ground_lit"] == 2


def test_r22_an_sso_from_too_far_north_offers_only_the_latitude():
    from launch_vehicle import orbit
    with pytest.raises((V.InputError, orbit.OrbitError, SizingError)) as ei:
        size_vehicle(load_design(os.path.join(ROOT, "validation", "firefly_alpha.yaml"), ASSUMP,
                                 {"mission.launch_site.latitude_deg": 90.0}), keep_history=False)
    opts = [o for o in (getattr(ei.value, "options", None) or [])]
    assert opts and not any(o.get("path") == "mission.orbit.inclination_deg" for o in opts)


# ---------------------------------------------------------------------------------------------- round 23 (2026-12-26)
def test_r23_a_gust_the_design_gives_wins_over_the_files():
    from launch_vehicle import wind
    f = "examples/wind_profiles/example_steady_sounding.csv"
    assert wind.load({"profile": f, "kind": "steady", "gust_increment_mps": 20.0})[0].gust_increment_mps == 20.0
    assert wind.load({"profile": f, "kind": "steady", "gust_increment_mps": 0.0})[0].gust_increment_mps == 9.0


def test_r23_a_chamber_pressure_under_2_bar_is_refused_and_a_cycle_offers_its_lower_case():
    with pytest.raises(V.InputError) as ei:
        V.validate_spec(load_design(DEFAULT, ASSUMP, {"stages[0].engine.chamber_pressure_Pa": 1.0e4}))
    assert any(i.code == "ENGPC" for i in ei.value.issues)
    with pytest.raises(V.InputError) as ei:
        V.validate_spec(load_design(DEFAULT, ASSUMP, {"stages[0].engine.cycle": "Staged_Combustion"}))
    labels = [o["label"] for i in ei.value.issues for o in (i.options or [])]
    assert "Use 'staged_combustion'" in labels


def test_r23_a_runaway_that_stops_at_max_iterations_says_diverged():
    src = open(os.path.join(ROOT, "src", "launch_vehicle", "convergence.py"), encoding="utf-8").read()
    assert 'status.startswith(("max iterations", "stalled"))' in src


# ---------------------------------------------------------------------------------------------- round 24 (2026-12-26)
def test_r24_a_negative_chamber_pressure_is_refused_not_a_trace():
    with pytest.raises(V.InputError) as ei:
        V.validate_spec(load_design(DEFAULT, ASSUMP, {"stages[0].engine.chamber_pressure_Pa": -1.0}))
    assert any(i.code == "ENGPC" for i in ei.value.issues)
    with pytest.raises(V.InputError) as ei:
        V.validate_spec(load_design(DEFAULT, ASSUMP, {"stages[0].engine.cycle": "Expander-Bleed"}))
    assert "Use 'expander_bleed'" in [o["label"] for i in ei.value.issues for o in (i.options or [])]


# ------------------------------------------------------------------------ the open items of rounds 18-25 (2026-12-26)
HTP = os.path.join(ROOT, "examples", "example_htp_kerolox.yaml")


def test_open_htp_unknown_combination_offers_only_what_its_engine_burns():
    from launch_vehicle.propellant_db import PropellantDBError
    with pytest.raises(PropellantDBError) as ei:
        load_design(HTP, ASSUMP, {"stages[0].propellant_combination": "HTP/RP1"})
    vals = [o["value"] for o in ei.value.options]
    assert vals == ["HTP-98/RP-1", None]


def test_open_htp_combination_clash_points_at_the_combination_not_a_missing_oxidiser_leaf():
    with pytest.raises(V.InputError) as ei:
        V.validate_spec(load_design(HTP, ASSUMP, {"stages[0].propellant_combination": "HTP-90/RP-1"}))
    choice = [i for i in ei.value.issues if i.code == "CHOICE"]
    assert choice and choice[0].field == "stages[0].propellant_combination"
    opts = choice[0].options
    assert {o["path"] for o in opts} == {"stages[0].propellant_combination"}
    assert opts[0]["value"] == "HTP-98/RP-1"


def test_open_htp_takes_a_chamber_pressure_over_its_database_engines():
    spec = load_design(HTP, ASSUMP, {"stages[0].engine.chamber_pressure_Pa": 7.0e6})
    assert spec.stages[0].engine.chamber_pressure_Pa == 7.0e6       # the design's value wins over BA-44's 100 bar
    with pytest.raises(V.InputError) as ei:
        V.validate_spec(load_design(HTP, ASSUMP, {"stages[0].engine.chamber_pressure_Pa": 5.0e4}))
    assert any(i.code == "ENGPC" for i in ei.value.issues)


def test_open_a_chamber_pressure_of_zero_is_engpc_not_the_gimbal_rule():
    with pytest.raises(V.InputError) as ei:
        V.validate_spec(load_design(DEFAULT, ASSUMP, {"stages[0].engine.chamber_pressure_Pa": 0.0}))
    codes = {i.code for i in ei.value.issues if i.level == "ERROR"}
    assert "ENGPC" in codes and "GIMB" not in codes


def test_open_a_refused_change_offers_the_designs_own_value_back():
    from launch_vehicle import webgui
    opts = webgui._put_back(DEFAULT, {"stages.1.engine.isp_vac_s": 0}, "stages[1].engine.isp_vac_s", [])
    assert opts and opts[0]["value"] == 340.0 and opts[0]["label"] == "Put back 340 s, the design's own"
    # not when the field was not changed, nor when the change is the design's own value
    assert webgui._put_back(DEFAULT, {"mission.payload_mass_kg": 1}, "stages[1].engine.isp_vac_s", []) == []
    assert webgui._put_back(DEFAULT, {"stages[1].engine.isp_vac_s": 340.0}, "stages[1].engine.isp_vac_s", []) == []


def _solid_smallsat_with_soyuz_boosters():
    """The review's base (review/REVIEW_18.md B2): the all-solid smallsat with Soyuz 2.1b's strap-on block."""
    import tempfile
    import yaml
    with open(os.path.join(ROOT, "examples", "example_solid_smallsat.yaml"), encoding="utf-8") as f:
        d = yaml.safe_load(f)
    with open(os.path.join(ROOT, "validation", "soyuz2_1b.yaml"), encoding="utf-8") as f:
        d["boosters"] = yaml.safe_load(f)["boosters"]
    fd, path = tempfile.mkstemp(suffix=".yaml")
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        yaml.safe_dump(d, f, sort_keys=False)
    return path


def test_open_boosters_too_big_for_a_small_solid_core_get_a_smaller_booster_that_sizes():
    path = _solid_smallsat_with_soyuz_boosters()
    try:
        with pytest.raises(SizingError) as ei:
            _size(path)
        assert "more than its delta-v share" in str(ei.value)
        small = [o for o in (ei.value.options or []) if o.get("label", "").startswith("Smaller boosters")]
        assert small, [o.get("label") for o in ei.value.options or []]
        ch = _changes(small[0])
        assert {"boosters.propellant_mass_each_kg", "boosters.diameter_m", "boosters.burn_time_s"} <= set(ch)
        assert _size(path, ch).converged
    finally:
        os.remove(path)


def test_open_a_refusal_with_no_fix_offers_undoing_the_change_that_caused_it():
    from launch_vehicle import webgui
    ov = {"stages[1].engine.isp_vac_s": 60.0, "mission.payload_mass_kg": 5000.0}
    opts = webgui._undo_fixes(DEFAULT, ASSUMP, ov)
    assert any(o["set"] == {"stages[1].engine.isp_vac_s": 340.0} for o in opts), [o["label"] for o in opts]
    assert all("checked: it sizes" in o["note"] or "together do" in o["note"] for o in opts)


def _wait_job(job, limit_s=300):
    import time
    t0 = time.time()
    while job["state"] == "running" and time.time() - t0 < limit_s:
        time.sleep(0.2)
    return job


def test_open_sensitivity_runs_in_the_background_with_progress_and_can_be_cancelled():
    from launch_vehicle import webgui, sensitivity
    path = os.path.join("validation", "pegasus_xl.yaml")
    jid = webgui._start_sensitivity({"path": path, "overrides": {}})["job"]
    job = _wait_job(webgui._SENS_JOBS[jid])
    st = webgui._sens_status(job)
    assert st["state"] == "done" and st["total"] > 0 and st["done"] == st["total"]
    assert st["result"]["studies"] and st["left_s"] is None
    base = size_vehicle(load_design(os.path.join(ROOT, path), ASSUMP), keep_history=False)
    assert sensitivity.count_cases(os.path.join(ROOT, path), ASSUMP, base) == st["total"]
    # cancelled before it starts: it stops at the first case, and says so
    jid = webgui._start_sensitivity({"path": path, "overrides": {}})["job"]
    webgui._SENS_JOBS[jid]["cancel"].set()
    assert _wait_job(webgui._SENS_JOBS[jid])["state"] == "cancelled"


# ---------------------------------------------------------------------------------------------- round 26 (2026-12-27)
def test_r26_a_negative_chamber_pressure_says_negative():
    with pytest.raises(V.InputError) as ei:
        V.validate_spec(load_design(DEFAULT, ASSUMP, {"stages[0].engine.chamber_pressure_Pa": -1.0}))
    msg = next(i.message for i in ei.value.issues if i.code == "ENGPC")
    assert "is negative" in msg and "e-05" not in msg


def test_r26_a_vacuum_isp_of_zero_is_not_offered_to_size_on_vacuum_isp():
    with pytest.raises(V.InputError) as ei:
        V.validate_spec(load_design(DEFAULT, ASSUMP, {"stages[0].engine.isp_vac_s": 0.0}))
    labels = [o["label"] for i in ei.value.issues for o in (i.options or [])]
    assert labels and not [x for x in labels if "size on vacuum isp" in x.lower()]


# ---------------------------------------------------------------------------------------------- round 27 (2026-12-27)
def test_r27_a_diverged_sizing_offers_no_values_worked_out_from_its_last_iterate():
    res = _size(os.path.join(ROOT, "validation", "delta4_heavy.yaml"),
                {"mission.orbit.type": "GEO_DIRECT", "mission.orbit.inclination_deg": 90, "constraints.max_accel_g": 8})
    assert not res.converged and str(res.status).startswith("diverged")
    assert not [i for i in res.issues if i.options and i.code != "CONV" and i.level != "INFO"]


# ---------------------------------------------------------------------------------------------- round 28 (2026-12-27)
FH_LAND = os.path.join(ROOT, "examples", "falcon_heavy_boosters_land.yaml")


def test_r28_a_smaller_load_per_booster_is_narrowed_inside_the_sizing_loop():
    # the loop tolerates too-wide tanks, and the fit check ran under it: no load was ever narrowed (REVIEW_28.md F2)
    ov = {"stages[0].frozen.enabled": False, "stages[1].frozen.enabled": False, "boosters.n_total": 6,
          "boosters.n_ground_lit": 6, "boosters.recovery.mode": "ship"}
    with pytest.raises(SizingError) as ei:
        size_vehicle(load_design(FH_LAND, ASSUMP, ov), keep_history=False)
    carry = [o for o in ei.value.options if o["label"].startswith("Carry")]
    assert carry and carry[0].get("set", {}).get("boosters.diameter_m", 9) < 3.7, carry
    with pytest.raises(SizingError) as e2:
        size_vehicle(load_design(FH_LAND, ASSUMP, dict(ov, **carry[0]["set"])), keep_history=False)
    assert "TOO WIDE" not in str(e2.value).upper() and e2.value.options


def test_r28_a_booster_thrust_out_of_range_on_a_frozen_core_aims_at_a_burn_the_core_outlasts():
    with pytest.raises(ConfigError) as ei:
        load_design(FH_LAND, ASSUMP, {"boosters.thrust_mode": "thrust", "boosters.thrust_vac_each_N": 600000.0})
    o = next(o for o in ei.value.options if o.get("path") == "boosters.thrust_vac_each_N")
    spec = load_design(FH_LAND, ASSUMP, {"boosters.thrust_mode": "thrust", "boosters.thrust_vac_each_N": o["value"]})
    st = spec.stages[0]
    core_burn = st.frozen["m_prop_kg"] * 9.80665 * st.prop_system.isp_vac_s / st.frozen["thrust_vac_N"]
    assert spec.boosters.burn_time_s < core_burn


def test_r28_a_landing_chosen_for_an_unknown_mode_also_puts_back_a_bad_descent_propellant():
    ov = {"stages[0].recovery.mode": "parachute", "stages[0].recovery.propellant_method": "user",
          "stages[0].recovery.propellant_kg": -5.0}
    path = os.path.join(ROOT, "examples", "example_design.yaml")
    with pytest.raises(ConfigError) as ei:
        load_design(path, ASSUMP, ov)
    ship = next(o for o in ei.value.options if o["label"].startswith("Land on a ship"))
    load_design(path, ASSUMP, dict(ov, **ship["set"]))          # not refused again for the -5 kg


def test_r28_two_stages_with_too_wide_tanks_get_one_fix_that_narrows_both():
    from unittest import mock
    from launch_vehicle import tank_sizing as ts
    real = ts.size_stage_tanks

    def fake(st, *a, **k):
        if not ts.oversized_tanks_tolerated():
            raise ts.InfeasibleGeometry("THE TANK IS TOO WIDE FOR WHAT IT HOLDS", options=[
                {"label": "Narrow this stage's tanks to 1.00 m", "path": f"stages[{st.index - 1}].tank.diameter_m",
                 "value": 1.0 + st.index / 10}])
        return real(st, *a, **k)
    spec = load_design(DEFAULT, ASSUMP)
    with mock.patch.object(ts, "size_stage_tanks", fake):
        with pytest.raises(SizingError) as ei:
            size_vehicle(spec, keep_history=False)
    liquid = [st.index for st in spec.stages if not st.is_solid]
    assert len(liquid) >= 2
    first = ei.value.options[0]
    assert first["label"].startswith("Narrow the tanks of stages")
    assert first["set"] == {f"stages[{i - 1}].tank.diameter_m": 1.0 + i / 10 for i in liquid}
    assert not [o for o in ei.value.options[1:] if o.get("path") or o.get("set")]


def test_r28_the_dome_ratio_offered_is_the_one_it_sets():
    from launch_vehicle import tank_sizing as ts
    with pytest.raises(ts.InfeasibleGeometry) as ei:
        ts.barrel_length(6.0, 1.5, 2.0)
    o = next(o for o in ei.value.options if str(o.get("path", "")).endswith("dome_aspect_ratio"))
    assert f"{o['value']:.2f}" in o["label"]


def test_r28_a_liquid_booster_too_wide_for_its_load_is_told_about_the_booster():
    with pytest.raises(SizingError) as ei:
        size_vehicle(load_design(os.path.join(ROOT, "validation", "soyuz2_1b.yaml"), ASSUMP,
                                 {"boosters.diameter_m": 4.0}), keep_history=False)
    msg = str(ei.value)
    assert "TOO WIDE" in msg and "this stage's tank.diameter_m" not in msg and "boosters.diameter_m" in msg
    assert not [o for o in ei.value.options if "more propellant" in o["label"]]
    assert not [o for o in ei.value.options if "stage" in o.get("note", "")]


# ---------------------------------------------------------------------------------------------- round 29 (2026-12-27)
def test_r29_a_booster_burn_time_typed_outside_the_range_is_refused_with_a_burn_inside_it():
    with pytest.raises(ConfigError) as ei:
        load_design(BOOSTERS, ASSUMP, {"boosters.burn_time_s": 2000.0})
    o = ei.value.options[0]
    assert o["path"] == "boosters.burn_time_s" and 5.0 <= o["value"] <= 600.0
    load_design(BOOSTERS, ASSUMP, {"boosters.burn_time_s": o["value"]})


def test_r29_no_boosters_at_all_is_not_offered_to_light_all_zero():
    spec = load_design(BOOSTERS, ASSUMP, {"boosters.n_total": 0, "boosters.n_ground_lit": 0})
    with pytest.raises(V.InputError) as ei:
        V.validate_spec(spec)
    labels = [o["label"] for i in ei.value.issues for o in (i.options or [])]
    assert labels and not [x for x in labels if "Light all 0" in x]


def test_r29_one_change_is_offered_once():
    from launch_vehicle.recovery import _once
    a = {"label": "A", "set": {"x": 1, "y": 2}, "note": "one"}
    b = {"label": "A", "set": {"y": 2, "x": 1}, "note": "two"}
    c = {"label": "C", "path": "x", "value": 1}
    assert _once([a, b, c]) == [a, c]


def test_r29_a_frozen_stage_that_leaves_the_open_stages_no_usable_propellant_is_named_with_fixes():
    path = os.path.join(ROOT, "examples", "falcon9_recovered.yaml")
    base = size_vehicle(load_design(path, ASSUMP), keep_history=False)
    s1 = base.stages[0]
    ov = {"stages[0].frozen.enabled": True, "stages[0].frozen.propellant_mass_kg": round(0.8 * s1.m_prop_mission_kg),
          "stages[0].frozen.dry_mass_kg": round(s1.m_dry_kg), "stages[0].frozen.thrust_vac_N": round(s1.thrust_vac_N),
          "stages[0].recovery.q_limit_Pa": 20000.0}
    with pytest.raises(SizingError) as ei:
        size_vehicle(load_design(path, ASSUMP, ov), keep_history=False)
    assert "frozen stage 1 delivers too little" in str(ei.value)
    paths = [o.get("path") for o in ei.value.options]
    assert "stages[0].frozen.enabled" in paths and "mission.payload_mass_kg" in paths


# ---------------------------------------------------------------------------------------------- round 30 (2026-12-27)
def test_r30_two_bad_inputs_get_one_fix_that_sets_both():
    spec = load_design(DEFAULT, ASSUMP, {"mission.wind.kind": "hurricane", "mission.wind.gust_increment_mps": -5.0})
    with pytest.raises(V.InputError) as ei:
        V.validate_spec(spec)
    first = ei.value.options[0]
    assert set(first.get("set") or {}) == {"mission.wind.kind", "mission.wind.gust_increment_mps"}, first
    V.validate_spec(load_design(DEFAULT, ASSUMP, first["set"]))


def test_r30_put_back_covers_every_typed_input_the_refusal_names():
    import tempfile
    from launch_vehicle import webgui
    soyuz = os.path.join(ROOT, "validation", "soyuz2_1b.yaml")
    with pytest.raises((V.InputError, ConfigError)) as ei:
        webgui.run_sizing(soyuz, ASSUMP, {"boosters.n_total": 0, "boosters.n_ground_lit": 0}, tempfile.mkdtemp(), "r30")
    both = [o for o in ei.value.options if set(o.get("set") or {}) == {"boosters.n_total", "boosters.n_ground_lit"}]
    assert both, ei.value.options
    V.validate_spec(load_design(soyuz, ASSUMP, both[0]["set"]))


def test_r30_a_long_ascent_on_a_typed_engine_thrust_has_values_to_click():
    a64 = os.path.join(ROOT, "validation", "ariane64.yaml")
    ov = {"stages[0].recovery.mode": "ship", "stages[0].recovery.propellant_method": "user",
          "stages[0].recovery.propellant_kg": 20000.0, "mission.orbit.type": "GEO_VIA_GTO",
          "mission.orbit.inclination_deg": 90.0}
    with pytest.raises(SizingError) as ei:
        size_vehicle(load_design(a64, ASSUMP, ov), keep_history=False)
    assert "far outside the range" in str(ei.value)
    valued = [o for o in ei.value.options if o.get("path") and "value" in o]
    paths = {o["path"] for o in valued}
    assert "mission.losses.model" in paths
    assert any(p.endswith("engine.thrust_vac_per_engine_N") for p in paths), paths


def test_r30_the_lift_off_thrust_fix_is_sized_before_it_is_offered():
    import tempfile
    from launch_vehicle import webgui
    d4h = os.path.join(ROOT, "validation", "delta4_heavy.yaml")
    out = webgui.run_sizing(d4h, ASSUMP, {"boosters.propellant_mass_each_kg": 100000.0}, tempfile.mkdtemp(), "r30")
    tw = next(i for i in out["issues"] if i.get("code") == "TWLIFT")
    o = next(o for o in tw["options"] if str(o.get("path", "")).endswith("engine.thrust_vac_per_engine_N"))
    assert o["note"].startswith("checked: sized with it"), o
    r = size_vehicle(load_design(d4h, ASSUMP, {"boosters.propellant_mass_each_kg": 100000.0, o["path"]: o["value"]}),
                     keep_history=False)
    assert r.stages[0].tw_ignition >= 1.15 or "still below" in o["note"], (r.stages[0].tw_ignition, o)


def test_r30_where_no_fix_clears_the_refusal_undoing_the_change_is_offered():
    import tempfile
    from launch_vehicle import webgui
    d4h = os.path.join(ROOT, "validation", "delta4_heavy.yaml")
    with pytest.raises(SizingError) as ei:
        webgui.run_sizing(d4h, ASSUMP, {"mission.payload_mass_kg": 1.0}, tempfile.mkdtemp(), "r30")
    assert any("mission.payload_mass_kg" in (o.get("set") or {o.get("path"): 1}) and not o.get("unlanded")
               for o in ei.value.options), ei.value.options


def test_r30_the_split_search_is_offered_with_the_thrust_to_weight_only_where_stage_1_follows_its_t_w():
    from unittest import mock
    from types import SimpleNamespace as NS
    from launch_vehicle import webgui
    up = [{"label": "Raise each stage-2 engine to 300 kN", "path": "stages[1].engine.thrust_vac_per_engine_N",
           "value": 300000.0}]
    res = NS(issues=[], liftoff_tw=1.4, stages=[NS(index=1, tw_ignition=1.4), NS(index=2, tw_ignition=0.3)],
             spec=NS(stages=[NS(frozen=None), NS(frozen=None)], mission={"loss_model": "book_penalty"}))
    oc = {"reached": False, "verdict": "suborbital", "headline": "x"}
    for free, want in (([], False), ([0], True)):
        with mock.patch("launch_vehicle.trajectory.underpowered_stages", return_value=[]), \
                mock.patch.object(webgui, "_upper_thrust_fix", return_value=list(up)), \
                mock.patch("launch_vehicle.optimization.tw_stages", return_value=free):
            out = webgui.orbit_issue(oc, res)
        search = [o for o in out[0]["options"] if "vehicle.optimise_dv_split" in (o.get("set") or {})]
        assert bool(search) == want, (free, out[0]["options"])
        if search:
            assert search[0]["set"].get("vehicle.optimise_thrust_to_weight") is True


# ---------------------------------------------------------------------------------------------- round 31 (2026-12-27)
def test_r31_a_booster_dome_flatter_than_a_hemisphere_is_refused_with_a_fix_not_a_crash():
    from launch_vehicle.validation import InputError
    d4h = os.path.join(ROOT, "validation", "delta4_heavy.yaml")
    with pytest.raises(InputError) as ei:
        size_vehicle(load_design(d4h, ASSUMP, {"boosters.dome_aspect_ratio": 0.5}), keep_history=False)
    assert "BOOSTDOME" in str(ei.value)
    opts = [o for o in ei.value.options or [] if o.get("path") == "boosters.dome_aspect_ratio"]
    assert opts and opts[0]["value"] == 1.0, ei.value.options


def test_r31_a_lift_off_thrust_fix_not_sized_in_time_says_so():
    from unittest import mock
    from types import SimpleNamespace as NS
    from launch_vehicle import webgui
    res = NS(spec=NS(constraints={"min_tw_liftoff": 1.15}), stages=[NS(tw_ignition=1.0)])
    issues = [{"code": "TWLIFT", "options": [{"label": "Raise each stage-1 engine to 6,428 kN", "value": 6428000.0,
                                              "path": "stages[0].engine.thrust_vac_per_engine_N",
                                              "note": "for a lift-off T/W of about 1.15"}]}]
    with mock.patch.object(webgui, "TWLIFT_CHECK_BUDGET_S", -1.0):
        webgui._twlift_checked("x.yaml", ASSUMP, {}, issues, res)
    assert issues[0]["options"][0]["note"].endswith("not checked: the time for checking ran out"), issues


def test_r31_where_every_fix_of_an_input_refusal_is_refused_again_undoing_is_offered_first():
    import tempfile
    from launch_vehicle import webgui
    fh = os.path.join(ROOT, "examples", "falcon_heavy_boosters_land.yaml")
    ov = {"boosters.thrust_mode": "thrust", "boosters.n_total": 1, "boosters.n_ground_lit": 1,
          "boosters.thrust_vac_each_N": 0.0, "stages[0].engine.thrust_to_weight_ignition": 1.6}
    with pytest.raises(ConfigError) as ei:
        webgui.run_sizing(fh, ASSUMP, ov, tempfile.mkdtemp(), "r31")
    first = ei.value.options[0]
    # the undo, or a fix that takes the next refusal's fix on too: either way the first button sizes
    # its note then says what the flight gave (review/REVIEW_38.md K2b)
    assert first["label"].startswith("Undo") or "checked: it sizes" in first["note"], ei.value.options


def test_r31_put_back_offers_every_input_changed_in_the_refused_block():
    from launch_vehicle import webgui
    soyuz = os.path.join(ROOT, "validation", "soyuz2_1b.yaml")
    ov = {"boosters.n_total": 0, "boosters.n_ground_lit": 0, "boosters.propellant_mass_each_kg": 5000000.0}
    out = webgui._put_back(soyuz, ov, "boosters.n_total", [], ["boosters.n_total", "boosters.n_ground_lit"])
    last = out[0]          # first since round 31 (review/REVIEW_31.md N2): it was the one option of five that sized
    assert last["label"] == "Put back every booster input you changed (3)", out
    assert set(last["set"]) == set(ov) and last["set"]["boosters.n_total"] == 4, last


def test_r31_a_split_found_with_the_strap_ons_landing_held_is_sized_before_it_is_applied():
    import tempfile
    from launch_vehicle import webgui
    soyuz = os.path.join(ROOT, "validation", "soyuz2_1b.yaml")
    out = webgui.run_sizing(soyuz, ASSUMP, {"boosters.recovery.mode": "rtls"}, tempfile.mkdtemp(), "r31")
    # it sizes (it was refused at the optimum found with the landing held, and every fix with it); the split shown is
    # the design's own, and the note says why
    opt = out.get("optimised") or {}
    assert not opt.get("applied") and "landing is flown" in opt.get("why", ""), opt


def test_r31_a_fix_refused_next_for_something_else_takes_that_ones_fix_on_once():
    import tempfile
    from launch_vehicle import webgui
    f9 = os.path.join(ROOT, "examples", "falcon9_recovered.yaml")
    ov = {"stages[0].recovery.q_limit_Pa": 20000.0, "stages[0].frozen.enabled": True,
          "stages[0].frozen.propellant_mass_kg": 287366.9, "stages[0].frozen.dry_mass_kg": 16107.9,
          "stages[0].frozen.thrust_vac_N": 8458018.6}
    from unittest import mock
    with mock.patch.object(webgui, "LAND_FIXES_CROSS_BUDGET_S", 1e9), pytest.raises(SizingError) as ei:
        webgui.run_sizing(f9, ASSUMP, ov, tempfile.mkdtemp(), "r31")
    first = ei.value.options[0]
    assert first["label"].startswith("Unfreeze stage 1, then "), ei.value.options
    # it sizes, and is then flown (review/REVIEW_37.md K2)
    assert "checked: it sizes" in first["note"] and "flown with it" in first["note"], first
    assert first["set"]["stages[0].frozen.enabled"] is False and len(first["set"]) > 1, first


def test_r31_a_step_across_that_fails_keeps_the_fixes_of_the_same_family():
    import tempfile
    from launch_vehicle import webgui
    from launch_vehicle.validation import InputError
    ret = os.path.join(ROOT, "examples", "retalt1.yaml")
    ov = {"stages[1].engine.from_database": "RD-253", "stages[1].engine.thrust_to_weight_ignition": 0.05}
    with pytest.raises(InputError) as ei:
        webgui.run_sizing(ret, ASSUMP, ov, tempfile.mkdtemp(), "r31")
    opts = ei.value.options
    assert opts[0]["label"].startswith("Undo") and "sizes" in opts[0]["note"], opts
    both = next(o for o in opts if o["label"].startswith("Use UDMH, and use N2O4"))
    assert "stages[1].tank.mass_method_fuel" in both["set"], both


# ---------------------------------------------------------------------------------------------- round 32 (2026-12-28)
def test_r32_a_lift_off_thrust_fix_keeps_its_sizing_when_a_later_step_is_refused():
    from launch_vehicle import webgui
    from launch_vehicle.optimization import apply_optimum
    a5 = os.path.join(ROOT, "validation", "ariane5_eca.yaml")
    ov = {"constraints.min_tw_liftoff": 2.2}
    res = size_vehicle(apply_optimum(load_design(a5, ASSUMP, ov))[0], keep_history=False)
    issues = [{"code": "TWLIFT", "options": [{"label": "Raise each stage-1 engine to 12,907 kN", "value": 12907000.0,
                                              "path": "stages[0].engine.thrust_vac_per_engine_N",
                                              "note": "for a lift-off T/W of about 2.20"}]}]
    webgui._twlift_checked(a5, ASSUMP, ov, issues, res)
    assert issues[0]["options"][0]["note"].startswith("checked: sized with it"), issues


def test_r32_a_sizing_that_diverges_offers_the_undo_that_sizes():
    import tempfile
    from launch_vehicle import webgui
    atlas = os.path.join(ROOT, "validation", "atlas5_551.yaml")
    # the split is pinned at the one the case had when this was written (0.703 / 0.297; re-derived since by
    # tools/derive_splits.py): with it this orbit and payload diverge, which is the case the test needs
    ov = {"mission.orbit.type": "GEO_DIRECT", "mission.orbit.inclination_deg": 45.0, "mission.payload_mass_kg": 15991.9,
          "vehicle.dv_fractions": [0.703, 0.297]}
    out = webgui.run_sizing(atlas, ASSUMP, ov, tempfile.mkdtemp(), "r32")
    conv = next(i for i in out["issues"] if i.get("code") == "CONV")
    assert conv["options"] and all("checked: it sizes" in o["note"] for o in conv["options"]), conv


# ---------------------------------------------------------------------------------------------- round 33 (2026-12-28)
def test_r33_a_lift_off_t_w_option_is_sized_and_says_what_it_gives():
    from launch_vehicle import webgui
    from launch_vehicle.optimization import apply_optimum
    ov = {"stages[0].engine.thrust_to_weight_ignition": 1.05}
    res = size_vehicle(apply_optimum(load_design(DEFAULT, ASSUMP, ov))[0], keep_history=False)
    tw = next(i for i in res.issues if i.code == "TWLIFT")
    issues = [{"code": "TWLIFT", "options": [dict(o) for o in (tw.options or [])]}]
    webgui._twlift_checked(DEFAULT, ASSUMP, ov, issues, res)
    o = next(o for o in issues[0]["options"] if o.get("path") == "stages[0].engine.thrust_to_weight_ignition")
    assert o["note"].startswith("checked: sized with it, the vehicle lifts off at T/W"), o


def test_r33_an_orbit_fix_is_flown_and_the_undo_comes_first_when_none_reaches_orbit():
    import tempfile
    from launch_vehicle import webgui
    atlas = os.path.join(ROOT, "validation", "atlas5_551.yaml")
    ov = {"boosters.n_total": 1, "boosters.n_ground_lit": 1}
    out = webgui.run_sizing(atlas, ASSUMP, ov, tempfile.mkdtemp(), "r33")
    miss = next(i for i in out["issues"] if i.get("code") == "ORBITMISS")
    opts = miss["options"]
    assert opts[0]["label"].startswith("Undo your change to boosters"), opts
    thrust = next(o for o in opts if o["label"].startswith("Raise each stage-2 engine"))
    assert "checked: sized and flown with it" in thrust["note"], thrust
    assert "not sized before" not in thrust["note"].lower(), thrust


def test_r33_with_strap_ons_the_split_search_alone_comes_before_the_one_with_the_t_w():
    from launch_vehicle import webgui
    res = _size(BOOSTERS)
    opts = webgui.orbit_issue({"reached": False, "verdict": "suborbital", "headline": "not in orbit"}, res)[0]["options"]
    labels = [o["label"] for o in opts]
    assert labels[-2:] == ["Optimise the split on losses from the simulated flight",
                           "Optimise the split and the thrust-to-weight on losses from the simulated flight"], labels


def test_r33_a_frozen_vehicle_short_of_its_orbit_has_its_unfreeze_fix_checked_and_chained():
    import tempfile
    from launch_vehicle import webgui
    fh = os.path.join(ROOT, "examples", "falcon_heavy.yaml")
    ov = {"stages[0].recovery.mode": "rtls", "stages[0].recovery.propellant_method": "user",
          "stages[0].recovery.propellant_kg": 40000.0}
    out = webgui.run_sizing(fh, ASSUMP, ov, tempfile.mkdtemp(), "r33")
    af = next(i for i in out["issues"] if i.get("code") == "ALLFROZEN" and i.get("level") == "ERROR")
    un = next(o for o in af["options"] if o["label"].startswith("Unfreeze stage 1"))
    assert "checked: it sizes" in un["note"], un


def test_r34_a_negative_perigee_is_offered_a_perigee_that_sizes():
    import tempfile
    from launch_vehicle import webgui
    soyuz = os.path.join(ROOT, "validation", "soyuz2_1b.yaml")
    ov = {"mission.orbit.type": "CUSTOM", "mission.orbit.perigee_altitude_km": -20.0,
          "mission.orbit.apogee_altitude_km": 35786.0, "mission.orbit.inclination_deg": 51.8}
    with pytest.raises(Exception) as ei:
        webgui.run_sizing(soyuz, ASSUMP, ov, tempfile.mkdtemp(), "r34")
    opts = getattr(ei.value, "options", None) or []
    # since review round 41 (F1) an orbit refusal's fixes are sized: where 200 km alone does not size, it is offered chained
    # with what makes it size
    assert any((o.get("path") == "mission.orbit.perigee_altitude_km" and o.get("value") == 200.0)
               or (o.get("set") or {}).get("mission.orbit.perigee_altitude_km") == 200.0 for o in opts), opts


def test_r34_the_orbit_miss_undo_says_whether_it_reaches_orbit():
    import tempfile
    from launch_vehicle import webgui
    from unittest import mock
    atlas = os.path.join(ROOT, "validation", "atlas5_551.yaml")
    # under load the 60 s budget ran out before the undo was flown (the shim, 2026-12-28): the budget is not under test
    with mock.patch.object(webgui, "ORBIT_FIX_CHECK_BUDGET_S", 1e9):
        out = webgui.run_sizing(atlas, ASSUMP, {"boosters.n_total": 1, "boosters.n_ground_lit": 1}, tempfile.mkdtemp(),
                                "r34")
    miss = next(i for i in out["issues"] if i.get("code") == "ORBITMISS")
    assert "flown, it" in miss["options"][0]["note"], miss["options"][0]


def test_r34_frozen_stage_1_lift_off_fixes_are_sized_and_say_what_they_give():
    from launch_vehicle import webgui
    from launch_vehicle.optimization import apply_optimum
    # stage 1 alone frozen at 80 % of its sized thrust: "Raise frozen stage 1's thrust" and "Unfreeze stage 1"
    ov = {k: v for k, v in _frozen(default_sized(), thrust=0.8).items() if k.startswith("stages[0]")}
    res = size_vehicle(apply_optimum(load_design(DEFAULT, ASSUMP, ov))[0], keep_history=False)
    tw = next(i for i in res.issues if i.code == "TWLIFT")
    issues = [{"code": "TWLIFT", "options": [dict(o) for o in (tw.options or [])]}]
    webgui._twlift_checked(DEFAULT, ASSUMP, ov, issues, res)
    valued = [o for o in issues[0]["options"] if _changes(o)]
    assert valued and all("checked" in (o.get("note") or "") for o in valued), issues


def test_r34_an_undo_that_changes_nothing_is_not_offered_on_an_orbit_miss():
    import tempfile
    from launch_vehicle import webgui
    a5 = os.path.join(ROOT, "validation", "ariane5_eca.yaml")
    ov = {"mission.launch_site.site": "SUAS Aerospace (proposed, south-west Ireland)",
          "mission.orbit.type": "GEO_VIA_GTO", "mission.orbit.inclination_deg": 90.0}
    out = webgui.run_sizing(a5, ASSUMP, ov, tempfile.mkdtemp(), "r34")
    miss = next(i for i in out["issues"] if i.get("code") == "ORBITMISS")
    assert not any(o["label"].startswith("Undo your change to mission.launch_site") for o in miss["options"]), miss
    assert any(o["label"].startswith("Undo your change to mission.orbit") for o in miss["options"]), miss


def test_r34_a_frozen_unfreeze_takes_on_the_put_back_of_the_refusal_it_meets():
    import tempfile
    from launch_vehicle import webgui
    fh = os.path.join(ROOT, "examples", "falcon_heavy.yaml")
    ov = {"stages[1].tank.tanks_per_propellant": 3, "stages[1].tank.arrangement": "common_bulkhead",
          "mission.cost_year": 1990, "stages[0].tank.arrangement": "side_by_side", "stages[0].tank.construction": "skinned"}
    out = webgui.run_sizing(fh, ASSUMP, ov, tempfile.mkdtemp(), "r34")
    af = next(i for i in out["issues"] if i.get("code") == "ALLFROZEN" and i.get("level") == "ERROR")
    assert any(o["label"].startswith("Unfreeze stage 1, then ") for o in af["options"]), af["options"]
