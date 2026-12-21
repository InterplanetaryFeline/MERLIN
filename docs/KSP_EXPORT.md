# Export to Kerbal Space Program

**Summary → Export to Kerbal Space Program** turns a sized vehicle into Kerbal Space Program parts and a craft
file (`src/launch_vehicle/ksp_export.py`). It is an engineering export, not a 3D model export. Every vehicle gets
parts of its own, generated from the sized design, so KSP flies with MERLIN's masses, thrust and Isp rather than
those of a stock part that looks similar.

## What you need

* **KSP 1.12.5** with a real-scale Earth, from **Real Solar System** or **Sol** (its successor) at real scale, with
  Kopernicus, which both need, and **ModuleManager**. The export panel checks the home planet the installed pack
  defines, by its radius in the pack's Kopernicus file, whatever the pack's folder is called: 6,371 km is accepted, and
  a scaled-down system (Sol at quarter or stock scale) is flagged, as is stock Kerbin. On either, the vehicle still
  loads but is hugely overpowered, because MERLIN's delta-v budget is for a real-size Earth.
* **Kerbal Joint Reinforcement Continued** (folder `GameData/KerbalJointReinforcement`). Without it the craft
  still loads and flies, but it is wobbly: KSP's joints between parts are far too soft for a real-size rocket, so the
  stack bends in flight (reported 2026-12-21 from a second PC). The export panel warns when it is missing.
* **Ferram Aerospace Research** is optional. With it, drag comes from the parts' shapes.
* Not needed, and not the target: RealFuels, Realism Overhaul, RP-1. The parts define their own propellants,
  so nothing from those mods is used.

## ReStock, and a craft with every part missing

Every generated part is built on a stock model (the Size 3 tank, the Mainsail engine, the size 3 fairing base), so no
art of MERLIN's own is needed. KSP drops a part whose model does not load, and a craft made only of such parts then
loads with every part missing although its files are in `GameData/MERLIN_Export/`. Reported 2026-12-13 from a second
PC, and confirmed by installing ReStock on the first: ReStock stops the original stock models loading (its
`Restock.restockblacklist` names `Squad/Parts/FuelTank/Size3Tanks/` and `Squad/Parts/Engine/liquidEngineMainsail_v2/`;
the size 3 fairing base is not on it).

Every export therefore carries `restock.cfg` beside `parts.cfg`: a ModuleManager patch, every block of it
`:NEEDS[ReStock]`, that moves each part onto ReStock's model of the same part (`restock-fueltank-375-2` for the
tank-shaped parts, `restock-engine-mainsail-2` with ReStock's `B_Gimbal` and its *Bare* variant for the engines).
ReStock keeps the stock parts' attach nodes, so its models have the stock models' origin and size, and the generated
scales and positions stay right. Without ReStock nothing in the file applies, so one export loads on either install,
and a craft copied from one to the other keeps working. The export panel says when ReStock is installed, and checks
that the three stock models are in `GameData/Squad/Parts/` (a damaged install; Steam's *Verify* restores them).

## Using it

1. Size the vehicle, then press **Export to Kerbal Space Program** on the Summary tab.
2. The panel shows MERLIN beside the KSP export, stage by stage: lift-off mass, dry mass, usable propellant,
   vacuum thrust, vacuum Isp and mixture ratio. They should agree. If they do not, the export is wrong; please
   report it.
3. Either:
   * **Install into KSP**: MERLIN finds the game in any Steam library (or takes the folder you type). It copies
     the parts into `GameData/MERLIN_Export/<vehicle>/` and the craft into `saves/<save>/Ships/VAB/`. Nothing
     else in the game folder is written.
   * **Download zip**: the same files plus a README, to unzip into the game folder yourself.
   The parts are named after the configuration's name. Exporting a changed design under the same name replaces
   the earlier parts, and the earlier craft then flies with the new numbers. Give a design you want to keep
   beside another its own name.
4. Start KSP, or restart it, since it reads parts only at start-up. Open the save and load the craft in the VAB.
5. Staging:
   * space ignites stage 1;
   * after burnout, space separates;
   * space again ignites the next stage, and jettisons the fairing at the stage MERLIN jettisons it.

## What is generated, and where the numbers come from

| KSP | from MERLIN |
|---|---|
| one part per geometry segment (aft skirt, tanks, intertank, forward skirt) | station, length and diameter from `res.geometry`; dry mass is the sum of the ledger items whose station falls in that segment; `CoMOffset` puts the dry centre of mass where those items put it |
| propellant in each tank | MERLIN's usable propellant (mission + start-up), as a resource of its own (`MERLIN_<vehicle>_<propellant>`) at MERLIN's density. Residual and loading-margin propellant, which MERLIN keeps on board to burnout, is counted in the tank's dry mass |
| each engine, on MERLIN's cluster ring: one engine part per stage, placed once per engine, the copies one symmetry group as a player would build the cluster (change one in the editor and all change) | vacuum thrust; vacuum Isp; an Isp-versus-pressure curve; propellant ratios. The curve is exactly the straight line MERLIN's thrust model follows, `T = mdot ve - Pa Ae` at constant `mdot`. It is given with explicit tangents so KSP's spline does not bend it. The ratios are MERLIN's mass mixture ratio converted to the volume ratio KSP uses |
| a solid stage's motor casing | the grain, as a propellant of its own at the grain's density (`spec.solid_propellants`), in the casing part. Slivers and slag (residual) count in the casing's dry mass |
| a solid stage's nozzle | an engine that cannot be throttled, shut down or restarted. It has MERLIN's vacuum thrust and Isp and the same straight-line Isp curve, and burns the grain at a constant mass flow, which is MERLIN's neutral-burn model, so it burns for MERLIN's burn time. It would weigh nothing, because MERLIN's casing relation already includes the nozzle, insulation and TVC, and splitting that mass would mean inventing the split. KSP gives no part less than 2 kg, though (measured: Scout G-1's ten mass-0 parts came out at 2.0 kg each, 20 kg in all). So every part lighter than that, nozzle or small skirt, is raised to 2 kg and the difference is taken from the heaviest part of its stage, which keeps each stage's mass MERLIN's |
| interstage | a decoupler |
| payload adapter | the base of a stock procedural fairing, carrying the PAF mass. The fairing outline is MERLIN's fairing segments, and the panel mass per area is set so the panels weigh MERLIN's fairing mass |
| payload | a mass part of MERLIN's payload mass and envelope |

**Not from MERLIN**, and needed for the vehicle to fly at all:

* a 20 kNm reaction wheel and 5000 units of ElectricCharge in the top stage's forward skirt, which is the
  command part;
* a 5° engine gimbal;
* four stock launch clamps on the first stage's aft skirt, released at stage 1 ignition. They stay on the pad
  and are not in the mass check. They were added after Scout G-1, standing on its single nozzle, toppled on
  the pad and broke up before ignition. KSP's own mass readout on the pad includes them, 4 × 100 kg.

**The Isp curve never goes below 1 s.** A vacuum engine with a large nozzle, such as Vega's AVUM, has
a straight line that crosses zero before one atmosphere (AVUM's reaches −2,246 s at sea level). A negative Isp
would be negative thrust in KSP, so the curve follows MERLIN's line down to 1 s and stays flat from there.
Such an engine is never lit that low anyway.

**Burn time includes the start-up propellant.** MERLIN burns it at ignition with no Δv credit, while KSP burns
it in flight. KSP's burn is therefore longer by start-up mass ÷ mass flow: 1 s for the TSTO's stage 1 and for
AVUM. The check compares the two on that basis.

The parts reuse stock meshes, scaled (the Size 3 tank, the Mainsail engine and the Size 3 fairing base), so no
new art is needed and no mesh can be missing. They look like stock parts stretched to MERLIN's sizes.

**Not exported yet**, and refused with a reason rather than exported wrong:

* strap-on boosters.

Solid stages are exported since the second version. The seven validation vehicles with solid stages and no
boosters all export with every stage's dry mass, propellant, thrust, Isp and burn time equal to MERLIN's:
Scout G-1, Minotaur I, Vega, Vega C, Epsilon, Pegasus XL and M-V.

**Solid stages and the launch clamps were checked in the game on 2026-12-05,** with Scout G-1 sized from KSP's
pad (15,157.4 kg; see [`KSP_TRAJECTORY_CHECK.md`](KSP_TRAJECTORY_CHECK.md)):
- the four solid stages and the four clamps loaded, and the clamps held the vehicle on the pad;
- KSP's staging readout gives 15,158.6 kg at lift-off and each stage's vacuum delta-v within 0.1 % of MERLIN's;
- it flew all four burns to orbit, including the 368 s coast to the top of the climb.

kRPC's whole-vessel mass on the pad was first 15,177.6 kg, 20 kg above both. The cause was KSP's 2 kg floor on part mass:
ten parts written with mass 0 each came out at 2 kg. KSP's staging readout uses the written masses, so it did not show the
extra, but the flight carried it: 8 kg of it on the fourth stage, which burns out at 241 kg, cost about 63 m/s. With the
export raising those parts to 2 kg and taking it from their stages, the vessel weighs 15,157.6 kg on the pad, the same as the
readout. An earlier attempt, before the clamps were added, toppled on the pad, and KSP then crashed while reloading.

## Checked in the game

This was checked once by hand, not in the test suite. The vehicle was the default two-stage LOX/RP-1 rocket (10
t to LEO) with its delta-v split as written (`vehicle.optimise_dv_split: false`). The game was KSP 1.12.5, RSS
20.1.3, FAR 0.16.1.2, kRPC 0.6. `tools/ksp_verify.py` launched the craft and read back what KSP built:

| | MERLIN | KSP |
|---|---|---|
| parts | 20 | 20, all found |
| lift-off mass | 410,002.7 kg | 410,002.8 kg |
| stage 1 thrust, vacuum | 6 × 967.96 kN | 6 × 967.96 kN |
| stage 1 Isp, vacuum / sea level | 300 s / 270 s | 300 s / 270 s |
| stage 2 thrust, vacuum | 497.71 kN | 497.71 kN |
| stage 2 Isp, vacuum | 340 s | 340 s |
| staging | ignite 1, separate, ignite 2 + fairing | the same |

The sea-level Isp is the curve's value at one atmosphere. For stage 1 that is MERLIN's own 270 s. For stage 2,
a vacuum engine, it is 100.3 s, which is what MERLIN's straight-line thrust model gives at one atmosphere.

### Flights

The vehicle was then flown by kRPC's autopilot along MERLIN's own computed trajectory
(`outputs/ksp_export/fly_merlin.py`). Flight 1 pointed it along MERLIN's flight-path angle γ(t). That proved
wrong for stage 2: MERLIN flies stage 2 with an angle of attack α between thrust and velocity, up to its 15°
limit (`trajectory._steering_alpha`), and Flight 1 left that out. Flight 2 points it along γ + α, which is the
thrust direction MERLIN actually flew.

MERLIN's speed is relative to the rotating Earth. KSP's is shown the same way, surface speed:

| t [s] | altitude MERLIN / KSP [km] | speed MERLIN / KSP [m/s] | mass MERLIN / KSP [t] |
|---|---|---|---|
| 60 | 8.1 / 8.3 | 348 / 348 | 289.6 / 291.3 |
| 120 | 41.6 / 41.8 | 1,415 / 1,392 | 171.1 / 174.0 |
| 158 (stage 1 burnout) | 82.4 / 84.0 | 2,915 / 2,887 | 96.1 / 97.7 |
| 250 | 198.3 / 205.5 | 3,237 / 3,241 | 59.1 / 59.4 |
| 400 | 336.0 / 359.9 | 4,450 / 4,405 | 36.7 / 37.1 |
| 546 (stage 2 burnout) | 398.6 / 453.2 | 7,310 / 7,144 | 14.7 / 15.3 |

Flight 2 is shown above.

* **Burnout times.** Stage 1 burned out at 159.5 s in KSP against 158.5 s in MERLIN, and stage 2 at 548.5 s
  against 546.4 s.
* **Mass.** KSP is 1-3 t heavier during stage 1. KSP burns MERLIN's start-up propellant in flight, where MERLIN
  burns it on the pad before lift-off, which shifts the KSP burn by about a second. The gap closes to 0.3-0.6 t
  through stage 2.
* **Speed.** It agrees within 2.3% throughout.
* **Altitude.** It drifts 55 km high by the end of stage 2. The steering is open-loop: a pitch-versus-time
  programme with no feedback, which is how MERLIN flies too. KSP started stage 2 0.8° steeper than MERLIN, and
  its autopilot held 0.53° above the command on average (2.66° at worst). A climb angle 2° steeper over the
  burn's last 300 s is enough for the extra altitude.
* **Orbit.** Both flights reached orbit, at 28.2° inclination from Cape Canaveral's latitude:
  * Flight 2: 255 × 764 km.
  * Flight 1 (γ only, which flew too flat in the middle of the burn and so built speed instead of height):
    300 × 1,510 km.

  MERLIN's own burnout is 398.6 km at 7,321 m/s and γ = 0, with the verdict "reached".

What this does and does not show:

* **It shows** that the exported vehicle is the sized vehicle: mass, propellant, thrust, Isp and staging are
  MERLIN's, read back from the game, and the mass flow tracks MERLIN's through both burns.
* **It does not show** that MERLIN's trajectory is right. KSP and MERLIN differ in their atmosphere, drag
  model, gravity model, the Earth's rotation and the autopilot's tracking. Agreement here shows only that the
  two simulations agree, not that either matches a real flight.

### Against MERLIN's trajectory, from KSP's own pad (2026-12-05)

`tools/ksp_trajectory_check.py` repeats the comparison properly. It reads the pad's position from the game
(28.60839°, -80.59975°, 103 m) and sizes the vehicle from it as *Size vehicle* does, optimum split included. It then
flies both to MERLIN's orbit, with KSP following MERLIN's profile including the coast and the circularising burn, and
writes [`KSP_TRAJECTORY_CHECK.md`](KSP_TRAJECTORY_CHECK.md) with plots. That run used the cluster export
(one engine part, six placed): KSP built the six stage-1 engines from the one part, the vehicle weighed
397,321.7 kg against MERLIN's 397,321.8 kg, and the thrust matched within 0.1 %. The six copies carry the editor's
`sym` links. kRPC cannot read symmetry groups, so that they open in the VAB as one group was not checked.

KSP's own delta-v readout matches MERLIN's worked out the same way to the metre per second, stage by stage. With
MERLIN's US76 atmosphere, maximum dynamic pressure agrees within 0.2 %. KSP's final orbit is 396.6 x 400.9 km
against MERLIN's 400 x 400 km, and the burnable propellant left is 977 kg against 976 kg. With MERLIN's default
(Edberg & Costa) atmosphere the maximum dynamic pressure is 19 % lower. The document gives the rest, and what each difference
comes from.
