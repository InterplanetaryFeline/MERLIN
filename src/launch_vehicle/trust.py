"""How far to trust a result: what the same calculation got wrong on real vehicles like this one.

Every validation vehicle has been sized the way the Size button does it (tools/measure_accuracy_record.py writes
config/accuracy_record.json). Here the ones of the same kind are picked out and their errors read back. It is a record, not a
model: no distribution is assumed, the numbers are the errors that were measured, and a handful of vehicles is a small
sample. It also says when the design is outside what the record covers.
"""
from __future__ import annotations

import functools
import json
import os
import statistics

from . import paths

#: fewer vehicles of the same kind than this and all of them are used instead
ENOUGH = 4
KINDS = {"liquid": "liquid stages and no boosters", "boosted": "a liquid core with strap-on boosters", "solid": "solid stages one above the other"}


def kind_of(spec) -> dict:
    solids = sum(1 for s in spec.stages if s.is_solid)
    return {"kind": "boosted" if spec.boosters is not None else "solid" if solids > len(spec.stages) / 2 else "liquid",
            "stages": len(spec.stages), "fuels": sorted({s.fuel for s in spec.stages if not s.is_solid and s.fuel})}


@functools.lru_cache(maxsize=1)
def record(path: str | None = None) -> dict | None:
    try:
        with open(path or os.path.join(paths.ROOT, "config", "accuracy_record.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


#: what the Summary calls each loss model; the names follow the loss-model choices on the Configure tab (gui_meta.py)
LOSS_NAMES = {"book_penalty": "Edberg & Costa's loss formula", "book_k1k2": "Edberg & Costa's k1/k2 loss form",
              "book_simple": "Edberg & Costa's simple loss form", "simulated": "losses from the simulated flight",
              "user": "losses given in the design file"}
#: the same for the design itself, whose losses may have been typed on the page rather than in its file (round 41, T2)
MY_LOSS_NAMES = dict(LOSS_NAMES, user="losses you gave")
#: and for a vehicle of the record, whose own file gives them
THEIR_LOSS_NAMES = dict(LOSS_NAMES, user="the losses given in their own files")


@functools.lru_cache(maxsize=64)
def file_losses(key: str) -> str | None:
    """The loss model a validation case's own file sets. The record's "formula" set sizes each case with it, so it is
    Edberg & Costa's formula for most and the losses given in the file for a few."""
    try:
        import yaml
        with open(os.path.join(paths.ROOT, "validation", key + ".yaml"), encoding="utf-8") as fh:
            m = (((yaml.safe_load(fh) or {}).get("mission") or {}).get("losses") or {}).get("model")
    except (OSError, ValueError, AttributeError, ImportError):
        return None
    m = m.get("v") if isinstance(m, dict) else m
    return m if m in LOSS_NAMES else None


def sized_with(mine: str, theirs: list) -> tuple[str, str | None]:
    """The sentence that says which losses the listed vehicles were sized with, against the design's own, and the
    model of the vehicles that are marked (those sized with other losses than most of them), if any."""
    name = MY_LOSS_NAMES.get(mine, LOSS_NAMES["book_penalty"])
    if mine == "simulated":
        return "Sized with losses from the simulated flight, like your design.", None
    known = [m for m in theirs if m]
    common = max(set(known), key=known.count) if known else mine
    others = sorted(set(known) - {common})
    marked = (" The vehicles marked * were sized with " + " or ".join(THEIR_LOSS_NAMES[m] for m in others) + ".") if others else ""
    if common == mine:
        return f"Sized with {name}, like your design.{marked}", common
    return (f"Your design uses {name}. These vehicles were sized with the losses their own design files set: "
            f"{THEIR_LOSS_NAMES[common]}.{marked}"), common


def _spread(errors, value=None):
    """The measured errors as a typical size, a range, and where the real figure would be if this one were as wrong."""
    if len(errors) < 3:
        return None
    e = sorted(errors)
    out = {"n": len(e), "typical": statistics.median(abs(x) for x in e), "low": e[0], "high": e[-1], "bias": statistics.median(e)}
    if value:
        out["value"] = value
        out["real_low"], out["real_high"] = value / (1 + e[-1]), value / (1 + e[0])
    return out


def assess(res, design_key: str = "") -> dict | None:
    """What the Summary shows. `design_key` is the design's file name: a real vehicle is not compared with itself."""
    rec = record()
    if not rec:
        return None
    me = kind_of(res.spec)
    mine = res.spec.mission.get("loss_model") or "user"
    model = "simulated" if mine == "simulated" else "formula"
    sized = {k: v for k, v in rec["vehicles"].items() if k != design_key and "glom" in v[model]}
    same = {k: v for k, v in sized.items() if v["kind"]["kind"] == me["kind"]}
    use, alike = (same, True) if len(same) >= ENOUGH else (sized, False)
    if len(use) < 3:
        return None
    errs = lambda f: [x for x in (f(v[model]) for v in use.values()) if x is not None]      # noqa: E731
    rows = [dict(label="Lift-off mass", unit="t", **(_spread(errs(lambda m: m["glom"]), res.glom_kg / 1e3) or {})),
            dict(label="Length", unit="m", **(_spread(errs(lambda m: m["length"]), res.geometry.total_length) or {}))]
    n = len(res.stages)
    for what, lab, get in (("prop", "propellant", lambda s: s.m_prop_loaded_kg), ("dry", "mass at burnout, empty", lambda s: s.m_inert_burnout_kg)):
        for name, i in (("First stage", 1), ("Last stage", n)):
            def of(v, i=i, n=n, what=what):
                st = v["stages"]
                return (st.get("1" if i == 1 else max(st, key=int)) or {}).get(what) if st else None
            sp = _spread(errs(of), get(res.stages[i - 1]) / 1e3)
            if sp and (i == 1 or n > 1):
                rows.append(dict(label=f"{name}: {lab}", unit="t", **sp))
    rows = [r for r in rows if "typical" in r]
    # the "formula" set sizes each vehicle with its own file's losses, which are not all one model (T1, round 40)
    theirs = {k: (file_losses(k) if model == "formula" else "simulated") for k in use}
    sentence, common = sized_with(mine, list(theirs.values()))
    listed = sorted(({"title": v["title"], "glom_t": v["glom_t"], "length_m": v.get("length_m"), "glom": v[model]["glom"], "length": v[model]["length"], "reaches": v[model]["reaches"],
                      "marked": bool(common and theirs[k] and theirs[k] != common)}
                     for k, v in use.items()), key=lambda r: abs(r["glom"]))
    failed = [v["title"] for k, v in rec["vehicles"].items() if k != design_key and "glom" not in v[model]
              and (not alike or v["kind"]["kind"] == me["kind"])]
    return {"rows": rows, "vehicles": listed, "failed": failed, "alike": alike, "kind": KINDS[me["kind"]], "model": model, "sized_with": sentence, "same_losses": common in (None, mine),
            "measured": rec["measured"], "outside": _outside(res, me, rec), "within": sum(1 for r in listed if abs(r["glom"]) <= 0.10)}


def _outside(res, me, rec) -> list:
    """What this design has that no vehicle in the record does."""
    real = list(rec["vehicles"].values())
    out = []
    lo, hi = min(v["glom_t"] for v in real), max(v["glom_t"] for v in real)
    g = res.glom_kg / 1e3
    if g < lo or g > hi:
        out.append(f"at {g:,.1f} t it is {'lighter' if g < lo else 'heavier'} than every vehicle in the record ({lo:,.0f} to {hi:,.0f} t)")
    seen = [f for v in real for f in v["kind"]["fuels"]]
    for f in me["fuels"]:
        k = seen.count(f)
        if k == 0:
            out.append(f"no vehicle in the record burns {f}")
        elif k == 1:
            out.append(f"only one vehicle in the record burns {f}")
    if len(res.stages) not in {v["kind"]["stages"] for v in real}:
        out.append(f"no vehicle in the record has {len(res.stages)} stages")
    if getattr(res, "recovery", None):
        out.append("its first stage lands: only two such designs have been checked (docs/RECOVERY.md), and both have first stages lighter than the real ones")
    if res.spec.mission.get("air_launch"):
        out.append("it is dropped from an aircraft, as only Pegasus XL is")
    return out
