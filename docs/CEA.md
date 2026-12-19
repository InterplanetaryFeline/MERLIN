# Estimating an engine's Isp with NASA CEA

MERLIN takes each engine's Isp as an input. Where no figure is published, the *estimate…* button beside *Vacuum specific
impulse* works one out with [NASA CEA](https://github.com/nasa/cea) (Chemical Equilibrium with Applications), through
NASA's own Python package. The code is `src/launch_vehicle/cea_engine.py`, method M116 (SUPPLEMENTARY: the book has no
such calculation, only Table 4.10's theoretical values at one chamber pressure, p.240).

## Using it

**In the app**

1. Open *Configure*, then the *Stages* tab, and find *Vacuum specific impulse*. Every liquid stage has an *estimate…*
   button beside the field. It is missing while something else holds the Isp: a frozen stage, or stage 1 flying a
   multiple of stage 2's engines.
2. The dialog opens with the stage's propellants, mixture ratio, chamber pressure and nozzle area ratio. Change any of
   the last three, or the efficiency; the answer follows. The propellants are the stage's, so change them there.
3. Read the table: CEA's ideal, the estimate, and what the design has now.
4. If the mixture ratio is yours to choose, look at the plot. *Use the best O/F* takes the ratio of highest Isp. Real
   engines often run off it, for cooling or smaller tanks; hydrogen engines fly near 5.5 to 6.
5. Press *Use these values*, then *Size vehicle*.

What *Use these values* writes:

| Field | When |
|---|---|
| Vacuum Isp | always |
| Sea-level Isp | on stage 1, and on an upper stage that already has one; cleared if the nozzle gives no thrust at sea level |
| Mixture ratio, chamber pressure, area ratio | those you changed in the dialog |
| c* | when the engine's size comes from the book relations, the only thing that reads it |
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
```

**Installing.** The Windows app includes CEA. From source, `pip install -r requirements.txt` brings it on Python 3.11 or
newer, or `pip install cea` by itself. Without it the button says what to install and the warning is not raised.

## How it is built in

| Part | Where |
|---|---|
| The calculation, its limits and the matching of propellants to CEA reactants | `src/launch_vehicle/cea_engine.py` |
| The dialog and what it writes | `gui_static/index.html` (`openCea`, `ceaApply`) |
| The route it asks, `POST /api/cea` | `webgui.py` |
| The warning | `validation.py` (`CEAISP`) |
| The efficiency | `config/engineering_assumptions.yaml`, `mer.cea_isp_efficiency` (*Model assumptions* tab) |
| Packing CEA and its database into the app | `tools/build_app.py` |
| Tests | `tests/test_cea_engine.py` |
| Measurements | `tools/validate_cea.py` (engines), `tools/validate_cea_vehicles.py` (whole vehicles) |

## Method

1. CEA solves the combustion and the expansion through the nozzle for the stage's propellants, mixture ratio, chamber
   pressure and area ratio: shifting equilibrium, infinite-area combustor, reactants at their boiling point (cryogens)
   or 298 K (storables). The result is the **ideal** vacuum Isp and c*.
2. A real engine delivers less. One efficiency, `mer.cea_isp_efficiency` = 0.94, carries the ideal to the estimate:
   `Isp_vac = 0.94 Isp_ideal`. It lumps combustion, nozzle and turbine-drive losses together.
3. The sea-level Isp is the vacuum one less the back pressure on the nozzle exit: `P0 eps c* / (Pc g0)`.

Sizing never calls CEA. The button fills inputs, and they are saved as `assumed` with the conditions in their source.

## How far it is from real engines

`tools/validate_cea.py` compares it with every engine of `config/engine_database.yaml` that publishes a mixture ratio,
chamber pressure, area ratio and vacuum Isp: 24 engines. [`CEA_VALIDATION_DATA.md`](CEA_VALIDATION_DATA.md) has the table.

| | |
|---|---|
| Published Isp as a share of the ideal | median 0.942, from 0.902 (MA-5A sustainer) to 0.981 (RD-0124) |
| Vacuum Isp, each engine predicted from the others | median error 3.9 s, RMS 7.5 s, worst 15.0 s (SSME) |
| Sea-level Isp from the published vacuum Isp, 15 engines | median error 2.0 s, worst 14.3 s (RS-68) |

Separate efficiencies were tried and not kept, since they predict no better: one for hydrogen engines and one for the
rest gives a median error of 4.5 s, and one per power cycle 4.0 s.

The calculation itself reproduces published theory: 98 % peroxide with RP-1 at 80 bar and area ratio 190 gives 346.9 s
(Krishnan: 347.4) and 334.2 s frozen (333.2).

## What it does to whole vehicles

`tools/validate_cea_vehicles.py` sizes the 19 real vehicles that have a liquid core stage twice, as the app's *Size
vehicle* does: with the Isp in the case file, and with CEA's estimate on every liquid core stage. Strap-ons and solid
stages keep theirs. [`CEA_VEHICLE_DATA.md`](CEA_VEHICLE_DATA.md) has every vehicle and stage. With each case's own loss
model, against the published lift-off mass:

| | Median \|error\| | Mean \|error\| | Bias | RMS | Within 10 % | Within 20 % |
|---|---|---|---|---|---|---|
| Isp from the case file | 10.3 % | 13.1 % | +1.6 % | 16.9 % | 8 of 19 | 16 of 19 |
| Isp from CEA | 9.9 % | 13.4 % | +0.7 % | 17.3 % | 10 of 19 | 15 of 19 |

So over the set, a vehicle sized without knowing any liquid engine's Isp comes out about as close as one sized with it.
That says the Isp is not what limits the accuracy of the sizing; it does not make the estimate as good as a published
figure. On one vehicle the difference can be large:

- lift-off mass changes by 2.9 % at the median and by less than 5 % on 16 of the 19, but by −19 % on Firefly
  Alpha, −12 % on Zhuque-2 and +7 % on SLS. Firefly's case has 295.6 s where CEA expects 317 s, Zhuque-2's second stage
  337 s against 352 s;
- with this loss model Titan II reaches its orbit with the file's Isp and not with CEA's;
- **hydrogen engines come out low and the others high**: the median difference is -6.6 s over 17 hydrogen stages
  and +4.0 s over the 20 others. In the engine database hydrogen engines deliver 0.935 to 0.975 of the ideal
  (median 0.960) and the rest 0.902 to 0.981 (median 0.937). For a hydrogen engine an efficiency of 0.96 is a fair
  thing to type in the dialog. The default stays one number because two predicted the database no better.

With simulated (flown) losses, 14 of the 19 size, the same ones with either Isp, and all 14 reach their orbit with either:

| | Median \|error\| | Mean \|error\| | Bias | RMS | Within 10 % | Within 20 % |
|---|---|---|---|---|---|---|
| Isp from the case file | 12.5 % | 11.2 % | −7.0 % | 12.9 % | 6 of 14 | 13 of 14 |
| Isp from CEA | 9.0 % | 11.4 % | −8.2 % | 14.4 % | 8 of 14 | 11 of 14 |

The same pattern: much alike on average, with Firefly Alpha (−19 % to −31 %) and Zhuque-2 (−14 % to −24 %) clearly worse.

## Limits

- Liquid stages only. Strap-ons do not carry a chamber pressure and area ratio, and solids need sourced binder chemistry.
- Only the shipped propellants are matched to CEA reactants. `RP-1` is CEA's own RP-1; propellants are not subcooled.
- Flow separation is not modelled, so the sea-level Isp of a large vacuum nozzle is not a figure to use. Where the back
  pressure exceeds the thrust no value is given.
- The package needs Python 3.11 or newer, while MERLIN runs on 3.10. It is optional from source and included in the app.

## What it showed about the library

Found while checking, and **not changed**, since a source has to settle each one:

- **LOX/methane** carries O/F 2.44, derived from book Table 4.5 (p.238). At 100 bar and area ratio 30 that gives an ideal
  346.5 s against 362.7 s at 3.6, so a methane stage left at the default mixture ratio flies about 15 s below its best.
- **Book Table 4.10, LOX/hydrazine c***: printed 1,992 m/s; CEA gives 1,892 at the same conditions, while five other rows
  checked agree within 1 %. Probably a misprint.
- **Book Table 4.10, chamber temperatures** are 230 to 280 K below CEA on every row checked, about what reading degrees
  Celsius as kelvin would do. MERLIN only displays them.
- **LOX/ethanol**: the table's row is for 75 % ethanol, and CEA agrees with it as such (278 s against 279). The library's
  row does not say so.
- **RS-68**: the book's area ratio of 12.5 (Table 4.14, p.245) does not fit its own sea-level Isp: it gives 379 s against
  the published 365 s. The 21.5 of ULA's guide, which is for the RS-68A, gives 357 s.
