"""Which code made each generated data file, so a test can say when one is out of date.

Asked 2026-12-31, after measured data in the docs was found older than the program more than once: "We have to make
sure the docs are up to date before every release". `tests/test_doc_tables.py` already checks that the docs show
what the data files hold; this checks that the data files hold what the program computes now.

Each data-writing tool calls `begin()` before it sizes anything and `finish()` once the file is written.
The stamp is a SHA-256 of the files that decide its numbers: the engine modules under `src/launch_vehicle/` (the
window, the reports and the exports are left out, as they draw numbers rather than compute them), the validation
cases, the design and assumption files under `config/`, and the tool itself with the tools it imports. Line ends
are normalised first, so a Windows checkout and the release runner agree. The stamps are kept in
`config/data_stamps.json`; `tests/test_data_stamps.py` recomputes them and names the tool to run for any that
differs, and `tools/refresh_data.py` runs the stale tools in order.

A stamp is strict: a change to an engine module that moves no number still asks for the file to be made again.
That is the price of never serving a number the program no longer gives.
"""
import glob
import hashlib
import json
import os
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAMPS = os.path.join("config", "data_stamps.json")

# modules that draw, export or explain numbers without computing them; a change to one does not stale any data
PRESENTATION = {
    "desktop.py", "docs_viewer.py", "webgui.py", "gui_meta.py", "report.py", "reporting.py", "charts.py",
    "schematic_2d.py", "cad_export.py", "cad_kernel.py", "gmat_export.py", "matlab_export.py", "ksp_export.py",
    "descriptions.py", "main.py", "run_watch.py", "method_register.py", "trust.py", "compare.py",
    "user_library.py", "paths.py", "studies.py",
}

# data file -> the tool that writes it (`tool`), the tools that must run first (`after`), the data files whose
# re-making makes this one again (`needs`), and inputs beyond the shared ones (`extra`). refresh_data runs them in
# this order.
DATA = {
    "docs/ERROR_ATTRIBUTION_DATA.md": dict(tool="attribute_error.py", after=["run_validation.py"]),
    "docs/VALIDATION_REPORT_DATA.md": dict(tool="build_validation_report.py", after=["run_validation.py"]),
    "config/accuracy_record.json": dict(tool="measure_accuracy_record.py", extra=["tools/validate_ascent.py",
                                                                                  "src/launch_vehicle/trust.py"]),
    "docs/PINNED_ARCHITECTURE_DATA.md": dict(tool="measure_pinned_architecture.py",   # reads the record's titles
                                             needs=["config/accuracy_record.json"]),
    "docs/SIMULATED_LOSSES_DATA.md": dict(tool="measure_simulated_losses.py"),
    "docs/ASCENT_VALIDATION.md": dict(tool="validate_ascent.py", extra=["tools/run_validation.py"]),
    "docs/DRAG_VALIDATION_DATA.md": dict(tool="validate_drag.py"),
    "docs/CEA_VALIDATION_DATA.md": dict(tool="validate_cea.py"),
    "docs/CEA_VEHICLE_DATA.md": dict(tool="validate_cea_vehicles.py", extra=["tools/validate_ascent.py"],
                                     args=["--flight"]),   # the file needs both loss models; doc_tables reads both
    "docs/RECOVERY_VALIDATION_DATA.md": dict(tool="validate_recovery.py"),
    "docs/MANUAL_EXAMPLES_DATA.md": dict(tool="measure_manual_examples.py",
                                         extra=["src/launch_vehicle/webgui.py", "src/launch_vehicle/gui_meta.py"]),
    "docs/COST_VALIDATION.md": dict(tool="validate_cost.py"),
    "docs/LENGTH_VALIDATION.md": dict(tool="validate_lengths.py", extra=["tools/validate_ascent.py"]),
    "docs/LOSS_MODEL_DATA.md": dict(tool="measure_loss_model.py"),   # ACCURACY.md 6b, re-measured 2026-12-31
    "docs/SOLID_RELATIONS_DATA.md": dict(tool="measure_solid_relations.py",   # ACCURACY.md 4.1 and 6 (2027-01-01)
                                         extra=["tools/attribute_error.py"]),
}


# tools whose tables of published values or reference cases other tools read (review round 52, D1)
REFERENCE_TOOLS = ["run_validation.py", "validate_ascent.py"]


def _shared():
    src = os.path.join(ROOT, "src", "launch_vehicle")
    files = [p for p in glob.glob(os.path.join(src, "**", "*.py"), recursive=True)
             if os.path.relpath(p, src).split(os.sep)[0] not in PRESENTATION | {"poster", "gui_static"}]
    files += glob.glob(os.path.join(ROOT, "validation", "**", "*.yaml"), recursive=True)
    files += glob.glob(os.path.join(ROOT, "config", "*.yaml"))
    files += [p for p in glob.glob(os.path.join(ROOT, "examples", "**", "*"), recursive=True)   # D2: sized too
              if os.path.isfile(p) and p.endswith((".yaml", ".csv", ".xlsx"))]
    files += [os.path.join(ROOT, "tools", t) for t in REFERENCE_TOOLS]
    return files


def inputs(data_file):
    """The files whose contents make `data_file`'s stamp, as paths relative to the project, sorted."""
    d = DATA[data_file]
    tools = [d["tool"]] + d.get("after", [])
    files = _shared() + [os.path.join(ROOT, "tools", t) for t in tools]
    files += [os.path.join(ROOT, *e.split("/")) for e in d.get("extra", [])]
    files += [os.path.join(ROOT, *n.split("/")) for n in d.get("needs", [])]          # D5: a data file it reads
    return sorted({os.path.relpath(f, ROOT).replace(os.sep, "/") for f in files})


def stamp(data_file):
    """SHA-256 of `data_file`'s inputs as they are now, line ends normalised."""
    h = hashlib.sha256()
    for rel in inputs(data_file):
        with open(os.path.join(ROOT, *rel.split("/")), "rb") as fh:
            h.update(rel.encode() + b"\0" + fh.read().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()


def _mtime(f):
    p = os.path.join(ROOT, *f.split("/"))
    return os.path.getmtime(p) if os.path.exists(p) else 0.0


def begin(*data_files):
    """Stamps taken before a tool sizes anything, so an edit made while it runs is not credited to its output.
    The personal library (designs/my_library.yaml, not in git) is left out of the sizing from here on: measured
    data is of the program as shipped (review round 52, D4)."""
    os.environ["MERLIN_NO_USER_LIBRARY"] = "1"
    return {f: (stamp(f), _mtime(f)) for f in data_files}


_UNEXPECTED = []


def refusal(ex, where="") -> bool:
    """True when `ex` is a vehicle the program refuses (MERLIN's own errors are ValueError or RuntimeError
    subclasses: InputError, ConfigError, SizingError, WindError and the rest), which a measurement records as its
    result. Anything else is the program or the machine failing, not the vehicle: running out of memory (numpy on
    this 12 GB laptop), or a NameError, KeyError or TypeError from a bug. It is noted, and `finish` then writes no
    stamp, so a table that says "does not size" for that reason stays marked out of date (review round 52, P2)."""
    import json
    # ValueError also covers errors that are never a vehicle's: numpy's LinAlgError, a file that does not decode or
    # parse, and Python's own "math domain error" from a bad number reaching math.log or math.sqrt (review round 56, DS1)
    try:
        from numpy.linalg import LinAlgError
    except ImportError:                                   # pragma: no cover - numpy is always there
        LinAlgError = ()
    program = (NotImplementedError, RecursionError, UnicodeError, json.JSONDecodeError) + (
        (LinAlgError,) if LinAlgError else ())
    if str(ex) in ("math domain error", "math range error"):
        program = program + (ValueError,)
    if isinstance(ex, (ValueError, RuntimeError)) and not isinstance(ex, program):
        return True
    _UNEXPECTED.append(f"{where + ': ' if where else ''}{type(ex).__name__}: {ex}"[:200])
    return False


def finish(token, ok=True, why=""):
    """Record the stamps `begin()` took for each file the tool has written since. `ok` False (a partial run, or
    sizing results made from older code) writes no stamp and says why, so the file stays marked out of date. So
    does any failure `refusal` found to be the program's rather than the vehicle's."""
    done = {f: s for f, (s, t0) in token.items() if _mtime(f) > t0}
    if ok and _UNEXPECTED:
        ok, why = False, (f"{len(_UNEXPECTED)} failure(s) were the program's, not the vehicle's, so the file may "
                          f"report them as results; the first: {_UNEXPECTED[0]}")
    if not ok:
        print(f"no stamp written for {', '.join(done) or 'nothing'}: {why}")
        return
    if done:
        record(done)


def upstream():
    """The stamp of what `tools/run_validation.py` sizes with; it writes this into validation_results.json, so the
    tools that read that file can tell whether its sizing is the program's as it is now."""
    os.environ["MERLIN_NO_USER_LIBRARY"] = "1"       # run_validation sizes the shipped library only (D4)
    h = hashlib.sha256()
    for f in sorted(_shared()) + [os.path.join(ROOT, "tools", "run_validation.py")]:
        with open(f, "rb") as fh:
            h.update(os.path.relpath(f, ROOT).replace(os.sep, "/").encode() + b"\0"
                     + fh.read().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()


def results_current(results):
    """(ok, why) for validation_results.json's contents."""
    if results.get("code") == upstream():
        return True, ""
    return False, ("outputs/validation/validation_results.json was sized by older code: "
                   "run tools/run_validation.py first (python tools/refresh_data.py does both)")


def _load():
    p = os.path.join(ROOT, STAMPS)
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def record(stamps):
    """Write stamps taken by `begin()`, once their files are written."""
    allst = _load()
    for f, s in stamps.items():
        allst[f] = dict(stamp=s, file=_file_hash(f), tool="tools/" + DATA[f]["tool"],
                        made=time.strftime("%Y-%m-%d %H:%M"))
    with open(os.path.join(ROOT, STAMPS), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(dict(sorted(allst.items())), fh, indent=1)
        fh.write("\n")


def _file_hash(f):
    """The data file's own contents, so a file overwritten or cut short after its stamp counts as out of date
    (review round 52, D3)."""
    p = os.path.join(ROOT, *f.split("/"))
    if not os.path.exists(p):
        return None
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()


def stale():
    """[(data file, why)] for every data file whose stamp is missing or differs from the code as it is now."""
    have = _load()
    out = []
    for f in DATA:
        if f not in have:
            out.append((f, "has no stamp"))
        elif have[f].get("file") != _file_hash(f):
            out.append((f, f"has been changed or cut short since its tool made it on {have[f]['made']}"))
        elif have[f]["stamp"] != stamp(f):
            out.append((f, f"was made on {have[f]['made']} from code that has changed since"))
    return out


if __name__ == "__main__":
    s = stale()
    for f, why in s:
        print(f"{f} {why}: run tools/{DATA[f]['tool']}")
    print(f"{len(DATA)} data files, {len(s)} out of date" + (": python tools/refresh_data.py" if s else ""))
