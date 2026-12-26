"""Strap-on boosters set by their vacuum thrust instead of their burn time (boosters.thrust_mode, added 2026-12-22),
and the Boosters tab split into topic cards."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from launch_vehicle.config_io import ConfigError, load_design          # noqa: E402
from launch_vehicle.convergence import burn_fixes_as_thrust, size_vehicle   # noqa: E402
from launch_vehicle.units import G0                                    # noqa: E402
from launch_vehicle import gui_meta, webgui                            # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
DESIGN = os.path.join(ROOT, "examples", "example_boosters.yaml")
ASSUMP = os.path.join(ROOT, "config", "engineering_assumptions.yaml")


def _spec(over=None):
    return load_design(DESIGN, ASSUMP, over or {})


def test_burn_time_follows_from_the_thrust():
    b = _spec().boosters
    F = 1.25 * b.prop_mass_each_kg * G0 * b.isp_vac_s / b.burn_time_s
    t = _spec({"boosters.thrust_mode": "thrust", "boosters.thrust_vac_each_N": F}).boosters
    assert t.thrust_mode == "thrust"
    assert t.burn_time_s == pytest.approx(b.burn_time_s / 1.25, rel=1e-12)


def test_the_thrust_the_boosters_have_sizes_the_same_vehicle():
    r0 = size_vehicle(_spec(), keep_history=False)
    F = r0.boosters.thrust_vac_each_N
    r1 = size_vehicle(_spec({"boosters.thrust_mode": "thrust", "boosters.thrust_vac_each_N": F}), keep_history=False)
    assert r1.boosters.burn_time_s == pytest.approx(r0.boosters.burn_time_s, rel=1e-9)
    assert r1.boosters.thrust_vac_each_N == pytest.approx(F, rel=1e-9)
    assert r1.glom_kg == pytest.approx(r0.glom_kg, rel=1e-6)


def test_burn_time_mode_ignores_the_thrust():
    b0 = _spec().boosters
    b1 = _spec({"boosters.thrust_vac_each_N": 1.0e6}).boosters
    assert b1.burn_time_s == b0.burn_time_s


def test_thrust_mode_without_a_thrust_is_refused_with_a_fix():
    with pytest.raises(ConfigError) as ei:
        _spec({"boosters.thrust_mode": "thrust"})
    assert ei.value.field == "boosters.thrust_vac_each_N"
    assert ei.value.options[0] == {"label": "Set the burn time instead", "path": "boosters.thrust_mode",
                                   "value": "burn_time"}


def test_a_burn_time_fix_becomes_a_thrust_fix_in_thrust_mode():
    spec = _spec({"boosters.thrust_mode": "thrust", "boosters.thrust_vac_each_N": 6.0e5})
    b = spec.boosters
    opts = [{"label": "Shorten the booster burn to 60 s", "path": "boosters.burn_time_s", "value": 60.0},
            {"label": "other", "path": "boosters.n_total", "value": 2}]
    field, out = burn_fixes_as_thrust(spec, "boosters.burn_time_s", opts)
    assert field == "boosters.thrust_vac_each_N"
    assert out[0]["path"] == "boosters.thrust_vac_each_N"
    assert out[0]["value"] == pytest.approx(b.prop_mass_each_kg * G0 * b.isp_vac_s / 60.0, abs=50.0)
    assert out[0]["label"].startswith("Raise the booster thrust to")
    assert out[1] == opts[1]
    # in burn-time mode nothing changes
    assert burn_fixes_as_thrust(_spec(), "boosters.burn_time_s", opts) == ("boosters.burn_time_s", opts)


def _rows():
    out = webgui.design_inputs(DESIGN, ASSUMP, describe=True)
    items = out["items"] if isinstance(out, dict) else out
    return [r for r in items if r["path"].startswith("boosters.")]


def test_the_boosters_tab_has_a_card_per_topic_in_order():
    rows = _rows()
    topics = []
    for r in rows:
        if r["topic"] not in topics:
            topics.append(r["topic"])
    # a solid booster cannot land, so it has no recovery card
    solid = _spec().boosters.kind == "solid"
    assert topics == [t for t, _ in gui_meta._BOOSTER_TOPICS if not (solid and t == "Recovery and landing")]
    assert {r["section"] for r in rows} == {"Strap-on boosters"}


def test_the_thrust_row_starts_at_the_boosters_own_thrust():
    rows = {r["path"]: r for r in _rows()}
    b = _spec().boosters
    mode, thrust, burn = rows["boosters.thrust_mode"], rows["boosters.thrust_vac_each_N"], rows["boosters.burn_time_s"]
    assert mode["value"] == "burn_time" and [c["value"] for c in mode["choices"]] == ["burn_time", "thrust"]
    assert thrust["value"] == pytest.approx(b.prop_mass_each_kg * G0 * b.isp_vac_s / b.burn_time_s, abs=50.0)
    assert thrust["display_units"] == "kN"
    assert thrust["shown_when"] == {"path": "boosters.thrust_mode", "values": ["thrust"], "required": True}
    assert burn["shown_when"] == {"path": "boosters.thrust_mode", "values": ["burn_time"], "required": True}
    assert thrust["topic"] == burn["topic"] == mode["topic"] == "Thrust and Isp"


def test_a_booster_picked_from_the_database_is_set_by_its_burn_time():
    solid = [v for v in gui_meta.engine_map().values() if "booster" in v]
    if not solid:
        pytest.skip("no solid motor in the engine database")
    assert all(v["booster"]["thrust_mode"] == "burn_time" for v in solid)
