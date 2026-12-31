"""The documentation describes the program as it is now (owner, 2026-12-31: "Docs should reflect current state").

tests/test_data_stamps.py and tests/test_doc_tables.py keep the numbers current; this keeps the words from turning
into a history. A reader does not know what v0.27 was, and "until 2026-12-22 it did X" describes a program they do
not have: what changed, and when, belongs in docs/CHANGELOG.md. It also checks the two places that state the
tool's limits say the same thing, and that the manual's module list is the package as it is.
"""
import glob
import os
import re
from helpers import *                                        # noqa: F401,F403

DOCS = os.path.join(ROOT, "docs")


def _read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def _user_docs():
    """Every document a user reads in the Docs viewer, but the changelog, whose job is the history."""
    out = [os.path.join(ROOT, "README.md")]
    out += [p for p in sorted(glob.glob(os.path.join(DOCS, "*.md"))) if os.path.basename(p) != "CHANGELOG.md"]
    return out


#: wording that dates a statement to a version or a day of the program's development
HISTORY = [
    (re.compile(r"\b(?:until|since|before|after|as of|at|in) v\d+\.\d+"), "a version of MERLIN"),
    (re.compile(r"\bv0\.\d+"), "a version of MERLIN"),
    (re.compile(r"\b(?:until|since|before|as of) 20\d\d-\d\d-\d\d"), "a day of its development"),
]
#: lines where a version means something else: the README's own title and release commands, and a source's words
ALLOWED = [
    re.compile(r"^# MERLIN \(v\d+\.\d+\.\d+\)$"),
    re.compile(r"^git (?:tag|push origin) v\d+\.\d+\.\d+$"),
    re.compile(r"FT: 549,000 kg; v1\.1: 506,000 kg"),          # Falcon 9 v1.1, the vehicle, quoted from a source
]


def test_no_document_dates_what_it_says_to_a_version_or_a_day():
    found = []
    for p in _user_docs():
        for n, line in enumerate(_read(p).splitlines(), 1):
            if any(a.search(line) for a in ALLOWED):
                continue
            for rx, what in HISTORY:
                m = rx.search(line)
                if m:
                    found.append(f"{os.path.relpath(p, ROOT)}:{n}: '{m.group(0)}' dates it to {what}: {line.strip()[:110]}")
                    break
    assert not found, ("say what the program does now; the history goes in docs/CHANGELOG.md:\n  "
                       + "\n  ".join(found))


def _limits(text, heading):
    a = text.index(heading) + len(heading)
    b = text.find("\n## ", a)
    if heading.startswith("**"):
        b = text.index("There is also no Excel", a)
    body = text[a:b if b > 0 else None].strip()
    body = re.sub(r"\[`([A-Z_]+\.md)`\]\(\1\)", r"`docs/\1`", body)      # the manual links what the README names
    body = re.sub(r"\(([A-Z_]+\.md)\)", r"(docs/\1)", body)
    return body


def test_the_manual_and_the_readme_list_the_same_limits():
    readme = _limits(_read(os.path.join(ROOT, "README.md")), "## What it does not do\n")
    manual = _limits(_read(os.path.join(DOCS, "USER_MANUAL.md")), "**What it does not do:**\n")
    assert manual == readme, "the user manual's 'What it does not do' differs from the README's: make them the same"


def test_the_manuals_module_list_is_the_package():
    pkg = os.path.join(ROOT, "src", "launch_vehicle")
    have = {f[:-3] for f in os.listdir(pkg) if f.endswith(".py") and not f.startswith("__")}
    have |= {d for d in os.listdir(pkg) if os.path.isfile(os.path.join(pkg, d, "__init__.py"))}
    line = next(l for l in _read(os.path.join(DOCS, "USER_MANUAL.md")).splitlines()
                if l.startswith("Modules in `src/launch_vehicle/`:"))
    listed = set(re.findall(r"`([a-z_0-9]+)`", line.split(":", 1)[1]))
    assert listed == have, f"missing: {sorted(have - listed)}; no longer there: {sorted(listed - have)}"
