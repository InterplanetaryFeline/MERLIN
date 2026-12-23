"""When strap-ons give a stage more delta-v than its share, the refusal says so and offers the levers that work.

Reported 2026-12-12 while probing which real architectures MERLIN can represent: PSLV-, GSLV- and Falcon Heavy-like
vehicles all refused with "the core stage runs out of propellant 0 kg before the boosters burn out", and the fixes
offered were to the boosters (shorten their burn, carry less). The real cause was that the core, which must outlast
its boosters, delivers more than the stage's delta-v share with the least propellant that lets it do so. The bisection
settled on that boundary and reported a 0 kg shortfall.
"""
import copy
import os
import tempfile

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "config", "engineering_assumptions.yaml")


def _raw(key):
    with open(os.path.join(ROOT, "validation", key + ".yaml"), encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _setv(node, keys, v):
    for k in keys[:-1]:
        node = node[k]
    leaf = node[keys[-1]]
    if isinstance(leaf, dict) and "v" in leaf:
        leaf["v"] = v
    else:
        node[keys[-1]] = v


def _pslv_like():
    """A solid core burning 110 s with six 12 t solid strap-ons, four ground-lit and two air-lit, 50 s per group."""
    d = _raw("minotaur1")
    _setv(d, ["stages", 0, "motor", "burn_time_s"], 110.0)
    _setv(d, ["stages", 0, "diameter_m"], 2.8)
    d["boosters"] = copy.deepcopy(_raw("h2a_202")["boosters"])
    for k, v in (("n_total", 6), ("n_ground_lit", 4), ("propellant_mass_each_kg", 12000.0), ("burn_time_s", 50.0),
                 ("diameter_m", 1.0)):
        _setv(d, ["boosters", k], v)
    path = os.path.join(tempfile.mkdtemp(), "pslv_like.yaml")
    with open(path, "w", encoding="utf-8") as fh:
        yaml.safe_dump(d, fh, sort_keys=False)
    return path


def _size(path, overrides):
    from launch_vehicle.config_io import load_design
    from launch_vehicle.convergence import size_vehicle
    return size_vehicle(load_design(path, A, dict(overrides, **{"vehicle.optimise_dv_split": False})),
                        keep_history=False)


def test_the_refusal_names_the_delta_v_share_not_a_zero_kilogram_shortfall():
    from launch_vehicle.convergence import SizingError
    path = _pslv_like()
    try:
        _size(path, {})
    except SizingError as ex:
        msg, opts = str(ex), ex.options or []
    else:
        raise AssertionError("the design as entered should be refused: stage 1's share is below what the core delivers")
    assert "more than its delta-v share" in msg
    assert "runs out of propellant 0 kg" not in msg
    labels = [o["label"] for o in opts]
    assert any(lab.startswith("Give stage 1 ") for lab in labels), labels
    # not offered since 2026-12-23: it starts from the refused split and was refused again every time it was tried
    assert "Let the optimiser choose the split" not in labels


def test_the_offered_share_settles_in_a_few_clicks():
    """A core with a set burn time keeps its mass flow as the share grows, so the offered share converges. The
    probe that found this settled in two clicks; four are allowed. Other refusals that follow (a casing too narrow
    for its propellant) are ordinary geometry fixes and are taken as offered."""
    from launch_vehicle.convergence import SizingError
    path, ov = _pslv_like(), {}
    for _ in range(6):
        try:
            res = _size(path, ov)
            break
        except SizingError as ex:
            opts = [o for o in (ex.options or []) if o.get("path")]
            # the share when it is offered (the lever under test), otherwise the first fix (ordinary geometry fixes)
            opt = next((o for o in opts if o["path"] == "vehicle.dv_fractions"), opts[0] if opts else None)
            assert opt is not None, str(ex)
            ov[opt["path"]] = opt["value"]
    else:
        raise AssertionError(f"still refused after six offered fixes: {ov}")
    assert res.converged
    assert ov["vehicle.dv_fractions"][0] > 0.3


def test_a_thrust_to_weight_core_is_not_offered_a_share_that_chases_itself():
    """In thrust-to-weight mode a larger share is a larger core with more thrust, and the minimum moves with it
    (56, 66, 71, 77, 81 % in five clicks on a Falcon Heavy-like vehicle), so the share is not offered there."""
    from launch_vehicle.convergence import _share_fixes
    from launch_vehicle.config_io import load_design
    spec = load_design(os.path.join(ROOT, "validation", "falcon9.yaml"), A)
    st = spec.stages[0]
    assert st.prop_system.tw_ignition is not None
    opts = _share_fixes(spec, st, 3000.0, 4000.0, mdot_now=3000.0, mdot_max=None, isp_ref=282.0, boost_thrust=1e7)
    assert not any(o.get("path") == "vehicle.dv_fractions" for o in opts)
    assert any(o.get("explain") for o in opts)          # it says why instead


def test_a_booster_casing_that_cannot_be_built_is_a_sizing_refusal_with_fixes():
    from launch_vehicle.convergence import SizingError
    path = _pslv_like()
    try:
        _size(path, {"boosters.propellant_mass_each_kg": 300.0})       # far too little for a 1 m casing
    except SizingError as ex:
        assert "solid motor" in str(ex)
        assert ex.options
    else:
        raise AssertionError("a 300 kg load in a 1 m casing leaves no barrel and should be refused")
