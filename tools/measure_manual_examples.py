"""The worked numbers the user manual quotes for the default design, measured, so that the manual shows them from data.

Writes docs/MANUAL_EXAMPLES_DATA.md, which docs/USER_MANUAL.md shows through tools/doc_tables.py:
    python tools/measure_manual_examples.py

Three measurements, each as the Size button sizes (the split optimiser on, as the default design has it):
  * thrust-to-weight optimisation: the split alone, and the split with the T/W, on Edberg & Costa's losses and on the
    simulated flight, with Edberg & Costa's engine relation, the calibrated one, and engines that throttle to 60 %;
  * picking a real engine for stage 1, applied the way the page applies it (gui_meta.engine_map);
  * Edberg & Costa's closed-form staging optimum against the numerical one;
  * the architecture command's example, Ariane 64 pinned with 1 to 5 P120C, computed as the command computes it (the
    manual showed its console output typed by hand, at 779,654 kg against 770,157 kg; review round 44, D2).
The manual quoted 397,246 kg for the default design in three places, typed by hand, after it had moved to 396,672 kg
(review round 43, D1): the numbers now come from here. Search times depend on the machine and are given as measured.
"""
import datetime
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from launch_vehicle import gui_meta, webgui                                      # noqa: E402
from launch_vehicle.config_io import load_design                                 # noqa: E402
from launch_vehicle.convergence import size_vehicle                              # noqa: E402
from launch_vehicle.optimization import (analytical_optimum_from_result, apply_optimum,  # noqa: E402
                                         glom_for_fractions)

DESIGN = os.path.join(ROOT, "config", "default_design.yaml")
ASSUMP = os.path.join(ROOT, "config", "engineering_assumptions.yaml")
OUT = os.path.join(ROOT, "docs", "MANUAL_EXAMPLES_DATA.md")
PICKS = ("Merlin 1D", "RD-180")


def sized(ov):
    """(result, seconds) of the default design with these overrides, as the Size button sizes it."""
    t = time.time()
    spec, _note = apply_optimum(load_design(DESIGN, ASSUMP, ov))
    return size_vehicle(spec, keep_history=False), time.time() - t


def stages_all(leaf, value):
    n = len(load_design(DESIGN, ASSUMP).stages)
    return {f"stages[{i}].engine.{leaf}": value for i in range(n)}


def pick(stage, name):
    """The overrides the page writes when a real engine is picked for this stage (index.html, the from_database pick)."""
    eng = gui_meta.engine_map()[name]
    items = {it["path"]: it["value"] for it in webgui.design_inputs(DESIGN, ASSUMP)["items"]}
    prefix, ov = f"stages[{stage}].engine.", {f"stages[{stage}].engine.from_database": name}
    by_ratio = items.get(prefix + "thrust_to_weight_ignition") not in (None, "")
    for pre, leaves in ((prefix, eng.get("engine") or {}), (f"stages[{stage}].", eng.get("stage") or {})):
        for leaf, v in leaves.items():
            p = pre + leaf
            if p not in items or v is None or (by_ratio and leaf.startswith("thrust_vac_")):
                continue
            if v != items[p]:
                ov[p] = v
    if (eng.get("engine") or {}).get("mass_user_per_engine_kg") is not None and prefix + "mass_method" in items:
        ov[prefix + "mass_method"] = "user"
    return ov


def kg(x):
    return f"{x:,.0f} kg"


def architecture_rows():
    """What `python -m launch_vehicle.main architecture --design validation/ariane64.yaml --boosters 1 2 3 4 5` prints,
    as a table: sized as the command sizes (its own split), then pinned."""
    from launch_vehicle import architecture as arch
    spec = load_design(os.path.join(ROOT, "validation", "ariane64.yaml"), ASSUMP)
    res = size_vehicle(spec, keep_history=False)
    pv = arch.pin(res)
    rows = [f"| As designed | {pv.reference_n_boosters} | {res.payload_mass_kg:,.0f} kg | {res.glom_kg:,.0f} kg | - | - |"]
    for out in arch.booster_count_sweep(pv, counts=[1, 2, 3, 4, 5]):
        if out.flyable:
            rows.append(f"| {out.n_boosters} P120C{' (as designed)' if out.is_reference else ''} | {out.n_boosters} | "
                        f"{out.payload_kg:,.0f} kg | {out.glom_kg:,.0f} kg | {out.liftoff_tw:.2f} | "
                        f"{out.payload_kg - res.payload_mass_kg:+,.0f} kg |")
        else:
            rows.append(f"| {out.n_boosters} P120C | {out.n_boosters} | does not fly | - | - | - |")
    return rows


def write(rows, picks, staging, arch_rows=()):
    """The data file, written after each part so that a later failure keeps what was measured."""
    text = "\n".join([
        "# Worked numbers of the user manual",
        "",
        f"Measured {datetime.date.today().isoformat()} by `tools/measure_manual_examples.py` on `config/default_design.yaml`, "
        "each sized as the Size button sizes it. `docs/USER_MANUAL.md` shows these through `tools/doc_tables.py`; "
        "re-run the tool after a change that moves the sizing. Search times are this machine's.",
        "",
        "## Thrust-to-weight optimisation on the default design",
        "",
        "| | Split only | Split and T/W | Lift-off / stage 2 T/W | Search time |",
        "|---|---:|---:|---|---:|",
        *rows,
        "",
        "## Picking a real engine on the default design",
        "",
        "| | Lift-off mass | Errors |",
        "|---|---:|---|",
        *picks,
        "",
        "## Staging optimum on the default design",
        "",
        "| | Lift-off mass |",
        "|---|---:|",
        *staging,
        "",
        "## Ariane 64 pinned with 1 to 5 P120C",
        "",
        "| | Boosters | Payload | Lift-off mass | Lift-off T/W | Payload against the design |",
        "|---|---:|---:|---:|---:|---:|",
        *arch_rows,
        "",
    ])
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def main():
    rows, notes = [], []
    simulated = {"mission.losses.model": "simulated"}
    tw = {"vehicle.optimise_thrust_to_weight": True}
    for label, base, split_too in (
            ("Edberg & Costa losses, Edberg & Costa engines", {}, True),
            ("Edberg & Costa losses, calibrated engines", stages_all("mass_method", "mer_calibrated"), False),
            ("Simulated losses, Edberg & Costa engines", simulated, True),
            ("Simulated losses, engines throttling to 60 %", dict(simulated, **stages_all("throttle_min_fraction", 0.6)), False)):
        split = sized(base)[0].glom_kg if split_too else None
        r, secs = sized(dict(base, **tw))
        rows.append(f"| {label} | {kg(split) if split else '-'} | {kg(r.glom_kg)} | "
                    f"{r.liftoff_tw:.2f} / {r.stages[1].tw_ignition:.2f} | {secs:.0f} s |")
        print(rows[-1], flush=True)
        write(rows, [], [])
    own = sized({})[0]
    def errs(r):
        return ", ".join(i.code for i in r.issues if i.level == "ERROR") or "none"
    picks = [f"| As shipped (its own engines) | {kg(own.glom_kg)} | {errs(own)} |"]
    for name in PICKS:
        ov = pick(0, name)
        r = sized(ov)[0]
        picks.append(f"| Stage 1 on {name} | {kg(r.glom_kg)} | {errs(r)} |")
        print(picks[-1], flush=True)
        # an engine whose published thrust the T/W does not ask of it is refused (ENGDBTW, review round 64): its first fix
        fix = next((i.options[0] for i in r.issues if i.code == "ENGDBTW" and i.options), None)
        if fix:
            r2 = sized({**ov, fix["path"]: fix["value"]})[0]
            picks.append(f"| Stage 1 on {name}, then \"{fix['label']}\" | {kg(r2.glom_kg)} | {errs(r2)} |")
            print(picks[-1], flush=True)
        write(rows, picks, [])
    an = analytical_optimum_from_result(own)
    closed = glom_for_fractions(own.spec, an["fractions"])
    staging = [f"| Numerical optimum (the split the Size button uses) | {own.glom_kg / 1e3:,.1f} t |",
               f"| Edberg & Costa's closed form, sized here | {closed / 1e3:,.1f} t |" if closed else
               "| Edberg & Costa's closed form, sized here | does not size |",
               f"| Gap | {100 * (closed - own.glom_kg) / own.glom_kg:.1f} % |" if closed else "| Gap | - |"]
    write(rows, picks, staging)
    arch_rows = architecture_rows()
    print(*arch_rows, sep="\n", flush=True)
    write(rows, picks, staging, arch_rows)
    print("wrote", os.path.relpath(OUT, ROOT))
    import doc_tables
    doc_tables.refresh()


if __name__ == "__main__":
    import data_stamp                      # which code made the file (tests/test_data_stamps.py)
    _stamp = data_stamp.begin("docs/MANUAL_EXAMPLES_DATA.md")
    rc = main()
    data_stamp.finish(_stamp, ok=rc in (None, 0), why='the tool did not finish')
