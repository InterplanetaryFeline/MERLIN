# The vehicle poster

The **Vehicle Poster** tab draws an A4 portrait engineering summary sheet of the vehicle on the Summary tab: what it
is, the mission it is sized for, a to-scale side elevation, its characteristics, its propulsion, its payload
capability, its ascent, and its mass at lift-off. **Export PDF (A4)** writes the same page as a vector PDF.

The code is `src/launch_vehicle/poster/`, one module per job:

| module | job |
|---|---|
| `data.py` | collects every value from the sized result and the analyses stored with it |
| `text.py` | number formatting and the generated sentences (subtitle, mission paragraph) |
| `illustration.py` | the side elevation, to scale, with its dimensions, scale bar and key |
| `plots.py` | the capability and trajectory plots |
| `layout.py` | the A4 page: blocks, typography, the three colour themes |
| `export.py` | PDF and SVG output, and `check_layout`, which proves nothing left the page or its block |

## Where every value comes from

Nothing on the poster is computed for the poster. All of it is read from the run the Size button made, and from
the analyses that ran with it.

| on the poster | from |
|---|---|
| name, short description | the design's `meta.name` and `meta.description` |
| mission paragraph | built from the mission inputs (payload, orbit, inclination, launch site) and the sized result (stage propellants and engine counts, lift-off mass and T/W, delta-v provided and required) |
| side elevation | `schematic_2d.draw_hardware`, the outline the Drawings tab draws, at one scale in both directions |
| dimensions | `res.geometry`: overall height, stage and fairing lengths, stage and fairing diameters, span over the strap-ons |
| characteristics | the sized result; the GTO figure is the capability analysis' 185 km perigee point, shown only when it was computed |
| propulsion | per stage: propellant, engine or motor name, count, total thrust at sea level and in vacuum, thrust per engine, the engine's sea-level and vacuum Isp, O/F, chamber pressure, burn time; the effective Isp the sizing used is printed under the table |
| payload capability | `performance.standard_curves`, drawn by `charts.plot_capability_vs_altitude` / `plot_capability_vs_inclination`, the functions behind the Capability tab's chart |
| ascent trajectory | the flown ascent (`trajectory.fly_design`), drawn by `charts.plot_ground_track`, the function behind the Trajectory tab's ground track, or as altitude and speed against time from the same history |
| mass at lift-off | stage propellant and dry mass, strap-ons, fairing, payload adapter, payload. The rows add up to the GLOM exactly (`tests/test_poster.py`) |
| ascent and orbit figures | the flown ascent: max q, maximum acceleration, first cutoff, the orbit reached, time to orbit, losses, propellant left |
| footer | MERLIN's version, the design file, a configuration identifier, the date |

The **configuration identifier** is the first eight hex digits of a SHA-1 over the design file's bytes and the
changes made to it in the GUI. Two posters with the same identifier were made from the same inputs.

A design that sizes its own engine keeps a generic placeholder name in its file, which sometimes names another
propellant ("Generic LOX/RP-1 booster engine" on a hydrolox stage). The poster prints *Engine sized by MERLIN*
instead. An engine filled from the engine database prints its database name.

## When something is missing

The capability curves and the ascent are optional analyses. If the run does not have them, the poster says so where
the plot would be, and that block shrinks to the note. **Run missing analyses** on the tab runs them through the
same code as ticking them before Size (`main._studies`, with the analyses already run passed in). Their result tabs
then appear as well. If an analysis runs and produces nothing, the poster says that instead.

An ascent that does not close is drawn as the closest attempt and labelled as one. The tiles then drop *Orbit
reached*, *Time to orbit* and *Propellant left*, and the first cutoff becomes *End of the attempt*. A sizing that
did not converge carries a red **SIZING DID NOT CONVERGE** tag in the header. Errors in the design checks are
counted in the footer.

## What the user can change

These change the page only. They are kept per design while MERLIN is open. They are never written into the design,
never sent to Size, and never stored with the result.

- the title, and the mission paragraph (empty means MERLIN's own text);
- the colour theme: *Blueprint navy*, *Graphite and amber*, or *Print (light header)*, which saves ink;
- the capability plot: against altitude, against inclination, or both;
- the trajectory plot: altitude against downrange with the flight events, altitude and speed against time, or both;
- the dimensions on the drawing, and each block (characteristics, propulsion, capability, trajectory, mass,
  ascent figures). The layout reflows when a block is turned off.

## The PDF

The PDF is matplotlib's vector output: one A4 portrait page, 210 × 297 mm. Text, the drawing and the plots are
vector paths, and nothing is rasterised. The font is DejaVu Sans, which ships with matplotlib, so every machine
draws the same page; it is embedded as TrueType. The preview in the tab is the same figure written as SVG with the
text as outlines, so the screen shows the printed page.

`tests/test_poster.py` checks the exported file itself:
- the page count and size, read from the PDF's MediaBox;
- that the font is embedded and that there is no image in the file;
- that `check_layout` finds no lettering off the page or outside its block, for vehicles of different shapes
  (strap-ons, four solid stages) and for every option that changes the layout.

## Limits

- A4 portrait only. The page size is one entry in `layout.PAGE_SIZES`, but the block positions are written for A4;
  A3 would need its own layout.
- The poster shows what the sizing and its analyses produce, with their limits. [`ACCURACY.md`](ACCURACY.md) has
  what those are. The footer says the page is a conceptual sizing result.
- A long design description or launch-site name is shortened with an ellipsis rather than wrapped.
