# Worked numbers of the user manual

Measured 2027-01-02 by `tools/measure_manual_examples.py` on `config/default_design.yaml`, each sized as the Size button sizes it. `docs/USER_MANUAL.md` shows these through `tools/doc_tables.py`; re-run the tool after a change that moves the sizing. Search times are this machine's.

## Thrust-to-weight optimisation on the default design

| | Split only | Split and T/W | Lift-off / stage 2 T/W | Search time |
|---|---:|---:|---|---:|
| Edberg & Costa losses, Edberg & Costa engines | 396,672 kg | 377,394 kg | 1.98 / 0.83 | 21 s |
| Edberg & Costa losses, calibrated engines | - | 391,470 kg | 1.94 / 0.77 | 18 s |
| Simulated losses, Edberg & Costa engines | 348,865 kg | 332,022 kg | 1.40 / 0.95 | 76 s |
| Simulated losses, engines throttling to 60 % | - | 331,763 kg | 1.42 / 0.96 | 73 s |

## Picking a real engine on the default design

| | Lift-off mass | Errors |
|---|---:|---|
| As shipped (its own engines) | 396,672 kg | none |
| Stage 1 on Merlin 1D | 367,914 kg | none |
| Stage 1 on RD-180 | 460,914 kg | ENGDBTW |
| Stage 1 on RD-180, then "Use one RD-180, near its published thrust" | 335,388 kg | none |

## Staging optimum on the default design

| | Lift-off mass |
|---|---:|
| Numerical optimum (the split the Size button uses) | 396.7 t |
| Edberg & Costa's closed form, sized here | 398.0 t |
| Gap | 0.3 % |

## Ariane 64 pinned with 1 to 5 P120C

| | Boosters | Payload | Lift-off mass | Lift-off T/W | Payload against the design |
|---|---:|---:|---:|---:|---:|
| As designed | 4 | 15,500 kg | 770,157 kg | - | - |
| 1 P120C | 1 | 7,930 kg | 303,070 kg | 1.20 | -7,570 kg |
| 2 P120C | 2 | 11,069 kg | 459,428 kg | 1.37 | -4,431 kg |
| 3 P120C | 3 | 13,506 kg | 615,032 kg | 1.45 | -1,994 kg |
| 4 P120C (as designed) | 4 | 15,508 kg | 770,166 kg | 1.50 | +8 kg |
| 5 P120C | 5 | 17,205 kg | 924,974 kg | 1.53 | +1,705 kg |
