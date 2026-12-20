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

* **The orbit's shape is handed over, not its speed.** MERLIN uses Edberg & Costa's Earth, whose gravity differs from GMAT's by
  0.08 %. The same speed would give another orbit.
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

Heights are above a 6,378 km sphere. The few kilometres after the brake are the Earth's uneven gravity, which MERLIN does not have. This
checks the hand-over and the burn. It does not check the ascent, nor MERLIN's masses.

GMAT's console program cannot draw the map and skips every output listed after it, so the map is last in the file.

## MERLIN's ascent, flown again in GMAT

`tools/validate_gmat_ascent.py` checks the simulated ascent itself. GMAT is given MERLIN's thrust and drag from the pitch kick on,
as a history of accelerations, and works out the gravity and the motion on its own. It is run twice. On **MERLIN's Earth**, a
round Earth with only its central pull, it checks MERLIN's equations of motion and their integration. On **GMAT's Earth**, with
gravity to degree 10, it shows what MERLIN's round Earth leaves out. Measured 2026-12-20 with GMAT R2026a, each vehicle at its
own split:

| Vehicle | Earth | Flight | Difference at the last stage's first cutoff | Difference at the end | Orbit, MERLIN [km] | Orbit, GMAT [km] |
|---|---|---|---|---|---|---|
| Falcon 9 | MERLIN's | 505 s | 3.2 m, 0.007 m/s | 3.2 m, 0.007 m/s | 199.75 × 200.25 | 199.74 × 200.23 |
| | GMAT's | | 1.6 km, 6.0 m/s | 1.6 km, 6.0 m/s | | 200.23 × 212.59 |
| Electron | MERLIN's | 3,201 s | 2.9 m, 0.009 m/s | 83 m, 0.086 m/s | 500.00 × 500.00 | 499.97 × 500.00 |
| | GMAT's | | 2.0 km, 9.0 m/s | 56 km, 53 m/s | | 483.40 × 508.20 |
| Vega | MERLIN's | 3,196 s | 1.6 m, 0.012 m/s | 119 m, 0.120 m/s | 699.58 × 700.42 | 699.57 × 700.38 |
| | GMAT's | | 0.4 km, 2.3 m/s | 11 km, 10 m/s | | 699.48 × 703.95 |
| Saturn V, to the Moon | MERLIN's | 2,248 s | 4.2 m, 0.005 m/s | 21 m, 0.027 m/s | 206.89 × 143,522 | 206.88 × 143,520 |
| | GMAT's | | 3.3 km, 8.8 m/s | 16 km, 6.4 m/s | | 209.18 × 147,280 |

**On MERLIN's Earth the two agree.** Within 3 to 4 m and 0.012 m/s up to the last stage's cutoff. Electron and Vega then coast for
45 minutes to a second burn, and a speed difference of a hundredth of a m/s grows to about 100 m on the way, as two-body motion
says it should (along the orbit, about three times the speed difference times the time). The coast itself is not the cause:
MERLIN's 10 s coast steps and 1 s steps give the same numbers.

**GMAT's Earth moves the orbit by up to 17 km.** The pull of the Earth's bulge, which MERLIN leaves out, changes the speed by 6 to
10 m/s by the end of the climb. A real vehicle's guidance steers that out; here the steering is MERLIN's, flown blind. For sizing it
is a few metres per second in a budget of 9,000.

**What this does not check:** the thrust, the drag, the masses and the steering are MERLIN's, so an error in them is in both
flights. The vertical rise off the pad is left out, because MERLIN holds the vehicle upright there while GMAT has no ground.

**How the check was made fair, and what went wrong on the way.** The first comparison showed Vega 2.4 km and 2.5 m/s apart. Two
faults of the replay, not of MERLIN, caused it. MERLIN tries several step lengths to find the exact moment of cutoff, and the replay
had kept the steps it rejected. And it held the thrust constant through each MERLIN step of up to 1.5 s, while a stage's
acceleration grows as it burns. Now each step is replayed in pieces of at most 0.25 s. Shorter pieces do worse, because GMAT
loses a little at every record of the file: Vega was 0.05 m/s apart at cutoff in pieces of 1/32 of a step.
