# MERLIN (v1.9.0)

**Mass Estimation Relationships for Launch vehicle Initial sizing**, by Szymon Błażejewicz.

## Download for Windows

**[⬇ Download the latest MERLIN for Windows](../../releases/latest)**: under *Assets*, take
`MERLIN-<version>-windows.zip`, unzip it, and run `MERLIN/MERLIN.exe`. No Python and no browser are needed; the full
GUI opens in its own window. Put the folder somewhere you can write to, such as Documents, because your saved
designs and outputs go inside it. It needs Microsoft Edge WebView2, which is part of Windows 11.
The app is not signed, so Windows may warn before its first start.

## About

Conceptual-design sizing for **multistage launch vehicles with liquid stages, solid motor stages and strap-on
boosters**, thrown away or with a first stage and liquid boosters that land. You state a mission, and it closes the mass budget and then analyses the resulting vehicle.
Every input carries its units, source and provenance, and every method cites where it comes from. The primary
reference is Edberg & Costa, *Design of Rockets and Space Launch Vehicles*, 2nd ed. (AIAA, 2022).

> **This is a preliminary design tool, not a design authority.** A closed mass budget shows that the stated
> assumptions are self-consistent, not that a vehicle can fly the mission. Its errors are measured and published
> below.

## Using it

**The Windows app is the main way to use MERLIN.** Start `MERLIN.exe`, open a design or press *New*, and press
*Size vehicle*. Everything runs on your computer and nothing is sent anywhere. It has two workspaces:

* ***Configure*** has a tab per discipline (Mission, Vehicle & fairing, Stages, Boosters, Libraries, Model assumptions),
  a search across all of them, and a to-scale preview of the vehicle that redraws a moment after each change.
* ***Results*** has the Summary, with a flight that checks the vehicle reaches its orbit, and a tab for every analysis.

The sun/moon button in the header switches between light and dark; until it is pressed the app follows Windows' own
setting. The [user manual](docs/USER_MANUAL.md) has the details.

## Running from source

For Linux and macOS, for the command line, or to work on the code. You need Python 3.10 or later (3.11 or later for
the Isp estimate). From the project folder:

```bash
python -m venv .venv
```

Activate it with `.venv\Scripts\activate` on Windows or `source .venv/bin/activate` on Linux and macOS, then:

```bash
pip install -r requirements.txt
pip install -e .
python tools/gui.py
```

That opens the same interface as the app, in your browser, on http://127.0.0.1:8000. The command line does the same work:

```bash
python -m launch_vehicle.main run --design config/default_design.yaml --out outputs --all-studies
python -m launch_vehicle.main optimize --design config/default_design.yaml
python -m launch_vehicle.main architecture --help
python -m launch_vehicle.main family --help
```

`examples/` has starting points, including `example_solid_smallsat.yaml` (three-stage all-solid) and
`example_boosters.yaml` (kerolox core with four solid strap-ons).

## What it does

* **Sizing:** serial liquid and solid stages and strap-on boosters, with the number of stages and boosters as
  inputs; tank and motor-case geometry, with structural, skinned or exposed tanks, stacked or side by side; stages fed by turbopumps or tank pressure;
  engine and nozzle dimensions, and a first stage on a multiple of the second stage's engines, burning its propellants
  with its Isp carried to the first stage's own nozzle ([docs/SHARED_ENGINE.md](docs/SHARED_ENGINE.md)); mass ledger,
  centre of mass and moments of inertia at every flight event. A stage that already exists can be frozen at its own propellant,
  dry mass and thrust, and the others are sized around it.
* **Recovery:** a first stage, and liquid strap-on boosters, that land on a ship or fly back to the launch site. The descent
  is flown to find the propellant it needs, and the payload that costs and the cost of reuse follow
  ([docs/RECOVERY.md](docs/RECOVERY.md)). A Falcon Heavy example flies its side boosters back.
* **Mission:** LEO, SSO, GTO and GEO delta-v budgets, 30 launch sites, and ascent losses from Edberg & Costa's methods
  or the vehicle's own simulated flight; propellant to bring the last stage down after the mission.
* **Libraries:** real engines and motors, propellants, propellant combinations and tank materials, and your own
  entries beside them. For an engine with no published Isp, an estimate from NASA CEA of its Isp, the share of
  the propellant its turbine takes, and its chamber and nozzle size ([docs/CEA.md](docs/CEA.md)).
* **Trades:** optimum staging by lift-off mass, cost or payload, optionally with each stage's thrust-to-weight
  in the same search, holding the limits you tick: burnout acceleration, maximum dynamic pressure, q-alpha in the
  design's winds, and structure sized to the flight loads ([docs/OPTIMISATION.md](docs/OPTIMISATION.md)).
  Engines that can throttle ease off to hold the acceleration limit. Also payload curves for other orbits;
  *Compare designs*, which sets any designs side by side on any of its parameters (every stage's own among them), as tables, overlaid time
  histories and mass build-ups; and parameter sweeps. From the command line: launcher families, pinning a
  vehicle's stages to change its strap-on count, or re-sizing the core for a fixed booster set.
* **Analysis:** 3-DoF ascent to orbit (linear tangent steering, engine cutoff, coast and restart, a core throttled while its boosters burn, solids, air launch, on a
  turning Earth with its equatorial bulge) and its optimisation, with the drag coefficient built up from the vehicle's own geometry; ground and flight loads with your own winds-aloft
  profile; shell stress and buckling; aerodynamics and stability; solid internal ballistics; payload environments;
  development, production and per-flight cost in work-years and dollars; reliability; Monte-Carlo uncertainty.
* **Outputs:** a self-contained design report, an Excel workbook with live cross-check formulas, dimensioned
  drawings, DXF, STL, OBJ and 3MF exports, STEP through an optional geometry kernel,
  and the whole vehicle as one MATLAB struct in a `.mat` file ([docs/MATLAB_EXPORT.md](docs/MATLAB_EXPORT.md)).
* **Vehicle poster:** an A4 engineering summary sheet of the sized vehicle, exported as a vector PDF. It has a
  to-scale elevation, the propulsion table, the capability and ascent plots, and the mass at lift-off, all drawn
  from the run ([docs/VEHICLE_POSTER.md](docs/VEHICLE_POSTER.md)).
* **Kerbal Space Program:** a flyable export for KSP 1.12.5 with Real Solar System or Sol and Kerbal Joint Reinforcement
  Continued (without it the craft flies, but wobbles), liquid and solid stages,
  installed straight into a save from the Summary tab, with or without ReStock. KSP flies MERLIN's masses, thrust and Isp, and an engine
  cluster is one part placed once per engine as a symmetry group ([docs/KSP_EXPORT.md](docs/KSP_EXPORT.md)).
  `tools/ksp_trajectory_check.py` flies the same vehicle from KSP's pad to the same orbit in both MERLIN and KSP
  and compares delta-v, the ascent, the loads and the orbit
  ([docs/KSP_TRAJECTORY_CHECK.md](docs/KSP_TRAJECTORY_CHECK.md)).
* **GMAT export:** the orbit the simulated ascent ends on, with the payload and the last stage, as a script for NASA's General
  Mission Analysis Tool, and `tools/validate_gmat_ascent.py`, which flies MERLIN's ascent again in GMAT and compares the two
  ([docs/GMAT.md](docs/GMAT.md)).

## What it does not do

* **Little is fed back.** Outside the thrust-to-weight search with simulated losses, which scales each
  candidate's shell masses to its flight loads, the structure is not re-sized to carry the loads it is shown to
  need. The vehicle is not re-sized around the better ascent the trajectory optimiser finds, and no motor casing is
  re-sized for the chamber pressure its own grain reaches.
* **Only a first stage and liquid boosters can come back**, landing on their engines: no winged, parachute or upper-stage
  recovery, and no solid boosters.
* **Edberg & Costa's loss methods do not see the ascent.** They charge losses from the ascent time, the lift-off
  acceleration and the mean Isp, so a closed mass budget does not mean the vehicle flies. Every sizing in the GUI is
  therefore flown once, and the Summary says when the vehicle does not reach its orbit; the stage-split optimiser flies
  its optimum and steps back from one that cannot reach orbit towards your own split. An optional loss method sizes the vehicle with the losses of its
  own simulated flight (`docs/ASCENT.md`).
* **Shared-core families are biased.** The sizer never carries a core oversized for the mission being flown, so
  a family's smaller variants come out too light when sized alone, and over-predict payload when the core is
  pinned. This is measured in `docs/ACCURACY.md` section 6b, and is not corrected.
* **Drag is an estimate.** It is built up from the outside shape, with no protuberances, fins, core-to-booster
  interference or plume effects, and it depends on the nose length, which most designs carry as an assumption.
  `docs/DRAG.md` has the measured error.
* **Not modelled:** propellant crossfeed, more than one booster set or boosters on a stage other than the first,
  boosters that outlast the core (GSLV Mk II), solid boosters lit before the core (Titan III/IV), several motors in one solid stage, stage-and-a-half
  and drop tanks, electric-pump feed, hybrid motors, a fairing jettisoned during a stage's burn, engine shutdowns in
  flight, dog-leg ascents and plane changes, boil-off and chill-down mass, products of inertia, and acoustic or shock
  prediction. A motor below about one tonne of propellant is badly served by every mass
  relation here.
* **Out of scope:** six-degree-of-freedom simulation, finite elements, CFD and flight software.

## How accurate it is

Twenty-four real vehicles, sized as the app's *Size vehicle* does and compared with their published lift-off mass. Each is
given its mission, its published engine data, diameters and propellants, and MERLIN works out the masses:

<!-- generated: readme_summary (tools/doc_tables.py; edit the data, not this table) -->
| Loss model | Vehicles | Size | Reach orbit when flown | Median absolute error | Within 10 % | Within 20 % |
|---|---|---|---|---|---|---|
| Edberg & Costa's (default) | All 24 | 24 | 18 | 13.7 % | 8 | 21 |
|  | 17 with liquid core stages | 17 | 12 | 11.3 % | 7 | 15 |
|  | 7 with solid core stages | 7 | 6 | 16.1 % | 1 | 6 |
| The vehicle's own simulated flight | All 24 | 19 | 18 | 14.5 % | 7 | 15 |
<!-- end generated -->

So treat an all-solid launcher with more caution than one with liquid core stages. With Edberg & Costa's losses
the all-solid vehicle furthest under its published mass is <!--v:ext.formula.solid.lightest.name-->Epsilon<!--/v-->, <!--v:ext.formula.solid.lightest.error-->-27.8 %<!--/v-->, and the one furthest
over is <!--v:ext.formula.solid.heaviest.name-->Vega<!--/v-->, <!--v:ext.formula.solid.heaviest.error-->+16.6 %<!--/v-->; among those with liquid core stages they are
<!--v:ext.formula.liquid.lightest.name-->Ariane 62<!--/v-->, <!--v:ext.formula.liquid.lightest.error-->-24.7 %<!--/v-->, and <!--v:ext.formula.liquid.heaviest.name-->Rocket Lab Electron<!--/v-->, <!--v:ext.formula.liquid.heaviest.error-->+16.8 %<!--/v-->. The Summary shows these errors beside
every result, for the vehicles most like yours. [`docs/ACCURACY.md`](docs/ACCURACY.md) names the vehicles that size without reaching
orbit and the ones that do not size with simulated losses, and attributes each error to its cause; its tables and this one
are written from `config/accuracy_record.json` by `tools/doc_tables.py`. No input was tuned to match a vehicle.

## Documentation

Every document below can also be read inside MERLIN: the **Docs** button (the book) in the header opens them, with a search across all of them.

| | |
|---|---|
| [`docs/USER_MANUAL.md`](docs/USER_MANUAL.md) | full manual: inputs, workflows, outputs, troubleshooting |
| [`docs/ACCURACY.md`](docs/ACCURACY.md) | what the tool gets wrong, measured, with the mechanism for each error |
| [`docs/ASCENT.md`](docs/ASCENT.md) | the 3-DoF ascent model, and how close it comes to real flights |
| [`docs/DRAG.md`](docs/DRAG.md) | how drag is estimated from the geometry, and how far that is from published data |
| [`docs/OPTIMISATION.md`](docs/OPTIMISATION.md) | the staging objectives, and what the search does not promise |
| [`docs/COST_VALIDATION.md`](docs/COST_VALIDATION.md) | the cost model against real programmes' work-years |
| [`docs/GMAT.md`](docs/GMAT.md) | the GMAT export: what is in the file, and what GMAT made of it |
| [`docs/KSP_EXPORT.md`](docs/KSP_EXPORT.md), [`docs/KSP_TRAJECTORY_CHECK.md`](docs/KSP_TRAJECTORY_CHECK.md) | the Kerbal Space Program export, and MERLIN's ascent against KSP's |
| [`docs/MATLAB_EXPORT.md`](docs/MATLAB_EXPORT.md) | every field of the MATLAB export |
| [`docs/CEA.md`](docs/CEA.md) | the engine estimate from NASA CEA (Isp, power cycle, flow separation, chamber size): how to use it, how it is built in, and how far it is from 24 real engines and 19 real vehicles |
| [`docs/RECOVERY.md`](docs/RECOVERY.md) | a first stage or boosters that land: how they are sized, checked against Falcon 9, the RETALT1 study and Falcon Heavy's published timeline |
| [`docs/LENGTH_VALIDATION.md`](docs/LENGTH_VALIDATION.md) | the length of 16 real vehicles, with the masses taken as published |
| [`docs/SHARED_ENGINE.md`](docs/SHARED_ENGINE.md) | stage 1 on stage 2's engines: how its Isp is carried, checked against Merlin 1D and Merlin Vacuum |
| [`docs/VEHICLE_POSTER.md`](docs/VEHICLE_POSTER.md) | the Vehicle Poster: where every value on it comes from, its options, the PDF |
| [`docs/CHANGELOG.md`](docs/CHANGELOG.md) | what changed in each version |
| [`outputs/engineering_method_register.xlsx`](outputs/engineering_method_register.xlsx) | every method with its source, assumptions, limits and verification |
| [`docs/VALIDATION_REPORT.md`](docs/VALIDATION_REPORT.md) | the validation runs against 24 real vehicles, the delta-v check, structural factors, and Edberg & Costa's Saturn V load examples |

## Sources

Most methods come from one book, cited throughout as **Edberg & Costa** with the page and equation:

> D. Edberg and W. Costa, *Design of Rockets and Space Launch Vehicles*, 2nd ed., AIAA, 2022.

The others, and what they are used for:

| Source | Used for |
|---|---|
| D. E. Koelle, *Handbook of Cost Engineering for Space Transportation Systems*, TRANSCOST 7.2 (2007) | cost, together with Edberg & Costa's cost chapter |
| B. T. C. Zandbergen, *Simple Parametric Relations for Solid Rocket Stage Inert Mass Estimation* (TU Delft, 2026) | optional mass relations for solid stages, steel and composite |
| Kibbey, *Small Launch Vehicle Sizing Analysis with Solid Rocket Examples* (NASA MSFC, NTRS 20190027424) | an optional mass relation for solid stages that changes with size |
| [NASA CEA](https://github.com/nasa/cea), Chemical Equilibrium with Applications | the ideal Isp behind the engine estimate |
| G. P. Sutton and O. Biblarz, *Rocket Propulsion Elements*, 9th ed. (Wiley) | the gas-generator power balance, chamber and nozzle size |
| A. de Iaco Veris, *Fundamental Concepts of Liquid-Propellant Rocket Engines* (Springer, 2021) | turbine gas data and chamber proportions, after NASA SP-125 |
| R. H. Schmucker, *Flow Processes in Overexpanded Chemical Rocket Nozzles* (NASA TM-77396) | flow separation in the nozzle |
| E. L. Fleeman, *Tactical Missile Design* (AIAA, 2001), and the OpenRocket technical documentation (S. Niskanen) | drag from the vehicle's shape |
| Arianespace, *Ariane 6 User's Manual*, Issue 2 (2021) | the heating limit for fairing jettison, and fairing venting |
| P. Goldyn et al., *Preliminary Design of Expendable and Reusable Mixed-Staged Launch Vehicles* (J. Spacecraft and Rockets, 2025), with two RETALT papers of the FAR 2022 conference | landing a first stage: the descent, its legs, fins and reserve |
| SpaceX's Falcon Heavy page and its Roman Space Telescope launch timeline; Everyday Astronaut's EchoStar 24 (Jupiter 3) launch page | the Falcon Heavy example whose side boosters fly back: the core's throttle, the payload, the landings |
| [GMAT](https://sourceforge.net/projects/gmat/) R2026a and its help files (NASA) | the GMAT export and its check |
| US Standard Atmosphere 1976 | air temperature and speed of sound |
| NIMA TR8350.2, *Department of Defense World Geodetic System 1984*, 3rd ed. (2000) | the Earth's size, gravity, rotation and bulge (J2), the default Earth since 1.9.1 |

This is not the whole list. The real engines, motors and vehicles MERLIN is checked against come from launch
providers' user's guides (Ariane 6, Delta IV, Electron, Minotaur I), manufacturers' data, NASA reports, Wikipedia and
spaceflight101. Propellant and material properties come from papers and mill datasheets. Every input states its own
source beside it in the app, and the [method register](outputs/engineering_method_register.xlsx) gives the source of
every method. A method marked *SUPPLEMENTARY* there is not from Edberg & Costa.

## Conventions

SI units · z up from the stage-1 nozzle exit plane · stage 1 = first to burn · **O/F = m_ox/m_fuel** ·
**s = m_inert/(m_inert + m_propellant)** (Eq. 5:5a), inert = dry + residual + loading margin, payload excluded.
The YAML is the source of truth and the workbook is a report of it. Every input leaf is `{v, u, d, s, t}`: value,
units, description, source and provenance (`user`, `reference` or `assumed`). Bare values are rejected.

## Testing

```bash
python -m pytest                           # 15 minutes to over an hour, depending on the machine's load
python tools/verify_workbook.py outputs/launch_vehicle_sizing_workbook.xlsx
```

Every push runs the whole suite on GitHub with the newest libraries (`.github/workflows/tests.yml`), split over four
machines.

## Building and releasing the Windows app

Releases are built automatically. Push a version tag that matches `pyproject.toml`, and the GitHub workflow in
`.github/workflows/release.yml` runs the tests on Windows, builds the app, and attaches
`MERLIN-<version>-windows.zip` to the release that the download link above points at:

```bash
git tag v1.9.0
git push origin v1.9.0
```

To build it on your own machine instead, from a clean virtual environment:

```bash
pip install -r requirements.txt pywebview pyinstaller
python tools/build_app.py --zip
```

That writes the app to `dist/MERLIN/` and the zip beside it. Use a clean environment, because PyInstaller bundles
everything the building Python can import.

## Licence and credit

MIT with an added attribution requirement: see [`LICENSE`](LICENSE). You may use, change and share the tool freely,
and any work you share that uses it or its results must credit "MERLIN by Szymon Błażejewicz".
[`CITATION.cff`](CITATION.cff) has the citation details.
