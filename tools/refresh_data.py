"""Make every generated data file again from the program as it is now, then refill the docs that show it.

    python tools/refresh_data.py            the out-of-date files only (tools/data_stamp.py says which)
    python tools/refresh_data.py --all      every file
    python tools/refresh_data.py --list     say which are out of date and stop

Run before every release, not after every change (owner, 2026-12-31): with MERLIN_RELEASE_CHECK=1, which the release
workflow sets, `tests/test_data_stamps.py` fails while any file is out of date. It
runs the tools one after another, never two at once, each in its own process, and with OPENBLAS_NUM_THREADS=1
so numpy does not run out of memory on a 12 GB machine. The full set takes about three hours on this laptop; each step
prints when it starts and how long it took, and the log in outputs/refresh_data.log is written as it goes, so a
run that is stopped still shows what finished. A tool that fails is reported and the rest still run.
"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import data_stamp                                            # noqa: E402

ROOT = data_stamp.ROOT
LOG = os.path.join(ROOT, "outputs", "refresh_data.log")


def plan(everything=False):
    """[tool file name] to run, in order, with each tool's `after` tools first and once."""
    stale = {f for f in data_stamp.DATA} if everything else {f for f, _ in data_stamp.stale()}
    for f, d in data_stamp.DATA.items():                     # a file whose input is re-made is re-made after it
        if any(n in stale for n in d.get("needs", [])):
            stale.add(f)
    steps = []
    for f, d in data_stamp.DATA.items():
        if f in stale:
            for t in d.get("after", []) + [d["tool"]]:
                if t not in steps:
                    steps.append(t)
    return steps


def _log(line):
    print(line, flush=True)
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(line + "\n")


def main(argv):
    if "--list" in argv:
        s = data_stamp.stale()
        for f, why in s:
            print(f"{f} {why}: tools/{data_stamp.DATA[f]['tool']}")
        print(f"{len(data_stamp.DATA)} data files, {len(s)} out of date")
        return 0
    steps = plan("--all" in argv)
    if not steps:
        print("every data file is up to date")
        return 0
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", PYTHONIOENCODING="utf-8")
    _log(f"--- refresh_data {time.strftime('%Y-%m-%d %H:%M')}: {len(steps)} tools: {', '.join(steps)}")
    failed, t_all = [], time.time()
    for i, tool in enumerate(steps, 1):
        _log(f"[{i}/{len(steps)}] {tool} started {time.strftime('%H:%M')}")
        t0 = time.time()
        args = next((d.get("args", []) for d in data_stamp.DATA.values() if d["tool"] == tool), [])
        rc = subprocess.call([sys.executable, os.path.join(HERE, tool), *args], cwd=ROOT, env=env)
        _log(f"[{i}/{len(steps)}] {tool} {'finished' if rc == 0 else f'FAILED (exit {rc})'} "
             f"in {(time.time() - t0) / 60:.1f} min")
        if rc != 0:
            failed.append(tool)
    rc = subprocess.call([sys.executable, os.path.join(HERE, "doc_tables.py")], cwd=ROOT, env=env)
    if rc != 0:
        failed.append("doc_tables.py")
    left = data_stamp.stale()
    _log(f"--- done in {(time.time() - t_all) / 60:.0f} min; {len(failed)} failed"
         + (f" ({', '.join(failed)})" if failed else "") + f"; {len(left)} still out of date"
         + "".join(f"\n    {f} {why}" for f, why in left))
    return 1 if failed or left else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
