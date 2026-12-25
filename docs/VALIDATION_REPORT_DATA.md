# Validation data tables

Generated from `outputs/validation/validation_results.json`. **No parameter was tuned to match a vehicle.** Unsourced engine values are tagged `assumed` in `validation/*.yaml`.

## 1. Real vehicles (payload and orbit as published)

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

## 2. Delta-v of the *published* stage masses vs the requirement the tool computes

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

## 3. Structural factors: predicted vs published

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

## 4. Propellant types on one mission (10 t to 400 km LEO, 28.5 deg, GLOM-minimising dv split)

| Combination | GLOM [t] | Dry [t] | Payload fraction | Length [m] | dv [m/s] |
|---|---|---|---|---|---|
| LOX/RP-1 + LOX/RP-1 | 352.8 | 15.2 | 2.83 % | 51.7 | 9,426 |
| LOX/LCH4 + LOX/LCH4 | 299.5 | 14.5 | 3.34 % | 53.3 | 9,450 |
| LOX/LH2 + LOX/LH2 | 180.4 | 13.9 | 5.54 % | 53.8 | 9,542 |
| LOX/RP-1 + LOX/LH2 | 210.8 | 13.5 | 4.74 % | 52.0 | 9,517 |
| N2O4/A-50 + N2O4/A-50 | 478.1 | 18.2 | 2.09 % | 55.7 | 9,385 |