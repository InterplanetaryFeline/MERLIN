"""Size every real vehicle the way the Size button does, and record how far each result is from the published figure.

    python tools/measure_accuracy_record.py          # writes config/accuracy_record.json

The Summary reads the record (launch_vehicle/trust.py) to say how far results for similar vehicles were off. Both loss
models are recorded, because they are different answers. Run it again whenever a change moves the sizing: it takes 10 to 20
minutes, and it saves after every vehicle.
"""
import datetime
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from launch_vehicle import __version__, trajectory as tj, trust                             # noqa: E402
from launch_vehicle.config_io import load_design                                             # noqa: E402
from launch_vehicle.convergence import size_vehicle                                          # noqa: E402
from launch_vehicle.optimization import apply_optimum                                        # noqa: E402
from validate_ascent import reference_tables                                                 # noqa: E402

ASSUMP = os.path.join(ROOT, "config", "engineering_assumptions.yaml")


def one(key, ref, model, folder="validation"):
    path = os.path.join(ROOT, folder, key + ".yaml")
    spec, _note = apply_optimum(load_design(path, ASSUMP, {"mission.losses.model": model} if model else None))
    res = size_vehicle(spec, keep_history=False)
    if not res.converged:
        raise ValueError("the sizing loop did not converge")
    rel = lambda now, was: round(now / was[0] - 1, 4)                                       # noqa: E731
    out = {"glom": rel(res.glom_kg, ref["glom"]), "length": rel(res.geometry.total_length, ref["length"]), "stages": {}}
    for s in res.stages:
        d = {}
        if s.index in ref.get("prop", {}):
            d["prop"] = rel(s.m_prop_loaded_kg, ref["prop"][s.index])
        if s.index in ref.get("dry", {}):
            d["dry"] = rel(s.m_inert_burnout_kg, ref["dry"][s.index])
        if d:
            out["stages"][str(s.index)] = d
    failed = [i.message for i in res.issues if i.level == "ERROR"]
    if failed:                                        # the app shows such a vehicle too, with the check that fails
        out["fails_check"] = failed[0]
    out["reaches"] = bool(tj.orbit_check(res, None, root=ROOT).get("reached"))
    return out, trust.kind_of(spec)


def main(only=()):
    dst = os.path.join(ROOT, "config", "accuracy_record.json")
    rec = {"measured": datetime.date.today().isoformat(), "version": __version__,
           "how": "tools/measure_accuracy_record.py: every validation case sized as the Size button sizes it; (MERLIN - published) / published",
           "vehicles": {}}
    if only and os.path.exists(dst):
        rec["vehicles"] = json.load(open(dst, encoding="utf-8"))["vehicles"]
    for key, ref in reference_tables()[0].items():
        if only and key not in only:
            continue
        row = {"title": ref["title"], "glom_t": ref["glom"][0] / 1e3, "length_m": ref["length"][0]}
        for lab, model in (("formula", None), ("simulated", "simulated")):
            t = time.time()
            try:
                row[lab], row["kind"] = one(key, ref, model)
            except Exception as ex:                                  # noqa: BLE001 - a vehicle that does not size is a result too
                import data_stamp
                data_stamp.refusal(ex, f"{key} {lab}")               # but not a bug or a memory failure (round 52, P2)
                row[lab] = {"failed": str(ex)[:200]}
            x = row[lab]
            print(f"{key:14s} {lab:10s} {time.time() - t:6.1f} s  " + (f"GLOM {100 * x['glom']:+.1f} %  length {100 * x['length']:+.1f} %  orbit {x['reaches']}"
                                                                       if "glom" in x else x["failed"][:100]), flush=True)
        if os.path.exists(os.path.join(ROOT, "validation", "estimates", key + ".yaml")):
            # the same vehicle with MERLIN's own engine-mass and casing estimates in place of the real engines' published
            # masses (validation/estimates/, owner 2026-12-29), so the estimates stay measured
            row["estimates"] = {}
            for lab, model in (("formula", None), ("simulated", "simulated")):
                t = time.time()
                try:
                    row["estimates"][lab], _k = one(key, ref, model, os.path.join("validation", "estimates"))
                except Exception as ex:                              # noqa: BLE001 - a result too
                    import data_stamp
                    data_stamp.refusal(ex, f"{key} estimates {lab}")
                    row["estimates"][lab] = {"failed": str(ex)[:200]}
                x = row["estimates"][lab]
                print(f"{key:14s} {lab:10s} {time.time() - t:6.1f} s  estimates: " + (
                    f"GLOM {100 * x['glom']:+.1f} %  length {100 * x['length']:+.1f} %  orbit {x['reaches']}"
                    if "glom" in x else x["failed"][:100]), flush=True)
        if "kind" not in row:
            row["kind"] = trust.kind_of(load_design(os.path.join(ROOT, "validation", key + ".yaml"), ASSUMP))
        rec["vehicles"][key] = row
        with open(dst, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(rec, fh, indent=1)
            fh.write("\n")


if __name__ == "__main__":
    import data_stamp                      # which code made the file (tests/test_data_stamps.py)
    _stamp = data_stamp.begin("config/accuracy_record.json")
    rc = main(sys.argv[1:])
    data_stamp.finish(_stamp, ok=not sys.argv[1:], why='only some vehicles were measured')
    import doc_tables                      # the documents that show this data (tests/test_doc_tables.py)
    doc_tables.refresh()
