# Export to GMAT

**Summary → Export to GMAT** writes the end of the simulated ascent as a script for NASA's
[General Mission Analysis Tool](https://sourceforge.net/projects/gmat/) (`src/launch_vehicle/gmat_export.py`, method M126). MERLIN flies the
vehicle to orbit; GMAT takes over from there. It flies no ascent.

## Using it

1. Size the vehicle, then press *Export to GMAT* at the bottom of the Summary.
2. Give the lift-off date and time (UTC). MERLIN has none of its own, and GMAT needs it for the Sun, the Moon and where the
   Earth has turned to. The launch site's longitude comes from the design when it has one.
3. Press *Download GMAT script*, open the file in GMAT and press *Run*. GMAT shows the orbit in 3D and on a map, and writes
   `MERLIN_Payload.txt` and `MERLIN_LastStage.txt` in its `output` folder.

A design whose simulated ascent does not reach orbit is refused, with the reason.

## What is in the file

| | From |
|---|---|
| Orbit: size, shape, tilt, where it lies, where the vehicle is on it | the last state of the simulated ascent |
| `Payload` (yellow) | the payload's mass; drag area from its envelope |
| `LastStage` (red) | everything else in orbit: the empty stage, adapter, residuals; drag area from its diameter and length |
| `StageTank`, `StageEngine` | the propellant the ascent left over and what is kept for the de-orbit burn; the stage's vacuum thrust and Isp |
| `Brake` | the de-orbit burn, when *Bring the last stage down* is ticked |
| `Forces` | Earth's gravity to degree and order 10, Moon, Sun, air (MSISE90) and sunlight |

Assumed: a drag coefficient of 2.2, and the average shadow of a tumbling cylinder, a quarter of its surface.

Two choices behind the numbers:

* **The orbit's shape is handed over, not its speed.** With Edberg & Costa's Earth (`earth_model: book`) MERLIN's gravity differs
  from GMAT's by 0.08 %, and the same speed would give another orbit. With WGS-84, the default since 1.9.1, the two are the same.
* **The brake is as strong as planned, not as long.** MERLIN sizes the de-orbit propellant for an empty stage. What the ascent leaves
  over makes the stage heavier, so the burn runs longer, on the leftover. With the sized 110 kg alone, the Falcon 9 below
  would have come down to 91 km and not 50.

## Checked in GMAT

Run in GMAT R2026a on 2026-12-20, from the check vehicles at their own delta-v split, lift-off 2027-03-01 12:00 UTC:

| Vehicle | Orbit in MERLIN [km] | Orbit GMAT starts from [km] | Perigee after the brake in GMAT, 50 km planned |
|---|---|---|---|
| Falcon 9 | 199.753 × 200.247 | 199.753 × 200.247 | 49 km |
| Electron | 499.992 × 500.009 | 499.992 × 500.009 | 55 km |
| Minotaur I | 185.010 × 634.724 | 185.010 × 634.724 | no burn (solid stage) |
| Vega | 699.559 × 700.441 | 699.559 × 700.441 | 51 km |

Run with MERLIN 1.9.0, on Edberg & Costa's Earth. Heights are above a 6,378 km sphere. The few kilometres after the brake are the Earth's uneven gravity, which MERLIN's brake sizing does not have. This
checks the hand-over and the burn. It does not check the ascent, nor MERLIN's masses.

GMAT's console program cannot draw the map and skips every output listed after it, so the map is last in the file.

## MERLIN's ascent, flown again in GMAT

`tools/validate_gmat_ascent.py` checks the simulated ascent itself. GMAT is given MERLIN's thrust and drag from the pitch kick on,
as a history of accelerations, and works out the gravity and the motion on its own. It is run twice. On **MERLIN's Earth** it
checks MERLIN's equations of motion and their integration: with the default Earth (`wgs84_j2`), GMAT's gravity to degree 2 and
order 0, the central pull and J2 alone; with a round one (`--earth wgs84`), the central pull alone. On **GMAT's Earth**, with
gravity to degree and order 10, it shows what MERLIN's Earth leaves out. GMAT then flies on for one more revolution, and the
lowest and highest point of it are the orbit as flown. Measured 2026-12-22 with GMAT R2026a, each vehicle at its own split.

**With the bulge (the default, `wgs84_j2`):**

| Vehicle | Earth | Difference at the last stage's first cutoff | Difference at the end | Height over the next revolution, MERLIN [km] | the same, GMAT [km] |
|---|---|---|---|---|---|
| Falcon 9, 200 km | MERLIN's | 1.5 km, 5.7 m/s | 1.5 km, 5.7 m/s | 199.02 to 200.91 | 199.02 to 200.92 |
| | GMAT's | 1.5 km, 5.8 m/s | 1.5 km, 5.8 m/s | | 199.36 to 201.01 |
| Electron, 500 km | MERLIN's | 0.26 km, 1.1 m/s | 2.2 km, 4.7 m/s | 495.67 to 504.31 | 495.69 to 504.40 |
| | GMAT's | 0.26 km, 1.2 m/s | 2.2 km, 4.8 m/s | | 495.69 to 504.05 |
| Vega, 700 km | MERLIN's | 5 m, 0.04 m/s | 140 m, 0.16 m/s | 697.06 to 713.43 | 697.06 to 713.35 |
| | GMAT's | 6 m, 0.04 m/s | 393 m, 0.44 m/s | | 697.14 to 713.17 |
| Saturn V, to the Moon | MERLIN's | 3.1 km, 8.0 m/s | 13.9 km, 2.1 m/s | (orbit 205.89 x 145,547) | (205.94 x 145,541) |
| | GMAT's | 3.1 km, 8.0 m/s | 14.0 km, 2.1 m/s | | (206.16 x 145,548) |

**On a round Earth (`wgs84`), for comparison:**

| Vehicle | Earth | Difference at the last stage's first cutoff | Difference at the end | Height over the next revolution, MERLIN [km] | the same, GMAT [km] |
|---|---|---|---|---|---|
| Falcon 9, 200 km | MERLIN's | 3.1 m, 0.007 m/s | 3.1 m, 0.007 m/s | 199.98 to 200.02 | 199.96 to 200.01 |
| | GMAT's | 1.6 km, 6.3 m/s | 1.6 km, 6.3 m/s | | 190.43 to 200.01 |
| Electron, 500 km | MERLIN's | 2.9 m, 0.009 m/s | 83 m, 0.086 m/s | 500.00 to 500.00 | 499.97 to 500.00 |
| | GMAT's | 1.5 km, 6.8 m/s | 10.2 km, 5.6 m/s | | 489.49 to 500.32 |
| Vega, 700 km | MERLIN's | 1.6 m, 0.012 m/s | 119 m, 0.12 m/s | 699.58 to 700.42 | 699.57 to 700.38 |
| | GMAT's | 0.7 km, 4.6 m/s | 37.7 km, 39.4 m/s | | 688.91 to 698.53 |
| Saturn V, to the Moon | MERLIN's | 4.2 m, 0.005 m/s | 22 m, 0.027 m/s | (orbit 206.91 x 146,096) | (206.90 x 146,093) |
| | GMAT's | 3.4 km, 8.8 m/s | 26.2 km, 31.8 m/s | | (197.33 x 148,958) |

**On a round Earth the orbit MERLIN predicts is up to 11 km too high.** Its equations are right (a few metres and a hundredth of a
m/s from GMAT on the same round Earth), but the real Earth's bulge pulls the vehicle down: GMAT's Falcon 9 flies down to 190 km
where MERLIN said 200.

**With the bulge, MERLIN's orbit is GMAT's to within 0.4 km**, on the same Earth and on GMAT's degree-10 Earth alike. The
0.4 km is J3 and higher, which MERLIN leaves out.

Two things were needed for that, besides the pull itself:

* **The orbit is judged with the local pull.** The two-body orbit through the cutoff state, with the true mu, is not the
  orbit the vehicle flies on a bulging Earth: cut off on it, Falcon 9 flew between 190 and 200 km. MERLIN judges it with
  mu_local = g r^2, the radial pull where the vehicle is (`ascent.Flight.kepler`). That alone gave 197.3 to 200.2 km.
* **The last flight is aimed by flying it** (`ascent.fly`), as a vehicle's targeting is worked out: fly on for a revolution,
  see how far the orbit as flown misses the one asked for, move the aim by that much and fly again, up to five flights. For
  a flight that burns twice the top of the coast is aimed too, and the final orbit. Falcon 9 then flies between 199.0 and
  200.9 km, Electron between 495.7 and 504.3. The Trajectory tab says how many flights it took and what the orbit as flown is.

The *Orbit* columns of the tool are the two-body orbit through the last state with the true mu, for both programs. On a
bulging Earth that is not the orbit as flown (Falcon 9: 199.9 x 209.4 km), and it is what GMAT is handed, as it should be:
GMAT flies the state in its own gravity.

**What is left of the spread.** A circular orbit cannot keep one height over a bulging Earth, but some of what is left is
MERLIN's. From the state at the last cutoff, the tightest orbit any speed (±4 m/s) and angle (±0.04 deg) gives spans 4.9 km
for Electron, which flies with 8.6; MERLIN aims at the middle height and not at the tightest orbit. Vega could not be aimed
at all: any lower aim for its first burn ends with *over*, the solid stages under AVUM already giving more energy than the
lower first orbit needs, so MERLIN keeps the first flight. Its last burn comes at 713 km instead of 700, and its orbit spans
16 km where 4.2 would be possible. In speed this is a few m/s.

**The position difference that is left is across the orbit plane.** MERLIN flies in the plane and leaves out the part of the
bulge's pull across it. Falcon 9's 1.5 km and 5.7 m/s at cutoff are 1,557 m and 5.79 m/s across the plane, a turn of the plane by
0.04 deg, which a real vehicle's guidance steers out. On Vega's polar orbit that part is small, and the difference is metres.

**A southbound launch** is now put on the southbound half of its orbit (`ascent.start_angle`). Before 2026-12-22 the tool put
every vehicle on the northbound half. None of the four launches south, so the earlier results are not affected.

**What this does not check:** the thrust, the drag, the masses and the steering are MERLIN's, so an error in them is in both
flights. The vertical rise off the pad is left out, because MERLIN holds the vehicle upright there while GMAT has no ground.

**How the check was made fair, and what went wrong on the way.** The first comparison showed Vega 2.4 km and 2.5 m/s apart. Two
faults of the replay, not of MERLIN, caused it. MERLIN tries several step lengths to find the exact moment of cutoff, and the replay
had kept the steps it rejected. And it held the thrust constant through each MERLIN step of up to 1.5 s, while a stage's
acceleration grows as it burns. Now each step is replayed in pieces of at most 0.25 s. Shorter pieces do worse, because GMAT
loses a little at every record of the file: Vega was 0.05 m/s apart at cutoff in pieces of 1/32 of a step.
