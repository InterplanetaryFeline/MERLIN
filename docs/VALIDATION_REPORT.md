# Validation report — real launch vehicles

> Every table in this file is copied from [`VALIDATION_REPORT_DATA.md`](VALIDATION_REPORT_DATA.md), which
> `tools/build_validation_report.py` writes from the validation runs, by `tools/doc_tables.py`, and
> `tests/test_doc_tables.py` fails if the two ever differ. [`ACCURACY.md`](ACCURACY.md) explains each result and
> attributes its error. The analysis this file carried from v0.3 (Scout G-1, motor against stage inert mass, the
> errata changes) described a mass model that has since changed, so it was taken out on 2026-12-25; it reads with
> `git show v1.9.0:docs/VALIDATION_REPORT.md`.

*Produced by `tools/run_validation.py` + `tools/build_validation_report.py` (raw data in `outputs/validation/`).
**Nothing was tuned to match a vehicle.** Values that were not found in the sources are tagged `assumed` inside the
corresponding `validation/*.yaml`, where every leaf carries its source.*

## 0. What is being compared

For each vehicle the tool is given the **published payload, orbit, launch site, propellants, engine/motor
performance and diameters** — and nothing about the stage masses. It then sizes the vehicle from scratch. The
comparison is therefore between *the tool's predicted gross mass* and *the real vehicle's published gross mass*.

Four runs are reported per vehicle:

| Run | Meaning |
|---|---|
| **As-published split** | the delta-v split written in the case file (derived from published stage masses where available, otherwise assumed) |
| **Optimised split** | the GLOM-minimising split found by `optimize_dv_split()` |
| **Lean margins** | *diagnostic*: optimised split with no mass-growth margin, no loading margin, residual 1 % (liquids) / 0 % (solids) |
| **Published casing k** | *diagnostic, solid vehicles only*: the solid casing relation replaced by each motor's real inert/propellant ratio |

The last two are not calibrations. They exist to separate "the model is wrong" from "this particular
statistical mass relation is conservative". These runs use the split optimiser on its own; what the app's *Size
vehicle* gives, which also flies the result, is in [`ACCURACY.md`](ACCURACY.md) §1.

---

## 1. Results: the real vehicles

<!-- generated: docs/VALIDATION_REPORT_DATA.md#1. (tools/doc_tables.py; edit the data, not this table) -->
| Vehicle | Published GLOM [t] | As-published split | Optimised split | Lean margins (diag.) | Published casing k (diag.) | Length pred./pub. [m] |
|---|---|---|---|---|---|---|
| NASA SLS Block 1 (2 x five-segment SRB + 4 x RS-25 + ICPS) | 2,608.0 | 2,328.6 (-11%) | 2,052.0 (-21%) | 1,997.0 (-23%) | n/a | 109.6 / 98.3 |
| JAXA/MHI H3-24L (4 x SRB-3 + 2 x LE-9 + LE-5B-3) | 575.0 | 536.6 (-7%) | 522.4 (-9%) | 490.7 (-15%) | n/a | 61.4 / 63.0 |
| Ariane 62 (2 x P120C + Vulcain 2.1 + Vinci) | 530.0 | 399.6 (-25%) | 399.2 (-25%) | not feasible | n/a | 47.6 / 63.0 |
| Ariane 64 (4 x P120C + Vulcain 2.1 + Vinci) | 860.0 | 770.2 (-10%) | 763.0 (-11%) | 748.4 (-13%) | n/a | 56.7 / 63.0 |
| Orbital/Northrop Minotaur I (4 solid stages) | 36.2 | 32.3 (-11%) | 29.5 (-18%) | 27.9 (-23%) | n/a | 21.7 / 19.2 |
| CASC/SAST Long March 12 (2 kerolox stages) | 433.0 | 362.5 (-16%) | 346.5 (-20%) | not feasible | n/a | 53.9 / 62.0 |
| Rocket Lab Electron (LOX/RP-1, composite) | 13.0 | 15.3 (+18%) | 14.9 (+14%) | 12.2 (-7%) | n/a | 18.1 / 18.0 |
| SpaceX Falcon 9 Block 5 (expendable, LOX/RP-1) | 549.1 | 646.1 (+18%) | 627.1 (+14%) | 544.4 (-1%) | n/a | 85.4 / 70.0 |
| Titan II GLV (N2O4/Aerozine-50) | 154.0 | 177.6 (+15%) | 177.5 (+15%) | 147.6 (-4%) | n/a | 38.5 / 33.2 |
| Saturn V (RP-1/LOX, LH2/LOX, LH2/LOX) to TLI | 2,894.0 | 2,819.1 (-3%) | 2,467.4 (-15%) | 2,128.3 (-26%) | n/a | 130.0 / 110.6 |
| LandSpace Zhuque-2 (LOX/CH4) | 219.0 | 177.6 (-19%) | 174.9 (-20%) | 146.4 (-33%) | n/a | 43.2 / 49.5 |
| Pegasus XL (3 solid stages, air-launched) | 23.1 | 19.6 (-15%) | 18.4 (-20%) | 17.6 (-24%) | 30.1 (+30%) | 17.7 / 16.9 |
| Vega (P80 + Zefiro 23 + Zefiro 9 + AVUM) | 137.0 | 177.3 (+29%) | 140.2 (+2%) | 127.6 (-7%) | 147.4 (+8%) | 39.2 / 30.0 |
| Epsilon (3 solid stages, M-35) | 97.6 | 70.5 (-28%) | 70.5 (-28%) | not feasible | n/a | 27.2 / 26.0 |
| Scout G-1 (4 solid stages) | 21.7 | 20.0 (-8%) | 19.4 (-11%) | 17.8 (-18%) | n/a | 24.8 / 22.9 |
| Vega C (3 solid stages + AVUM+) | 210.0 | 187.4 (-11%) | 165.5 (-21%) | 152.7 (-27%) | n/a | 40.1 / 34.8 |
| M-V (3 solid stages) | 139.0 | 140.2 (+1%) | 135.8 (-2%) | 122.0 (-12%) | n/a | 33.3 / 30.8 |
| Firefly Alpha (LOX/RP-1, composite) | 54.1 | 58.5 (+8%) | 56.8 (+5%) | 44.0 (-19%) | n/a | 33.3 / 29.5 |
| Delta II 7920 (9 x GEM-40, 6 ground-lit + 3 air-lit) | 231.9 | 281.4 (+21%) | 222.5 (-4%) | not feasible | n/a | 51.2 / 38.9 |
| Atlas V 551 (5 x AJ-60A + CCB + Centaur III) | 587.0 | 608.9 (+4%) | 466.3 (-21%) | not feasible | n/a | 72.6 / 58.3 |
| Ariane 5 ECA (2 x EAP + EPC + ESC-A) | 780.0 | 824.1 (+6%) | 779.8 (-0%) | 740.8 (-5%) | n/a | 73.7 / 52.0 |
| H-IIA 202 (2 x SRB-A + LE-7A core + LE-5B) | 285.0 | 286.8 (+1%) | 267.6 (-6%) | 256.0 (-10%) | n/a | 60.0 / 53.0 |
| Soyuz-2.1b (4 tapered strap-ons + Blok A + Blok I) | 312.0 | 291.1 (-7%) | 272.6 (-13%) | not feasible | n/a | 41.9 / 46.1 |
| Delta IV Heavy (3 x Common Booster Core + DCSS) | 733.0 | 714.2 (-3%) | 714.2 (-3%) | 696.1 (-5%) | n/a | 70.1 / 70.7 |
<!-- end generated -->

*Not feasible* means that run did not size: the tool refuses a configuration it cannot build (a core that burns
out before its boosters, for instance) and says so rather than producing a number.

---

## 2. Is the delta-v requirement right?

An independent check that does not involve mass modelling: take the **published** stage masses, compute the
ideal (loss-free) delta-v they deliver with the published Isp values, and compare with the requirement the tool
computes for that mission. Only vehicles whose every stage mass is published appear.

<!-- generated: docs/VALIDATION_REPORT_DATA.md#2. (tools/doc_tables.py; edit the data, not this table) -->
| Vehicle | Ideal dv from published masses [m/s] | Required (loss model) [m/s] | Margin |
|---|---|---|---|
| Orbital/Northrop Minotaur I (4 solid stages) | 8,513 | 8,744 | -2.6 % |
| Rocket Lab Electron (LOX/RP-1, composite) | 9,743 | 9,963 | -2.2 % |
| SpaceX Falcon 9 Block 5 (expendable, LOX/RP-1) | 9,031 | 9,094 | -0.7 % |
| Titan II GLV (N2O4/Aerozine-50) | 9,201 | 8,985 | +2.4 % |
| Saturn V (RP-1/LOX, LH2/LOX, LH2/LOX) to TLI | 12,987 | 12,354 | +5.1 % |
| Pegasus XL (3 solid stages, air-launched) | 8,134 | 8,523 | -4.6 % |
| Vega (P80 + Zefiro 23 + Zefiro 9 + AVUM) | 9,876 | 10,260 | -3.7 % |
| Scout G-1 (4 solid stages) | 9,087 | 9,701 | -6.3 % |
| Vega C (3 solid stages + AVUM+) | 10,237 | 9,943 | +3.0 % |
| M-V (3 solid stages) | 9,772 | 8,680 | +12.6 % |
<!-- end generated -->

A real vehicle should show a small positive margin. Edberg & Costa state an RMS error of about 260 m/s for their
loss regression, roughly 3 % of these totals; [`ACCURACY.md`](ACCURACY.md) §2 and §4.2 discuss the vehicles outside it.

---

## 3. Structural factors: predicted vs published

`s = m_inert / (m_inert + m_propellant)`, Edberg & Costa Eq. 5:5a, for every stage whose propellant and inert
masses are both published.

<!-- generated: docs/VALIDATION_REPORT_DATA.md#3. (tools/doc_tables.py; edit the data, not this table) -->
| Vehicle | Stage | Type | s predicted | s published | ratio |
|---|---|---|---|---|---|
| NASA SLS Block 1 | 1 | liquid | 0.0989 | 0.0914 | 1.08 |
| Orbital/Northrop Minotaur I | 1 | solid | 0.1400 | 0.0993 | 1.41 |
| Orbital/Northrop Minotaur I | 2 | solid | 0.1520 | 0.1131 | 1.34 |
| Orbital/Northrop Minotaur I | 3 | solid | 0.0789 | 0.0958 | 0.82 |
| Orbital/Northrop Minotaur I | 4 | solid | 0.0821 | 0.1406 | 0.58 |
| Rocket Lab Electron | 1 | liquid | 0.0817 | 0.0931 | 0.88 |
| Rocket Lab Electron | 2 | liquid | 0.0877 | 0.1111 | 0.79 |
| SpaceX Falcon 9 Block 5 | 1 | liquid | 0.0608 | 0.0608 | 1.00 |
| SpaceX Falcon 9 Block 5 | 2 | liquid | 0.0507 | 0.0404 | 1.26 |
| Titan II GLV | 1 | liquid | 0.0649 | 0.0538 | 1.21 |
| Titan II GLV | 2 | liquid | 0.0829 | 0.0767 | 1.08 |
| Saturn V | 1 | liquid | 0.0751 | 0.0585 | 1.28 |
| Saturn V | 2 | liquid | 0.0806 | 0.0665 | 1.21 |
| Saturn V | 3 | liquid | 0.0848 | 0.0988 | 0.86 |
| Pegasus XL | 1 | solid | 0.0778 | 0.0836 | 0.93 |
| Pegasus XL | 2 | solid | 0.0794 | 0.0958 | 0.83 |
| Pegasus XL | 3 | solid | 0.0824 | 0.1406 | 0.59 |
| Vega | 1 | solid | 0.0766 | 0.0766 | 1.00 |
| Vega | 2 | solid | 0.0771 | 0.0751 | 1.03 |
| Vega | 3 | solid | 0.0776 | 0.0802 | 0.97 |
| Vega | 4 | liquid | 0.1702 | 0.1924 | 0.88 |
| Epsilon | 1 | solid | 0.0768 | 0.1160 | 0.66 |
| Epsilon | 2 | solid | 0.0775 | 0.1176 | 0.66 |
| Epsilon | 3 | solid | 0.0790 | 0.2424 | 0.33 |
| Scout G-1 | 1 | solid | 0.1405 | 0.1314 | 1.07 |
| Scout G-1 | 2 | solid | 0.1748 | 0.2202 | 0.79 |
| Scout G-1 | 3 | solid | 0.0839 | 0.2050 | 0.41 |
| Scout G-1 | 4 | solid | 0.0891 | 0.1602 | 0.56 |
| Vega C | 1 | solid | 0.0766 | 0.0733 | 1.04 |
| Vega C | 2 | solid | 0.0770 | 0.0818 | 0.94 |
| Vega C | 3 | solid | 0.0775 | 0.0808 | 0.96 |
| Vega C | 4 | liquid | 0.1618 | 0.4843 | 0.33 |
| M-V | 1 | solid | 0.1197 | 0.1325 | 0.90 |
| M-V | 2 | solid | 0.1254 | 0.0833 | 1.50 |
| M-V | 3 | solid | 0.1481 | 0.0833 | 1.78 |
| Delta II 7920 | 1 | liquid | 0.0750 | 0.0558 | 1.35 |
| Delta II 7920 | 2 | liquid | 0.0557 | 0.1366 | 0.41 |
| Atlas V 551 | 1 | liquid | 0.0925 | 0.0690 | 1.34 |
| Atlas V 551 | 2 | liquid | 0.0793 | 0.0972 | 0.82 |
| Ariane 5 ECA | 1 | liquid | 0.0915 | 0.0796 | 1.15 |
| Ariane 5 ECA | 2 | liquid | 0.0887 | 0.2335 | 0.38 |
| H-IIA 202 | 1 | liquid | 0.1181 | 0.0982 | 1.20 |
| H-IIA 202 | 2 | liquid | 0.0987 | 0.1531 | 0.64 |
| Soyuz-2.1b | 1 | liquid | 0.1020 | 0.0677 | 1.51 |
| Soyuz-2.1b | 2 | liquid | 0.0658 | 0.0848 | 0.78 |
| Delta IV Heavy | 1 | liquid | 0.1054 | 0.1178 | 0.89 |
| Delta IV Heavy | 2 | liquid | 0.1182 | 0.1136 | 1.04 |
<!-- end generated -->

[`ACCURACY.md`](ACCURACY.md) §4 has the causes: the solid casing relation (§4.1) and stage equipment that does not
scale with the stage (§4.3).

---

## 4. Strap-on boosters (parallel burn)

The vehicles with strap-ons in §1 exercise Edberg & Costa Sec. 5.11 end to end, including Delta II's **six
ground-lit plus three air-lit** GEM-40s, which produce three powered phases. The booster propellant and empty
masses are inputs (published), so these cases test the **phase model, the mass-averaged Isp of Eq. 5:66, the
jettison bookkeeping and the core sizing**, not the booster mass model. The mass ledger and the independent phase
sequence agree to within 1e-9 at every event (tested).

A real solid booster is front-loaded, while this tool models constant thrust equal to the **burn average** (total
impulse ÷ burn time), so its lift-off thrust-to-weight is lower than the quoted one. This is a modelling choice, not
an error, but it matters if you use lift-off T/W as a constraint.

---

## 5. Propellant types on one mission

<!-- generated: docs/VALIDATION_REPORT_DATA.md#4. (tools/doc_tables.py; edit the data, not this table) -->
| Combination | GLOM [t] | Dry [t] | Payload fraction | Length [m] | dv [m/s] |
|---|---|---|---|---|---|
| LOX/RP-1 + LOX/RP-1 | 352.8 | 15.2 | 2.83 % | 51.7 | 9,426 |
| LOX/LCH4 + LOX/LCH4 | 299.5 | 14.5 | 3.34 % | 53.3 | 9,450 |
| LOX/LH2 + LOX/LH2 | 180.4 | 13.9 | 5.54 % | 53.8 | 9,542 |
| LOX/RP-1 + LOX/LH2 | 210.8 | 13.5 | 4.74 % | 52.0 | 9,517 |
| N2O4/A-50 + N2O4/A-50 | 478.1 | 18.2 | 2.09 % | 55.7 | 9,385 |
<!-- end generated -->

The **ordering** is the result; the exact masses are not, because the first-stage LH2 and all methalox Isp
values are illustrative rather than engine data. Hydrogen's advantage is overstated here: the tool charges no
penalty for the larger stage diameters that LH2 needs beyond the tank mass itself, and no boil-off.

---

## 6. Loads: Edberg & Costa's own Saturn V worked examples

Chapter 9 works two complete load cases on the Saturn V/Apollo 11 and prints their spreadsheets. Both are
reproduced from Edberg & Costa's published inputs in `tests/test_loads.py`, which is the closest thing to an
independent check this module can have.

### 6.1 Ground wind, Table 9.5 (p.566)

Eleven segments, from the escape tower to the engine fairings. Computed from the wind profile and C_D = 0.77
alone, with no number taken from the table itself:

| Quantity | Agreement |
|---|---|
| Side area of every segment | within 1 % of all eleven printed values |
| Wind speed at every centroid | within 0.5 % |
| Dynamic pressure at every centroid | within 0.5 % |
| Transverse drag force on every segment | within 1 % |
| Shear, all twelve stations | within 0.3 % |
| Bending moment at the base | 67,056 vs 67,860 kN·m, **−1.2 %** |

The moment difference has two identified causes, and nothing else.

**Cause 1 — Table 9.3's skirt centroid is wrong.** The table gives the centroid of a skirt's side area as
`h = l(d1/d3 + 2)/(3(d1/d3 + 1))` above the bottom, with `d1` forward and `d3` aft. As `d1 → 0` a skirt becomes
a cone, so that expression must reduce to the table's own cone entry, `l/3`. It gives `2l/3`. It is the correct
expression with the two diameters interchanged, and it puts the centroid on the *narrow* side of mid-span, where
there is less area. The correct form, `l(2·d_fwd + d_aft)/(3(d_fwd + d_aft))`, is derived in `loads.py`, agrees
with both of the table's other two entries, and is the same expression this tool already uses for the centroid
of a thin frustum shell in `mass_properties._frustum_zc`. Edberg & Costa's value propagated into its worked examples:
Table 9.11 names its skirt centroids as 90.5, 70.0 and 8.3 m elevation, each of which is the mirror of the
correct 89.7, 69.6 and 8.0 m. Substituting Edberg & Costa's centroid back in reproduces its first four moments to
0.1 %, which is what shows the two calculations are otherwise identical.

**Cause 2 — two rows of Table 9.5 exceed their own geometric bound.** A force applied inside a segment of
length `L` cannot raise the bending moment across it by more than `(V_above + F_segment)·L`. The S-II/S-IVB
skirt row rises by 2,572 kN·m against a bound of 2,553, and the bottom fairing row by 11,113 against 11,100.
Both overshoots are small (0.7 % and 0.1 %) but they are computed from the table's *own* printed shear and force
columns, so no centroid convention can produce them. `test_two_of_the_books_table_95_moment_rows_exceed_their_own_geometric_bound`
asserts this, and asserts that the other nine rows stay inside the bound.

### 6.2 Flight at max-q, Tables 9.8 and 9.11 (pp.596, 603)

| Quantity | Edberg & Costa | This module | Note |
|---|---|---|---|
| Air loads on four areas, body axes (Table 9.8) | — | within 2.7 % on 15 of 16 numbers | from Edberg & Costa's chart reads |
| Gimbal side force to trim | 1,161 kN | 1,165 kN | +0.3 % |
| Total lateral force | 2,736 kN | 2,741 kN | +0.2 % |
| Lateral load factor n_z | 0.154 | 0.1540 | — |
| Gimbal deflection, four of five engines | 2.15° | 2.16° | — |
| Axial running total, all 18 rows (Table 9.11) | up to 40,018 kN | within 3 kN | 0.005 % |

The sixteenth number is skirt 3's lift, 311.0 kN against Edberg & Costa's 374.5. Section 9.2.3 states
`CNα = 1.3/rad` and then computes with `CN = 0.235`, but 1.3/rad × 8.6° = 0.195. The 0.235 is skirt 2's `CN`
from four lines earlier. 311.0 kN is what Edberg & Costa's own stated coefficient gives.

**A third inconsistency, which this module resolves rather than reproduces.** Section 9.2.2 computes
n_x = 2.10 from a *measured* whole-vehicle axial force of 1,134 kN (C_D = 0.263 from Fig. 9.51), while Table 9.11
sums its *own* per-panel axial air loads to 2,843.7 kN — a factor of 2.5 on the same physical quantity. That is
why Edberg & Costa's axial running total misses zero at the gimbals by 1,468 kN, 3.8 % of the thrust, which the table
itself labels "should be ~0". Using the panel sum consistently would give n_x = 2.01 rather than 2.10. This
module scales the per-panel estimates so their total is the drag the trajectory actually flew with: n_x is then
consistent with the trajectory, and the axial curve closes on the thrust exactly.

### 6.3 What is not validated

The supersonic normal-force charts, Figs. 9.38–9.39, are not reproduced — Edberg & Costa say their origin is unknown
— so the default `CNα` is the slender-body 2/rad, which Edberg & Costa's subsonic Table 9.7 also gives. Against the
Saturn V chart reads at Mach 1.71 that is about 30 % low for a nose cone with an afterbody (the chart carries
lift over onto the cylinder behind it) and 29–67 % high for a flare. Per-panel chart reads can be supplied
through `mission.aerodynamics.cna_overrides`, and the Saturn V comparisons above use Edberg & Costa's.

Nothing downstream of the loads is validated, because nothing downstream of the loads exists yet: there are no
shell stresses, no buckling allowables and no margins of safety in this tool.

## 7. Cost

The cost model is compared with Koelle's worked examples and with the Ariane 5 programme in
[`COST_VALIDATION.md`](COST_VALIDATION.md), which `tools/validate_cost.py` writes.

## 8. Limitations of this validation

* The cases' inputs and their confidence are in each `validation/*.yaml`, leaf by leaf; Wikipedia-only values are
  marked there, and `assumed` where no source gave them.
* Published "payload to LEO" figures rarely state the exact orbit; where the altitude was not given it is
  assumed and flagged.
* Lengths: [`LENGTH_VALIDATION.md`](LENGTH_VALIDATION.md) measures them with the published masses, and
  [`ACCURACY.md`](ACCURACY.md) as the app sizes them. The layout factors (skirt, intertank, interstage and
  engine-bay lengths) are assumptions.
* The runs above size with Edberg & Costa's loss regression (RMS ≈ 260 m/s), which is an extrapolation above LEO
  and for air launch is replaced by the case's own estimates. The losses of the vehicle's own simulated ascent can
  feed back into the sizing instead (`losses.model: simulated`); [`ACCURACY.md`](ACCURACY.md) §1 gives both.
* The centre-of-pressure build-up is validated only against Edberg & Costa's Saturn V force list (§6.2 above). No
  vehicle in the table has a published CP or static margin here to check against, and the build-up omits
  viscous crossflow on the cylinders, which biases it forward by an unquantified amount.
* **Nothing downstream of the loads is validated against a real vehicle.** The Chapter 10 stress and buckling
  analysis reproduces all five of the chapter's worked examples (so the equations are right), and the Chapter 12
  control checks reproduce its Saturn V time-to-double, but no vehicle in the table above has published wall
  thicknesses, margins of safety or gimbal budgets to compare with. The monocoque sizing coming out at 2.0× the
  MER mass is self-consistent arithmetic, not a measurement: it is the size of the gap between a monocoque shell
  and whatever construction the fitted relationships actually describe.
* The solid-motor internal ballistics has **no validation case at all**. Edberg & Costa work no example, and the
  burning-rate coefficient is calibrated to each motor's own design pressure rather than measured, so the
  thrust-time curves are statements about grain geometry and cannot be checked against a real motor's trace
  without ballistic data this tool does not have.
* Pegasus XL's wing and fins are not modelled; Falcon 9 is sized as expendable with no recovery hardware;
  Saturn V is sized to a translunar injection modelled as a highly eccentric orbit.
* **The CAD export is checked for internal consistency, never against a CAD application.** Mesh volumes are
  compared against the exact closed form for a faceted solid of revolution, every edge is required to be shared
  by exactly two oppositely-wound triangles, and the DXF is parsed back by a group-code reader written from the
  format specification rather than from the writer. The 3MF is unzipped and re-parsed against the 3MF Core
  Specification's own rules — part structure, namespaces, zero-based indices, outward winding, the six permitted
  units and their scaling — by a reader written from that specification, and its two OPC strings were confirmed
  against a package this project itself produces. No DXF, STL, OBJ or 3MF produced here has been opened in any
  CAD package, because none is available in this environment. The format work is therefore verified as
  *arithmetic and structure* and unverified as *interoperability*.
* **The exact-solid (STEP) route has never run against a real geometry kernel.** `cad_kernel.py` drives CadQuery
  when a user installs it, but CadQuery cannot be installed in this environment — it has no network — so no call
  in that module has reached OpenCASCADE. The tests drive it against a stub that computes each revolved volume
  by Pappus' theorem from the points and axis actually passed, which checks the *geometric content* of the calls
  and, through a deliberately wrong axis, that the guard rejects a bad solid; it cannot show that OpenCASCADE
  accepts the calls or that the workplane convention assumed is the one it implements. In place of that missing
  test the module verifies itself at run time on the user's machine: every solid's kernel volume is compared
  against a closed-form frustum sum and the profile's bounding box, and nothing is written if any part is out by
  more than 1e-6 relative. `--verify-kernel` prints that comparison. Until someone has run it on a real install,
  **treat STEP and BREP as unproven**; the faceted formats are the ones with checks behind them.
* **Delta IV Heavy's accuracy is partly inherited.** Most of its mass is the two Common Booster Cores, whose
  propellant and inert masses are both typed in from the published figures; only the core's propellant is solved.
  On the real vehicle the strap-ons are the same article as the core, while the tool sizes the core and reads the
  boosters from input, so the core and the strap-ons coming out alike is a result, not a constraint the tool enforces.
* **An imported vehicle is not an independent validation case.** The importer carries what a public source
  publishes — payload, diameters, engine counts, thrust, Isp, propellants — and leaves everything else at the
  base design's assumptions, so an imported file tests the sizing loop against a published payload and nothing
  more: the assumed fields no source carries move the result, and more so for a small vehicle, where more of the
  inert mass comes from assumptions. Growing the table in section 1 by importing rows would make it longer without
  making it stronger, so the hand-written cases there are still the evidence.
* These comparisons show that the model is in the right range and identify which assumptions dominate the
  error. They do not qualify it for design use.
