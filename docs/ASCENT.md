# The ascent simulation

Methods M108 (the flight) and M109 (its losses in the sizing). [`ASCENT_VALIDATION.md`](ASCENT_VALIDATION.md) is the generated
comparison with real vehicles; `USER_MANUAL.md` section 7.5 is how to use it.

## 1. What it replaced, and why

Until v1.3 an ascent was one continuous burn from lift-off to the target altitude: Edberg & Costa's gravity turn, one pitch kick found
by shooting for the altitude, and a flight path angle commanded linearly to zero above the air. The Earth did not turn, the
engine never stopped, and nothing coasted. Flown on the 24 validation vehicles it put 2 in their orbit. Most of what it called a
vehicle's shortfall was the way the vehicle was flown: the shipped default at its optimised split fell 318 m/s short of 400 km
climbing straight there, and has 193 m/s to spare inserted at 185 km and raised.

## 2. The flight

| Phase | What happens | Source |
|---|---|---|
| Vertical rise | 10 s (an input), and until 30 m/s | Edberg & Costa p.369; the 30 m/s is ASSUMED |
| Pitch kick | a step in flight path angle, searched (below) | Edberg & Costa Sec. 6.4.7 |
| Gravity turn | thrust along the velocity, so no angle of attack in the air | Edberg & Costa Sec. 6.4.7, Eq. 6:58 |
| Hand-over | at 60 km, or when the dynamic pressure falls to 1 kPa | ASSUMED |
| Linear tangent steering | tan θ changes linearly with time, through every remaining burn | Edberg & Costa Eq. 6:59, p.371 |
| Cutoff | when the orbital energy equals the target orbit's, for a last stage that can stop | - |
| Coast, second burn | above 200 km, and for high apogees | Edberg & Costa pp.372-373, Fig. 6.20 |

The equations are Edberg & Costa's Table 6.1 in a frame turning with the part of the Earth's rotation that lies in the orbit plane,
ω = ω_E cos i, which adds a centrifugal and a Coriolis term (SUPPLEMENTARY). The launch site's speed across the plane is removed
by a constant yaw whose sine is that speed over the vacuum ideal speed.

**The Earth's bulge (J2, M127, SUPPLEMENTARY).** With the default Earth model, `wgs84_j2`, the flight also feels the pull of the
Earth's equatorial bulge: an extra radial pull, 1.5 J2 μ R²/r⁴ (3 sin²φ − 1) outward, and one along the track,
−3 J2 μ R²/r⁴ sin φ sin i cos u, where φ is the latitude under the vehicle and u its angle from the ascending node. Two things
follow, and both were measured against GMAT (docs/GMAT.md):

* **The orbit is judged with the local pull.** The two-body orbit through the cutoff state, with the true μ, is not the orbit
  the vehicle then flies. Cut off on it, a Falcon 9 aimed at 200 km circular flew between 190 and 200 km. MERLIN judges it
  with μ_local = g r², the radial pull where the vehicle is.
* **The final flight is aimed by flying it.** MERLIN flies on for a revolution, measures the orbit as flown, moves the aim by
  what it missed by and flies again (up to five flights, to 100 m; for two burns, the top of the coast and the final orbit
  are aimed too). Falcon 9 then flies between 199.0 and 200.9 km and Electron between 495.7 and 504.3 km; GMAT, with the
  Earth's gravity to degree 10, gets the same within 0.4 km. The Trajectory tab gives the orbit as flown and how many
  flights it took. Only the flight that is shown and exported is aimed. The pitch-kick search, the
  flights that give the simulated losses to the sizing loop, the ascent optimiser and the recovery's flights are not:
  whether a corrected aim can be flown is a yes or a no, and with the aim in them Vega's simulated losses stopped settling
  (sized with 1,917 m/s, it lost 1,899, and back), while the aim moves the cutoff by a few m/s.
* **What it cannot aim.** Vega: every lower aim for its first burn ends *over*, the solid stages under AVUM already giving
  more energy than that orbit needs, so the first flight is kept: last burn at 713 km instead of 700, orbit 697 to 713 km.
  And MERLIN aims at the orbit's middle height, not at the tightest orbit: Electron's spans 8.6 km where 4.9 would be
  possible from the same point.

On a round Earth (`wgs84`, `book`) nothing of this applies and the equations are those above. The delta-v budget is
Keplerian under all three: J2 reaches the sizing through the simulated losses (loss model `simulated`) and nowhere else.

Where the stages below a liquid last stage carry past the first orbit on their own (SLS), that orbit is flown as it is and the
second burn needs less.

**Solving it.** Eq. 6:59 with both ends free has two constants, which are exactly enough for two terminal conditions: the
altitude and a level arrival. A damped Newton iteration finds them, starting in vacuum when it has nothing better to start
from. The pitch kick is what is left, and it is chosen for the most speed in hand at the end: kicks are spread over the flight
path angle they reach the hand-over with, because a slow lift-off makes the turn depend on the kick exponentially. A
failed turn counts by the way it failed: one that tips over backwards stands for 90 deg and one that noses into the ground
for 0 deg, so the grid is refined between the two. Until 2026-12-17 it was refined only next to a kick that worked, and on
Delta IV Heavy's slow lift-off (T/W 1.2, core throttled at 26 s) every kick that works lies between 0.030 and 0.032 deg,
between two grid points that both failed, so the search reported no ascent. A flight takes about a second; a vehicle
that fails takes 5 to 30.

**When nothing closes** there is no orbit to report, so the closest attempt is flown and shown: over pitch kicks and steering
constants (a grid, then a pattern search), the one on the highest perigee when its last stage stops or when it falls back
through 100 km (ASSUMED). It is a diagnosis and not proof that no better one exists. Until then the first kick tried was shown,
which for Ariane 64 and Atlas V went almost straight up to 1,500 km.

**Ways to orbit.** `auto` goes straight in up to 200 km. Higher, it inserts at 185 km (an input) on an ellipse whose top is the
target, coasts there and burns level. A high apogee is left from a circular parking orbit, along the velocity, at the next
equator crossing. A solid last stage coasts to the top of the climb and fires once, level; the solver picks the pitch of the
stages below and the moment of ignition.

## 3. What was tried and measured

* **Linear tangent in inertial space instead of above the local horizon.** 2 m/s at most, on seven vehicles including the
  lowest-thrust upper stages. Not kept.
* **A pitch slope during the burns before a solid's last stage.** 1 m/s at most on Scout, Minotaur, Pegasus and M-V. Not kept.
* **A strap-on's effective Isp.** The boosters module carries a sea-level/vacuum average, which is right for a mass ratio. The
  old ascent flew on it and then took the core's back pressure off as well. The flight now uses vacuum thrust and every nozzle's
  back pressure; H-IIA as sized went from 511 m/s short to 207 to spare.
* **The kick at a fixed 10 s.** At a lift-off thrust-to-weight near 1.1 the vehicle has about 10 m/s then, and the smallest kick in
  double precision still nosed over: the angle grows as (v/v_kick)^(g/a). Hence the 30 m/s.

## 4. How it compares with reality

With the sizing taken out (published masses, thrust, payload and orbit), a perfect model and perfect data would leave no speed in
hand. Six of the fifteen flights that reach orbit are within 150 m/s of zero, which is about 1.5 % of the speed to orbit (measured
2026-12-17, `ASCENT_VALIDATION.md` §1). The larger misses have a likely reason that can be named:

* **M-V +956**: the published masses are the motors; 5.6 t of the lift-off mass is in none of them.
* **Vega +523**: the published AVUM empty mass is 131 kg, and its successor's is 695.
* **Soyuz +531, H-IIA +429, Atlas V +376, Minotaur I +248, Saturn V +197**: incomplete hardware in the published masses (Saturn
  V's instrument unit, escape tower and interstages; H-IIA's assumed second-stage empty mass), cores that really throttle, and
  this tool's own fairing and adapter masses. H-IIA carried 11 t until 2026-12-16; JAXA's own figure is 10 t.
* **Scout −545, Electron −237**: Scout's published masses and Isp give 8,879 m/s in total for a polar 555 km orbit; Electron's
  masses are a community wiki's.
* **Delta IV Heavy** does not fly. It is flown with the RS-68A, the core throttle-down and the strap-on cutoff of ULA's Delta IV
  user's guide (2013), and those need about 212 t of propellant per core where the published load is 200,400 kg: about 250 m/s
  short. With 212 t it reaches orbit and cuts the core off at the guide's 327 s and 5.92 km/s, but lifts off at 780 t against
  the published 733 t. The published figures disagree with each other.

The Pegasus of Edberg & Costa's Fig. 6.41 is followed to about 10 s and 25 km through two burnouts without its wing, with 68.6 kPa of
dynamic pressure against 66.9. Saturn V's S-IC burns out at 162 s and 64 km, and the S-II flies at up to 17 deg of angle of attack
against Edberg & Costa's 10-14.

## 5. Feeding the losses back into the sizing

Error in lift-off mass against the published figure, sized with the design's own loss method and with the simulated losses, with
the design's own Δv split and with the split optimised for lift-off mass. Measured 2026-12-18; regenerate with
`python tools/measure_simulated_losses.py`.

| Vehicle | Design's loss method, own split | Simulated, own split | Design's method, optimised split | Simulated, optimised split | Optimised split: method / simulated [%] | Reaches orbit: own / optimised, design's method | Refused because |
|---|---|---|---|---|---|---|---|
| Ariane 5 ECA (2 x EAP + EPC + ESC-A) | +9.7 % | - | +2.9 % | - | 46 / 54; - | no / no | own split: ascent does not close; optimised: no split sizes and flies |
| Ariane 62 (2 x P120C + Vulcain 2.1 + Vinci) | -23.5 % | - | -23.6 % | - | 47 / 53; - | yes / yes | own split: core too small for its strap-ons; optimised: no split sizes and flies |
| Ariane 64 (4 x P120C + Vulcain 2.1 + Vinci) | -9.3 % | - | -10.3 % | -15.7 % | 60 / 40; 66 / 34 | no / yes | own split: core too small for its strap-ons |
| Atlas V 551 (5 x AJ-60A + CCB + Centaur III) | +7.1 % | -7.8 % | -19.0 % | -7.2 % | 36 / 64; 70 / 30 | yes / no |  |
| CASC/SAST Long March 12 (2 kerolox stages) | -15.9 % | - | -19.3 % | - | 47 / 53; - | no / yes | own split: ascent does not close; optimised: ascent does not close |
| Delta II 7920 (9 x GEM-40, 6 ground-lit + 3 air-lit) | +28.3 % | - | -0.4 % | - | 40 / 60; - | no / no | own split: ascent does not close; optimised: no split sizes and flies |
| Delta IV Heavy (3 x Common Booster Core + DCSS) | -2.4 % | - | -2.4 % | - | 73 / 27; - | no / no | own split: ascent does not close; optimised: no split sizes and flies |
| Rocket Lab Electron (LOX/RP-1, composite) | +21.8 % | +9.5 % | +18.0 % | +8.9 % | 34 / 66; 40 / 60 | yes / yes |  |
| Epsilon (3 solid stages) | -19.8 % | -24.5 % | -25.2 % | -24.6 % | 29 / 32 / 39; 36 / 38 / 26 | yes / no |  |
| SpaceX Falcon 9 Block 5 (expendable, LOX/RP-1) | +17.6 % | +5.4 % | +14.2 % | +5.1 % | 32 / 68; 47 / 53 | yes / yes |  |
| Firefly Alpha (LOX/RP-1, composite) | +8.9 % | - | +6.1 % | -19.4 % | 40 / 60; 41 / 59 | yes / yes | own split: tank not buildable |
| H-IIA 202 (2 x SRB-A + LE-7A core + LE-5B) | +1.6 % | -11.1 % | +1.6 % | -11.0 % | 67 / 33; 67 / 33 | yes / yes |  |
| JAXA/MHI H3-24L (4 x SRB-3 + 2 x LE-9 + LE-5B-3) | -3.8 % | - | -6.4 % | -17.6 % | 54 / 46; 52 / 48 | yes / yes | own split: tank not buildable |
| M-V (3 solid stages) | +3.9 % | +1.6 % | +0.6 % | +0.4 % | 25 / 30 / 45; 26 / 26 / 48 | yes / yes |  |
| Orbital/Northrop Minotaur I (4 solid stages) | -6.1 % | -11.6 % | -13.4 % | -14.9 % | 17 / 17 / 33 / 33; 19 / 16 / 37 / 29 | yes / yes |  |
| Pegasus XL (3 solid stages, air-launched) | -13.0 % | -22.3 % | -17.6 % | -26.5 % | 32 / 31 / 37; 35 / 28 / 37 | yes / yes |  |
| Saturn V (RP-1/LOX, LH2/LOX, LH2/LOX) to TLI | -2.4 % | +1.7 % | -13.2 % | +1.7 % | 16 / 44 / 39; 26 / 38 / 35 | short / short |  |
| Scout G-1 (4 solid stages) | -8.7 % | -21.7 % | -11.5 % | -21.2 % | 22 / 23 / 24 / 31; 23 / 21 / 26 / 31 | yes / yes |  |
| NASA SLS Block 1 (2 x five-segment SRB + 4 x RS-25 + ICPS) | -10.2 % | - | -20.8 % | -22.4 % | 43 / 57; 64 / 36 | yes / no | own split: losses run away |
| Soyuz-2.1b (4 tapered strap-ons + Blok A + Blok I) | -3.6 % | -13.1 % | -10.5 % | -13.9 % | 38 / 62; 51 / 49 | yes / no |  |
| Titan II GLV (N2O4/Aerozine-50) | +15.8 % | +15.1 % | +15.8 % | - | 40 / 60; - | yes / yes | optimised: tank not buildable |
| Vega (P80 + Zefiro 23 + Zefiro 9 + AVUM) | +37.5 % | -4.3 % | +0.5 % | - | 21 / 17 / 22 / 41; - | yes / no | optimised: ascent does not close |
| Vega C (3 solid stages + AVUM+) | +37.0 % | -0.1 % | +4.6 % | - | 29 / 16 / 17 / 39; - | yes / no | optimised: ascent does not close |
| LandSpace Zhuque-2 (LOX/CH4) | -18.6 % | -8.7 % | -19.8 % | -13.9 % | 44 / 56; 49 / 51 | no / no |  |

own split: 15 vehicles size both ways. Mean absolute error 14.3 % with the design's method, 10.6 % simulated; median 13.0 % and 9.5 %; mean signed +4.7 % and -6.1 %.

optimised split: 16 vehicles size both ways. Mean absolute error 13.0 % with the design's method, 14.0 % simulated; median 13.3 % and 14.4 %; mean signed -7.9 % and -12.0 %.

A dash is a vehicle the simulated method refuses. Most are refused because the vehicle as this tool sizes it cannot be flown, and
SLS because its engines are fixed: a heavier vehicle flies worse on them, and the sizing runs away. (Soyuz-2.1b was refused this way too until its split was derived from its published masses on 2026-12-16.)

**What it says.** At the design's own split, for the 15 vehicles that size both ways, the mean absolute error falls from 14.3 % to
10.6 % and the median from 13.0 % to 9.5 %. Vega and Vega C, where the regression charges a fast solid or a slow last stage far
too much, go from +37 % to within 5 %. Scout goes the other way, from −8.7 % to −21.7 %: since 2026-12-16 its split is derived
from its published masses, and the simulated losses are lighter than the regression's. With the split optimised for the lowest
mass it does not help: 13.0 % against 14.0 %, and everything comes out lighter, because an optimiser takes every optimism there
is in the mass model. So it is a good check on a design whose split is known, and it stays off by default: it refuses 9 of the
24 vehicles at their own split.

**Which of these vehicles fly.** The *Reaches orbit* column flies each vehicle sized with the design's loss method
(`trajectory.orbit_check`, added 2026-12-11). Optimised on the regression, 11 of the 24 do not reach orbit, among them
Delta II (-0.4 %), Vega (+0.5 %), Delta IV Heavy (-2.4 %), Ariane 5 ECA (+2.9 %) and Vega C (+4.6 %). Four of them are among
the six smallest errors in the optimised column, so the closeness was partly the regression's blind spot, not the mass model.
At their own split 17 of the 24 reach orbit. Vega, Vega C, Epsilon, SLS, Atlas V 551 and Soyuz-2.1b fly at their own split and
not at the optimum, which is the failure reported on
TRISTAGE-LOX-RP1-10t-LEO: the regression sees only the ascent time, the lift-off acceleration and the mean Isp, so moving
delta-v off a low-Isp lower stage looks free, and the stage above then lights low and steep at a low thrust-to-weight. The
GUI's optimiser now flies its optimum and refuses one that does not reach orbit when the design's own split does
(`optimization.apply_optimum`). Counting only the vehicles that reach orbit hardly moves the summary statistic: median
12.3 % over all 24 optimised vehicles, 13.4 % over the 13 that fly. The individual rows move, not the median.

On the shipped default the lift-off mass goes from 410.0 t to 349.4 t with its own split, and the optimised split from 35/65 to
45/55 (349.1 t). The regression's losses were a margin as well as an error, and this takes both away.

## 6. What it does not do

Of the Earth's gravity, only the central pull and the in-plane part of J2: the bulge also pulls across the orbit plane, which
turns the plane a little (Falcon 9: 1.6 km and 5.8 m/s across it at cutoff, 0.04 deg, in GMAT), and a real vehicle's guidance
steers that out; J3 and higher terms move the orbit by a few hundred metres. Heights are above a sphere of the Earth's equatorial radius,
not above the flattened Earth.
No wind, lift or attitude dynamics; no plane change; no apogee burn for a geostationary orbit (a GTO is where the flight ends);
no engines shut down in flight and no thrust profile beyond a minimum throttle held to an acceleration limit and a liquid core
stepped down beside its strap-ons (`boosters.core_throttle_*`); no propellant lost between two burns, and every liquid last stage
may restart once; no optimal control, only one kick and one tangent arc. A second arc, the last stage steered on its own, was
tried on Delta IV Heavy on 2026-12-17: no steering with one arc or two gave it more than the equivalent of 7.53 of the 7.79 km/s
it needs, so the arc was not built.
