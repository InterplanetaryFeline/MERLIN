"""Lock all diameters (Stages tab). Reported 2026-12-09: "I keep getting an error about an invalid (old) diameter, even
though I've locked the new value". The lock keeps the fairing wide enough for the payload, but it read the payload's
width from `fairing.envelope_diameter_m`, which no design has: the input is `mission.payload_envelope_diameter_m`. So a
lock narrower than the payload put the fairing at the lock, and the sizing refused with the payload's own diameter -
Falcon 9 locked at 3.5 m: "payload envelope plus radial clearance (3.60 m) does not fit inside the 3.50 m fairing".
"""
from __future__ import annotations
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSUMPTIONS = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
PAGE = os.path.join(ROOT, "src", "launch_vehicle", "gui_static", "index.html")


def _page():
    return open(PAGE, encoding="utf-8").read()


def _apply_lock_body():
    s = _page()
    a = s.index("function applyLock(D)")
    return s[a:s.index("\nfunction setLock", a)]


def test_every_path_the_lock_reads_is_an_input_the_designs_have():
    from launch_vehicle import webgui
    body = _apply_lock_body()
    read = set(re.findall(r'valueOf\("([^"]+)"\)', body))
    assert "mission.payload_envelope_diameter_m" in read and "fairing.radial_clearance_m" in read
    for design in ("config/default_design.yaml", "validation/falcon9.yaml"):
        paths = {i["path"] for i in webgui.design_inputs(os.path.join(ROOT, design), ASSUMPTIONS)["items"]}
        assert "mission.payload_envelope_diameter_m" in paths and "fairing.radial_clearance_m" in paths


def test_a_lock_narrower_than_the_payload_keeps_the_fairing_clear_of_it():
    """What applyLock writes, done here on the server side: the fairing at envelope + 2 x clearance, the stages at the
    lock. The sizing then has no fairing refusal, and every diameter it quotes is one the lock or the payload set."""
    from launch_vehicle import webgui
    p = os.path.join(ROOT, "validation", "falcon9.yaml")
    val = {i["path"]: i["value"] for i in webgui.design_inputs(p, ASSUMPTIONS)["items"]}
    D = 3.5
    need = float(val["mission.payload_envelope_diameter_m"]) + 2 * float(val["fairing.radial_clearance_m"])
    assert need > D                                      # the case that failed: the payload is wider than the lock
    ov = {k: D for k in val if re.fullmatch(r"stages\[\d+\]\.diameter_m", k)}
    ov["fairing.diameter_m"] = round(need + 0.005, 3)
    pv = webgui.preview_geometry(p, ov)
    assert pv["ok"]
    assert not any("FAIRFIT" in e or "fairing" in e for e in pv["errors"])


def test_a_shape_change_keeps_the_lock():
    """Adding a stage, switching a stage liquid/solid or fitting boosters reloads the design as a draft; the lock was
    switched off by that reload without a word."""
    s = _page()
    for fn in ("async function switchStageType", "async function setStageCount", "async function setBoosters"):
        a = s.index(fn)
        body = s[a:s.index("\n}\n", a)]
        assert "const lockWas = {...S.diaLock};" in body and "if (lockWas.on)" in body, fn
