# A first stage that comes back

Stage 1 can land on a ship downrange or fly back to the launch site. Set **After separation, the stage** in the
*Recovery and landing* fold of stage 1. Two examples are ready to open: *Falcon 9, first stage lands* and *RETALT1*.

## What it adds to the sizing

| | How | Source |
|---|---|---|
| Descent propellant | The ascent is flown, the stage is flown down from where it is dropped, and the vehicle is sized again until the propellant it carries is what the landing burns | simulated here; check below |
| or a share of the ascent propellant | 8.5 % | Goldyn et al. Eqs. 44-45, for a landing downrange |
| or a mass you give | | |
| Reserve | 14 % more than the landing burns | RETALT1 keeps 7 t on 50 t (De Zaiacomo et al.) |
| Landing legs | 9 % of the rest of the dry mass | Goldyn et al., Table D1 |
| Grid fins | four, from the stage diameter: a titanium lattice 0.4 diameters long with 130 mm cells and 10 mm walls | Goldyn et al., Table D1. The 0.10 m depth is assumed |

The propellant stays in the tanks through the whole ascent, so it makes the tanks, the structure and the vehicle heavier.
The *Recovery* tab shows the burns, the loads, the flight down and the payload recovery costs. The *Cost* tab spreads the
stage's production over the flights it makes.

## The flight down

A point mass, base first, over a rotating Earth in the US 1976 atmosphere (whatever the design's ascent uses: Edberg & Costa's
exponential one is too dense above 15 km and would make the entry burn look a quarter cheaper):

1. **Boostback** (back to the launch site only): 10 s after separation, against the horizontal motion, until it would come
   down at the pad.
2. **Entry burn**, with a third of the engines: the cheapest start altitude and length that keep the dynamic pressure under the
   limit (100 kPa by default, RETALT1's).
3. **Fall**, engines off: drag coefficient 1.6 above the speed of sound, read back from Goldyn et al. Fig. 9; 0.9 below it is
   assumed.
4. **Landing burn**: the latest start that stops at the ground, with the fewest engines that can do it on the propellant the
   stage carries, and the throttle your engine allows. Until 2026-12-22 a landing that burned more than was on board was
   taken too, so the search for the descent propellant could go back and forth between one engine and two: RETALT1 carrying
   0.30 t of propellant a tonne landed would land on one engine burning 0.35. On WGS-84's constants its sizing stopped settling.

Lift, steering, wind, control propellant, heating limits and engine restarts are not modelled. The heat flux is printed,
not limited. The Kerbal Space Program export carries the descent propellant as dead mass. Only stage 1 can come back, and it must be liquid and built up from its components.

## How good it is

`tools/validate_recovery.py` regenerates [the numbers](RECOVERY_VALIDATION_DATA.md). Nothing was fitted to them.

**The flight down on its own** agrees with Goldyn et al.'s trajectory tool within 4 % at 100 kPa for both Falcon 9 and
RETALT1. At other limits it can be far off: 14 % low for Falcon 9 and 17 % low for RETALT1 at 120 kPa, 23 % high for RETALT1
at 60 kPa. Their
RETALT1 landed mass is not printed, so the published 59.3 t dry and 7 t reserve were used.

**Falcon 9** carrying 18.5 t with its first stage landing on a ship: 543 t at lift-off against the real 549 t. When the split is
optimised with the landing, MERLIN drops the stage at about 2,100 m/s for a ship and 1,660 m/s for the launch site, without
being told to. Two errors cancel here, so do not read 1 % as the accuracy: MERLIN's first stage is 38 % lighter than
the real one when dry. A lighter stage also needs less propellant to land. At 549 t the ship landing costs 13 % of the payload,
against 19 % from the published 18.5 and 22.8 t.

**RETALT1**: 730 t against 926 t, and 15 t of descent propellant against the 57 t it carries. Its stages come out 23 and 31 %
lighter dry than the study's. Its 57 t is also more than it needs: Goldyn et al. find 30 t burned at 100 kPa. Its landing burn,
5.2 t on two engines, is half the published 9 to 11 t: MERLIN lands it on the fewest engines that can, with the propellant on
board, and with MERLIN's lighter stage that is two. Until 2026-12-22 it landed on one engine (11.8 t, 768 t at lift-off), which
was also an answer on Edberg & Costa's Earth, though only
just; on WGS-84's constants no one-engine landing has the propellant it needs. It now finds the two-engine landing on either Earth. Its engine
performance is not in the papers read; the example uses Vulcain 2's, moved to other area ratios with NASA CEA.

So recovery in MERLIN is as good as its dry masses. If you know the dry mass of your stage, put the difference in
*Other recovery hardware* and the landing follows it.

## What to watch

* **Split.** An expendable vehicle's best split drops stage 1 too fast to land. Switch *Optimise the delta-v split* on with
  losses from the simulated flight. It takes about a minute, because every candidate is flown.
* **Landing thrust-to-weight.** With few large engines, one engine lifts the empty stage several times over. The tab says so when the
  stage cannot hover.
* **Cost.** Ten flights per stage is an assumption. Refurbishment defaults to the Space Shuttle's 2.3 % of the vehicle and
  11 % of the engines per flight (Koelle pp. 171-172), the only flown examples in that source; a stage designed for reuse should need less.

## Strap-on boosters that land

Liquid strap-ons can land too, each as a first stage does: set **After separation, each booster** in the *Recovery and
landing* fold of the Boosters tab. A solid booster cannot (it cannot be throttled or relit), and is refused with the ways
out. The example is *Falcon Heavy, side boosters land (Jupiter 3)*.

* **What they keep comes out of their load.** The booster's propellant load is its tanks, so the descent propellant is
  part of it: the booster burns less on the way up, for a shorter time at the same thrust, and is dropped slower, with the
  propellant it kept. Falcon Heavy's side boosters fly this way. The legs, the grid fins and the reserve are the stage's.
* **One booster is flown down per group.** Every booster of a group is the same, so all carry what the hardest landing
  among them needs. A booster has no throttle input: its engines land at full thrust.
* **No payload comparison.** The Recovery tab gives what each booster keeps and its flight down. To see what landing
  costs, size again with the boosters thrown away.

Falcon Heavy is built hardware, so the example freezes its core and upper stage at Falcon 9's published masses and thrust,
and the result is what they deliver. Sized instead, its core came out so small beside the fixed boosters that they were
dropped far too fast to fly back. The core also throttles while the boosters burn. SpaceX does not say how
far; the example works it out from SpaceX's timeline for the Roman launch, where the boosters cut off at 2:24 and the core at
3:51, which a Falcon 9 core lasts only at 0.378 of full flow from 10 s after lift-off (an input, worked out in the
example's generator). Without that throttle the boosters are dropped too fast, and none flies back.

<!-- generated: docs/RECOVERY_VALIDATION_DATA.md#Strap-on (tools/doc_tables.py; edit the data, not this table) -->
| | SpaceX (Roman) | MERLIN (Jupiter 3) |
|---|---|---|
| side boosters cut off | 144 s | 129 s |
| boostback burn | 65 s (2:43 to 3:48) | 45 s |
| entry burn | 10 s (6:19 to 6:29) | 0 s |
| boosters land | 460 s (7:40) | 339 s |
| dropped at | - | 1,756 m/s, 43 km |
| descent propellant per booster, with the reserve | - | 49.6 t (14.3 % of what it burns going up) |
| lift-off mass | - | 1,393.9 t |
| delta-v spare over a standard GTO | about 800 m/s (the flight's GTO-1000) | 710 m/s |
<!-- end generated -->

The expendable example, *Falcon Heavy (expendable)*, is the same hardware with every core thrown away, asked for SpaceX's
published 63.8 t to LEO. Frozen, it no longer grows to fit the payload, so it says what Falcon 9's stages lift:

<!-- generated: docs/RECOVERY_VALIDATION_DATA.md#Falcon_Heavy_thrown_away (tools/doc_tables.py; edit the data, not this table) -->
| | SpaceX | MERLIN | Difference |
|---|---|---|---|
| payload to LEO | 63.8 t | 47.0 t | -26 % |
| delta-v with 63.8 t on top, against what the orbit needs | - | 8,222 of 9,000 m/s (-778 m/s) | |
| lift-off mass | - | 1,447.0 t | |
<!-- end generated -->

That is the finding, and no input is moved to close it. What might make up the difference is not measured: the real core
is a strengthened stage, heavier than Falcon 9's figures, which would widen the gap; Edberg & Costa's loss relation, fitted
to serial vehicles, may charge a three-core vehicle too much; and the published figure is a capability no flight has used.

The first table sets the booster flight beside Roman's. MERLIN's boosters cut off earlier than SpaceX's: their mass flow comes
from the published vacuum thrust and Isp, which burn the load faster than the published burn time does. The descent model
flies the shortest landing it can (M121), with no entry burn when the fall stays under the dynamic pressure limit. The orbit asked of the example is a standard transfer orbit, less than the flight's
GTO-1000; the delta-v left over is what that difference would take.

## Sources

* P. Goldyn et al., *Preliminary Design of Expendable and Reusable Mixed-Staged Launch Vehicles*, Journal of Spacecraft and Rockets,
  2025, doi 10.2514/1.A36174.
* G. De Zaiacomo et al., *Mission Engineering for the Recovery and Vertical Landing of an Orbital Launch Vehicle*, FAR 2022.
* A. Marwege et al., *Key Technologies for Retro Propulsive Vertical Descent and Landing - RETALT - an Overview*, FAR 2022.
* SpaceX, *Roman Space Telescope Mission* (spacex.com/launches/roman), the launch timeline, read 2026-12-26.
* Everyday Astronaut, *EchoStar 24 | Falcon Heavy* (everydayastronaut.com/echostar-24-falcon-heavy-2), read 2026-12-26: Jupiter 3's
  9,200 kg, its GTO-1000, the side boosters' landing at LZ-1 and LZ-2 and the expended centre core.
* D. E. Koelle, *Handbook of Cost Engineering*, TRANSCOST 7.2, 2007.
