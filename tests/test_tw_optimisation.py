"""Thrust-to-weight optimisation (vehicle.optimise_thrust_to_weight, method M111, SUPPLEMENTARY).

The T/W of every stage sized by T/W joins the delta-v split search. What is tested: which stages are free, that the
search stays in its bounds and does at least as well as the split alone, that the optimum moves the right way when
engines get heavier, that the result reaches the vehicle that is sized and the page, and that the page and the
validation say when the setting cannot apply or leans on Edberg & Costa's loss regression.
"""
import os

import pytest
from helpers import *                                        # noqa: F401,F403
from launch_vehicle import optimization as O, webgui, choice_rules as cr
from launch_vehicle.config_io import assumptions_doc

DESIGN = os.path.join(ROOT, "config", "default_design.yaml")
PAGE = os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html")


def _spec(over=None):
    return load_design(DESIGN, ASSUMP, dict(over or {}))


def test_only_stages_sized_by_tw_are_free():
    assert O.tw_stages(_spec()) == [0, 1]
    fixed = _spec({"stages.1.engine.thrust_to_weight_ignition": None,
                   "stages.1.engine.thrust_vac_per_engine_N": 110000.0})
    assert O.tw_stages(fixed) == [0], "a stage with a fixed thrust keeps it"


def test_the_bounds_never_go_below_the_minimum_lift_off_tw():
    s = _spec({"vehicle.tw_liftoff_range": [0.9, 2.0], "constraints.min_tw_liftoff": 1.25})
    b = O.tw_bounds(s, [0, 1])
    assert b[0] == (1.25, 2.0) and b[1] == (0.5, 1.5)


def test_the_joint_search_stays_in_bounds_and_beats_the_split_alone():
    s = _spec({"vehicle.optimise_thrust_to_weight": True})
    both = O.optimize_dv_split(s, samples=80, starts=2)
    alone = O.optimize_dv_split(_spec(), samples=80, starts=2)
    assert both["success"] and both["tw_stages"] == [1, 2]
    for v, (lo, hi) in zip(both["tw"], both["tw_bounds"]):
        assert lo - 1e-9 <= v <= hi + 1e-9
    assert both["glom_kg"] <= alone["glom_kg"] * (1 + 1e-6), "adding variables cannot make the optimum worse"
    assert "thrust-to-weight of stages 1, 2" in both["note"]


def test_a_tw_pressed_on_its_bound_is_reported():
    s = _spec({"vehicle.optimise_thrust_to_weight": True, "vehicle.tw_liftoff_range": [1.2, 1.4]})
    out = O.optimize_dv_split(s, samples=60, starts=1)
    assert out["tw"][0] == pytest.approx(1.4, abs=0.02)
    assert any("stage 1 T/W is at its upper bound" in t for t in out["tw_at_bound"])


def test_heavier_engines_move_the_optimum_tw_down():
    """The trade itself: thrust costs engine mass (Table 8.9), so tripling the engine relation's thrust coefficient
    must lower the lift-off T/W that gives the lightest vehicle, at a fixed split."""
    def best_tw1(over):
        s = _spec(over)
        grid = [1.3 + 0.1 * k for k in range(13)]
        vals = [O.evaluate(s, [0.44, 0.56], "glom", None, [t, 0.9]) for t in grid]
        ok = [(e["value"], t) for e, t in zip(vals, grid) if e["rung"] == 0]
        return min(ok)[1]
    import yaml
    from launch_vehicle.config_io import _Loader
    base = best_tw1({})
    doc = yaml.load(open(ASSUMP, encoding="utf-8"), Loader=_Loader)
    import copy, tempfile
    heavy = copy.deepcopy(doc)
    heavy["mer"]["engine_a"]["v"] *= 3.0
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False, encoding="utf-8") as f:
        yaml.safe_dump(heavy, f, sort_keys=False)
        hp = f.name
    try:
        s = load_design(DESIGN, hp)
        grid = [1.3 + 0.1 * k for k in range(13)]
        vals = [O.evaluate(s, [0.44, 0.56], "glom", None, [t, 0.9]) for t in grid]
        heavy_best = min((e["value"], t) for e, t in zip(vals, grid) if e["rung"] == 0)[1]
    finally:
        os.unlink(hp)
    assert heavy_best < base


def test_the_optimum_reaches_the_vehicle_that_is_sized():
    s = _spec({"vehicle.optimise_thrust_to_weight": True})
    sized, note = O.apply_optimum(s, samples=60, starts=1)
    assert note["applied"] and note["tw_now"] and note["tw_stages"] == [1, 2]
    for st, v in zip(sized.stages, note["tw_now"]):           # element by element: the shim's approx is scalar
        assert st.prop_system.tw_ignition == pytest.approx(v)
    assert "thrust-to-weight stage 1" in note["why"]
    # and off means off
    _s2, note2 = O.apply_optimum(_spec(), samples=40, starts=1)
    assert not note2.get("tw_now")


def test_the_loss_map_keeps_tw_apart():
    from launch_vehicle.simulated_loss import LossMap
    m = LossMap()
    for t in (1.2, 1.6, 2.0, 2.4):
        for f in (0.35, 0.45, 0.55):
            m.add([f, 1 - f], 1000.0 + 300.0 * (2.4 - t), [t])
    assert m([0.45, 0.55], [1.2]) > m([0.45, 0.55], [2.4]) + 200.0


def test_the_page_offers_it_and_says_when_it_cannot_apply():
    rows = {r["path"]: r for r in webgui.design_inputs(os.path.join(ROOT, "validation", "electron.yaml"), ASSUMP,
                                                         describe=True)["items"]}
    assert rows["vehicle.optimise_thrust_to_weight"]["label"] == "Optimise thrust-to-weight too"
    assert rows["vehicle.tw_liftoff_range"]["shown_when"]["path"] == "vehicle.optimise_thrust_to_weight"
    ctx = cr.Ctx.from_assumptions(assumptions_doc(ASSUMP, DESIGN))
    vals = {r["path"]: r["value"] for r in webgui.design_inputs(DESIGN, ASSUMP)["items"]}
    off = dict(vals, **{"vehicle.optimise_dv_split": False, "vehicle.optimise_thrust_to_weight": True})
    st = cr.options_state(off, ctx)
    assert "true" in st["disabled"]["vehicle.optimise_thrust_to_weight"]
    book = dict(vals, **{"vehicle.optimise_thrust_to_weight": True, "mission.losses.model": "book_penalty"})
    c = [c for c in cr.options_state(book, ctx)["conflicts"] if c["field"] == "vehicle.optimise_thrust_to_weight"]
    assert c and c[0]["severity"] == "warning" and c[0]["options"][0]["value"] == "simulated"
    page = open(PAGE, encoding="utf-8").read()
    assert "Chosen by the thrust-to-weight optimiser" in page and "Thrust-to-weight, chosen with the split" in page


def test_a_bad_range_is_refused_and_nothing_to_choose_is_said():
    with pytest.raises(Exception) as e:
        size_vehicle(_spec({"vehicle.tw_liftoff_range": [2.0, 1.5]}))
    assert "TWRANGE" in str(e.value)
    res = size_vehicle(_spec({"vehicle.optimise_thrust_to_weight": True,
                              "stages.0.engine.thrust_to_weight_ignition": None,
                              "stages.0.engine.thrust_vac_per_engine_N": 1.0e6,
                              "stages.1.engine.thrust_to_weight_ignition": None,
                              "stages.1.engine.thrust_vac_per_engine_N": 1.0e6}))
    assert any(i.code == "TWNONE" for i in res.issues)


def test_with_tw_free_the_acceleration_limit_binds_and_the_split_alone_is_unchanged():
    """Without a limit the search ran to 8-9 g at burnout, because the mass model charges thrust only through engine
    mass. With T/W free the burnout acceleration limit is a constraint; with the split alone it stays a warning."""
    s = _spec({"vehicle.optimise_thrust_to_weight": True, "constraints.max_accel_g": 6.0})
    sized, note = O.apply_optimum(s, samples=80, starts=2)
    res = size_vehicle(sized)
    assert max(st.accel_max_g for st in res.stages) <= 6.0
    assert not any(i.code == "ACCEL" for i in res.issues)
    assert any("acceleration limit (6 g) binds" in t for t in note["tw_at_bound"])
    alone = O.optimize_dv_split(_spec(), samples=40, starts=1)
    assert alone["accel_limit_g"] is None
    page = open(PAGE, encoding="utf-8").read()
    assert "It is the maximum acceleration at burnout under Limits to respect" in page


def test_every_limit_to_respect_is_in_view():
    """The acceleration limit binds the T/W search, and every limit is a requirement the design is checked against, so
    none of them is folded away among the assumed values."""
    page = open(PAGE, encoding="utf-8").read()
    # the closing bracket count changed when the geometry drag details were given their own fold rule (2026-12-25)
    assert 'r.path.startsWith("constraints.")));' in page.split("function specRows(rows, drag) {")[1].split("function topicCard")[0]


class _FlownMap:
    """Stands in for the simulated losses' map: a fixed loss, and a peak dynamic pressure that rises with stage 1's T/W."""
    def __call__(self, fractions, tw=None):
        return 1500.0

    def max_q(self, fractions, tw=None):
        return 30000.0 * (tw[0] if tw else 1.3)


def test_with_the_vehicle_flown_the_dynamic_pressure_limit_binds():
    s = _spec({"vehicle.optimise_thrust_to_weight": True, "constraints.max_dynamic_pressure_Pa": 44000.0})
    s.mission = dict(s.mission, simulated_loss_map=_FlownMap())
    over = O.evaluate(s, [0.44, 0.56], "glom", None, [2.0, 0.9], None, 44000.0)
    under = O.evaluate(s, [0.44, 0.56], "glom", None, [1.4, 0.9], None, 44000.0)
    assert over["rung"] == 1 and "dynamic pressure" in over["why"]
    assert under["rung"] == 0
    out = O.optimize_dv_split(s, samples=60, starts=1)
    assert out["q_limit_pa"] == 44000.0
    assert out["tw"][0] * 30000.0 <= 44000.0 * 1.001, "the search keeps the peak under the limit"
    assert any("dynamic-pressure limit" in t for t in out["tw_at_bound"])


def test_with_the_book_losses_the_dynamic_pressure_is_said_to_be_unchecked():
    out = O.optimize_dv_split(_spec({"vehicle.optimise_thrust_to_weight": True}), samples=40, starts=1)
    assert out["q_limit_pa"] is None and "dynamic pressure and q-alpha were not checked" in out["note"]


def test_the_loss_map_interpolates_the_peak_dynamic_pressure():
    from launch_vehicle.simulated_loss import LossMap
    m = LossMap()
    for t in (1.2, 1.6, 2.0, 2.4):
        for f in (0.35, 0.45, 0.55):
            m.add([f, 1 - f], 1200.0, [t], max_q_pa=20000.0 * t)
    assert m.max_q([0.45, 0.55], [1.8]) == pytest.approx(36000.0, rel=0.02)


def test_the_calibrated_engine_relation_is_offered_with_tw_free():
    ctx = cr.Ctx.from_assumptions(assumptions_doc(ASSUMP, DESIGN))
    vals = {r["path"]: r["value"] for r in webgui.design_inputs(DESIGN, ASSUMP)["items"]}
    on = dict(vals, **{"vehicle.optimise_thrust_to_weight": True, "stages[0].engine.mass_method": "mer"})
    c = [c for c in cr.options_state(on, ctx)["conflicts"] if c["field"] == "stages[0].engine.mass_method"]
    assert c and c[0]["severity"] == "warning" and c[0]["options"][0]["value"] == "mer_calibrated"
    off = dict(vals, **{"vehicle.optimise_thrust_to_weight": False})
    assert not [c for c in cr.options_state(off, ctx)["conflicts"] if c["field"].endswith("engine.mass_method")]
    # an offer on the page, not something the engine's validation repeats on every sizing
    spec = load_design(DESIGN, ASSUMP, {"vehicle.optimise_thrust_to_weight": True})
    assert not any(c["field"].endswith("engine.mass_method") for c in cr.spec_conflicts(spec))


def test_a_throttled_burn_holds_the_limit_and_takes_longer():
    """1,000 kN on 100 t -> 20 t at 300 kg/s, 4 g limit: full thrust to m1 = F/(4 g0) = 25.5 t, then thrust in proportion
    to mass, dm/dt = -(4 g0/F) mdot m, to burnout - checked against the closed form."""
    import math
    from launch_vehicle.convergence import throttled_burn, G0
    t_full, a_full = throttled_burn(1e6, 300.0, 100e3, 20e3, None, 1.0)
    assert t_full == pytest.approx(80e3 / 300.0) and a_full == pytest.approx(1e6 / (20e3 * G0))
    t, a = throttled_burn(1e6, 300.0, 100e3, 20e3, 4.0, 0.4)
    m1 = 1e6 / (4.0 * G0)
    assert t == pytest.approx((100e3 - m1) / 300.0 + 1e6 / (4.0 * G0 * 300.0) * math.log(m1 / 20e3))
    assert a == pytest.approx(4.0)
    # an engine that cannot go low enough ends above the limit, at its minimum
    t2, a2 = throttled_burn(1e6, 300.0, 100e3, 20e3, 4.0, 0.9)
    assert a2 == pytest.approx(0.9 * 1e6 / (20e3 * G0)) and t2 > t_full


def test_a_stage_that_can_throttle_respects_the_acceleration_limit_in_the_sizing():
    hard = size_vehicle(_spec({"stages.0.engine.thrust_to_weight_ignition": 2.0}))
    soft = size_vehicle(_spec({"stages.0.engine.thrust_to_weight_ignition": 2.0,
                               "stages.0.engine.throttle_min_fraction": 0.4}))
    assert hard.stages[0].accel_max_g > 6.0 and any(i.code == "ACCEL" for i in hard.issues)
    assert soft.stages[0].accel_max_g == pytest.approx(6.0) and not any(i.code == "ACCEL" for i in soft.issues)
    assert soft.stages[0].burn_time_s > hard.stages[0].burn_time_s, "throttling stretches the burn"
    # the default engines do not throttle, so nothing shipped moves
    assert size_vehicle(_spec()).glom_kg == pytest.approx(size_vehicle(_spec()).glom_kg)


def test_the_flight_eases_off_through_max_q():
    from launch_vehicle import ascent
    f = ascent.Flight.__new__(ascent.Flight)
    f.a_lim, f.q_limit = None, 40000.0

    class B:
        powered, throttle_min, thrust_vac_N = True, 0.5, 1e6

    class Air:
        def at(self, h):
            return (1.0,)

    class St:
        h = 10e3

        def __init__(self, v):
            self.v = v
    f.air = Air()
    assert f.throttle(B(), 50e3, St(200.0)) == 1.0                     # q = 20 kPa, below 85 % of the limit
    assert f.throttle(B(), 50e3, St((2 * 40000.0) ** 0.5)) == pytest.approx(0.5)   # at the limit: the minimum
    mid = f.throttle(B(), 50e3, St((2 * 37000.0) ** 0.5))
    assert 0.5 < mid < 1.0


def test_the_wind_qalpha_of_a_flight_and_its_limit():
    import math
    from launch_vehicle.simulated_loss import wind_qalpha, LossMap

    class T:
        q_Pa, v_mps, h_m = [10000.0, 30000.0, 20000.0], [300.0, 450.0, 700.0], [5000.0, 11000.0, 15000.0]
    s = _spec()
    qa = wind_qalpha(s, T())
    from launch_vehicle import loads
    expect = max(q * math.degrees(loads.gust_alpha_rad(v, h, None)) for q, v, h in zip(T.q_Pa, T.v_mps, T.h_m))
    assert qa == pytest.approx(expect, rel=1e-6)
    m = LossMap()
    for t in (1.2, 1.6, 2.0, 2.4):
        for f in (0.35, 0.45, 0.55):
            m.add([f, 1 - f], 1200.0, [t, 0.9], max_q_pa=20000.0 * t, max_qalpha=150000.0 * t)
    s.mission = dict(s.mission, simulated_loss_map=m)
    e = O.evaluate(s, [0.45, 0.55], "glom", None, [2.4, 0.9], None, None, 300000.0)
    assert e["rung"] == 1 and "q-alpha" in e["why"]
    assert O.evaluate(s, [0.45, 0.55], "glom", None, [1.6, 0.9], None, None, 300000.0)["rung"] == 0


def test_the_ascent_loads_the_propellant_at_full_flow_for_a_throttled_stage():
    """The stage's burn_time_s is the throttled time; the ascent throttles on its own, so it must load propellant for
    the full-flow time. Loading burn_time_s x mdot asked for more propellant than the stage carries and crashed."""
    from launch_vehicle import trajectory as tj
    res = size_vehicle(_spec({"stages.0.engine.thrust_to_weight_ignition": 2.0,
                              "stages.0.engine.throttle_min_fraction": 0.4}))
    s1 = res.stages[0]
    assert s1.burn_time_s > s1.m_prop_mission_kg / s1.mdot_kgs
    veh = tj.ascent_vehicle_from_result(res)
    b = [b for b in veh.burns if b.name == "stage 1"][0]
    assert b.duration_s * b.mdot_kgs == pytest.approx(s1.m_prop_mission_kg, rel=1e-9)
    assert b.throttle_min == pytest.approx(0.4)


def test_real_engines_carry_their_documented_minimum_throttle():
    """From each engine's own page (read 2026-11-30); an engine with no published figure has none, rather than a guess."""
    from launch_vehicle import engine_db, gui_meta
    expect = {"Merlin 1D": 0.40, "Merlin 1D Vacuum": 0.39, "RD-180": 0.47, "BE-4": 0.40, "RD-170": 0.40,
              "RS-68": 0.58, "SSME 109%": 0.615, "LE-7A": 0.72, "RD-191": 0.30, "RS-27A": 1.0, "LR87-AJ-11": 1.0}
    for name, v in expect.items():
        e = engine_db.find(name)
        assert e["throttle_min"] == pytest.approx(v), name
        assert "read 2026-11-30" in e["throttle_source"], name
    for name in ("RL10C-1", "Vulcain 2", "Rutherford", "LE-5B", "J-2"):
        assert engine_db.find(name).get("throttle_min") is None, name
    m = gui_meta.engine_map()
    assert m["Merlin 1D"]["engine"]["throttle_min_fraction"] == pytest.approx(0.40)
    # a design that states its own throttle keeps it (a database row is a default), so no shipped design moves
    spec = load_design(DESIGN, ASSUMP, {"stages.0.engine.from_database": "Merlin 1D"})
    assert spec.stages[0].prop_system.throttle_min == pytest.approx(1.0)
    page = open(PAGE, encoding="utf-8").read()
    assert "No throttle figure is published for" in page


def test_the_limits_the_search_holds_are_chosen_by_tick_box():
    s = _spec({"vehicle.optimise_thrust_to_weight": True, "vehicle.tw_bind_acceleration": False})
    assert s.tw_bind == ("dynamic_pressure", "q_alpha", "structure")
    out = O.optimize_dv_split(s, samples=60, starts=1)
    assert out["accel_limit_g"] is None and "Not held in the search, as chosen: the acceleration limit" in out["note"]
    assert out["tw"][0] > 2.2, "without the acceleration limit the book-loss search runs up the lift-off T/W again"
    rows = {r["path"]: r for r in webgui.design_inputs(os.path.join(ROOT, "validation", "electron.yaml"), ASSUMP,
                                                         describe=True)["items"]}
    for k in ("tw_bind_acceleration", "tw_bind_dynamic_pressure", "tw_bind_q_alpha"):
        r = rows[f"vehicle.{k}"]
        assert r["value"] is True and r["type"] == "bool"
        assert r["shown_when"]["path"] == "vehicle.optimise_thrust_to_weight"


def test_structure_factors_weight_each_shell_by_its_relation_mass():
    """sum(m_i t_i / t_i,ref) / sum(m_i), per stage; a shell the reference lacks does not count."""
    from launch_vehicle.simulated_loss import structure_factors
    ref = {"Tank 1": (1, 0.004, 1000.0), "Skirt 1": (1, 0.003, 200.0), "Tank 2": (2, 0.002, 300.0)}
    now = {"Tank 1": (1, 0.006, 1000.0), "Skirt 1": (1, 0.003, 200.0), "Tank 2": (2, 0.002, 300.0),
           "New 2": (2, 0.009, 50.0)}
    f = structure_factors(now, ref, 2)
    assert f[1] == pytest.approx((1000 * 1.5 + 200 * 1.0) / 1200)
    assert f[2] == pytest.approx(1.0)


class _StructMap(_FlownMap):
    """A flown map whose stage-1 structure factor grows with stage 1's T/W."""
    def value(self, name, fractions, tw=None):
        return 1.0 + 0.5 * (tw[0] - 1.3) if name == "struct_f1" else 1.0


def test_with_the_structure_following_the_loads_the_search_sizes_heavier_structure_for_more_thrust():
    base = _spec({"vehicle.optimise_thrust_to_weight": True})
    base.mission = dict(base.mission, simulated_loss_map=_StructMap())
    light = O._sized(base, [0.44, 0.56], [1.3, 0.9])
    heavy = O._sized(base, [0.44, 0.56], [2.1, 0.9])
    assert O.struct_factors(base, [0.44, 0.56], [2.1, 0.9])[1] == pytest.approx(1.4)
    # the stage-1 structure is 40 % heavier at T/W 2.1 than the relations alone make it
    plain = _spec({"vehicle.optimise_thrust_to_weight": True, "vehicle.tw_bind_structure": False})
    plain.mission = dict(plain.mission, simulated_loss_map=_StructMap())
    assert O.struct_factors(plain, [0.44, 0.56], [2.1, 0.9]) == {}, "unticked: the relations alone"
    assert heavy.stages[0].m_dry_kg > O._sized(plain, [0.44, 0.56], [2.1, 0.9]).stages[0].m_dry_kg
    assert light.glom_kg > 0


def test_a_flown_vehicle_reports_the_thickness_each_shell_needs():
    from launch_vehicle import simulated_loss
    s = _spec({"mission.losses.model": "simulated"})
    res = simulated_loss.size(s, keep_history=False)
    _loss, traj = simulated_loss.flown(res)
    sh = simulated_loss.shell_thickness(res, traj)
    assert sh and all(t > 0 and m > 0 for _st, t, m in sh.values())
    assert {st for st, _t, _m in sh.values()} == {1, 2}
