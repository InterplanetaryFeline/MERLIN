"""Review round 54 (2026-12-31): a solid motor's casing inputs and nozzle embed fraction are checked at once."""
from helpers import *                                        # noqa: F401,F403
from launch_vehicle.config_io import load_design
from launch_vehicle.validation import validate_spec, InputError

DESIGN = "examples/example_solid_smallsat.yaml"
ASSUMP = "config/engineering_assumptions.yaml"


def _refusal(ov):
    try:
        validate_spec(load_design(DESIGN, ASSUMP, ov))
    except InputError as e:
        return e
    return None


def test_p2_mass_fraction_without_a_fraction_is_refused_naming_the_input():
    e = _refusal({"stages[0].motor.casing_mass_method": "mass_fraction", "stages[0].motor.casing_mass_fraction": None})
    assert e is not None and "casing_mass_fraction above 0" in str(e)


def test_p2_a_negative_user_casing_mass_is_refused():
    e = _refusal({"stages[0].motor.casing_mass_method": "user_mass", "stages[0].motor.casing_mass_kg": -100})
    assert e is not None and "casing_mass_kg of 0 or more" in str(e)


def test_sm1_a_solid_nozzle_embed_fraction_outside_0_1_is_refused():
    e = _refusal({"stages[0].motor.embed_fraction": 1.5})
    assert e is not None and "nozzle embed fraction must be in [0,1]" in str(e)
    assert _refusal({"stages[0].motor.embed_fraction": 0.35}) is None
