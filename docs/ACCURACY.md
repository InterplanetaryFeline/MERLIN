# How close is this tool to real launch vehicles, and why isn't it closer?

Every table of results here, and every result written in a sentence that is marked as one, is filled from its data by
`tools/doc_tables.py`, and `tests/test_doc_tables.py` fails if any differs: the split-optimiser runs from
[`VALIDATION_REPORT_DATA.md`](VALIDATION_REPORT_DATA.md) (`tools/run_validation.py`, `tools/build_validation_report.py`),
the error attribution from [`ERROR_ATTRIBUTION_DATA.md`](ERROR_ATTRIBUTION_DATA.md) (`tools/attribute_error.py`), and the
app's results from `config/accuracy_record.json` (`tools/measure_accuracy_record.py`). Sections that record an analysis
of an earlier version say which, and their numbers are that version's. **No parameter has been tuned to match a
vehicle.** Every input in `validation/*.yaml` carries its own source in its `s:` field.

This document answers two questions that the validation report answers only in pieces: *how far off is each
vehicle*, and *which part of the model put it there*. If you only read one thing, read §1 and §5.

---

## 1. The short version

Twenty-four real vehicles, sized from payload and orbit. As the app's *Size vehicle* gives them, which flies each
result and, when the optimum does not reach orbit, steps back towards the case's own split to the lightest split tried
that does (the table and its history are below):

<!-- generated: readme_summary (tools/doc_tables.py; edit the data, not this table) -->
| Loss model | Vehicles | Size | Reach orbit when flown | Median absolute error | Within 10 % | Within 20 % |
|---|---|---|---|---|---|---|
| Edberg & Costa's (default) | All 24 | 24 | 18 | 13.7 % | 8 | 21 |
|  | 17 with liquid core stages | 17 | 12 | 11.3 % | 7 | 15 |
|  | 7 with solid core stages | 7 | 6 | 16.1 % | 1 | 6 |
| The vehicle's own simulated flight | All 24 | 19 | 18 | 14.5 % | 7 | 15 |
<!-- end generated -->

The split optimiser on its own, which is what §2 attributes the errors with, gives:

<!-- generated: optimiser_summary (tools/doc_tables.py; edit the data, not this table) -->
| | N | median \|GLOM error\| | mean |
|---|---|---|---|
| **All-liquid vehicles (strap-ons included)** | 17 | **13.3 %** | 12.7 % |
| **Vehicles with serial solid stages** | 7 | **16.1 %** | 14.8 % |
<!-- end generated -->

Minotaur I is the strongest independent check on the solids: a four-stage solid spanning 770 kg to 20,785 kg of
propellant per motor, predicted to a **mass bias of <!--v:attr.minotaur1.bias-->+2.2 %<!--/v-->** using `book_steel` on its two 1960s
Minuteman stages and `kibbey_medium` on its two composite Orion motors, which is its real construction rather than a
fitted choice.

The solid casing relation is §4.1 and §6. Composite-cased solid stages use Kibbey's size-dependent NASA
relation rather than Edberg & Costa's flat casing constant (Eq. 8:18, k = 0.1154, which carries no scale term at all).
Built as the sizing builds it, on the check vehicles' <!--v:cell:docs/SOLID_RELATIONS_DATA.md#Figures|merlin.n|value-->19<!--/v--> composite solid stages at their published
propellant loads, it is off by <!--v:cell:docs/SOLID_RELATIONS_DATA.md#Figures|kibbey_medium.merlin.mae|value-->24.7 %<!--/v--> on average with a bias of <!--v:cell:docs/SOLID_RELATIONS_DATA.md#Figures|kibbey_medium.merlin.bias|value-->-23.9 %<!--/v-->;
no alternative does better (§6).

**The material matters more than the fitting form, so steel cases were deliberately left alone.** Kibbey on
a segmented-steel case is catastrophic — Ariane 5's EAP −45 %, Scout's Algol −49 % (measured when the relation came in) — where Edberg &
Costa's steel constant lands within −2 % and +5 %. Scout G-1 therefore keeps `book_steel` on stages 1–2 and uses Kibbey on
3–4, which is its real construction, not a per-vehicle fit.

Two cautions: a motor below roughly one tonne of propellant is badly served by every relation here (real inert fractions
climb to 0.16–0.19 and nothing reproduces that), and the solid error has no one sign: with the optimised split Scout G-1
comes out <!--v:opt.scout_g1-->-10.8 %<!--/v-->, Pegasus XL <!--v:opt.pegasus_xl-->-16.1 %<!--/v--> and Epsilon <!--v:opt.epsilon-->-27.8 %<!--/v-->, while Vega comes out
<!--v:opt.vega-->+7.0 %<!--/v-->.

**A small error is not proof of a good vehicle.** The split is optimised on Edberg & Costa's loss regression, which sees
only the ascent time, the lift-off acceleration and the mean Isp, so it cannot tell a split that closes the delta-v budget
from one that flies. As the app sizes them with that regression, <!--v:appsum.formula.all.sized-->24<!--/v--> vehicles size and
<!--v:appsum.formula.all.reach-->18<!--/v--> of them reach orbit when flown; the ones that do not are marked *no orbit* in the
table below, and Ariane 5 ECA (<!--v:app.ariane5_eca.formula-->+0.5 %<!--/v-->) and Delta IV Heavy (<!--v:app.delta4_heavy.formula-->-4.9 %<!--/v-->)
are among them. [`ASCENT.md`](ASCENT.md) §4 puts the misses down to throttled cores, incomplete or inconsistent published
masses and upper stages with very little thrust.

### As the app sizes them

The second table of §1, and §2, come from the split optimiser on its own, which is what attributes the errors cleanly. The app
does more: it flies the optimum and, when that does not reach orbit and the design's own split does, steps back along
the line between them to the lightest split tried that reaches orbit and is lighter than the design's own. This is what *Size vehicle* gives on the same 24 case files (measured <!--v:measured-->2027-01-01<!--/v--> with `tools/measure_accuracy_record.py`,
after the cases took their figures from the manufacturers' user manuals, and with the boattail described below), with the
case's own losses and with the simulated ones.

#### With real engines

Where the engine database has the engine or solid motor a stage flies, the case names it, and its
published dry mass or inert fraction replaces MERLIN's estimate; the case's own sourced thrust and Isp still win over the
database row. These are the headline figures:

<!-- generated: app_vehicles (tools/doc_tables.py; edit the data, not this table) -->
| Vehicle | Published [t] | Edberg & Costa losses [t] | Simulated losses [t] |
|---|---|---|---|
| Ariane 5 ECA (2 x EAP + EPC + ESC-A) | 780.0 | 783.8 (+0.5 %), no orbit | does not size |
| Ariane 62 (2 x P120C + Vulcain 2.1 + Vinci) | 530.0 | 399.2 (-24.7 %) | does not size |
| Ariane 64 (4 x P120C + Vulcain 2.1 + Vinci) | 860.0 | 763.0 (-11.3 %) | 721.3 (-16.1 %) |
| Atlas V 551 (5 x AJ-60A + CCB + Centaur III) | 587.0 | 594.9 (+1.3 %) | 543.0 (-7.5 %) |
| CASC/SAST Long March 12 (2 kerolox stages) | 433.0 | 346.5 (-20.0 %) | does not size |
| Delta II 7920 (9 x GEM-40, 6 ground-lit + 3 air-lit) | 231.9 | 222.5 (-4.1 %), no orbit | does not size |
| Delta IV Heavy (3 x Common Booster Core + DCSS) | 733.0 | 697.2 (-4.9 %), no orbit | does not size |
| Epsilon (3 solid stages, M-35) | 97.6 | 70.5 (-27.8 %), no orbit | 73.5 (-24.7 %) |
| Firefly Alpha (LOX/RP-1, composite) | 54.1 | 56.8 (+5.0 %) | 45.8 (-15.4 %) |
| H-IIA 202 (2 x SRB-A + LE-7A core + LE-5B) | 285.0 | 279.3 (-2.0 %) | 256.7 (-9.9 %) |
| JAXA/MHI H3-24L (4 x SRB-3 + 2 x LE-9 + LE-5B-3) | 575.0 | 522.4 (-9.2 %) | 467.5 (-18.7 %) |
| LandSpace Zhuque-2 (LOX/CH4) | 219.0 | 174.9 (-20.1 %), no orbit | 187.3 (-14.5 %) |
| M-V (3 solid stages) | 139.0 | 135.8 (-2.3 %) | 135.7 (-2.4 %) |
| NASA SLS Block 1 (2 x five-segment SRB + 4 x RS-25 + ICPS) | 2,608.0 | 2,113.3 (-19.0 %) | 2,037.4 (-21.9 %) |
| Orbital/Northrop Minotaur I (4 solid stages) | 36.2 | 29.6 (-18.2 %) | 29.5 (-18.5 %) |
| Pegasus XL (3 solid stages, air-launched) | 23.1 | 19.4 (-16.1 %) | 17.8 (-23.0 %) |
| Rocket Lab Electron (LOX/RP-1, composite) | 13.0 | 15.2 (+16.8 %) | 14.1 (+8.3 %) |
| Saturn V (RP-1/LOX, LH2/LOX, LH2/LOX) to TLI | 2,894.0 | 2,507.7 (-13.4 %), no orbit | 3,021.6 (+4.4 %) |
| Scout G-1 (4 solid stages) | 21.7 | 19.4 (-10.8 %) | 17.6 (-19.0 %) |
| Soyuz-2.1b (4 tapered strap-ons + Blok A + Blok I) | 312.0 | 278.2 (-10.8 %) | 271.1 (-13.1 %) |
| SpaceX Falcon 9 Block 5 (expendable, LOX/RP-1) | 549.1 | 627.2 (+14.2 %) | 586.8 (+6.9 %) |
| Titan II GLV (N2O4/Aerozine-50) | 154.0 | 177.5 (+15.3 %) | 175.4 (+13.9 %) |
| Vega (P80 + Zefiro 23 + Zefiro 9 + AVUM) | 137.0 | 159.7 (+16.6 %) | 131.9 (-3.7 %) |
| Vega C (3 solid stages + AVUM+) | 210.0 | 180.3 (-14.1 %) | 162.0 (-22.9 %), no orbit |
<!-- end generated -->

#### With MERLIN's engine and motor estimates

A case that flies a published engine or motor mass does not test MERLIN's own estimate of it: the Edberg & Costa engine-mass
relation (Table 8.9) and Kibbey's casing relation. So each case where the real engines change a mass is kept a second time
with MERLIN's estimates in their place, in `validation/estimates/` (written by `tools/make_validation_cases.py`, and open
in the app under *Check cases: MERLIN engine and motor estimates*). The cases whose engines are not in the database, or whose rows give no
mass, are the same either way and are in the table above only. Lift-off mass error, as the app sizes them:

<!-- generated: app_estimates (tools/doc_tables.py; edit the data, not this table) -->
| Vehicle | Published [t] | Edberg & Costa losses: real engines | with MERLIN's engine and motor estimates | Simulated losses: real engines | with MERLIN's engine and motor estimates |
|---|---|---|---|---|---|
| Ariane 5 ECA (2 x EAP + EPC + ESC-A) | 780.0 | +0.5 %, no orbit | -0.0 %, no orbit | does not size | does not size |
| Atlas V 551 (5 x AJ-60A + CCB + Centaur III) | 587.0 | +1.3 % | -1.4 % | -7.5 % | -11.6 % |
| Delta IV Heavy (3 x Common Booster Core + DCSS) | 733.0 | -4.9 %, no orbit | -5.9 %, no orbit | does not size | does not size |
| H-IIA 202 (2 x SRB-A + LE-7A core + LE-5B) | 285.0 | -2.0 % | -3.9 % | -9.9 % | -11.9 % |
| NASA SLS Block 1 (2 x five-segment SRB + 4 x RS-25 + ICPS) | 2,608.0 | -19.0 % | -19.9 % | -21.9 % | -22.9 % |
| Pegasus XL (3 solid stages, air-launched) | 23.1 | -16.1 % | -20.3 % | -23.0 % | -27.2 % |
| Rocket Lab Electron (LOX/RP-1, composite) | 13.0 | +16.8 % | +14.3 % | +8.3 % | +5.5 % |
| Saturn V (RP-1/LOX, LH2/LOX, LH2/LOX) to TLI | 2,894.0 | -13.4 %, no orbit | -14.7 %, no orbit | +4.4 % | +1.5 % |
| Soyuz-2.1b (4 tapered strap-ons + Blok A + Blok I) | 312.0 | -10.8 % | -12.5 % | -13.1 % | -15.8 % |
| Vega (P80 + Zefiro 23 + Zefiro 9 + AVUM) | 137.0 | +16.6 % | +10.7 % | -3.7 % | -9.2 % |
| *Median \|error\|, Edberg & Costa losses, the 10 that size both ways* | | 12.1 % | 11.6 % | | |
| *Median \|error\|, Simulated losses, the 8 that size both ways* | |  | | 9.1 % | 11.8 % |
<!-- end generated -->

*What changed on 2026-12-23:* fifteen cases were checked against their manufacturers' user manuals and reference guides,
and eleven of them changed an input (Ariane 62 and 64, Saturn V and Titan II only gained citations); Delta IV Heavy took
ULA's cutaway (docs/CHANGELOG.md has each change and its measured effect). Epsilon's and Vega C's
published payload and orbit changed with them, and Epsilon, SLS and Firefly Alpha were also given the published lift-off
mass and stage masses from those documents. Over the 24, the median error with Edberg & Costa's losses went from 13.4 % to
12.0 % and the mean from 12.9 % to 12.5 %; with simulated losses the median stayed at 14.5 % and the mean went from 13.5 %
to 14.2 %. One more vehicle misses orbit under each: Epsilon with Edberg & Costa's losses, Vega C with simulated ones.
Vega C moved most, +32.6 % to −4.0 % with Edberg & Costa's losses: the old case carried Wikipedia's 2,300 kg to 700 km, the
manual tabulates 2,250 kg to 500 km at 88°. Two got worse, and each has a measured cause:

* **Falcon 9, +14.0 % → +19.9 %** (+17.7 % since the boattail fix below). The fairing is now its real 5.2 m composite one
  instead of a 3.7 m one the size of the stage. Sized at the same split, that cost 2.6 points (+0.5 t of fairing and +0.7 t
  of conical adapter that stayed on stage 2 to orbit, where the real vehicle's taper is part of the fairing and is dropped
  with it). The rest is the split:
  the optimiser's 32 % / 68 % split, which the old case was sized at, now ends on a 132 x 200 km orbit when flown, so the
  app steps back from it towards the case's own split, derived from the published stage masses, to the lightest split
  tried that reaches orbit; stage 2 still carries far more propellant than published (§2 has each stage). The old +14.0 % was the optimiser's split giving stage 2 178 t of propellant, almost twice the real
  load: a closer total from a vehicle that was less like the real one. Unchanged: the vacuum delta-v asked for, 9,087 m/s
  against the 9,031 m/s the published masses give.
* **Epsilon, −20.3 % → −29.3 %, and now short of orbit.** The manual's mission is a lighter payload to a higher orbit,
  1,190 kg to 250 x 2,000 km against Wikipedia's 1,500 kg to 250 x 500 km. Measured one change at a time on the new case,
  the 310 kg less payload takes 16 t off, and the higher apogee puts 10 t back. The published mass rose from 95.4 to
  97.6 t. The tool already asks for more delta-v than the real vehicle has (9,479 m/s against 8,836 m/s from the manual's
  masses at the case's Isp), so the lightness is structural: the stages come out 3.6, 1.2 and 0.4 t empty against 8.7,
  2.0 and 0.8 t published, 5.2 t against 11.5 t in all. That is §4.1 and §4.3, now measurable on this vehicle because the
  manual gives every stage. The vehicle the tool sizes then falls short when flown, which is §4.2: the loss regression
  was not fitted to small solids.

*The boattail.* A fairing wider than the stage under it tapers down to that stage. Edberg & Costa describe the taper as the
fairing's own boattail skirt (p.5, Atlas V item 25), so by default it is part of the fairing: of the fairing's material and
dropped with it (`fairing.boattail`; `stage` builds it as a conical adapter on the upper stage, carried to orbit). Twelve of the 24 cases have such a fairing, and every one came
out lighter, because the cone no longer rides to orbit on the stage with the largest growth factor. Edberg & Costa losses:
Falcon 9 +19.9 → +17.7 %, Vega +32.9 → +29.4 %, Firefly Alpha +10.8 → +5.0 %, Atlas V +5.9 → +3.7 %, Scout G-1 −12.7 →
−10.8 %, Epsilon −29.3 → −27.8 %, Pegasus XL −18.1 → −17.3 %, Minotaur I −14.4 → −14.1 %; and the vehicles already too
light got lighter: Vega C −4.0 → −10.8 % (its cone rode on the 0.7 t AVUM+), Soyuz-2.1b −4.5 → −6.7 %, M-V −0.3 → −2.3 %,
Delta II −2.9 → −4.1 %. The median over the 24 went from 12.0 % to 11.1 % with Edberg & Costa's losses and from 14.5 % to
15.1 % with simulated ones (mean 12.5 → 12.2 % and 14.2 % unchanged), and Vega C now reaches orbit with simulated losses.

**Electron's published payload is delivered with its Kick Stage**, a small third
stage (40 kg dry, 120 N Curie engine, about 320 s) that the case does not model, because its propellant load and
propellants are not published: the case carries the 200 kg to 500 km SSO on two stages, so its second stage does work
the real Kick Stage does.

<!-- generated: app_summary (tools/doc_tables.py; edit the data, not this table) -->
| | Vehicles that size | Reach orbit | Median \|error\| | Mean \|error\| | Within 10 % | Within 20 % |
|---|---|---|---|---|---|---|
| Edberg & Costa losses, all | 24 | 18 | 13.7 % | 12.4 % | 8 | 21 |
| — liquid core stages | 17 | 12 | 11.3 % | 11.3 % | 7 | 15 |
| — solid core stages | 7 | 6 | 16.1 % | 15.1 % | 1 | 6 |
| Simulated losses, all | 19 | 18 | 14.5 % | 13.9 % | 7 | 15 |
| — liquid core stages | 12 | 12 | 13.5 % | 12.6 % | 5 | 11 |
| — solid core stages | 7 | 6 | 19.0 % | 16.3 % | 2 | 4 |
<!-- end generated -->

This table is measured by `tools/measure_accuracy_record.py`, on <!--v:measured-->2027-01-01<!--/v-->;
`config/accuracy_record.json` holds it for the Summary's *How far to trust this*. The default Earth is WGS-84's, with the
Earth's bulge (J2) in the simulated ascent. [`LENGTH_VALIDATION.md`](LENGTH_VALIDATION.md) measures the lengths.

Vega shows the difference between the two ways of sizing: with the optimised split it comes out <!--v:opt.vega-->+7.0 %<!--/v-->, and as the
app sizes it <!--v:app.vega.formula-->+16.6 %<!--/v-->, because the app flies the optimum, finds it short of orbit and steps back
towards the case's own split to the lightest split tried that reaches orbit.

---

## 2. Every vehicle, measured

`GLOM error` is the optimised-split run against the published lift-off mass. `dv gap` is what the tool asks
of the mission minus what that vehicle's own published masses and Isp actually deliver — positive means the
tool thinks the mission is harder than the real rocket found it. `mass bias` is the tool's predicted stage
inert against the published stage inert **at the published propellant load**, averaged over the stages whose
masses are published; feeding the real propellant removes the delta-v budget, the Isp and the staging split
from that comparison, so what is left is the mass model alone. `dGLOM/dInert` is measured, not assumed: every
stage's inert margin is raised 10 % and the resulting GLOM change is divided by 0.10.

<!-- generated: docs/ERROR_ATTRIBUTION_DATA.md#Every_vehicle (tools/doc_tables.py; edit the data, not this table) -->
| vehicle | solid | GLOM error | dv gap [m/s] | mass bias | dGLOM/dInert |
|---|---|---|---|---|---|
| Ariane 5 ECA | – | +0.5 % |  |  | 0.28 |
| **M-V** | **YES** | **-2.3 %** | **-1,092** | **+32.1 %** | 1.26 |
| Delta II 7920 | – | -4.1 % |  |  | 0.42 |
| H-IIA 202 | – | -4.8 % |  |  | 0.25 |
| Delta IV Heavy | – | -4.9 % |  |  | 0.15 |
| Firefly Alpha | – | +5.0 % |  |  | 0.77 |
| **Vega** | **YES** | **+7.0 %** | **+399** | **+11.5 %** | 0.90 |
| JAXA/MHI H3-24L | – | -9.2 % |  |  | 0.33 |
| **Scout G-1** | **YES** | **-10.8 %** | **+613** | **-33.4 %** | 0.93 |
| Ariane 64 | – | -11.3 % |  |  | 0.10 |
| Soyuz-2.1b | – | -11.4 % |  |  | 0.21 |
| Saturn V | – | -13.3 % | -633 |  | 0.39 |
| SpaceX Falcon 9 Block 5 | – | +14.2 % | +63 |  | 0.23 |
| Titan II GLV | – | +15.3 % | -217 |  | 0.51 |
| **Pegasus XL** | **YES** | **-16.1 %** | **+389** | **-13.5 %** | 0.59 |
| Rocket Lab Electron | – | +16.8 % | +220 |  | 0.62 |
| **Orbital/Northrop Minotaur I** | **YES** | **-18.4 %** | **+231** | **+2.2 %** | 0.69 |
| CASC/SAST Long March 12 | – | -20.0 % |  |  | 0.40 |
| Atlas V 551 | – | -20.0 % |  |  | 0.30 |
| LandSpace Zhuque-2 | – | -20.1 % |  |  | 0.65 |
| NASA SLS Block 1 | – | -20.7 % |  |  | 0.30 |
| **Vega C** | **YES** | **-21.2 %** | **-294** | **-1.9 %** | 0.72 |
| Ariane 62 | – | -24.7 % |  |  | 0.09 |
| **Epsilon** | **YES** | **-27.8 %** |  | **-48.8 %** | 0.57 |
<!-- end generated -->

**The solid error has no one sign.** Vega comes out <!--v:opt.vega-->+7.0 %<!--/v--> with a mass bias of <!--v:attr.vega.bias-->+11.5 %<!--/v-->, measured
at the published propellant loads, and Vega C <!--v:opt.vega_c-->-21.2 %<!--/v--> with a mass bias of <!--v:attr.vega_c.bias-->-1.9 %<!--/v-->. Vega C's
motors are on Kibbey's relation, which gets them right; Vega's P80FW and Zefiro 23 carry their published inert fractions
from the engine database, so Vega's bias does not measure that relation. Vega C's lightness is its delta-v gap (<!--v:attr.vega_c.dv-->-294<!--/v--> m/s, the
tool asking less of the mission than the real vehicle delivers), not its mass model. Scout G-1, Pegasus XL and Epsilon
come out light (<!--v:opt.scout_g1-->-10.8 %<!--/v-->, <!--v:opt.pegasus_xl-->-16.1 %<!--/v-->, <!--v:opt.epsilon-->-27.8 %<!--/v-->). A solid estimate from this tool is not
reliably conservative.

Blank cells mean the published data needed for that measurement does not exist for that vehicle — per-stage
inert masses for the mass bias, per-stage masses and Isp for the dv gap. Nothing has been estimated to fill
a blank.

**The sensitivity column is the one most worth staring at.** Liquid vehicles sit at <!--v:sensrange.liquid-->0.09–0.77<!--/v-->: a 10 %
inert error moves GLOM by about a tenth of that range in per cent. Solid vehicles sit at **<!--v:sensrange.solid-->0.57–1.26<!--/v-->**. A
solid stage carries a bigger inert fraction and a worse mass ratio, so the fixed point amplifies rather than damps.
M-V keeps the highest leverage (<!--v:attr.m_v.sens-->1.26<!--/v-->) and is the
one solid case still on the Edberg & Costa relation.

---

## 3. Why each solid vehicle lands where it does

With the delta-v split optimised, from the table of §2. These seven are the interesting cases, and no two fail the
same way.

**M-V, <!--v:opt.m_v-->-2.3 %<!--/v--> — Edberg & Costa's relation, close for the wrong reason.** Its dv gap is **<!--v:attr.m_v.dv-->-1,092<!--/v--> m/s**:
the real vehicle carries over a kilometre per second more capability than the tool asks of the mission. An earlier
revision of this document explained that away as the quoted payload and the published stage masses "not being
from the same flight"; that is not supported — `mission.payload_mass_kg` is sourced "Wikipedia 'M-V':
1,800 kg to a 250 km low Earth orbit", which is the mission modelled. The gap is unexplained, and assuming
otherwise is what nearly produced a bogus loss correction (§6b). That surplus largely cancels a **<!--v:attr.m_v.bias-->+32.1 %<!--/v-->**
mass bias. Two large errors in opposite directions. M-V is also the only solid vehicle here whose first stage is
**heavier** than Edberg & Costa's constant — inert/propellant 0.153 against k = 0.1154 — which is a useful corrective
to the idea that Edberg & Costa are uniformly conservative about solids. It is not conservative; it is uncalibrated,
and which way it errs depends on the vehicle. It is the one solid case still on the Edberg & Costa relation (§6).

**Vega, <!--v:opt.vega-->+7.0 %<!--/v-->, and Vega C, <!--v:opt.vega_c-->-21.2 %<!--/v-->.** Mass biases of **<!--v:attr.vega.bias-->+11.5 %<!--/v-->** and
**<!--v:attr.vega_c.bias-->-1.9 %<!--/v-->**, measured at the published propellant loads. Vega C's motors are on Kibbey's relation,
which gets these large filament-wound motors right; Vega's P80FW and Zefiro 23 carry their published inert fractions from
the engine database, so its bias measures the rest of the stage build-up, not the casing relation. What separates the two is the delta-v: Vega's dv gap is <!--v:attr.vega.dv-->+399<!--/v--> m/s and Vega C's
<!--v:attr.vega_c.dv-->-294<!--/v--> m/s, so the tool sizes Vega C for less than its real mission and it comes out light. As the app sizes
them (§1) they come out <!--v:app.vega.formula-->+16.6 %<!--/v--> and <!--v:app.vega_c.formula-->-14.1 %<!--/v-->.

**Epsilon, <!--v:opt.epsilon-->-27.8 %<!--/v-->.** The Epsilon User's Manual gives every stage's mass, and the mass bias is
**<!--v:attr.epsilon.bias-->-48.8 %<!--/v-->**: the stages come out about half their published empty mass. That is §4.1 and §4.3. There is no dv
gap because the capability check (`CAP` in `tools/run_validation.py`) has no entry for Epsilon.

**Pegasus XL, <!--v:opt.pegasus_xl-->-16.1 %<!--/v-->.** A **<!--v:attr.pegasus_xl.dv-->+389<!--/v--> m/s** dv gap and a **<!--v:attr.pegasus_xl.bias-->-13.5 %<!--/v-->**
mass bias pull in opposite directions, and the mass bias wins. The dv gap is an air-launch loss estimate that no
regression was fitted to — the published errata replaces the 40 m/s drag figure with the **322 m/s measured on the
first flight**, and the case carries that. Its first stage, the Orion 50S XL, carries its published inert fraction
from the engine database. The mass bias is §4.3: its stages are small, and their equipment does not
scale.

**Scout G-1, <!--v:opt.scout_g1-->-10.8 %<!--/v-->.** The largest dv gap among the solids (**<!--v:attr.scout_g1.dv-->+613<!--/v--> m/s**, against a loss
regression whose own stated RMS error is 260 m/s) and the largest light mass bias after Epsilon
(**<!--v:attr.scout_g1.bias-->-33.4 %<!--/v-->**), with a sensitivity of <!--v:attr.scout_g1.sens-->0.93<!--/v-->. Kibbey's relation and an equipment build-up that
under-charges its small stages (§4.3) put it on the light side.

**Minotaur I, <!--v:opt.minotaur1-->-18.4 %<!--/v-->.** The strongest independent check: four motors spanning 770 kg to 20,785 kg of
propellant, a mass bias of **<!--v:attr.minotaur1.bias-->+2.2 %<!--/v-->**, and a <!--v:attr.minotaur1.dv-->+231<!--/v--> m/s dv gap. It uses `book_steel`
on its two Minuteman stages and `kibbey_medium` on its two composite Orion motors, which is its real construction rather
than a fitted choice.

---

## 4. The sources of discrepancy, each with its measured size

Ordered by how much damage each does.

### 4.1 The solid casing coefficient is a constant where reality has a strong size trend

**Measured against 55 STAR-family motors** whose loaded and burnout masses are published together, so the
difference is motor inert with no stage equipment in it (`solid_inert.MOTOR_DATASET`):

| propellant | motors | measured inert/propellant | Edberg & Costa k = 0.1154 |
|---|---|---|---|
| under 100 kg | 8 | 0.184 | **−36 %** |
| 100 – 500 kg | 20 | 0.092 | **+26 %** |
| 500 – 1,500 kg | 19 | 0.080 | **+44 %** |
| over 1,500 kg | 8 | 0.076 | **+51 %** |

Motor inert fraction falls from ~0.18 at 30 kg of propellant toward a floor near 0.060, so a single constant
crosses the real curve near 150–200 kg and is wrong in opposite directions either side. The fitted
alternative, `star_motor` (`f = 0.0602 + 0.0051 (m_p/4536)^(-2/3)`, MAPE 14 %), is scoped to upper-stage
class: tested against real launch-vehicle *stages* it runs 31 % light, because apogee-kick motors carry no
TVC and no flight structure and are genuinely a different product.

**Effect on a vehicle:** the dominant term for Vega C, and for the stages of Vega and Pegasus whose motors are not in the
engine database (their others carry published inert fractions). Worth 29 % of lift-off mass on a
three-stage solid carrying 150 kg to 500 km polar.

### 4.2 The ascent-loss regression was not fitted to small multi-stage solids

Edberg & Costa Eq. 3:37–3:38, stated RMS error ~260 m/s. Measured dv gaps (§2): Scout **<!--v:attr.scout_g1.dv-->+613<!--/v-->**,
Pegasus **<!--v:attr.pegasus_xl.dv-->+389<!--/v-->**, Vega **<!--v:attr.vega.dv-->+399<!--/v-->**, Minotaur I **<!--v:attr.minotaur1.dv-->+231<!--/v-->**, Electron
**<!--v:attr.electron.dv-->+220<!--/v-->** m/s. All are small vehicles; the large ones sit between <!--v:attr.falcon9.dv-->+63<!--/v--> (Falcon 9) and
<!--v:attr.saturn5.dv-->-633<!--/v--> m/s (Saturn V), i.e. the regression is about right or generous to them. Pegasus' gap is an
air-launch case carrying its own loss estimates, not the regression.

On Scout the gap is more than twice the regression's own stated error. A four-stage solid that is over in 176 s of
burn is not the kind of ascent the regression was fitted to.
`losses.model: user` or the 3-DoF trajectory are the ways out.

### 4.3 Stage equipment that does not scale

The build-up's skirts, avionics, wiring and separation hardware are assumed values that do not change with
stage size. On a large stage they are a rounding error. On a small one they are most of the mass, and the
assumption is badly short:

* Scout stage 3: the real stage carries **237 kg** of equipment on a 98 kg motor. The tool charges **50 kg**.
* Scout stage 4: predicted 73 kg against 41 kg published, **but 36 kg of that is a forward adapter cone**
  that LTV books separately as the heatshield. Like-for-like the error is **−19 %**, not +77 %.

This is the half of the solid problem that is still unmodelled (**R33** in §7). It has been invisible
because it cancels against §4.1 — and that cancellation is accidental and size-dependent, so **fixing §4.1
alone makes small notional upper stages come out light**. Naming a real motor fixes both at once, which is
why §6 recommends it.

### 4.4 Bookkeeping: the sources do not agree on what a "stage" contains

Three separate instances found:

* **Scout stage 4** — the adapter/heatshield above, worth 96 percentage points of apparent error.
* **Vega C** — stage inert masses differ by **20–54 %** between Wikipedia (11,200 / 3,230 / 929 kg) and
  Zandbergen (13,393 / 4,238 / 1,433 kg) *for the same three motors*. Almost certainly motor-level against
  stage-level, and neither source says which. The case cites the figures it uses.
* **Motor versus stage generally** — Edberg & Costa's k is a motor coefficient; most published "inert masses" are
  stage-level. Comparing them directly is what made solid results unreadable before `MOTOR_DATASET` existed.

When a published figure and a predicted one disagree by more than about 30 %, **check what each contains
before believing the model is wrong**.

### 4.5 The delta-v split matters more than almost anything else

Vega sized with its as-written split is **188 t**; re-optimised it is **138 t**, against 137 t published.
The same vehicle, the same mass model, a 37 % difference. Delta II 7920: 297 t against 231 t. A fixed split that
is far from optimal inflates mass enormously, and for a marginal vehicle the inflation is violent. (Measured
2026-12-18. Nine check cases carry a split derived from their published masses rather than assumed, and on those the
effect is small: Scout is 19.8 t as written against 19.2 t optimised.)

The optimiser also **does not know about casing geometry**: on M-V it starves the 2.2 m third stage below
what that diameter can physically hold, and the run falls back to the as-published split and says so.

### 4.6 Smaller contributors, for completeness

* **Engine mass MER** is biased low by about 22 % against 16 real engines; `mer_calibrated` applies the
  measured 1.221 factor. The validation cases whose engine is in the engine database with a published
  dry mass fly that mass instead (Ariane 5 ECA, Atlas V, Delta IV Heavy, Electron stage 1, H-IIA, Soyuz, Saturn V and
  SLS), so their errors do not include this bias.
* **The avionics MER is a step function** — 75 kg below a 1 t payload, 350 kg above it. A small launcher
  just over the threshold is charged 350 kg on an upper stage weighing a few hundred kilograms.
  `avionics_mass_override_kg` exists for this.
* **Solid thrust is modelled as the burn average**, where a real grain is front-loaded. Lift-off T/W comes
  out low (1.12 against ~1.8 for Ariane 5). A modelling choice, not an error, but it matters if you
  constrain on lift-off T/W.
* **Liquid strap-ons are one bulk-density envelope** with no intertank, so the modelled Delta IV Common
  Booster Core strap-on is 34.3 m against a real 40.8 m.
* **An oversized design produces oversized hardware, and the tool says so.** Scout G-1 and M-V both raise
  `ENGFIT` on the as-published split: the nozzle is computed from the thrust the *sized* vehicle needs, and
  a nozzle for a 54 t Scout does not fit on a 1.14 m case. The error is a true statement about the design
  the tool produced, not a bad assumption, and it is left in rather than suppressed by lowering an assumed
  expansion ratio - which would hide the oversizing instead of fixing it.
* **Length is predicted worse than mass.** The tool mostly runs long — Vega 58.8 m against 30.0 m, Vega C
  64.6 m against 34.8 m, Ariane 5 ECA 80.6 m against 52.0 m, Falcon 9 81.5 m against 70.0 m — because stages are
  sized at a fixed user diameter and the layout adds generous skirts and interstages. A few come out close or short
  (Soyuz-2.1b 45.4 m against 46.1 m, Zhuque-2 44.2 m against 49.5 m), so it is not a bound either way.

---

## 5. What this means for a trade study

**The error is not random, so it does not cancel between architectures.** A liquid-versus-solid comparison
run on defaults is biased against the solid option by roughly the amount in §4.1, amplified by the
sensitivity in §2. On the three-stage solid example that is 29 % of lift-off mass — larger than the margin
most such trades turn on.

Three practical consequences:

1. **A trade whose two architectures sit within 30 % of each other is not decidable on defaults.** Replace
   the solid mass method first (§6), then re-run.
2. **Comparisons within one architecture class are far more trustworthy than comparisons across classes.**
   Two liquid variants, or two solid variants, share their biases; a liquid against a solid does not.
3. **The relative ordering of propellant combinations on the same mission is more reliable than any
   absolute mass**, because the delta-v and loss terms are common to all of them.

---

## 6. What to do about it

**Composite solid stages default to `kibbey_medium`.** Edberg & Costa's Eq. 8:18 constant (k = 0.1154 for
graphite-epoxy) has no scale term, so it predicts the same inert fraction for a 141-tonne P120C and a 215 kg Altair.
Real motors do not behave that way. `tools/measure_solid_relations.py` measures every relation two ways, into
[`SOLID_RELATIONS_DATA.md`](SOLID_RELATIONS_DATA.md). Against the flown stages of Zandbergen's table (in-sample for his
own relations) and Scout's two upper stages, kept out of it:

<!-- generated: docs/SOLID_RELATIONS_DATA.md#Against_published_stages (tools/doc_tables.py; edit the data, not this table) -->
| Relation | Composite: mean abs. error | median abs. error | bias | Steel: mean abs. error | median abs. error | bias | Scout S3 | Scout S4 |
|---|---|---|---|---|---|---|---|---|
| `zandbergen_steel_S1` | 50.3 % | 46.0 % | +49.9 % | 19.9 % | 12.8 % | -15.0 % | -34 % | -10 % |
| `zandbergen_steel_S2` | 80.2 % | 70.2 % | +80.2 % | 19.1 % | 10.6 % | +1.4 % | +117 % | +1230 % |
| `zandbergen_steel_S3` | 84.4 % | 80.0 % | +84.4 % | 18.2 % | 11.2 % | +0.6 % | +8 % | +74 % |
| `zandbergen_composite_C1` | 17.2 % | 16.8 % | -2.6 % | 44.7 % | 40.4 % | -44.7 % | -57 % | -42 % |
| `zandbergen_composite_C2` | 16.9 % | 13.5 % | +1.0 % | 43.5 % | 40.1 % | -43.5 % | -51 % | -30 % |
| `kibbey_high` | 17.0 % | 16.0 % | -0.6 % | 43.7 % | 37.3 % | -43.7 % | -52 % | -21 % |
| `kibbey_medium` | 33.0 % | 35.2 % | -33.0 % | 62.1 % | 57.9 % | -62.1 % | -68 % | -49 % |
| `kibbey_low` | 46.7 % | 48.3 % | -46.7 % | 69.8 % | 66.7 % | -69.8 % | -75 % | -61 % |
<!-- end generated -->

And MERLIN's whole stage as the sizing builds it (the relation, the structure factor, the skirts and interstage, the
avionics and wiring Edberg & Costa's Table 8.8 gives the stage, and the inert margin), for the check vehicles'
composite solid stages at their published propellant:

<!-- generated: docs/SOLID_RELATIONS_DATA.md#MERLIN's_stage (tools/doc_tables.py; edit the data, not this table) -->
| Stage | Propellant [kg] | Published inert [kg] | `kibbey_medium` | `kibbey_high` | `zandbergen_composite_C2` | `star_motor` | `in_range` |
|---|---|---|---|---|---|---|---|
| Epsilon stage 1 (SRB-A3) | 66,300 | 8,700 | 5,506 (-36.7 %) | 8,159 (-6.2 %) | 8,124 (-6.6 %) | 4,844 (-44.3 %) | 5,506 (-36.7 %) |
| Epsilon stage 2 (M-35) | 15,000 | 2,000 | 1,260 (-37.0 %) | 1,870 (-6.5 %) | 1,928 (-3.6 %) | 1,508 (-24.6 %) | 1,260 (-37.0 %) |
| Epsilon stage 3 (KM-V2c) | 2,500 | 800 | 219 (-72.7 %) | 327 (-59.2 %) | 340 (-57.4 %) | 565 (-29.4 %) | 565 (-29.4 %) |
| M-V stage 1 (M-14) | 72,000 | 11,000 | 5,978 (-45.7 %) | 8,856 (-19.5 %) | 8,799 (-20.0 %) | 5,387 (-51.0 %) | 5,978 (-45.7 %) |
| M-V stage 2 (M-25) | 33,000 | 3,000 | 2,752 (-8.3 %) | 4,080 (+36.0 %) | 4,135 (+37.8 %) | 2,633 (-12.2 %) | 2,752 (-8.3 %) |
| M-V stage 3 (M-34) | 11,000 | 1,000 | 928 (-7.2 %) | 1,378 (+37.8 %) | 1,428 (+42.8 %) | 1,254 (+25.4 %) | 928 (-7.2 %) |
| Orbital/Northrop Minotaur I stage 3 (Orion 50XL) | 3,925 | 416 | 338 (-18.7 %) | 504 (+21.1 %) | 527 (+26.6 %) | 392 (-5.9 %) | 350 (-15.8 %) |
| Orbital/Northrop Minotaur I stage 4 (Orion 38) | 770 | 126 | 72 (-43.0 %) | 108 (-14.0 %) | 109 (-13.6 %) | 166 (+31.7 %) | 166 (+31.7 %) |
| Pegasus XL stage 1 (Orion 50S XL) | 15,014 | 1,369 | 1,261 (-7.9 %) | 1,872 (+36.7 %) | 1,930 (+41.0 %) | 1,210 (-11.6 %) | 1,261 (-7.9 %) |
| Pegasus XL stage 2 (Orion 50 XL) | 3,925 | 416 | 338 (-18.7 %) | 504 (+21.1 %) | 527 (+26.6 %) | 402 (-3.4 %) | 352 (-15.3 %) |
| Pegasus XL stage 3 (Orion 38) | 770 | 126 | 72 (-43.0 %) | 108 (-14.0 %) | 109 (-13.6 %) | 171 (+36.0 %) | 171 (+36.0 %) |
| Scout G-1 stage 3 (Antares IIIA) | 1,299 | 335 | 117 (-65.1 %) | 176 (-47.5 %) | 181 (-46.1 %) | 184 (-45.0 %) | 184 (-45.0 %) |
| Scout G-1 stage 4 (Altair IIIA) | 215 | 41 | 23 (-43.5 %) | 36 (-13.1 %) | 32 (-22.7 %) | 108 (+163.9 %) | 108 (+163.9 %) |
| Vega stage 1 (P80FW) | 88,365 | 7,330 | 7,330 (+0.0 %) | 10,859 (+48.1 %) | 10,728 (+46.4 %) | 6,566 (-10.4 %) | 7,330 (+0.0 %) |
| Vega stage 2 (Zefiro 23) | 24,000 | 1,950 | 2,006 (+2.9 %) | 2,976 (+52.6 %) | 3,039 (+55.8 %) | 1,863 (-4.5 %) | 2,006 (+2.9 %) |
| Vega stage 3 (Zefiro 9) | 10,500 | 915 | 886 (-3.2 %) | 1,316 (+43.9 %) | 1,365 (+49.2 %) | 970 (+6.0 %) | 886 (-3.2 %) |
| Vega C stage 1 (P120C) | 141,634 | 11,200 | 11,732 (+4.7 %) | 17,375 (+55.1 %) | 16,936 (+51.2 %) | 10,185 (-9.1 %) | 11,732 (+4.7 %) |
| Vega C stage 2 (Zefiro 40) | 36,239 | 3,230 | 3,020 (-6.5 %) | 4,477 (+38.6 %) | 4,528 (+40.2 %) | 2,799 (-13.3 %) | 3,020 (-6.5 %) |
| Vega C stage 3 (Zefiro 9) | 10,567 | 929 | 892 (-4.0 %) | 1,325 (+42.6 %) | 1,374 (+47.9 %) | 981 (+5.6 %) | 892 (-4.0 %) |
| **All** | | | mean abs. 24.7 %, bias -23.9 % | mean abs. 32.3 %, bias +13.4 % | mean abs. 34.2 %, bias +14.8 % | mean abs. 28.1 %, bias +0.2 % | mean abs. 26.4 %, bias -1.2 % |
| **Within star_motor's range (7)** | | | mean abs. 43.5 %, bias -43.5 % | mean abs. 27.2 %, bias -15.1 % | mean abs. 29.5 %, bias -14.3 % | mean abs. 45.0 %, bias +21.2 % | mean abs. 48.2 %, bias +18.0 % |
<!-- end generated -->

Against the flown stages alone `kibbey_medium` is the most biased of the candidates (<!--v:cell:docs/SOLID_RELATIONS_DATA.md#Figures|kibbey_medium.composite.bias|value-->-33.0 %<!--/v-->),
but as MERLIN builds a stage it is the least wrong on average, because the stage around the relation (margin, skirts)
makes up part of the difference and because the check vehicles' published masses are booked differently from
Zandbergen's. Two alternatives were tried and not adopted:

* **`kibbey_high` or Zandbergen's relation everywhere** removes the bias but swaps one family's error for the other's:
  Vega's stages go from within a few per cent to far too heavy, while Epsilon's and M-V's first stages come right.
* **`in_range`, each relation inside its fitted range** (the STAR-motor fit within its fitted propellant range, Kibbey's
  above, handed over across a band so the sizing stays continuous) removes the bias too, but scatters the small stages
  both ways: a motor-only relation lets MERLIN's avionics allocation back in, and Edberg & Costa's Table 8.8 puts about
  60 kg of avionics on a small launcher's top stage, more than Scout's whole published fourth stage. For the same reason
  the stage's inert mass can fall as its propellant grows inside the hand-over band, where the avionics and skirts the
  STAR fit adds give way to Kibbey's figure, which already contains them, so a split optimiser tends to put the stage at
  the top of the STAR range. Strap-on boosters get Kibbey's relation at every size. It is offered as a casing method, not
  the default; the avionics step is its own item in §7.

**One relation is applied to every composite stage rather than a technology band picked per vehicle** — a per-era band
is physically defensible but, chosen after seeing the errors, is indistinguishable from fitting.

M-V is the single solid case left on `book_composite`, and the reason is recorded in its design file: under
`kibbey_medium` its third stage needs so little propellant that two hemispherical domes alone exceed the
casing volume and the geometry is refused. That is downstream of the Δv budget under-asking M-V (its delta-v gap is
<!--v:cell:docs/LOSS_MODEL_DATA.md#Figures|m_v.gap|value-->-1,061 m/s<!--/v-->, §6b), not of the casing relation.

Then, in order of how much they buy you:

1. **Name a real motor for any solid stage.** `motor.from_database: "Star 37FM"` **with
   `casing_mass_method: mass_fraction`** uses that motor's own published inert/propellant ratio. Eleven STAR
   motors are in the database, 112–4,265 kg of propellant, k from 0.0616 to 0.125. This fixes §4.1 and §4.3
   together, because a real motor's mass is a real motor's mass. Naming a motor and leaving a `book_*`
   method in place now raises a `CASEDB` warning, because the real figure would otherwise be loaded and then
   ignored.
2. **For a notional upper-stage-class motor, use `casing_mass_method: star_motor`.** Not for a booster.
3. **Re-optimise the delta-v split** (§4.5) before reading any absolute mass.
4. **Replace the loss model** for a small multi-stage solid — `losses.model: user` with a measured or
   assumed allowance, or run the 3-DoF trajectory (§4.2).
5. **Override the avionics step** on a small launcher just above the 1 t payload threshold.
6. **Read the warnings.** `CASEDB`, `CASESTAGE`, `CASEMARGIN`, `ENGCAL` and `SITELAT` each mark a place
   where the tool knows the answer is suspect.

---

## 6b. The loss model: measured, and deliberately NOT corrected

The `dv gap` column of §2 is the Edberg & Costa loss regression's error, almost directly. If a real vehicle flies its
mission on its published masses and Isp, the Δv those masses deliver *is* the true requirement, so

    gap = (orbit Δv + modelled loss − rotation) − (orbit Δv + true loss − rotation) = modelled − true loss

<!--v:cell:docs/LOSS_MODEL_DATA.md#Figures|loo.n|value-->8<!--/v--> check cases can supply it: the ones with published stage masses that also use `losses.model: book_penalty`.
Saturn V and Pegasus XL are left out because they use `user` losses and so cannot calibrate the Edberg & Costa model at
all. `tools/measure_loss_model.py` measures everything in this section into [`LOSS_MODEL_DATA.md`](LOSS_MODEL_DATA.md).

<!-- generated: docs/LOSS_MODEL_DATA.md#Delta-v_gap (tools/doc_tables.py; edit the data, not this table) -->
| vehicle | payload | perigee | gap, the case's own split | gap, optimised split |
|---|---|---|---|---|
| Titan II GLV (N2O4/Aerozine-50) | 3,574 kg | 160 km | -216 m/s | -217 m/s |
| Orbital/Northrop Minotaur I (4 solid stages) | 580 kg | 185 km | +147 m/s | +147 m/s |
| SpaceX Falcon 9 Block 5 (expendable, LOX/RP-1) | 22,800 kg | 200 km | +56 m/s | +56 m/s |
| M-V (3 solid stages) | 1,800 kg | 250 km | -1,061 m/s | -1,092 m/s |
| Rocket Lab Electron (LOX/RP-1, composite) | 200 kg | 500 km | +220 m/s | +220 m/s |
| Vega C (3 solid stages + AVUM+) | 2,250 kg | 500 km | -356 m/s | -356 m/s |
| Scout G-1 (4 solid stages) | 165 kg | 555 km | +599 m/s | +613 m/s |
| Vega (P80 + Zefiro 23 + Zefiro 9 + AVUM) | 1,430 kg | 700 km | +337 m/s | +337 m/s |
<!-- end generated -->

### 6b.1 Leave-one-out: no correction beats none

The obvious reading is that the regression over-charges small vehicles flying high and under-charges some others, and
that a correction by payload or by orbit altitude would fix it. The low-orbit group rules that out on its own: the
<!--v:cell:docs/LOSS_MODEL_DATA.md#Figures|low.n|value-->4<!--/v--> vehicles inserted at 160 to 250 km carry <!--v:cell:docs/LOSS_MODEL_DATA.md#Figures|low.payload.min|value-->580 kg<!--/v--> to <!--v:cell:docs/LOSS_MODEL_DATA.md#Figures|low.payload.max|value-->22,800 kg<!--/v-->, and their gaps
spread over <!--v:cell:docs/LOSS_MODEL_DATA.md#Figures|low.gap.spread|value-->1,208 m/s<!--/v-->, with no steady trend in either payload or altitude.

Leave-one-out says the same with numbers. Each candidate correction is fitted on every vehicle but one and scored on that
one, against the null model of applying no correction at all:

<!-- generated: docs/LOSS_MODEL_DATA.md#Leave-one-out (tools/doc_tables.py; edit the data, not this table) -->
| predictor | RMS, all 8 | RMS, without M-V (3 solid stages) |
|---|---|---|
| (no correction) | 480 m/s | 320 m/s |
| constant offset | 547 m/s | 350 m/s |
| log payload | 620 m/s | 384 m/s |
| perigee altitude | 530 m/s | 342 m/s |
| sqrt(altitude) | 537 m/s | 349 m/s |
| ascent time | 677 m/s | 404 m/s |
<!-- end generated -->

**Every candidate correction is worse out-of-sample than doing nothing** (<!--v:cell:docs/LOSS_MODEL_DATA.md#Figures|loo.beat_none|value-->0<!--/v--> of them beat it), with all
the vehicles and also with <!--v:cell:docs/LOSS_MODEL_DATA.md#Figures|loo.worst|value-->M-V (3 solid stages)<!--/v-->, the largest gap, left out. M-V cannot be dropped on its data either:
`mission.payload_mass_kg` is sourced "Wikipedia 'M-V': 1,800 kg to a 250 km low Earth orbit", exactly the mission
modelled.

So no loss correction is shipped. A fitted factor here would only look good on the vehicles it was fitted to, which is
the population-scale version of tuning an input to match a vehicle. What the tool offers instead is `losses.model:
user`, where you supply gravity, drag and steering losses yourself and the budget says so — which is what Saturn V and
Pegasus XL do — and the simulated loss method, which charges the losses of the vehicle's own flight
([`ASCENT.md`](ASCENT.md)).

### 6b.2 A caution the Long March 12 case produced

Long March 12 has three published pairings — 12,000 kg to 200 km, 10,000 kg to 300 km, 6,000 kg to 700 km SSO against
one 433 t lift-off mass — which looks like a test of the budget's altitude dependence with the hardware held fixed.
**It cannot be one, because the published figures are not mutually consistent.** Circular speed *falls* 59 m/s from
200 km to 300 km and this tool's whole budget moves by <!--v:cell:docs/LOSS_MODEL_DATA.md#Figures|cz12.budget.200_300|value-->+168 m/s<!--/v-->, yet the published payload drops
16.7 %; at an upper-stage Isp of 341.5 s that drop implies over 600 m/s of extra Δv. The three figures are quoted on
different assumptions — margin, inclination or launch site — and the 700 km SSO figure is separately unusable, since
SSO needs about 98° and every Long March 12 flight has been from Wenchang at 19.6° latitude. The case therefore flies a
single mission at its headline figure, and `tests/test_validation_cases.py` records the inconsistency so that nobody
"fixes" the case to hit all three, which would mean tuning inputs to match numbers that disagree with each other.

### 6b.3 The shared-core family: what minimal stage sizing cannot reproduce

Ariane 62 and Ariane 64 fly **the same LLPM core and the same Vinci upper stage**. Only the booster count (two P120C
against four) and the payload change. So the A62's core is sized for the *A64's* mission, not its own: it holds
140,000 kg of propellant where this tool's minimum-mass core for the A62 mission holds <!--v:cell:docs/LOSS_MODEL_DATA.md#Figures|ariane62.core_prop|value-->49,000 kg<!--/v-->. A tool
that sizes every stage for its own share of the delta-v must therefore under-predict the A62 heavily and the A64 much
less. With H3-24L and SLS Block 1, the four hydrolox cores with large solid boosters:

<!-- generated: docs/LOSS_MODEL_DATA.md#Shared_core (tools/doc_tables.py; edit the data, not this table) -->
| vehicle | published | tool | error | core propellant | upper-stage propellant |
|---|---|---|---|---|---|
| JAXA/MHI H3-24L (4 x SRB-3 + 2 x LE-9 + LE-5B-3) | 575,000 kg | 536,631 kg | **-6.7 %** | 179,287 kg | 18,142 kg |
| Ariane 64 (4 x P120C + Vulcain 2.1 + Vinci) | 860,000 kg | 770,157 kg | **-10.4 %** | 74,311 kg | 53,021 kg |
| NASA SLS Block 1 (2 x five-segment SRB + 4 x RS-25 + ICPS) | 2,608,000 kg | 2,411,276 kg | **-7.5 %** | 839,615 kg | 28,922 kg |
| Ariane 62 (2 x P120C + Vulcain 2.1 + Vinci) | 530,000 kg | 399,561 kg | **-24.6 %** | 48,985 kg | 24,802 kg |
<!-- end generated -->

Every one comes out light, and the A62, whose core is sized for another vehicle's mission, is the worst by far —
`tests/test_validation_cases.py` pins both. Among the other three the order does not follow how far each core is
oversized: SLS, whose core is shared with Block 1B and Block 2, comes out closer than Ariane 64, whose core is sized for
itself. The A62 is the clear case; the rest are within a few points of each other, and other errors decide their order.

SLS Block 1's length is an independent check: <!--v:len.sls_block1.formula-->95.1 m<!--/v--> against a published
<!--v:len.sls_block1.published-->98.3 m<!--/v--> (<!--v:len.sls_block1.formula.error-->-3.3 %<!--/v-->), on a dimension
nothing was fitted to.

That spread is not noise, and it is not a defect to be excused. It is the boundary of what "size each stage minimally
for its share of the delta-v" can represent. A real launcher family amortises one core across several configurations,
and no stage-wise minimal sizer reproduces that. **Read an absolute mass from this tool as the mass of a minimum vehicle
for the stated mission, not as a prediction of what a manufacturer will build.**

Two further notes on the pair. The A64's agreement comes with a *different internal distribution*: the tool puts
<!--v:cell:docs/LOSS_MODEL_DATA.md#Figures|ariane64.core_prop|value-->74,000 kg<!--/v--> of propellant in the core and <!--v:cell:docs/LOSS_MODEL_DATA.md#Figures|ariane64.upper_prop|value-->53,000 kg<!--/v--> in the upper stage, where the real
vehicle has 140,000 and 32,000 — so the lift-off mass agreeing to <!--v:cell:docs/LOSS_MODEL_DATA.md#Figures|ariane64.error|value-->-10.4 %<!--/v--> conceals a quite different
vehicle, and the GLOM column should not be read as "the stages are right". And the altitude for both is **derived, not
assumed**: no source states it, but sun-synchronicity fixes the inclination/altitude pair through
i = arccos(−(a/12352 km)^3.5), and the published 97.4° gives 500 km (against 97.03° at 400 km and 97.79° at 600 km).

Their tank diameters are narrower than the real 5.4 m stages, and that is a *consequence* of minimal sizing rather than
an independent assumption: a hydrolox stage's LOX tank is volumetrically about a third of its LH2 tank, and a minimal
core's LOX does not fill a 5.4 m tank whose end caps alone take 58 m³.

### 6b.4 What would make the loss model calibratable

Not more vehicles of the same kind but a different measurement: per-vehicle loss budgets from flown trajectory data,
which no public source gives for these vehicles. A large payload to a HIGH orbit is still missing from the set. Long
March 6A (6,500 kg to 500 km SSO from Taiyuan) would fill it, but its four FG-112 boosters supply 4,828 kN of a
7,204 kN lift-off thrust and no source publishes their propellant mass, inert mass, Isp or burn time; deriving them
from the published lift-off mass would fit the case to the number it exists to validate. Other vehicles with published
figures include Astra Rocket 3.3, LauncherOne, Terran 1, RS1, Ceres-1, Kuaizhou-1A, Kinetica-1, Shavit, Black Arrow,
Diamant and SS-520-5.

### 6b.5 Pinned architectures: the same finding, measured from the other side

§6b.3 says a minimal stage sizer must under-predict the smaller member of a shared-core family. The pinned
architecture trade (`architecture.py`, method M102, `python -m launch_vehicle.main architecture`) lets that claim be tested
directly rather than argued: hold one variant's stages and its strap-on unit at the values the sizing loop
converged on, change only how many strap-ons are fitted, re-solve the parallel burn, and bisect the payload.

**The mechanism is exact at the reference count.** Pinned and re-solved, six boosted designs reproduce the
sizing loop's own per-stage Δv to 1 part in 10⁹, the same GLOM and the same lift-off T/W, and the payload
root-find returns the design's own payload to better than 0.1 %. This matters because the existing
`performance.FrozenVehicle` cannot do it: that class carries the parallel phase as one stored number, which on
Ariane 64 is about **−2,900 m/s** — not a contribution but the difference between the serial rocket equation
applied to the core and the phase model's answer for the same stage. Holding a correction that size fixed
while removing half the boosters would have produced a confident, meaningless number. `PinnedVehicle`
re-solves `boosters.phase_sequence` instead.

**And it over-predicts the smaller variants, on both families that publish figures for several counts of one
core, and under-predicts the larger.** This is the measurement, not a target:

<!-- generated: docs/PINNED_ARCHITECTURE_DATA.md#Every_count (tools/doc_tables.py; edit the data, not this table) -->
| pinned core | asked for | published | pinned answer | error |
|---|---|---|---|---|
| Delta II 7920 (9 x GEM-40) | 3 x GEM-40 | 2,800 kg | 3,415 kg | **+22.0 %** |
| Delta II 7920 (9 x GEM-40) | 4 x GEM-40 | 3,200 kg | 3,780 kg | **+18.1 %** |
| Ariane 64 (4 x P120C) | 2 x P120C | 7,200 kg | 11,069 kg | **+53.7 %** |
| Ariane 62 (2 x P120C) | 4 x P120C | 15,500 kg | 9,661 kg | **-37.7 %** |
<!-- end generated -->

Delta II figures: Space Launch Report Delta II data sheet (NASA-hosted copy), one table, 185 km × 28.5°, one
core, three counts; the nine-booster payload is the design file's. Ariane figures: the user-manual values the two
design files already carry, 500 km SSO. `tools/measure_pinned_architecture.py` measures the table (each design sized at
its own split, then pinned) and the ratios below, into [`PINNED_ARCHITECTURE_DATA.md`](PINNED_ARCHITECTURE_DATA.md).

Stated as the slope a user actually reads off the sweep, Delta II's real payload ratio from 3 to 9 boosters is
**<!--v:cell:docs/PINNED_ARCHITECTURE_DATA.md#Figures|delta2_7920.3.ratio.published|value-->1.80<!--/v-->**; the pinned model gives **<!--v:cell:docs/PINNED_ARCHITECTURE_DATA.md#Figures|delta2_7920.3.ratio.pinned|value-->1.47<!--/v-->**. Ariane 6's real 2→4 ratio is
**<!--v:cell:docs/PINNED_ARCHITECTURE_DATA.md#Figures|ariane64.2.ratio.published|value-->2.15<!--/v-->** against the pinned model's **<!--v:cell:docs/PINNED_ARCHITECTURE_DATA.md#Figures|ariane64.2.ratio.pinned|value-->1.40<!--/v-->**. Two independent families, same direction, and the two
pinned Ariane cores agree with each other (<!--v:cell:docs/PINNED_ARCHITECTURE_DATA.md#Figures|ariane62.4.ratio.pinned|value-->1.34<!--/v--> from the A62 with four boosters, <!--v:cell:docs/PINNED_ARCHITECTURE_DATA.md#Figures|ariane64.2.ratio.pinned|value-->1.40<!--/v--> from the A64 with two)
while both disagree with reality the same way — so this is a reproducible property of the model, not scatter. Pinned
with four boosters, the A62's core under-predicts the A64's payload for the same reason the A64's over-predicts the A62's.

**Why.** Two causes, and only the first is avoidable in principle:

1. The pinned core is the one the loop drew for the *reference* mission. The tool's A64 core holds
   <!--v:cell:docs/LOSS_MODEL_DATA.md#Figures|ariane64.core_prop|value-->74,000 kg<!--/v--> where the real shared LLPM holds 140,000 kg (§6b.3). Pin it and move the booster count and you
   have pinned the wrong core for the new architecture — the error of §6b.3 inherited, not a new one.
2. `performance.required_dv_mps` holds ascent time at the reference design's value, by design: "burn times are
   hardware and do not move during a sweep." They do not, but the *trajectory* does. A configuration with a
   third of its boosters removed climbs at a far lower initial acceleration for far longer, and pays a gravity
   loss the accel₀ term alone does not charge it. The loss model has no per-configuration ascent time to give.

**Not corrected.** A factor fitted to these six points would close them, and §6b.1 measures what happens
to such factors under leave-one-out: none beats applying nothing. Two families are not a
calibration set, and the correction would be absorbing a core-sizing error under the name of a loss model.
What the tool does instead is print the bias beside every sweep and refuse the configurations that fail on
physics rather than on Δv — a count whose lift-off T/W is at or below 1.0 returns no payload at all, with the
Δv-feasible value moved to a separate field so nothing can read it as a capability.

**How to use it, then.** Differences of one booster either side of the reference count are the model's
useful range. Two or more away, read the direction and not the number, and expect the small variant to be
flattered by roughly 20–50 %. The other direction — `--size-core`, where the loop re-sizes the core for a
fixed booster set — carries none of this bias, because nothing is pinned; it answers a different question
("design a core for these boosters") and is the one to use when the core is not yet built.

### 6b.6 Families: the two errors bracket the answer, and they have one cause

Family folders (`families.py`, `python -m launch_vehicle.main family`) hold the shipped Delta II and Ariane 6
families. A family is the one configuration where this tool's hardest limitation is checkable rather than arguable,
because the variants fly **one core** and each publishes its own figure. Delta II is the better of the two: three
variants, one Extra-Extended Long Tank Thor first stage, one AJ10-118K second stage, and one published table covering
all three.

Sizing each variant **on its own**, which is what the tool does everywhere else:

<!-- generated: docs/LOSS_MODEL_DATA.md#Families_sized_alone (tools/doc_tables.py; edit the data, not this table) -->
| variant | tool GLOM | published | error |
|---|---|---|---|
| Delta II 7320 (3 x GEM-40) | 128,854 kg | 152,000 kg | **-15.2 %** |
| Delta II 7420 (4 x GEM-40) | 143,194 kg | 162,000 kg | **-11.6 %** |
| Delta II 7920 (9 x GEM-40, 6+3) | 224,475 kg | 228,000 kg | **-1.5 %** |
| Ariane 62 (2 x P120C) | 399,222 kg | 530,000 kg | **-24.7 %** |
| Ariane 64 (4 x P120C) | 762,956 kg | 860,000 kg | **-11.3 %** |
<!-- end generated -->

Pinning the **reference variant's** core and asking it for each other variant's booster count (§6b.5):

<!-- generated: docs/LOSS_MODEL_DATA.md#Families_pinned (tools/doc_tables.py; edit the data, not this table) -->
| variant | pinned payload | published | error |
|---|---|---|---|
| Delta II 7320 (3 x GEM-40) | 3,475 kg | 2,800 kg | **+24.1 %** |
| Delta II 7420 (4 x GEM-40) | 3,844 kg | 3,200 kg | **+20.1 %** |
| Delta II 7920 (9 x GEM-40, 6+3) | 5,100 kg | 5,100 kg | **+0.0 %** (reference) |
| Ariane 62 (2 x P120C) | 11,069 kg | 7,200 kg | **+53.7 %** |
| Ariane 64 (4 x P120C) | 15,508 kg | 15,500 kg | **+0.1 %** (reference) |
<!-- end generated -->

**The two tables err in opposite directions, and that is the useful part.** Both come from one thing the tool
cannot represent: *a core that is oversized for the mission being flown.* Every stage here is sized for its own
share of the Δv, so

* sized alone, each variant gets its own **minimal** core. The tool's A62 core holds <!--v:cell:docs/LOSS_MODEL_DATA.md#Figures|ariane62.core_prop|value-->49,000 kg<!--/v--> where
  the real shared LLPM holds 140,000 kg, so the small variants come out far too light.
* pinned, the reference variant's core is bigger — <!--v:cell:docs/LOSS_MODEL_DATA.md#Figures|ariane64.core_prop|value-->74,000 kg<!--/v--> for the A64 — but still far lighter than
  the real 140,000 kg, and a core lighter than the real one **flatters** the payload, because the strap-ons
  are not being asked to lift propellant and tankage this mission does not need.

Real core mass therefore runs *tool's own variant < pinned reference < real shared core*, and the published
payload sits below both estimates. The real A62 pays for sharing the A64's core; the tool never charges that,
in either direction. This also explains why Ariane's errors are larger than Delta II's: the P120C/LLPM split
puts far more of the stack in the shared core than GEM-40s/Thor does, so there is more to be wrong about.

**What this does not license.** Two families, five points, and a mechanism that would be fitted rather than
derived — the same situation §6b.1 measures, where no fitted correction survived leave-one-out. Nothing
is corrected. What the family machinery gives is a measurement **reproducible by anyone**:
`python -m launch_vehicle.main family --name delta_ii --pinned` prints both tables, and a user who writes a manifest for their own family
gets the same two numbers for their own vehicle, with the published figures required to carry a source and to
be marked `reference` so a family can never quietly grade itself against its own assumptions.

**The experiment that would settle it** is cheap: pin the core at the family's *real* published
propellant load instead of at the tool's own sizing, and re-run the pinned table. If the error collapses, the
whole of §6b.5 is core sizing; whatever is left is an ascent-time effect. Neither is guesswork once the
family carries the real figure.

---

## 7. What would move the numbers most

Ordered by measured payoff rather than by effort:

| what | worth |
|---|---|
| A stage-equipment model that scales with stage size | the other half of the solid error (§4.3); masked at present by §4.1 |
| A flag when a design falls outside the loss regression's fitted population | Scout's <!--v:cell:docs/LOSS_MODEL_DATA.md#Figures|scout_g1.gap|value-->+599 m/s<!--/v--> delta-v gap, more than twice the regression's stated error (§6b) |
| A refusal to extrapolate an affine mass relation below its fitted floor | an error on the smallest stages that at present just happens |
| A better avionics model than the step function | the biggest single term on a small launcher (§4.3) |
| Closing the structure → mass loop | the largest error the tool can see and declines to act on |

---

## 8. Honesty notes

* <!--v:optsum.solid.n-->7<!--/v--> solid vehicles is a small sample. The medians in §1 will move as more are added, and such a move is a change in the
  sample, not an improvement to the model.
* `mass bias` is measured only where per-stage inert masses are published (the blanks of §2).
* The three attribution columns in §2 **do not sum to the GLOM error**, and are not meant to. A rocket is a
  fixed point; a mass error and a delta-v error interact, and the interaction grows as a vehicle approaches
  the edge of its capability. They are attributions, not a decomposition.
* Published figures disagree with each other (§4.4). Where two sources conflict the case cites the one it
  used, and the disagreement is reported rather than averaged away.
* **The sizing loop's answer does not depend on where it starts.** `size_vehicle` is a fixed-point
  iteration seeded from an aggregate guess, and if the converged answer moved with that guess, every error
  in this document would be partly an artefact of the seed. Swept over s = 0.05…0.18 on five designs — the
  shipped default, the three-stage example, the solid smallsat, Ariane 5 ECA and Delta IV Heavy — the
  converged GLOM is **identical to ~1e-8 relative**, i.e. to the convergence tolerance. Pinned as a test.
  Prompted by Balesdent (2011) App. B, which found a comparable iteration landing on *different* optima
  from different seeds; ours does not. See [`OPTIMISATION.md`](OPTIMISATION.md) §6.
* **As the app sizes them with Edberg & Costa's losses, <!--v:appsum.formula.all.reach-->18<!--/v--> of the <!--v:appsum.formula.all.sized-->24<!--/v-->
  check vehicles reach their orbit in the simulated ascent** (the *no orbit* rows of §1 are the others). Most of what
  keeps the others out is the vehicles and not the flight: several are sized with second stages that burn for many
  minutes at a thrust-to-weight well below 1, while on their published masses most of the same vehicles do reach orbit
  (§1 of [`ASCENT_VALIDATION.md`](ASCENT_VALIDATION.md) has each one's speed in hand).
  [`ASCENT_VALIDATION.md`](ASCENT_VALIDATION.md) has the tables, [`ASCENT.md`](ASCENT.md) the model and what feeding the
  simulated losses back into the sizing does to the lift-off mass errors. None of this touches the errors in §1: the default
  loss method is still the regression.
* **The optimised columns in this document come from a search that is local**, run from several starts with
  the spread between them reported. On the cases here the starts agree to 0.000 %, which is evidence and
  not a proof of global optimality. The same document records a case where the optimiser silently returned
  its own starting point, which is why it is measured rather than assumed.
