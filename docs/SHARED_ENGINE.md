# Stage 1 on stage 2's engines: how the Isp is carried, and how close it comes

*Use a multiple of the 2nd stage's engines* (`stages[0].engine.use_upper_stage_engine`, method M114, SUPPLEMENTARY)
gives stage 1 stage 2's engine core: its propellants (with their tank insulation), its mixture ratio, its chamber
pressure and its mass flow per engine. The nozzle is stage 1's own, because the upper stage's is expanded for vacuum and
would not work at sea level. This page says how stage 1's Isp follows from stage 2's, and measures the method against
the one real pair in the engine database that shares a core.

## The method

The same chamber behind a different nozzle keeps its characteristic velocity c* and changes only its thrust
coefficient Cf, so

    Isp_vac,1 = Isp_vac,2 x Cf_vac(eps1) / Cf_vac(eps2)

where Cf_vac is the vacuum thrust coefficient of an ideal nozzle of expansion ratio eps: the momentum term of the
exhaust velocity (Edberg & Costa Eq. 4:9, p.218) plus the exit-pressure term (Eq. 4:11, p.219), per unit chamber pressure and
throat area. The exit pressure comes from the isentropic area-Mach relation, which Edberg & Costa do not give
(SUPPLEMENTARY). The ratio of specific heats is an assumption, `mer.engine_share_gamma` = 1.2.

At sea level the thrust equation (Eq. 4:8, p.216) takes the back pressure off the exit:

    Isp_SL,1 = Isp_vac,1 - P0 eps1 c* / (Pc g0),   c* = Isp_vac,2 g0 / Cf_vac(eps2)

The exit area per unit mass flow, eps c* / Pc, comes from the engine itself, so the result does not move with the
vehicle's size. Taking the exit area from stage 2's typed exit diameter instead gave 269 s on the default design
before the optimiser re-split it and 285 s after (measured 2026-12-14), and was replaced.

Code: `engine_match.cf_vac` and `engine_match.size`.

## Checked against Merlin 1D and Merlin 1D Vacuum

Falcon 9 flies nine Merlin 1D engines below one Merlin 1D Vacuum: one core, two nozzles. Starting from the vacuum
engine's published figures, the method predicts the sea-level engine. The figures are the engine database's
(`config/engine_database.yaml`, each with its source): Merlin 1D Vacuum 348 s at expansion ratio 165; Merlin 1D
expansion ratio 16, chamber pressure 9.7 MPa, published Isp 311 s in vacuum and 282 s at sea level.

| Assumed gamma | Predicted Merlin 1D, vacuum | Predicted Merlin 1D, sea level | c* inferred |
|---|---|---|---|
| 1.15 | 309.6 s (-0.4 %) | 281.4 s (-0.2 %) | 1,652 m/s |
| **1.20** (used) | **315.3 s (+1.4 %)** | **286.0 s (+1.4 %)** | 1,721 m/s |
| 1.25 | 320.3 s (+3.0 %) | 289.9 s (+2.8 %) | 1,783 m/s |
| Published | 311 s | 282 s | |

At the gamma the tool uses, the prediction is 1.4 % high in vacuum and at sea level. The ideal-nozzle relations leave
out divergence and boundary-layer losses, and gamma is an assumption, so a percent or two is the expected size of the
error.

gamma is **not** set to 1.15 to make Merlin match: that would fit an input to one engine, which this project does not
do. 1.2 is a typical value for hydrocarbon, hydrolox and storable combustion products; the 1.4 % is the measured error.
`tests/test_engine_match.py` keeps this check, reading the figures from the engine database, and fails if the
prediction moves more than 2 % from the published Isp.

## How stage 2's expansion ratio reaches stage 1

Stage 2's Isp is an input, and its expansion ratio says how much of that Isp is credited to its nozzle rather than its
chamber. With the same typed Isp, a larger eps2 credits more to the big nozzle, leaves a weaker chamber (lower c*), and
so gives stage 1's short nozzle less. On the default design (stage 2 at 340 s, stage 1 at eps 20, 70.9 bar):

| eps2 | c* inferred | Stage 1 Isp, vacuum | Stage 1 Isp, sea level | Stage 1 nozzle exit diameter |
|---|---|---|---|---|
| 60 | 1,740 m/s | 323.0 s | 272.3 s | 1.21 m |
| **100** (as shipped) | 1,708 m/s | 317.1 s | 267.3 s | 0.94 m |
| 150 | 1,686 m/s | 313.0 s | 263.9 s | 0.77 m |
| 200 | 1,672 m/s | 310.4 s | 261.7 s | 0.66 m |

A larger nozzle on the same chamber does give a higher Isp, so raising eps2 alone tells the tool that the chamber is
weaker; raise stage 2's Isp with it and stage 1's stays where it was.

Stage 1's nozzle takes stage 2's throat, inferred from stage 2's typed exit diameter (throat area = exit area / eps2),
so its exit diameter is D2 sqrt(eps1 / eps2). That sets how many engines fit the stage and how long they are, not their
performance. The typed diameter does not follow stage 2's thrust, while the sea-level Isp is worked out from the engine
itself; the two agree only when the typed diameter matches the engine's real size.

## What is not modelled

Nozzle efficiency (divergence, boundary layer), flow separation in an over-expanded sea-level nozzle, and a mixture
ratio that differs between the two stages' engines (all three are taken as stage 2's). While the box is ticked, stage
1's own Isp cannot be typed: published figures for the actual sea-level engine are replaced by the derivation, which on
Merlin is 1.4 % off.
