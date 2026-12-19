"""Stage 1 on a multiple of stage 2's engines (engine_match.py), and the total thrust per stage in the results.

Asked for on 2026-12-09: "an option where the engines for the first and second stages are the same, but the first stage
uses a multiple of the number of engines found in the second stage ... scale the quantity to get as close as possible to
the target TWR", and "the total thrust of a stage - thrust per engine times the number of engines - in the results".
The owner chose the shared CORE (propellants, mixture ratio, mass flow per engine) with stage 1 keeping its own sea-level
nozzle, because the upper stage's engine is a vacuum engine in most designs and would not work at sea level.
"""
from __future__ import annotations
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from launch_vehicle import engine_match                                                # noqa: E402
from launch_vehicle.config_io import load_design                                       # noqa: E402
from launch_vehicle.convergence import size_vehicle                                    # noqa: E402
from launch_vehicle.validation import InputError                                       # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSUMPTIONS = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
DEFAULT = os.path.join(ROOT, "config", "default_design.yaml")
THREE_STAGE = os.path.join(ROOT, "examples", "example_3stage_leo.yaml")
ARIANE = os.path.join(ROOT, "validation", "ariane64.yaml")
ON = {"stages[0].engine.use_upper_stage_engine": True}
G0 = 9.80665


def _sized(path, **ov):
    return size_vehicle(load_design(path, ASSUMPTIONS, {**ON, **ov}), keep_history=False)


def test_stage_1_shares_stage_2s_engine_core_with_its_own_nozzle():
    r = _sized(DEFAULT)
    n1, n2 = r.spec.stages[0].prop_system.n_engines, r.spec.stages[1].prop_system.n_engines
    m = r.engine_match
    assert n1 == m["n_engines"] and n1 % n2 == 0
    # the same mass flow per engine on both stages: the core
    assert abs(r.stages[0].mdot_kgs / n1 - r.stages[1].mdot_kgs / n2) < 1e-6 * r.stages[1].mdot_kgs
    # each stage's thrust is that mass flow at ITS OWN vacuum Isp: stage 1 keeps its sea-level nozzle
    e1, e2 = r.spec.stages[0].prop_system, r.spec.stages[1].prop_system
    assert abs(r.stages[0].thrust_vac_N / n1 - m["mdot_each_kgs"] * G0 * e1.isp_vac_s) < 1e-3
    assert abs(r.stages[1].thrust_vac_N / n2 - m["mdot_each_kgs"] * G0 * e2.isp_vac_s) < 1e-3
    assert e1.isp_vac_s != e2.isp_vac_s and r.spec.stages[0].of_ratio == r.spec.stages[1].of_ratio


def test_the_count_is_a_multiple_of_stage_2s_and_the_closest_to_the_target():
    r = _sized(THREE_STAGE)
    m = r.engine_match
    assert m["n_upper"] == 2 and m["n_engines"] % 2 == 0
    tried = {int(n): tw for n, tw in m["tried"].items() if tw is not None}
    assert len(tried) >= 2 and all(n % 2 == 0 for n in tried)
    best = min(tried, key=lambda n: abs(tried[n] - m["target_tw"]))
    assert m["n_engines"] == best and abs(r.stages[0].tw_ignition - m["tw"]) < 1e-12
    # a count either side of the chosen one was sized, so "closest" is a comparison and not a guess
    assert min(tried) < m["n_engines"] or max(tried) > m["n_engines"]


def test_where_the_count_barely_moves_the_t_w_the_lightest_vehicle_is_taken():
    """Ariane 64: strap-ons burn alongside the core, so each core engine added burns more core propellant before they
    separate, and 8, 9 and 10 engines all give a T/W of 1.40 while each adds 8 t."""
    r = _sized(ARIANE)
    m = r.engine_match
    assert "lightest vehicle was taken" in m["why"]
    assert m["n_engines"] == min(int(n) for n, tw in m["tried"].items() if tw is not None)


def test_stage_1_takes_stage_2s_propellants_and_insulation():
    """Asked for 2026-12-14: with the option on, stage 1's fuel and oxidiser are stage 2's, set and greyed like the mixture
    ratio, where they used to be refused when they differed. Their tank insulation comes with them."""
    spec = load_design(DEFAULT, ASSUMPTIONS, ON)
    spec.stages[0].fuel = "LH2"
    r = engine_match.size(spec)
    s1, s2 = r.spec.stages[0], r.spec.stages[1]
    assert (s1.fuel, s1.oxidizer) == (s2.fuel, s2.oxidizer)
    assert s1.tank.insulated == s2.tank.insulated
    st = r.engine_match["stage1"]
    assert st["stages[0].fuel"] == s2.fuel and st["stages[0].oxidizer"] == s2.oxidizer
    assert any("propellants set to stage 2's" in n for n in r.engine_match["notes"])


def test_stage_1s_isp_is_stage_2s_carried_to_its_own_nozzle():
    """Same chamber, own expansion ratio: Isp_vac1 = Isp_vac2 Cf_vac(eps1) / Cf_vac(eps2), and at sea level that less the
    back pressure on the exit, with Ae/mdot = eps c*/Pc from the engine - so it does not move with the vehicle's size
    (taking Ae from the typed exit diameter gave 269 s before the optimiser re-split the design and 285 s after)."""
    from launch_vehicle.optimization import apply_optimum
    spec = load_design(DEFAULT, ASSUMPTIONS, {**ON, "vehicle.optimise_dv_split": False})
    e1, e2 = spec.stages[0].engine, spec.stages[1].engine
    g = float(spec.mer.get("engine_share_gamma", 1.2))
    want_vac = e2.isp_vac_s * engine_match.cf_vac(e1.expansion_ratio, g) / engine_match.cf_vac(e2.expansion_ratio, g)
    cstar = e2.isp_vac_s * G0 / engine_match.cf_vac(e2.expansion_ratio, g)
    want_sl = want_vac - 101325.0 * e1.expansion_ratio * cstar / (e2.chamber_pressure_Pa * G0)
    vals = []
    for opt in (False, True):
        s, _ = apply_optimum(load_design(DEFAULT, ASSUMPTIONS, {**ON, "vehicle.optimise_dv_split": opt}))
        st = size_vehicle(s, keep_history=False).engine_match["stage1"]
        vals.append((st["stages[0].engine.isp_vac_s"], st["stages[0].engine.isp_sl_s"]))
    assert vals[0] == vals[1], "the vehicle's size must not move a shared engine's Isp"
    assert abs(vals[0][0] - want_vac) < 0.01 and abs(vals[0][1] - want_sl) < 0.01
    assert want_sl < want_vac < e2.isp_vac_s                  # a shorter nozzle, and back pressure at sea level


def test_the_thrust_coefficient_rises_with_expansion_and_its_gamma_matters_little():
    assert engine_match.cf_vac(16, 1.2) < engine_match.cf_vac(100, 1.2) < engine_match.cf_vac(165, 1.2)
    for a, b in ((20, 100), (16, 165)):
        r = [engine_match.cf_vac(a, g) / engine_match.cf_vac(b, g) for g in (1.15, 1.2, 1.25)]
        assert abs(r[0] / r[1] - 1) < 0.02 and abs(r[2] / r[1] - 1) < 0.02     # the measured spread, 2026-12-14


def test_the_option_is_for_stage_1_only():
    from launch_vehicle.validation import validate_spec
    spec = load_design(DEFAULT, ASSUMPTIONS)
    spec.stages[1].prop_system.use_upper_engine = True
    try:
        validate_spec(spec)
        codes = []
    except InputError as ex:
        codes = [str(ex)]
    assert any("ENGMATCH" in c or "first-stage option" in c for c in codes)


def test_off_by_default_and_nothing_changes():
    a = size_vehicle(load_design(DEFAULT, ASSUMPTIONS), keep_history=False)
    assert getattr(a, "engine_match", None) is None and not engine_match.wanted(a.spec)


def test_simulated_losses_size_with_the_option():
    """With Edberg & Costa's first guess a fixed-thrust stage 1 ran out of flights before its loss settled; the candidates
    now start from the loss the sizing at the target settled on."""
    r = _sized(DEFAULT, **{"mission.losses.model": "simulated"})
    assert r.converged and r.engine_match["n_engines"] >= 1
    assert (r.budget.info.get("simulated_loss") or {}).get("settled")


# ---- the GUI ---------------------------------------------------------------------------------------------------------

def test_the_gui_offers_the_option_under_stage_1s_engine_count():
    from launch_vehicle import webgui
    items = webgui.design_inputs(DEFAULT, ASSUMPTIONS)["items"]
    paths = [i["path"] for i in items]
    k = paths.index("stages[0].engine.use_upper_stage_engine")
    assert paths[k - 1] == "stages[0].engine.n_engines" and items[k]["type"] == "bool" and items[k]["value"] is False
    assert items[k]["provenance"] == "user"          # a choice of yours, not an assumption folded away with them
    # and on the Stages tab it is a panel in the engine-count row, like Lock all diameters in the diameter row,
    # not a row among the assumed values that only a search found (owner, 2026-12-09)
    page = open(os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html"), encoding="utf-8").read()
    assert 'if (k === "engine.n_engines")' in page and "function engineSharePanel()" in page
    assert "if (it.path === SHARE_PATH) continue;" in page
    assert "stages[1].engine.use_upper_stage_engine" not in paths
    from launch_vehicle import gui_meta
    assert "use_upper_stage_engine" in open(gui_meta.__file__, encoding="utf-8").read()


def test_the_result_carries_the_choice_and_the_thrust_per_stage():
    import tempfile
    from launch_vehicle import webgui
    with tempfile.TemporaryDirectory() as tmp:
        out = webgui.run_sizing(DEFAULT, ASSUMPTIONS, dict(ON), tmp, "em1")
        st = webgui._STATE["em1"]
    m = out["engine_match"]
    assert m and out["stages"][0]["n_engines"] == m["n_engines"]
    assert st["res"].spec.stages[0].prop_system.n_engines == m["n_engines"]     # what the analyses are handed
    for s in out["stages"]:
        assert abs(s["thrust_vac_each_N"] * s["n_engines"] - s["thrust_vac_N"]) < 1e-6 * s["thrust_vac_N"]


def test_total_stage_thrust_is_thrust_per_engine_times_the_count():
    from launch_vehicle import webgui
    for path in (DEFAULT, ARIANE, os.path.join(ROOT, "validation", "scout_g1.yaml")):
        res = size_vehicle(load_design(path, ASSUMPTIONS), keep_history=False)
        j = webgui.result_json(res, "t")
        for s, spec_st in zip(j["stages"], res.spec.stages):
            n = 1 if spec_st.is_solid else spec_st.prop_system.n_engines
            assert s["n_engines"] == n
            assert abs(s["thrust_vac_each_N"] * n - s["thrust_vac_N"]) < 1e-6 * s["thrust_vac_N"]
            if s["thrust_sl_N"]:
                assert abs(s["thrust_sl_each_N"] * n - s["thrust_sl_N"]) < 1e-6 * s["thrust_sl_N"]
            else:
                assert s["thrust_sl_each_N"] is None                       # a vacuum engine has no sea-level thrust
        if j["boosters"]:
            b = j["boosters"]
            core_sl = j["stages"][0]["thrust_sl_N"]
            assert abs(core_sl + b["n_total"] * b["thrust_sl_each_N"] - j["liftoff_thrust_N"]) < 1e-6 * j["liftoff_thrust_N"]


def test_the_page_shows_the_thrust_table_and_the_choice():
    page = open(os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html"), encoding="utf-8").read()
    assert "Stage total, vacuum [kN]" in page and "Stage total, sea level [kN]" in page
    assert "thrust per engine × number of engines" in page
    assert "Engines shared with stage 2" in page and "r.engine_match" in page


def test_stage_1s_nozzle_takes_stage_2s_throat_at_its_own_expansion_ratio():
    """The default design's 1.20 m exit was drawn for its own 968 kN engines; on stage 2's 439 kN core it was kept, and
    13 of them could not fit the 4 m stage (owner, 2026-12-09: "I have 6 engines but the error says 13 don't fit")."""
    import math
    r = _sized(DEFAULT)
    e1, e2 = r.spec.stages[0].prop_system, r.spec.stages[1].prop_system
    env2 = r.stages[1].envelope
    k = math.sqrt(e1.expansion_ratio / e2.expansion_ratio)
    assert abs(e1.exit_diameter_m - k * env2.exit_diameter_m) < 1e-9 and abs(e1.length_m - k * env2.length_m) < 1e-9


def test_writing_the_values_back_gives_the_same_values():
    """The GUI writes stage1 into the inputs, like Lock all diameters; sizing again must not move them."""
    m = _sized(DEFAULT).engine_match
    assert set(m["stage1"]) >= {"stages[0].engine.n_engines", "stages[0].engine.exit_diameter_m", "stages[0].engine.length_m"}
    again = _sized(DEFAULT, **m["stage1"]).engine_match
    assert again["stage1"] == m["stage1"]


def test_an_engine_fit_refusal_says_the_count_came_from_the_option():
    r = _sized(DEFAULT)                                        # split as entered: 13 small engines, one ring too few
    fit = [i.message for i in r.issues if i.code == "ENGFIT" and i.level == "ERROR"]
    assert fit and all("use a multiple of the 2nd stage's engines" in m for m in fit)


def test_the_preview_reports_the_count_it_chose():
    from launch_vehicle import webgui
    pv = webgui.preview_geometry(DEFAULT, dict(ON))
    assert pv["ok"] and pv["engine_match"]["n_engines"] == pv["stages"][0]["n_engines"]
    assert webgui.preview_geometry(DEFAULT, {})["engine_match"] is None
    page = open(os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html"), encoding="utf-8").read()
    assert "Preview, with the split as entered" in page
    # ticking writes the values into stage 1's fields and greys them; unticking puts the user's back
    assert "function applyShare(m)" in page and "function restoreShare()" in page
    assert "path in S.share.saved" in page


def test_the_carried_isp_predicts_merlin_1d_from_merlin_vacuum_within_2_percent():
    """One core, two nozzles: Falcon 9's Merlin 1D under its Merlin 1D Vacuum. From the vacuum engine's published Isp and
    expansion ratio, the method predicts the sea-level engine 1.4 % high at the assumed gamma of 1.2 (measured
    2026-12-14, docs/SHARED_ENGINE.md). gamma is not fitted to this pair; this pins the measured error."""
    from launch_vehicle import engine_db
    rows = {r["name"]: r for r in engine_db.entries()}
    sl, vac = rows["Merlin 1D"], rows["Merlin 1D Vacuum"]
    g = 1.2
    cf2 = engine_match.cf_vac(vac["expansion_ratio"], g)
    isp_vac = vac["isp_vac_s"] * engine_match.cf_vac(sl["expansion_ratio"], g) / cf2
    cstar = vac["isp_vac_s"] * G0 / cf2
    isp_sl = isp_vac - 101325.0 * sl["expansion_ratio"] * cstar / (sl["chamber_pressure_Pa"] * G0)
    assert abs(isp_vac / sl["isp_vac_s"] - 1) < 0.02, isp_vac
    assert abs(isp_sl / sl["isp_sl_s"] - 1) < 0.02, isp_sl
    assert round(isp_vac, 1) == 315.3 and round(isp_sl, 1) == 286.0       # the figures docs/SHARED_ENGINE.md gives
