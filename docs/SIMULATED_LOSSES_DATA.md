# Simulated losses: the measurements

Written by `tools/measure_simulated_losses.py` on 2026-12-31; do not edit by hand. `docs/ASCENT.md` section 5 discusses them, through `tools/doc_tables.py`.

## Every vehicle

| Vehicle | Design's loss method, own split | Simulated, own split | Design's method, optimised split | Simulated, optimised split | Optimised split: method / simulated [%] | Reaches orbit: own / optimised, design's method | Refused because |
|---|---|---|---|---|---|---|---|
| Ariane 5 ECA (2 x EAP + EPC + ESC-A) | +6.8 % | - | +0.5 % | - | 46 / 54; - | no / no | own split: ascent does not close; optimised: no split sizes and flies |
| Ariane 62 (2 x P120C + Vulcain 2.1 + Vinci) | -24.6 % | - | -24.7 % | - | 48 / 52; - | yes / yes | own split: core too small for its strap-ons; optimised: no split sizes and flies |
| Ariane 64 (4 x P120C + Vulcain 2.1 + Vinci) | -10.4 % | - | -11.3 % | -16.1 % | 59 / 41; 65 / 35 | no / yes | own split: core too small for its strap-ons |
| Atlas V 551 (5 x AJ-60A + CCB + Centaur III) | +7.1 % | -8.8 % | -20.0 % | -8.5 % | 37 / 63; 70 / 30 | yes / no |  |
| CASC/SAST Long March 12 (2 kerolox stages) | -16.3 % | - | -20.0 % | - | 49 / 51; - | no / yes | own split: ascent does not close; optimised: ascent does not close |
| Delta II 7920 (9 x GEM-40, 6 ground-lit + 3 air-lit) | +21.4 % | - | -4.1 % | - | 39 / 61; - | no / no | own split: ascent does not close; optimised: no split sizes and flies |
| Delta IV Heavy (3 x Common Booster Core + DCSS) | -0.2 % | - | -4.9 % | - | 60 / 40; - | no / no | own split: ascent does not close; optimised: no split sizes and flies |
| Rocket Lab Electron (LOX/RP-1, composite) | +21.5 % | +9.2 % | +16.8 % | +8.3 % | 33 / 67; 39 / 61 | yes / yes |  |
| Epsilon (3 solid stages, M-35) | -27.7 % | - | -27.8 % | -24.7 % | 28 / 32 / 40; 31 / 40 / 28 | short / short | own split: infeasible design at iteration 1: stage 2: solid motor: the  |
| SpaceX Falcon 9 Block 5 (expendable, LOX/RP-1) | +17.7 % | +7.1 % | +14.2 % | +6.9 % | 32 / 68; 47 / 53 | yes / short |  |
| Firefly Alpha (LOX/RP-1, composite) | +8.1 % | -15.1 % | +5.0 % | -15.4 % | 39 / 61; 45 / 55 | yes / yes |  |
| H-IIA 202 (2 x SRB-A + LE-7A core + LE-5B) | +3.0 % | -10.0 % | -4.8 % | - | 44 / 56; - | yes / no | optimised: tank not buildable |
| JAXA/MHI H3-24L (4 x SRB-3 + 2 x LE-9 + LE-5B-3) | -6.7 % | - | -9.2 % | -18.7 % | 53 / 47; 51 / 49 | yes / yes | own split: tank not buildable |
| M-V (3 solid stages) | +0.9 % | -1.2 % | -2.3 % | -2.3 % | 25 / 30 / 45; 26 / 26 / 48 | yes / yes |  |
| Orbital/Northrop Minotaur I (4 solid stages) | -10.7 % | -14.6 % | -18.4 % | -18.3 % | 17 / 16 / 34 / 34; 18 / 15 / 37 / 30 | yes / short |  |
| Pegasus XL (3 solid stages, air-launched) | -8.0 % | -16.5 % | -16.1 % | -23.0 % | 26 / 34 / 40; 31 / 32 / 37 | yes / yes |  |
| Saturn V (RP-1/LOX, LH2/LOX, LH2/LOX) to TLI | +0.5 % | +4.5 % | -13.3 % | +4.4 % | 15 / 44 / 40; 23 / 39 / 38 | short / short |  |
| Scout G-1 (4 solid stages) | -7.9 % | -20.8 % | -10.8 % | -20.5 % | 22 / 23 / 24 / 31; 23 / 21 / 26 / 30 | yes / yes |  |
| NASA SLS Block 1 (2 x five-segment SRB + 4 x RS-25 + ICPS) | -7.5 % | - | -20.7 % | -21.9 % | 41 / 59; 64 / 36 | yes / no | own split: losses run away |
| Soyuz-2.1b (4 tapered strap-ons + Blok A + Blok I) | -4.5 % | -13.6 % | -11.4 % | -13.1 % | 39 / 61; 44 / 56 | yes / no |  |
| Titan II GLV (N2O4/Aerozine-50) | +15.3 % | +14.7 % | +15.3 % | +13.9 % | 40 / 60; 44 / 56 | yes / yes |  |
| Vega (P80 + Zefiro 23 + Zefiro 9 + AVUM) | +37.7 % | -3.7 % | +7.0 % | - | 21 / 19 / 27 / 33; - | yes / no | optimised: ascent does not close |
| Vega C (3 solid stages + AVUM+) | -10.8 % | -22.8 % | -21.2 % | - | 24 / 20 / 27 / 29; - | yes / no | optimised: ascent does not close |
| LandSpace Zhuque-2 (LOX/CH4) | -18.9 % | -9.3 % | -20.1 % | -14.5 % | 44 / 56; 49 / 51 | no / no |  |

## Figures

| name | value |
|---|---|
| own.both | 15 |
| own.mean.method | 11.5 % |
| own.mean.simulated | 11.5 % |
| own.median.method | 8.1 % |
| own.median.simulated | 10.0 % |
| own.signed.method | +3.4 % |
| own.signed.simulated | -6.7 % |
| own.refused.simulated | 9 |
| opt.both | 16 |
| opt.mean.method | 14.5 % |
| opt.mean.simulated | 14.4 % |
| opt.median.method | 14.8 % |
| opt.median.simulated | 14.9 % |
| opt.signed.method | -8.1 % |
| opt.signed.simulated | -10.2 % |
| opt.refused.simulated | 8 |
| own.sized | 24 |
| own.fly | 16 |
| own.nofly | 8 |
| own.median.all | 9.3 % |
| own.median.fly | 8.1 % |
| opt.sized | 24 |
| opt.fly | 10 |
| opt.nofly | 14 |
| opt.median.all | 13.8 % |
| opt.median.fly | 13.3 % |
| default.own | 409.4 t |
| default.simulated | 349.1 t |
| default.simulated_opt | 348.9 t |
| default.split | 44 / 56 |
| default.opt_split | 47 / 53 |
