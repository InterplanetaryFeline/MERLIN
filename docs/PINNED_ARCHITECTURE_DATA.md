# Pinned architectures: the measurements

Written by `tools/measure_pinned_architecture.py` on 2026-12-25; do not edit by hand. `docs/ACCURACY.md` section 6b.5 discusses them. Each design is sized at its own split, then pinned.

## Every count

| pinned core | asked for | published | pinned answer | error |
|---|---|---|---|---|
| Delta II 7920 (9 x GEM-40) | 3 x GEM-40 | 2,800 kg | 3,415 kg | **+22.0 %** |
| Delta II 7920 (9 x GEM-40) | 4 x GEM-40 | 3,200 kg | 3,780 kg | **+18.1 %** |
| Ariane 64 (4 x P120C) | 2 x P120C | 7,200 kg | 11,069 kg | **+53.7 %** |
| Ariane 62 (2 x P120C) | 4 x P120C | 15,500 kg | 9,661 kg | **-37.7 %** |

Sources of the published payloads: Ariane 6 User's Manual, as validation/ariane62.yaml carries it; Ariane 6 User's Manual, as validation/ariane64.yaml carries it; Space Launch Report Delta II data sheet (NASA-hosted copy), 185 km x 28.5 deg.

## Figures

| name | value |
|---|---|
| delta2_7920.3.pinned | 3,415 kg |
| delta2_7920.3.error | +22.0 % |
| delta2_7920.own | 5,030 kg |
| delta2_7920.3.ratio.pinned | 1.47 |
| delta2_7920.3.ratio.published | 1.80 |
| delta2_7920.4.pinned | 3,780 kg |
| delta2_7920.4.error | +18.1 % |
| delta2_7920.4.ratio.pinned | 1.33 |
| delta2_7920.4.ratio.published | 1.57 |
| ariane64.2.pinned | 11,069 kg |
| ariane64.2.error | +53.7 % |
| ariane64.own | 15,500 kg |
| ariane64.2.ratio.pinned | 1.40 |
| ariane64.2.ratio.published | 2.15 |
| ariane62.4.pinned | 9,661 kg |
| ariane62.4.error | -37.7 % |
| ariane62.own | 7,200 kg |
| ariane62.4.ratio.pinned | 1.34 |
| ariane62.4.ratio.published | 2.15 |
