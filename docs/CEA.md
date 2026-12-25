# Estimating an engine with NASA CEA

MERLIN takes each engine's Isp as an input. Where no figure is published, *Estimate the engine*, in the *Engine* section of
the *Stages* tab, works one out with [NASA CEA](https://github.com/nasa/cea) (Chemical Equilibrium with Applications),
through NASA's own Python package. State the engine's power cycle and it also works out what driving the pumps costs; give a
thrust and it sizes the chamber and nozzle. The code is `src/launch_vehicle/cea_engine.py` (method M116) and
`engine_cycle.py` (M117 to M119), all SUPPLEMENTARY: Edberg & Costa have no such calculation, only Table 4.10's theoretical
values at one chamber pressure, p.240, and the nozzle length relation the size uses.

The power cycle, flow separation and engine size were prompted by the engine-sizing scripts of
[janstruzinski](https://github.com/janstruzinski), who worked them out on RocketCEA. MERLIN's version is written from the
sources named below and uses none of their code.

## Using it

**In the app**

1. Open *Configure*, then the *Stages* tab. Under *Pick a real engine*, at the top of the *Engine* section, the row
   *Estimate the engine (NASA CEA)* has an *Estimate…* button for every liquid stage; the small *estimate* link beside
   *Vacuum specific impulse* opens the same dialog. Both are missing while something else holds the Isp: a frozen stage, or stage 1 flying a
   multiple of stage 2's engines.
2. The dialog opens with the stage's propellants, power cycle, mixture ratio, chamber pressure, nozzle area ratio and
   thrust per engine (the fixed one, or the last sizing's). Change anything but the propellants; the answer follows.
3. Read the table: CEA's ideal, the estimate, and what the design has now.
4. If the nozzle would not run full at sea level, a note says from what altitude it does. On stage 1 a button takes the
   largest area ratio that runs full.
5. *Power cycle*: pick *gas generator* to see how much propellant the turbine takes, the mixture ratio left in the
   chamber, and the Isp against chamber pressure. A higher pressure allows a larger nozzle but costs turbine flow, so the
   Isp peaks. *Turbine and pumps* holds the assumptions; a blank field uses the grey value.
6. If the mixture ratio is yours to choose, look at its plot. *Use the best O/F* takes the ratio of highest Isp. Real
   engines often run off it, for cooling or smaller tanks; hydrogen engines fly near 5.5 to 6.
7. *Chamber and nozzle* draws the thrust chamber to scale with its dimensions. Tick the box below it to put the length
   and exit diameter into the design.
8. Press *Use these values*, then *Size vehicle*.

What *Use these values* writes, which the row then lists under its button:

| Field | When |
|---|---|
| Vacuum Isp | always |
| Sea-level Isp | on stage 1, and on an upper stage that already has one; cleared if the nozzle gives no thrust at sea level |
| Mixture ratio, chamber pressure, area ratio, power cycle | those you changed in the dialog |
| Engine length, nozzle exit diameter | when the box is ticked; the design then uses them instead of the Edberg & Costa relations |
| c* | when the engine's size comes from the Edberg & Costa relations, the only thing that reads it |
| Isp used for sizing | when it was "my own figure", which would ignore both Isp |

Each Isp is tagged `assumed`, with a source such as *Estimated with NASA CEA 3.3.4: LOX/RP-1, O/F 2.5, 70.9 bar, area
ratio 20, ideal 342.7 s x 0.94*, and a saved design keeps it. It does not follow a later change of those conditions:
estimate again. The ↺ beside a field puts the old value back.

**The warning.** If a stage's vacuum Isp is above the ideal, the checks say so (`CEAISP`) and offer the estimate as a
one-click fix. Either the Isp is wrong or one of the conditions beside it is.

**From Python**

```python
from launch_vehicle import cea_engine as ce
r = ce.estimate("LOX", "RP-1", of_ratio=2.5, chamber_pressure_Pa=7.0e6, expansion_ratio=20.0, efficiency=0.94)
r["isp_vac_s"], r["isp_sl_s"], r["cstar_mps"], r["ideal"]["isp_vac_s"]
ce.of_sweep("LOX", "RP-1", 7.0e6, 20.0)["best_of"]

from launch_vehicle import engine_cycle as ec
r = ec.estimate("LOX", "RP-1", 2.34, 9.7e6, 16.0, cycle="gas_generator", densities=(1140.0, 820.0),
                body={"thrust_vac_N": 981e3})
r["gas_generator"]["turbine_share"], r["chamber_of"], r["separation"]["state"], r["dimensions"]["exit_diameter_m"]
```

**Installing.** The Windows app includes CEA. From source, `pip install -r requirements.txt` brings it on Python 3.11 or
newer, or `pip install cea` by itself. Without it the button says what to install and the warning is not raised.

## How it is built in

| Part | Where |
|---|---|
| The calculation, its limits and the matching of propellants to CEA reactants | `src/launch_vehicle/cea_engine.py` |
| The power cycle, flow separation and chamber size | `src/launch_vehicle/engine_cycle.py` |
| The dialog and what it writes | `gui_static/index.html` (`openCea`, `ceaApply`) |
| The route it asks, `POST /api/cea` | `webgui.py` |
| The warning | `validation.py` (`CEAISP`) |
| The efficiencies | `config/engineering_assumptions.yaml`, `mer.cea_isp_efficiency` and `mer.cea_chamber_efficiency` (*Model assumptions* tab) |
| Packing CEA and its database into the app | `tools/build_app.py` |
| Tests | `tests/test_cea_engine.py`, `tests/test_engine_cycle.py` |
| Measurements | `tools/validate_cea.py` (engines), `tools/validate_cea_vehicles.py` (whole vehicles) |

## Method

1. CEA solves the combustion and the expansion through the nozzle for the stage's propellants, mixture ratio, chamber
   pressure and area ratio: shifting equilibrium, infinite-area combustor, reactants at their boiling point (cryogens)
   or 298 K (storables). The result is the **ideal** vacuum Isp and c*.
2. A real engine delivers less. One efficiency, `mer.cea_isp_efficiency` = 0.94, carries the ideal to the estimate:
   `Isp_vac = 0.94 Isp_ideal`. It lumps combustion, nozzle and turbine-drive losses together.
3. The sea-level Isp is the vacuum one less the back pressure on the nozzle exit: `P0 eps c* / (Pc g0)`.

Sizing never calls CEA. The button fills inputs, and they are saved as `assumed` with the conditions in their source.

### Frozen at the throat

The dialog's *Expansion* choice (added 2026-12-21) switches step 1 to CEA with the composition frozen at the throat: the
gas stops reacting there instead of recombining down the nozzle. Frozen is the lower bound of the ideal and shifting
equilibrium the upper, and a real nozzle lies between. Each choice has its own efficiency, measured the same way on the
same 24 engines: `mer.cea_isp_efficiency_frozen` = 0.98 (median 0.980) and, with the power cycle stated,
`mer.cea_chamber_efficiency_frozen` = 0.99 (median 0.987). With them, frozen predicts each engine from the others with
a median error of 5.8 s (worst 15.4 s) against shifting's 3.9 s, so shifting stays the default. c* is the same either
way (the composition is frozen only after the throat), and the flow-separation check keeps the shifting exit pressure,
on which its margin was measured. Two engines deliver more than the frozen ideal: the SSME (453 s against 452.9 s)
and the RD-0124 (359 s against 352.9 s).

### With a gas generator (M117)

A gas generator burns a few per cent of the propellant fuel-rich to drive the turbine, then dumps it at low Isp.

1. The pumps raise all the propellant to 1.6 times the chamber pressure (`dp / (rho eta_p)` per kilogram). The turbine
   expands gas at 1,000 K to 2 bar, or by 20 to 1 if that is less. Their ratio is the turbine's share of the flow.
2. The stage's mixture ratio is what the tanks supply. The turbine takes its share fuel-rich, so the chamber runs richer
   in oxidizer, and CEA is asked at the chamber's ratio.
3. The engine's Isp is the two streams' mean by flow. The chamber delivers 0.95 of its ideal, a figure measured with the
   turbine taken out; the exhaust leaves through a sonic nozzle.

Equations: Sutton & Biblarz, *Rocket Propulsion Elements*, 9th ed., Eqs. 10-16, 10-18 and 11-1 to 11-5. Defaults come
from the ranges there and can all be changed. Staged combustion and expander engines lose no propellant; the dialog does
not check that they can reach the pressure.

**The turbine gas is not CEA's.** CEA assumes chemical equilibrium, which a fuel-rich kerosene gas generator does not
reach. Against the design table in de Iaco Veris, *Fundamental Concepts of Liquid-Propellant Rocket Engines* (2021),
pp.291-292, after NASA SP-125:

| Turbine gas | O/F | Temperature, table | Temperature, CEA | Work per kg at 20 to 1, table | CEA |
|---|---|---|---|---|---|
| LOX/RP-1 | 0.303 | 867 K | 1,171 K | 536 kJ | 1,745 kJ |
| LOX/RP-1 | 0.516 | 1,200 K | 1,301 K | 1,066 kJ | 1,831 kJ |
| LOX/LH2 | 0.903 | 922 K | 887 K | 4,122 kJ | 3,958 kJ |

So MERLIN uses the table for LOX/RP-1, LOX/LH2 and N2O4 with the hydrazines (the UDMH row for all of them). Methane and
the rest have no table: CEA is used and the dialog warns that the turbine's share may be well above the one shown.

*Turbine gas from* (under *Turbine and pumps*, added 2026-12-22) lets the user take CEA instead of the table for every
propellant. CEA's gas is the gas generator's equilibrium chamber, with the ratio of specific heats worked out from
CEA's frozen cp and molar mass, not its equilibrium gamma. For the Merlin-like engine of `tests/test_engine_cycle.py`
(LOX/RP-1, O/F 2.34, 97 bar, area ratio 16, turbine gas at 1,000 K) the turbine then takes 2.4 % of the flow instead
of 4.8 %, and the vacuum Isp is 317.0 s instead of 311.3 s (311 published). The dialog warns when CEA is chosen and
offers the table back where the propellants have one. CEA's frozen-at-the-throat option does not change this gas:
CEA always solves the chamber, here the gas generator, in equilibrium.

### Flow separation (M118)

A nozzle too large for sea level does not run full: the flow leaves the wall. Schmucker's criterion (NASA TM-77396,
Eq. 11, fitted to rocket tests) puts that where the wall pressure is `(1.88 M - 1)^-0.64` of the air's. CEA gives a
one-dimensional exit pressure, and a bell's wall pressure is higher, so the criterion alone calls engines separated that
fire at sea level every launch. The answer is therefore graded by the exit pressure over the criterion's:

| | |
|---|---|
| 1 or more | runs full |
| 0.60 to 1 | may separate: Vulcain 2 (0.62), LE-7A (0.67), the Atlas sustainer (0.68), Vulcain (0.70) and the SSME (0.77) run here |
| below 0.60 | separates: the dialog gives no sea-level Isp to use |

The ascent simulation already changes thrust with air pressure. It does not model separation.

### Chamber and nozzle size (M119)

The throat follows from the chamber's flow, c* and pressure, and the exit from the area ratio. The chamber has L* times
the throat area in volume and a cross-section of 1.9 times the throat's (3.5 pressure-fed), from the ranges in de Iaco Veris, pp.84-85. The
bell is 80 % of a 15 degree cone (Edberg & Costa Eq. 8:30). These are inside dimensions of one thrust chamber, without the gimbal,
pumps or pipes.

## How far it is from real engines

`tools/validate_cea.py` compares it with every engine of `config/engine_database.yaml` that publishes a mixture ratio,
chamber pressure, area ratio and vacuum Isp: 24 engines. [`CEA_VALIDATION_DATA.md`](CEA_VALIDATION_DATA.md) has the table.

<!-- generated: docs/CEA_VALIDATION_DATA.md#The_CEA_Isp_estimate (tools/doc_tables.py; edit the data, not this table) -->
| | |
|---|---|
| Delivered share of the ideal vacuum Isp | median 0.942, 0.902 to 0.981 |
| Vacuum Isp, each engine predicted from the others | median error 3.9 s, RMS 7.5 s, worst 15.0 s |
| Sea-level Isp from the published vacuum one (15 engines) | median error 2.0 s (bias -0.6 s), worst 14.3 s |
<!-- end generated -->

Separate efficiencies were tried and not kept, since they predicted no better when the estimate was added on 2026-12-19:
one for hydrogen engines and one for the rest gave a median error of 4.5 s, and one per power cycle 4.0 s.

With the power cycle stated, and the same default turbine and pumps for every gas generator:

<!-- generated: docs/CEA_VALIDATION_DATA.md#With_the_power_cycle_stated (tools/doc_tables.py; edit the data, not this table) -->
| | |
|---|---|
| Delivered share of the thrust chamber's ideal | median 0.951: gas generators 0.954, the others 0.949 |
| Vacuum Isp, each engine predicted from the others | median error 3.8 s, RMS 7.1 s, worst 15.6 s |
| Propellant the turbine takes, gas generators | 1.0 to 4.8 % |
| Nozzle exit diameter (13 engines) | median error 1.9 %, worst 8.2 % |
| Lowest separation margin of an engine that fires at sea level | 0.62 |
<!-- end generated -->

Frozen at the throat, the same measurements give a median delivered share and range of <!--v:re:docs/CEA_VALIDATION_DATA.md|frozen ideal vacuum Isp \| median ([\d.]+, [\d.]+ to [\d.]+)-->0.980, 0.933 to 1.017<!--/v--> and a median error of
<!--v:re:docs/CEA_VALIDATION_DATA.md|Frozen at the throat[\s\S]*?Vacuum Isp, each engine predicted from the others \| median error ([\d.]+ s)-->5.8 s<!--/v--> (worst <!--v:re:docs/CEA_VALIDATION_DATA.md|Frozen at the throat[\s\S]*?Vacuum Isp, each engine predicted from the others \| median error [\d.]+ s, RMS [\d.]+ s, worst ([\d.]+ s)-->15.4 s<!--/v-->); with the cycle stated, <!--v:re:docs/CEA_VALIDATION_DATA.md|stated: share of the thrust chamber.s frozen ideal \| median ([\d.]+)-->0.987<!--/v--> and <!--v:re:docs/CEA_VALIDATION_DATA.md|stated: vacuum Isp, each engine predicted from the others \| median error ([\d.]+ s)-->5.6 s<!--/v--> (worst <!--v:re:docs/CEA_VALIDATION_DATA.md|stated: vacuum Isp, each engine predicted from the others \| median error [\d.]+ s, RMS [\d.]+ s, worst ([\d.]+ s)-->15.5 s<!--/v-->).

So stating the cycle hardly improves the Isp. What it adds is where the loss goes: the turbine's share of the flow. Merlin
1D, predicted from the other engines, comes out at <!--v:re:docs/CEA_VALIDATION_DATA.md|\| Merlin 1D \| LOX/RP-1 \|[^\n]*?\| ([\d.]+) \| \d+ \| [\d.]+ \|-->316.9<!--/v--> s in vacuum without its cycle and <!--v:re:docs/CEA_VALIDATION_DATA.md|\| Merlin 1D \| gas generator \|[^\n]*?\| \d+ \| ([\d.]+) \|-->312.0<!--/v--> s with
it, against a published 311 s, and at <!--v:re:docs/CEA_VALIDATION_DATA.md|\| Merlin 1D \| LOX/RP-1 \|[^\n]*?\| (\d[\d.]*) \|\n-->280.1<!--/v--> s at sea level against 282.

Only the RS-68's chamber is published separately (Sutton Fig. 6-9a, p.222): 415 s at O/F 6.74 for an engine at 409 s and
6.0, which means 3.9 % of the flow through the turbine. The defaults give <!--v:re:docs/CEA_VALIDATION_DATA.md|\| RS-68 \| gas generator \| ([\d.]+ %)-->2.3 %<!--/v--> and <!--v:re:docs/CEA_VALIDATION_DATA.md|\| RS-68 \| gas generator \| [\d.]+ % \| ([\d.]+) \(-->6.45<!--/v-->, so they are low there. Chamber
sizes have not been checked against real ones.

The calculation itself reproduces published theory: 98 % peroxide with RP-1 at 80 bar and area ratio 190 gives 346.9 s
(Krishnan: 347.4) and 334.2 s frozen (333.2).

## What it does to whole vehicles

`tools/validate_cea_vehicles.py` sizes the 19 real vehicles that have a liquid core stage twice, as the app's *Size
vehicle* does: with the Isp in the case file, and with CEA's estimate on every liquid core stage. Strap-ons and solid
stages keep theirs. [`CEA_VEHICLE_DATA.md`](CEA_VEHICLE_DATA.md) has every vehicle and stage. With each case's own loss
model, against the published lift-off mass:

<!-- generated: docs/CEA_VEHICLE_DATA.md#The_cases@2 (tools/doc_tables.py; edit the data, not this table) -->
| | Median \|error\| | Mean \|error\| | Bias | RMS | Within 10 % | Within 20 % | Worst |
|---|---|---|---|---|---|---|---|
| Isp from the case file | 10.8 % | 11.6 % | -2.6 % | 14.1 % | 8 | 16 | 29 % |
| Isp from CEA | 10.9 % | 12.1 % | -2.5 % | 14.8 % | 7 | 15 | 30 % |
<!-- end generated -->

So over the set, a vehicle sized without knowing any liquid engine's Isp comes out about as close as one sized with it.
That says the Isp is not what limits the accuracy of the sizing; it does not make the estimate as good as a published
figure. On one vehicle the difference can be large:

- lift-off mass changes by <!--v:cea.change.median-->2.5 %<!--/v--> at the median and by less than 5 % on <!--v:cea.change.under5-->15<!--/v--> of the <!--v:cea.change.n-->19<!--/v-->, but by
  <!--v:cell:docs/CEA_VEHICLE_DATA.md#The cases|Firefly Alpha (LOX/RP-1, composite)|Change-->-18.7 %<!--/v--> on Firefly Alpha, <!--v:cell:docs/CEA_VEHICLE_DATA.md#The cases|Delta II 7920 (9 x GEM-40, 6 ground-lit + 3 air-lit)|Change-->+17.7 %<!--/v--> on Delta II and <!--v:cell:docs/CEA_VEHICLE_DATA.md#The cases|LandSpace Zhuque-2 (LOX/CH4)|Change-->-12.4 %<!--/v--> on Zhuque-2. Firefly's
  first stage has <!--v:re:docs/CEA_VEHICLE_DATA.md|\| Firefly Alpha [^|]*\| 1 \| [^|]*\| [^|]*\| [^|]*\| [^|]*\| ([\d.]+) \|-->296<!--/v--> s in its case file where CEA expects <!--v:re:docs/CEA_VEHICLE_DATA.md|\| Firefly Alpha [^|]*\| 1 \| [^|]*\| [^|]*\| [^|]*\| [^|]*\| [\d.]+ \| ([\d.]+) \|-->317.2<!--/v--> s, Zhuque-2's
  second stage <!--v:re:docs/CEA_VEHICLE_DATA.md|\| LandSpace Zhuque-2 [^|]*\| 2 \| [^|]*\| [^|]*\| [^|]*\| [^|]*\| ([\d.]+) \|-->337<!--/v--> s against <!--v:re:docs/CEA_VEHICLE_DATA.md|\| LandSpace Zhuque-2 [^|]*\| 2 \| [^|]*\| [^|]*\| [^|]*\| [^|]*\| [\d.]+ \| ([\d.]+) \|-->352.1<!--/v--> s;
- a vehicle marked *(no orbit)* in [`CEA_VEHICLE_DATA.md`](CEA_VEHICLE_DATA.md) sizes but does not reach its orbit when
  flown, and some reach it with one Isp and not the other;
- **hydrogen engines come out low and the others high**: the median difference is <!--v:cea.stage.lh2.median-->-6.6 s<!--/v--> over <!--v:cea.stage.lh2.n-->17<!--/v--> hydrogen
  stages and <!--v:cea.stage.other.median-->+4.0 s<!--/v--> over the <!--v:cea.stage.other.n-->20<!--/v--> others. In the engine database hydrogen engines deliver <!--v:cea.engine.lh2.min-->0.935<!--/v--> to <!--v:cea.engine.lh2.max-->0.975<!--/v--> of the ideal
  (median <!--v:cea.engine.lh2.median-->0.960<!--/v-->) and the rest <!--v:cea.engine.other.min-->0.902<!--/v--> to <!--v:cea.engine.other.max-->0.981<!--/v--> (median <!--v:cea.engine.other.median-->0.937<!--/v-->). For a hydrogen engine an efficiency of 0.96 is a fair
  thing to type in the dialog. The default stays one number because two predicted the database no better.

With simulated (flown) losses, <!--v:re:docs/CEA_VEHICLE_DATA.md|Over the (\d+) vehicles that size both ways:\n\n\| \| Median[^\n]*\n[^\n]*\n\| Isp from the case file \| [\d.]+ % \| [\d.]+ % \| -?[\d.]+ % \| [\d.]+ % \| \d+ \| \d+ \| \d+ % \|\n\| Isp from CEA[^\n]*\n\n## The Isp-->14<!--/v--> vehicles size both ways:

<!-- generated: docs/CEA_VEHICLE_DATA.md#Simulated@2 (tools/doc_tables.py; edit the data, not this table) -->
| | Median \|error\| | Mean \|error\| | Bias | RMS | Within 10 % | Within 20 % | Worst |
|---|---|---|---|---|---|---|---|
| Isp from the case file | 14.2 % | 13.0 % | -9.0 % | 14.1 % | 4 | 13 | 23 % |
| Isp from CEA | 12.9 % | 13.9 % | -11.0 % | 16.2 % | 5 | 10 | 30 % |
<!-- end generated -->

The same pattern: much alike on average, with Firefly Alpha (with the file's Isp, then CEA's: <!--v:cell:docs/CEA_VEHICLE_DATA.md#Simulated|Firefly Alpha (LOX/RP-1, composite)|Isp from the case file-->45.8 (-15 %)<!--/v--> and <!--v:cell:docs/CEA_VEHICLE_DATA.md#Simulated|Firefly Alpha (LOX/RP-1, composite)|Isp from CEA-->37.9 (-30 %)<!--/v-->) and Zhuque-2
(<!--v:cell:docs/CEA_VEHICLE_DATA.md#Simulated|LandSpace Zhuque-2 (LOX/CH4)|Isp from the case file-->187.3 (-14 %)<!--/v--> and <!--v:cell:docs/CEA_VEHICLE_DATA.md#Simulated|LandSpace Zhuque-2 (LOX/CH4)|Isp from CEA-->164.7 (-25 %)<!--/v-->) clearly worse with CEA's Isp.

## Limits

- Liquid stages only. Strap-ons do not carry a chamber pressure and area ratio, and solids need sourced binder chemistry.
- Only the shipped propellants are matched to CEA reactants. `RP-1` is CEA's own RP-1; propellants are not subcooled.
- The turbine's share rests on assumed efficiencies, the same for every engine; it is an order of magnitude to a factor
  of about 1.7 (RS-68), not a design value.
- An expander-bleed cycle is treated as closed, and whether a closed cycle's turbine can reach the pressure is not checked.
- Turbine gas is fuel-rich only. Fuels that burn hotter than the turbine allows at any ratio are refused.
- The size is for one chamber. For an engine with several, enter one chamber's thrust.
- The package needs Python 3.11 or newer, while MERLIN runs on 3.10. It is optional from source and included in the app.

## What it showed about the library

Found while checking, and **not changed**, since a source has to settle each one:

- **LOX/methane** carries O/F 2.44, derived from Edberg & Costa Table 4.5 (p.238). At 100 bar and area ratio 30 that gives an ideal
  346.5 s against 362.7 s at 3.6, so a methane stage left at the default mixture ratio flies about 15 s below its best.
- **Edberg & Costa Table 4.10, LOX/hydrazine c***: printed 1,992 m/s; CEA gives 1,892 at the same conditions, while five other rows
  checked agree within 1 %. Probably a misprint.
- **Edberg & Costa Table 4.10, chamber temperatures** are 230 to 280 K below CEA on every row checked, about what reading degrees
  Celsius as kelvin would do. MERLIN only displays them.
- **LOX/ethanol**: the table's row is for 75 % ethanol, and CEA agrees with it as such (278 s against 279). The library's
  row does not say so.
- **RS-68**: Edberg & Costa's area ratio of 12.5 (Table 4.14, p.245) does not fit its own sea-level Isp: it gives 379 s against
  the published 365 s. The 21.5 of ULA's guide, which is for the RS-68A, gives 357 s.
