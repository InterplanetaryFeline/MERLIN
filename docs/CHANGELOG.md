# Changelog

Newest first. Entries are kept as written at each release, so what they say about the tool's limits and numbers
was true of that version. [`ACCURACY.md`](ACCURACY.md) has the current measurements.

**Not yet released**

- **Measured data is checked against the program** (asked 2026-12-31: "We have to make sure the docs are up to date before every release"): each tool that writes measured data (the validation report, the error attribution, the accuracy record and ten more) now records a stamp of the code, validation cases, examples and assumptions it sized with, and of the file it wrote, in `config/data_stamps.json`. The data is refreshed before each release rather than after every change: in the release build (MERLIN_RELEASE_CHECK=1) `tests/test_data_stamps.py` fails, naming the tool to run, when any of them was made by code that has changed since, so a release stops on stale numbers; in everyday test runs that check is skipped, and `python tools/data_stamp.py` lists what is out of date. `python tools/refresh_data.py` makes every out-of-date file again in order (about three hours for all of them) and refills the tables in the docs. The measuring tools leave your personal library out, so measured data is of the program as shipped.
- **The loss-model and shared-core analysis re-measured** (owner, 2026-12-31: "Re-measure it"): `docs/ACCURACY.md` §6b held analyses measured several versions ago, with their numbers typed in. `tools/measure_loss_model.py` now measures them on the program as it is, into `docs/LOSS_MODEL_DATA.md` (stamped like the other data, about four minutes): the delta-v gap of the eight cases with published stage masses on Edberg & Costa's losses, the leave-one-out test of loss corrections, the four hydrolox cores with large solid boosters, both families sized alone and pinned, and Long March 12's budget between 200 and 300 km. The finding stands and is stronger: no correction by payload, altitude or ascent time beats applying none, with all eight vehicles (480 m/s) and also without M-V (320 m/s), where a payload correction used to look better. Ariane 62 is still by far the lightest of the shared-core group (−24.6 %), but SLS (−7.5 %) now comes out closer than Ariane 64 (−10.4 %), so the section no longer claims the order of the other three follows how far each core is oversized. Long March 12's budget moves 168 m/s from 200 to 300 km, not the 75 m/s quoted. The development history (R34, the R numbers of §7) is gone from the section.
- **The documents describe the program as it is** (owner, 2026-12-31: "Docs should reflect current state"): the user manual's opening no longer calls the tool expendable-only with no reusable vehicles or combustion modelling, and its list of limits is the README's (it said nothing is fed back and no booster can land, and listed throttling as not modelled). Sentences that dated a behaviour to a version or a day ("until v1.1", "since 2026-12-29") now say what the program does; the history stays here. The ascent validation table loses its "Before" column, typed in from an ascent model several versions old. The manual's module list is the package as it is. `tests/test_docs_current.py` fails on version or date history in any document but this one, when the manual's limits differ from the README's, and when the module list is out of date.
- **The solid stage relations measured again, and an in-range option** (owner, 2027-01-01: fix the small solid stages): the default for a composite-cased solid stage, `kibbey_medium`, rested on a measurement typed into the docs several versions ago. `tools/measure_solid_relations.py` now measures every relation against Zandbergen's flown stages and, built as the sizing builds a stage (avionics, wiring and margin included), against the check vehicles' composite solid stages, into `docs/SOLID_RELATIONS_DATA.md`. `kibbey_medium` stays the default: it is the least wrong as MERLIN builds a stage, though biased light. A new casing method, `in_range`, uses each relation inside its fitted propellant range (the STAR-motor fit within its fitted 25-4,300 kg range, Kibbey's above, handed over across a band so a stage near the boundary still converges). It was tried as the default and measured worse once the avionics were counted, because a motor-only relation lets Edberg & Costa's avionics allocation back onto small top stages (about 60 kg on Scout's fourth stage, whose whole published inert is 41 kg), so it is offered in the casing-method list instead. ACCURACY.md section 6 and the method register now say this from the generated data; their old "23 % and -8 %" figures are gone.
- **Two stale inputs in the check cases fixed** (owner, 2027-01-01): H-IIA's second stage had an assumed 3,000 kg as its published mass; it is now Edberg & Costa's Table 5.2 structural mass, 3,100 kg, and flown on its published masses H-IIA has +360 m/s in hand instead of +393. And eleven cases carry a delta-v split "derived from the published stage masses" that was worked out once and typed into the generator, so later changes to those masses or payloads left it behind. `tools/derive_splits.py` now works them out the way the generator's notes describe, and `tests/test_derived_splits.py` fails when a case's split is off by more than 0.005. Four agreed already (Falcon 9, M-V, Titan II, Vega C); seven moved by 0.010 to 0.025: Atlas V 551 0.703 -> 0.689 on stage 1, Delta IV Heavy 0.734 -> 0.723, Electron 0.429 -> 0.416, H-IIA 0.669 -> 0.644, Minotaur I, Scout G-1 and Soyuz-2.1b 0.570 -> 0.553. SLS keeps its starting split from the ICPS's own masses, which says so. The measured data needs refreshing before the release.
- **Review round 56, fixed** (review/REVIEW_56.md): strap-on boosters set to the in-range rule now get Kibbey's nominal relation at every size, with a note saying so, instead of the STAR-motor fit (made for upper-stage motors) below 4,300 kg; the in-range note says the stage's inert mass can fall as propellant grows inside the hand-over band, and a mass growth margin on such a stage is warned about as it is for Kibbey's relation; the STAR fit's stated range comes from its data (25-4,264 kg of propellant; the 4,590 kg printed before was Star 63F's total mass); the payload attach fitting and the avionics now put a payload of exactly 1,000 kg on the same side of their threshold; the report no longer says twice that the design's own split was sized; an expired result asked for from the cost, wind or KSP tabs says it is no longer kept; the split texts no longer quote per-stage figures that went stale, the capability table's Electron second stage uses the user's guide's 2,000 kg, and the data-stamp check no longer accepts a numerical or file error as a vehicle refusing. Two older tests that needed a vehicle at a particular edge (M-V's nozzle just too wide, an Atlas V orbit that diverges) now set the split they were written with, since the re-derived splits moved those vehicles off the edge.
- **Review round 57, fixed** (review/REVIEW_57.md): a stage's or the strap-ons' inert mass growth margin must be from 0 to below 1, with a fix that sets it to 0; at -1.5 a stage had sized "converged" with -5,292 kg of dry mass. A number that is not finite (NaN or infinity), typed or in the file, is refused where the design is loaded, naming the input and offering the design's own value; before, a NaN payload reached the optimiser and came back as "diverged". A sizing that diverges no longer lists its tanks' volume checks beside CONV, and a failed volume check says the two volumes. The in-range margin warning says it applies when the stage sizes into Kibbey's relation. Undo labels read "payload mass 10,000 kg" rather than the key name; a stage count of 2.5 is refused rather than cut to 2; a casing of 0 kg no longer prints a 0/0 warning.
- **Review round 58, fixed** (review/REVIEW_58.md): a value typed for an assumption (a mass relation, the convergence settings; library entries keep the validation's own check) is checked as the design's own values are: text that is not a number, NaN and infinity are refused naming the input, with the shipped value offered (before, '350' for an avionics mass came back as a TypeError with a traceback), a number typed as text is read as the number, and a negative mass, length, time or fraction is refused where the shipped value is not negative. The undo of an assumption names its shipped value rather than "not set". The Loads tab's wind settings are checked as Size checks them before they are kept, so an unknown kind or a negative or NaN gust is refused there with its fix. A comparison's name cannot contain a slash.
- **Review round 59, fixed** (review/REVIEW_59.md): a path that goes on past a single value (earth_model.mu_m3_s2) is refused by name instead of crashing; an unknown Earth model, an iteration limit below 1, a tolerance outside 0-1 and a relaxation factor outside 0-1 are refused with the shipped value as the fix (before, a raw KeyError or UnboundLocalError); a share above 1 is refused (the avionics upper-stage share at 1.7 had left the other stages -245 kg); the Monte Carlo study needs at least 3 samples, the fewest it reports a distribution from, where 2 ran and showed nothing; removing a library entry that is not there says so; a tank order that does not name the fuel and the oxidizer once each is refused before sizing, with both orders offered.
- **Review round 60, fixed** (review/REVIEW_60.md, twelve vehicles built in the GUI and each refusal answered with its first fix): a fix that undoes the payload or the orbit you typed is no longer the first button while another fix is offered that is not known to be refused, and it says the value now in force ("payload mass 10,000 kg (now 300)"); before, three of the twelve vehicles "sized" at the saved 10 t. An undo that would set the values already in force is not offered, which had sent a 4-stage vehicle round the same refusal five times. The report gives how far the reached orbit's perigee and apogee are from the target, and says when one is outside the tolerance, where it read "counted as reached within 10 km" over an apogee 2,836 km high. An iteration limit of 2.5 is refused rather than cut to 2.
- **Review round 68, fixed** (review/REVIEW_68.md, 53 cases, 136 sizings):
  - A strap-on booster count, a ground-lit count and the stage the boosters attach to must be whole numbers: 2.5 boosters had sized as 2 with no word. The nearest counts are offered.
  - The workbook has a row for the de-orbit propellant kept, which had been folded into the stage's residual; its Sensitivity sheet is filled once the studies have run on the same result (it had stayed empty), says how to fill it when they have not, and an Uncertainty sheet carries the Monte Carlo percentiles.
  - "Change the orbit type to LEO" is offered after the other fixes, as an undo of the mission is: a GTO with no apogee had turned into LEO in two first-fix clicks. An undo of a thrust or thrust-to-weight you typed comes after the fixes that keep it.
  - The report's summary gives a transfer orbit's perigee and apogee, where it gave the perigee alone.
  - GEO_VIA_GTO says that the vehicle is sized to the transfer orbit and that the spacecraft's own burn to geostationary orbit is not in it, with that burn's ideal delta-v.
  - An eccentricity of 1 or more says it is an escape orbit, which MERLIN does not size, and offers a 400,000 km apogee (an assumed bound orbit near the Moon's distance) before the circular orbit.
- **Review round 66, fixed** (review/REVIEW_66.md, 343 sizings; all 49 engine-check fixes cleared their error):
  - True is refused on every number input the design gives, with or without units: it had been read as 1 on 19 of 60 inputs tried, giving an O/F of 1, 100 % ullage, or a diverged 19,700 t vehicle from the pressurant fraction.
  - The propellant library's insulation, boiling point and tank-relation numbers are checked as its density is, with the shipped value as the fix: text had answered a bare TypeError.
  - The scaled-engine fix renames the engine "Scaled engine (<name> Isp)": the report had still read "6 x Rutherford".
- **Review round 65, fixed** (review/REVIEW_65.md, 277 sizings, every engine in the database tried):
  - The engine-thrust check now covers engines that publish only a sea-level thrust (RD-170, Merlin 1A and 1C, RS-68, RS-68A, F-1, BE-4), compared at sea level: F-1 x 6 had flown at a fifth of its thrust with its published mass, 38 % heavy, with no error.
  - Its engine-count fix is offered only where it changes the count, by at most four times: "Use one Vulcain 2" on a stage with one changed nothing, and 167 Rutherfords led to a 65 m stage. An engine stronger than the ratio asks is offered its own published thrust instead. The scaled-engine fix takes the engine's name off, so a "Rutherford" is not flown at 29 times its thrust under that name.
  - `mer.nested_stacking` typed as "false" is off (it had nested Falcon 9's stages), and anything else is refused with both as fixes.
  - A stage's engine count must be a whole number of at least one: 9.5 had become 9 and True 1. A number given as True is refused. "7,000" is offered 7,000 before 7. "FIXED" and "sso" are offered "fixed" and SSO; with the split optimiser on, as by default, a bad allocation mode had been replaced by the search before the check saw it, and sized without a word.
- **Review round 64, fixed** (review/REVIEW_64.md, 187 sizings and 14 command-line runs):
  - A real engine on a stage sized by thrust-to-weight kept its published mass while the ratio set its thrust: Rutherford x 9 on the default design was flown at 482 kN an engine against its published 26 kN, at 35 kg, and the vehicle came out 22 % light with warnings only. Where the ratio asks each engine for more than 1.5 times its published thrust, or less than two thirds of it, the sizing is now refused (ENGDBTW), with the engine count that gives the published thrust and the mass Edberg & Costa's relation gives for the thrust flown as fixes. The manual's RD-180 example, six engines of the published mass at about a quarter of their thrust, was this case and now says so.
  - Every on/off input reads "false" typed as text as off: Earth's rotation, tank insulation, bringing the last stage down, the thrust-to-weight search's limits and a frozen stage had read it as on.
  - Side-by-side tanks per propellant given as text and a de-orbit perigee given as text are refused by name with their fixes instead of a bare ValueError.
  - An undo of your own choice of a real engine or of a landing is no longer the first fix while another is offered; "mode not set" for a stage with no landing reads "no landing".
  - The engine-database warning says which fields it filled and which the design kept; it had said "filled" where the design already stated the engine's figures.
  - The command line refuses a Monte Carlo study of fewer than 3 samples and a comparison of one design, as the GUI does.
  - The README's worst-case sentence is generated from the accuracy record: it had named Vega and Epsilon as the worst solid cases and Falcon 9 as the heaviest liquid one after the record moved.
- **Review round 63, fixed** (review/REVIEW_63.md, twelve vehicles built in the GUI, 116 sizings):
  - The stage count gives the same vehicle whichever way it is reached. Going 2 -> 3 -> 4 had kept stage 3's tank at the width fitted for three stages and left stage 4 at the full diameter; that draft sized, so nothing was narrowed, and it did not reach orbit, where 2 -> 4 did. A tank an earlier count change narrowed is now fitted again with the new stages.
  - Removing a stage gives its share of the delta-v back to the stage it now tops out on, so 2 -> 3 -> 2 comes back to 44 / 56 instead of 61.1 / 38.9.
  - An error with a fix is listed before an error with none: a 1,000,000 kg payload led with a length limit that offered nothing ("see CONV"), and Falcon Heavy as shipped led with an orbit miss with no fix, above the error that offered one.
  - An on/off input written in and left blank is refused with both as fixes; a blank over the design's own "on" had turned the split optimiser off without a word. Left out of the file, the switch still takes its default.
  - The accuracy record is measured again, because the split optimiser's step-back changed what Size gives for eight of the 24 cases (Vega, SLS, Minotaur I, Soyuz-2.1b, Vega C, Atlas V, Falcon 9, H-IIA). The text that said the app sizes the case's own split now says it steps back towards it.
- **Review round 62 and open findings, fixed** (review/REVIEW_62.md):
  - The mission block's "Put back every mission input you changed" is no longer the first fix: for an SSO at 3,000 km it also turned SSO back into LEO. The refusal says "an SSO orbit".
  - An on/off input (the split optimiser, the thrust-to-weight optimiser, a stage's use of the upper-stage engine) that is not on or off is refused with both as fixes; "maybe" had been read as on. "true" and "false" typed as text, and 1 and 0, are read as they say.
  - With the split optimiser on, raising a stage or vehicle length limit says "(the split is optimised again)": the optimiser keeps every stage inside those limits, so a higher limit can change the split and the mass.
  - An optimum that sizes and does not reach orbit, where the design's own split does, is stepped back along the line towards the design's own split, four flights by bisection, to the lightest split that reaches orbit; it is used when it is lighter than the design's own. The 3-stage example's optimum had been refused on every Size and the search's time wasted; it now applies a split that flies. Your own split, with the two fixes, is kept only when no split tried is both.
  - A stage added with the stage-count control halves the share of the stage it sits on, and the stages below keep theirs; the old rule (the new stage takes 1/N and the rest keep their ratios) gave the default design at three stages 29.3 / 37.3 / 33.3 %, which missed its orbit. The draft is sized once as it is made, and where the added stage's tanks are too wide for its propellant they are narrowed to the widest that leaves a barrel, tagged assumed and named in the note. The default design at three and four stages now sizes and reaches orbit as drafted.
  - Checked in Edberg & Costa (pp.180-182) and in its source for Eq. 3:37, Schilling's "Launch Vehicle Performance Estimation": neither states the altitude range the ascent-loss regression was fitted over, so the 2,000 km bound on LEO and SSO stays as it is.
- **Review round 61, fixed** (review/REVIEW_61.md): a LEO or SSO orbit with its perigee above 2,000 km is refused, offering 1,000 km or a transfer orbit; at 36,000 km Edberg & Costa's ascent-loss regression, fitted to low orbits, had asked for 917 km/s and the refusal offered nothing. An inclination outside 0-180 deg is refused, offering the nearest plane a direct ascent from the site reaches, and the latitude fix for an unreachable inclination no longer shows a negative latitude while setting a positive one. An undo says the value "now" in force rather than "you asked for", since it may have come from an earlier fix. The ascent validation's table of check vehicles says it sizes each on its file's own split, without the optimiser the GUI applies.
- **Left over from review rounds 52-54, fixed** (2026-12-31):
  - A measured data file is no longer stamped as current when a vehicle in it failed because of the program or the machine (running out of memory, or a programming error) rather than being refused as a design. The four measurement tools that record a failed vehicle as a result (accuracy record, CEA vehicles, lengths, simulated losses) now tell such failures apart, and the file stays marked out of date with the first failure named.
  - Pressing Size on a design with no edits no longer counts as an unsaved change. The delta-v split and thrust-to-weight the optimiser writes back are left out of the close-and-download warning, because sizing again makes them again; a value you edit afterwards counts as before.
  - The design report says when the delta-v split was optimised, with the split before and after and what it changed, the same line the GUI and the command line print; or that optimisation was asked for and not applied.
  - The poster preview, the poster PDF and the report PDF say an expired result in the same words as the other downloads, and let go of their saved files.
  - A nozzle area ratio of 1 or less is warned: it is a nozzle with no divergent part, and the Isp given is used as it stands.
  - A wind file with no wind gives no max-q alpha flight case (it was placed at lift-off, 0 km and 0 m/s); the max-q case says why.
  - A wind file whose directions are all single digits is pointed out in the flight-case notes, since a decimal comma (0,12,5) reads as a speed and a direction.
- **Review round 54, fixed** (2026-12-31, 80 cases, none crashed; round 53's fixes held, every download button among them): a solid motor whose casing method is *mass_fraction* with no fraction, or *user_mass* with a negative mass, is refused at once naming the input, where it used to be reported 45 s later as a delta-v split failure; a solid motor's nozzle embed fraction outside 0-1 is refused, as a liquid engine's already was.
- **Review round 53, fixed** (2026-12-31, 64 cases, none crashed; round 52's fixes held): a download is fetched first and saved from memory, so a result the server no longer keeps (it keeps the last six) says so in the app instead of replacing the page with an error and losing unsaved changes. The library editor reads your library while the measuring tools leave it out of their sizing; with the switch set, adding an entry had overwritten the file. The optimiser's line says *higher* for a payload it raised. A wind file row with more values than column names is refused naming the decimal comma. A flight load case at an altitude the wind file does not reach says that the file's last value is held out to it, and names the wind profile it used instead of always Edberg & Costa's curve.
- **Review round 52, fixed** (2026-12-31, 62 cases, none crashed; round 51's fixes held): the error attribution tool crashed after writing its file; the stamp now also covers the published-value tables, the example designs, the files a tool reads and the data file itself, and leaves the personal library out of the sizing. Downloading a report or a workbook in the browser no longer asks whether to leave the page, and the desktop window forgets an unsaved-changes note after a reload. A wind file with a decimal comma ("12,5") was read as 125 m/s and is now refused, saying to write 12.5; a thousands comma ("1,250") is still read. A wind value that is not a number (nan, inf) is refused. The optimiser's line says the objective went down ("glom 0.94 % lower") instead of "+0.94 %".
- **Review round 51, fixed** (2026-12-31, 52 cases; round 50's fixes held, and none of 68,641 replayed fairing fixes was refused again): the command-line `architecture` command sized the design at its own delta-v split where the Architecture tab sizes it at the split the optimiser finds, so the two disagreed (Ariane 64, 770,157 against 762,956 kg); it now uses the optimiser's split and says so. Closing the window or the browser tab with changes not saved now asks first, as New and Open already did.
- **Review round 50, fixed** (2026-12-31; round 49's fixes held, two causes of a traceback found): a tank material not in the library raised a bare KeyError on sizing, saving and opening the design; it is refused naming the field, with a one-click *Use* for each library material, and a design file that names one still opens, showing its own name, so it can be fixed there. The trade sweep's misspelt-path refusal reached the page as a crash and is now a message, without an example path that fitted no other case. The fairing check refused its own *shrink the envelope* and *widen the fairing* fixes by floating-point rounding (6.4 + 2 x 0.1 > 6.6), 10-12 % of them; it now compares with a tolerance. A fix that names a propellant combination or a database engine writes what picking it from the dropdown writes (fuel, oxidiser and mixture ratio, or the engine's figures); "Use HTP-90/RP-1" alone was refused next for the stage's LOX. A search result scrolls to the match on its own line, not the first in its section; an escaped pipe in a table cell stays in the result line; a sweep's note counts the cases refused before sizing as *not sized*.
- **Review round 49, fixed** (2026-12-31, 59 cases on the documentation viewer and round 48's fixes, none crashed; no path outside the documents could be read): the viewer's table headers were white on pale grey in light mode and are now in the text colour; a search result in a section with a code block landed on the wrong section, as `#` comment lines in code were taken for headings; a search result's number now counts the lines that hold every word (the changelog came first for nearly anything) and a document whose title holds the words comes first; result lines lose their Markdown; blocks indented by four spaces are code (three formulas in ACCURACY.md and SHARED_ENGINE.md ran into the text); `\|` shows `|`; the desktop app reads the documents from beside `MERLIN.exe` even when `MERLIN_HOME` points its data elsewhere, and a viewer that cannot open says so inside itself; the selected document in dark mode is 4.5:1 or more; the README says the documents can be read in the app. A grid trade sweep over a misspelt path is refused before any sizing, naming the path, where every case used to fail alike; one at a time, the path's own cases fail and the rest are kept, as before.
- **The documentation inside the app** (asked for 2026-12-31): a **Docs** button with a book icon in the header opens a viewer with the README, the licence and every document in `docs/` (the KSP flight logs included, with their plots), grouped as *Start here*, *Documentation*, *Measured data (generated)* and *KSP flights*. A search box finds every word typed across all of them, lists the lines that match and marks them in the document; links between documents open in the viewer, a heading link scrolls to it, **Back** returns to where you were, and web links open in the system browser. The Markdown is converted by `docs_viewer.py`, which escapes everything and refuses any file that is not one of the documents. The User Manual's contents link to 7.4b, broken since the heading was renamed, now goes to it.

- **Review round 48, fixed** (2026-12-31): a trade sweep, and Compare designs, sized each case at the design's own split while the design asks for the split optimiser (408,203 kg against the Size button's 395,803 kg for the same case); each case is now sized as the Size button sizes it, and the notes say so. The GMAT panel's orbit says it is the two-body orbit GMAT is given, beside the Summary's, which counts the Earth's bulge. The README no longer quotes a parameter count that held for one stage count.
- **Review round 47** (2026-12-31, a regression pass over rounds 41-46): no regressions and no new defect; every mass sized earlier in the night came out the same to the kilogram. Two nits fixed: the fairing fixes are rounded to the centimetre, so their labels read "5.21 m" and are the value set, and the Summary's control row points at the Checks sub-tab, where its notes are.
- **Review round 46, fixed** (2026-12-31): the control checks added in round 45 flagged 16 of the 20 check vehicles that reach orbit, all of which fly; they are now notes that say they are Edberg & Costa's rules of thumb, met by few real vehicles in this model, which steers with the core's gimbal alone in the worst-case gust. Strap-ons that land have their own section in the report, and the workbook's dashboard carries the landing propellant and hardware of a first stage or boosters that land; its loss line no longer says the losses are user estimates. A fix's label names the value it sets, an adapter many times its payload is said in times, not a seven-digit percentage, and the delta-v split row shows its % unit.
- **Review round 45, fixed** (2026-12-31, a new user's first hour): the split optimiser's note over a design whose splits all broke an input check or a tank's geometry said "a vehicle that cannot fly this mission" beside a Summary that said it reaches orbit; it now names the check or the geometry as the cause and counts "in 67 of the 201 splits tried". Edberg & Costa's control checks that fail on the Stability tab are warnings on the Checks tab and in the report, and the Summary's control row says what it fails. A new design points at the engine length and nozzle exit it keeps from the default. "This vehicle needs the delta-v spread over more stages" offers another stage as a button, and names the Isp when that is what is far too low. An orbit below 120 km is refused with 200 km offered; a latitude past the pole is offered the highest one that reaches the orbit's inclination, not 90 deg. The put-back button shows its value with its unit, and the split's boxes are numbered for a screen reader.
- **Review round 44, fixed** (2026-12-31): switching a stage's type or the strap-on kind there and back borrowed a part from a donor (Ariane 64's P120C came back as 17-tonne strap-ons, Electron's stage 2 at 58 t, Vega's P80 as a generic motor); like the stage count, each shape control now offers back the design you had, with its own parts. More results that were typed by hand are generated: the manual's architecture example (779,654 kg against 770,157 kg today), its accuracy summary (Vega quoted at +0.5 %, +37.7 % in the record) and the SLS length in ACCURACY.md. The command line refuses a folder, a file that is not YAML, or YAML with a syntax error in one line with the line number. Every input field carries its name for a screen reader. Group folders, saved design files and saved comparisons keep letters of any alphabet, and two names that come to one file name no longer share it; library names say they take A-Z.
- **Review round 43, fixed** (2026-12-31): the user manual's worked numbers for the default design (the thrust-to-weight table, picking a real engine, the closed-form staging optimum) were typed by hand and had gone stale (397,246 kg against 396,672 kg); `tools/measure_manual_examples.py` measures them into `docs/MANUAL_EXAMPLES_DATA.md` and the manual shows them from there, and the engine paragraph now says what the pick does today. The validation cases gave the engine's source for each stage's diameter: each diameter now cites a source that gives it, keeps the one set before (which `stage_common` had overwritten on Vega's AVUM, Vega C's AVUM+, Delta II, Centaur and Ariane 5), or says that no source is recorded yet and is marked assumed (Saturn V's S-II and S-IVB, Delta IV Heavy, H-IIA, H3, Long March 12, SLS's ICPS); no value changed. The workbook and the method register no longer say MERLIN has no trajectory, loads, stability, recovery or throttling. The command line refuses a design file that does not exist in words. Taking the stage count down and back up offers the design you had back, with its own stages. A draft's Save tooltip no longer calls it a shipped file, and a saved comparison's path is shown with forward slashes.
- **Review round 42, fixed** (2026-12-31): Save, pressed just after a change while the preview was still reading the file, failed 2 times in 3 with a raw PermissionError and left a .part file behind; it waits a moment for the file, and otherwise says in words that the file is in use and was not changed. A parameter sweep's result no longer comes back folded away. Saving a comparison under a name already saved asks before replacing it. Poster options that do not exist, sent to the API, are refused by name. A decimal comma typed for a number ("3,1") is refused with "Set it to 3.1" rather than guessed, and the refusal reads "it is a number, in m".
- **Review round 41, fixed** (2026-12-31, the whole program): Edberg & Costa's simple and k1/k2 loss forms, whose losses and burn times can feed each other and run away (CZ-12), are refused with the runaway named and "Use Edberg & Costa's loss formula" offered, where the split optimiser crashed with an OverflowError and the refusal printed a 143-digit mass ratio; text where a number belongs ("abc" for a diameter, sent or written in the file) is refused naming the input, with the design's own value offered back, and a number written as text is read; the Open dialog, opened before the design list has arrived, says it is loading and fills in when it comes; the fixes of an orbit or launch-site refusal (GTO with no apogee, an inclination below the site's latitude) are sized and flown like the others; on a vehicle that misses its orbit, the fixes of its other issues say so; the trust box says "with the same method" when the losses differ and calls the design's own "losses you gave"; the library dialog's title names all it holds.
- **The Summary's "How far to trust this" names the losses** (asked 2026-12-30; review/REVIEW_40.md T1): it says which loss model the design uses and which the listed vehicles were sized with, and marks with * the vehicles sized with other losses than most (Saturn V, SLS and Pegasus XL use the losses given in their files). Before, every loss model but the simulated flight was called Edberg & Costa's formula.
- **Review rounds 37-39, fixed** (2026-12-30): a refusal's fixes that size are also flown, on a sizing refusal and on a refusal of the inputs, and their notes say whether the vehicle reaches orbit (Epsilon's width fix came back down while its note said "it sizes"); a chained fix is named after the value it applies; strap-ons of under a kilonewton no longer crash the thrust fix; Stop ends a sizing still waiting for another; the live preview no longer waits out a long sizing, and redraws when it ends; odd job ids are refused in words; a reused token keeps the earlier result's figures; the preview's stage labels no longer overlap (Vega's stages 3 and 4).
- **The validation cases fly their real engines where the engine database has them** (asked 2026-12-29): Ariane 5 ECA (Vulcain 2, HM7B), Atlas V 551 (RD-180), Delta II (RS-27A), Delta IV Heavy (RS-68A, RL10B-2), Electron stage 1 (Rutherford), Falcon 9 (Merlin 1D, Merlin 1D Vacuum), H-IIA (LE-7A, LE-5B), Soyuz 2.1b (RD-108A, RD-0124), Saturn V (F-1, J-2) and SLS (RS-25, RL10B-2). Each case keeps its own sourced thrust and Isp, which win over the database row; the engine's published dry mass replaces the Edberg & Costa mass estimate, or an assumed mass, where the row has one. Stages whose exact engine is not in the database (Atlas V's RL10A-4-2, Titan II's -5/-7 engines, Ariane 6, H3, Electron's vacuum Rutherford, Delta II's AJ10-118K) and every solid motor and strap-on keep their typed figures. The database row "SSME 109%" is now called **RS-25**.
  - *Two sets of check cases* (asked 2026-12-29): a case that flies a published engine or motor mass no longer tests MERLIN's own estimate of it, so each of the ten cases where the real engines change a mass is also written with MERLIN's estimates, to `validation/estimates/`. Both are measured (`tools/measure_accuracy_record.py`); `docs/ACCURACY.md` shows them as *With real engines* (the headline) and *With MERLIN's engine and motor estimates*, and the Open dialog lists the second set as *Check cases: MERLIN engine and motor estimates*.
- **A long sizing shows what it is doing and can be stopped; the fixes of an optimised design are sized** (asked 2026-12-29, review/REVIEW_35.md N3, REVIEW_36.md K1 and R2):
  - *Size runs in the background.* The status line says what is running (the split search, the fixes being checked, the orbit check), for how long, and how many sizings and flights it has done, and a **Stop** button ends it and keeps the last result. There is no time limit: the split and thrust-to-weight search on the simulated flight can run past 10 minutes on a vehicle with strap-ons.
  - *A refusal on a design whose split optimiser is on has its fixes sized*, at the split that was sized, so the next stage's fix of the same kind is taken on (Epsilon at 300 kg: "Make this stage no wider than 1.079 m" now widens stage 2's limit too), and each one that sizes is sized again with the optimiser on, as the button will size it.
  - *A landing stage 1 that cannot close from its split*: where its strap-ons alone bring it past the speed a landing stage is dropped at, the refusal says so and offers no split fixes; the delta-v share it offers is never below what the strap-ons give; and "Let MERLIN find a split that lands" is flown before it is offered.
- **Strap-on boosters that land** (asked 2026-12-26: Falcon Heavy's side boosters land while its core is thrown away, and the GUI had no way to land a booster). Liquid boosters get a *Recovery and landing* fold on the Boosters tab (`boosters.recovery`, method M128, SUPPLEMENTARY), the same settings as a stage's: a ship or back to the launch site, the descent propellant simulated, a share or a mass you give, legs, grid fins and the reserve. What each booster keeps comes out of its load, as Falcon Heavy's side boosters do: it burns less, for a shorter time at the same thrust, and is dropped slower. One booster per group is flown down from where the ascent drops it. The Recovery tab, the Summary and the preview show them; a solid booster is refused, with *Throw the boosters away* and *Use liquid boosters*.
  - *New example: Falcon Heavy, side boosters land (Jupiter 3)*, from `tools/make_falcon_heavy_example.py`: 9,200 kg (Everyday Astronaut), Falcon 9's stages frozen at their published figures, the core throttled to 0.378 from 10 s, worked out from SpaceX's timeline for the Roman launch (boosters off at 2:24, core at 3:51). Without that throttle, or with the core sized rather than frozen, the boosters were dropped at 2.6 to 3.5 km/s and none could fly back. The orbit asked is a standard GTO (assumed), less than the flight's GTO-1000. `docs/RECOVERY.md` sets its booster flight beside SpaceX's timeline.
  - *Falcon Heavy (expendable) is frozen too*, as the landing example (asked 2026-12-26), so both describe the same hardware. It was sized, and grew to carry SpaceX's 63.8 t to LEO; frozen at Falcon 9's figures and throttled the same way, it is refused as short of that orbit and offered the payload it lifts, about a quarter less (`docs/RECOVERY.md`, generated).
  - *BOOSTBURN counts the core's throttled burn.* It compared the core's full-flow burn time, so a core throttled to outlast its boosters by 87 s was refused as lasting 148 s against their 148 s.
- **The Open dialog: no two designs share a name, and the COMBO cases are examples** (asked 2026-12-26). `examples/example_engine_database.yaml` carried `example_design.yaml`'s name and description, so the list showed *EXAMPLE-TSTO-LOX-RP1-10t-LEO* twice; it is now *EXAMPLE-TSTO-RD180-RL10-10t-LEO*, "Real engines from the database: RD-180 first stage, RL10C-1 upper stage". The five `validation/combo_*` cases, one illustrative vehicle per propellant pair, were listed under *Check cases (real vehicles)*; they are listed under *Examples* now. The files stay in `validation/`, because the validation run scores them as a trend. A test fails if two designs share a name again.
- **The open items of review rounds 18-25, fixed** (asked 2026-12-26):
  - *A refusal at a field you changed offers your design's own value back*, first: *Put back 340 s, the design's own*. An Isp of 0 had only *Pick a real engine*, with no value.
  - *A refusal with no fix of its own tries undoing your changes*, a block at a time (the launch site's name and latitude together, the orbit's type and inclination together), and offers the undos that size, within 120 s (assumed). If none does on its own, it offers *Undo all your changes (the design as saved)*, when that sizes. Saturn V landing on 5 t of user propellant gets two undos that size; Delta IV Heavy sent to GEO from 89.9° N gets the design as saved (714.2 t, which still breaks its own BOOSTBURN).
  - *Strap-ons too big for their core get "Smaller boosters"*: the load the core can outlast, with the diameter and burn time scaled as the cube root of the load (the thrust following, when the boosters are set by their thrust), sized before it is offered; up to ten smaller loads are tried. The load on its own kept a 2.68 m casing with no barrel left between its domes and a 120 s burn the core still had to outlast. On the solid smallsat with Soyuz 2.1b's strap-ons (open since round 18), all three review cases now get a fix that sizes; before, none did.
  - *The HTP example takes a propellant fix and a chamber pressure.* An unknown combination on a stage with a database engine is offered only the combinations that engine burns; a combination that clashes with the engine is refused at the combination, offering the engine's own and *Clear the combination*, where *Use HTP-90* wrote an oxidiser entry that stage does not have. `engine.chamber_pressure_Pa` can be set on an engine that takes it from the database, and the design's value replaces the row's.
  - *Sensitivity shows its progress and can be stopped.* The studies run in the background, and the tab says which case of how many is running, the time so far and about how long is left at the pace so far, with a *Cancel* button that stops them between two cases. On `falcon9_recovered`, which flies simulated losses with a landing, each case takes about 20 s: the studies took 974 s and the upper-stage comparison 98 s, after a 19 s sizing (measured 2026-12-26), where the review's request was cut off at 600 s with only a spinner shown. The cases are not made cheaper: holding the landing fixed across them would change the answers.
  - *A chamber pressure of exactly 0 is refused as too low* (ENGPC, with its fixes), not read as blank and refused by the gimbal-mass rule.
  - *The gust is described as it works*: a design's gust above zero replaces the one a profile file declares, and zero keeps the file's. A `steady` profile always has a gust, so data that already contains it should be declared `gust_envelope`. The user manual had said the file's header beats the design's setting, which since round 23 is true of the kind only.
- **Twenty-fifth review (review/REVIEW_25.md, 73 of 100 cases: 36 sized, 37 refused, none crashed, 536 exports all good):** the round-24 fixes hold; the chamber-pressure refusal gives the pressure in bar, as its limit. *Open, small:* a chamber pressure of exactly 0 is read as blank and refused by the gimbal-mass rule instead; an Isp of 0 offers only "Pick a real engine", which has no value; one diverged Delta IV Heavy case has no fix.
- **Twenty-fourth review (review/REVIEW_24.md, 80 of 100 cases: 32 sized, 45 refused, 2 not converged as meant, 1 crashed, 506 exports all good), and what it found fixed:** a negative chamber pressure is refused (ENGPC), where -1 Pa reached the split optimiser and came back as a Python trace; "Expander-Bleed" offers "Use 'expander_bleed'". *Open:* the HTP example cannot take a propellant-combination fix or a chamber-pressure override, as its stage has no oxidizer or chamber_pressure_Pa entry to write; five strap-on refusals have no fix that sizes, three of them the solid smallsat with liquid boosters (open since round 18); a design cannot ask for no gust on top of a wind file that declares one, since 0 means "the file's gust".
- **Twenty-third review (review/REVIEW_23.md, 93 of 100 cases: 42 sized, 50 refused, 1 not converged, none crashed, 640 exports all good), and what it found fixed:** a gust the design gives now wins over a wind file's own declaration (the example sounding's 9 m/s replaced 0 and 20 m/s alike, so the flight loads never moved with the gust typed); the file's kind still wins; a chamber pressure under 2 bar (assumed) is refused, since 0.1 bar ran a stage away to a 4.2 km vehicle; a sizing that stops at its iteration limit or stalls past 2 × 10^7 kg or under a 0.1 % payload fraction says it diverged; an unknown power cycle offers its own lower-case spelling where that is a cycle. *Open:* on the HTP example the second step of the combination chain writes an oxidiser entry that design does not have; Atlas V 551 with an unbuildable stage-2 tank has no fix.
- **Twenty-second review (review/REVIEW_22.md, 100 cases: 59 sized, 41 refused, none crashed, 757 exports all good), and what it found fixed:** a wind profile file that cannot be read is refused at its field with Edberg & Costa's profile as the fix (it was accepted, and the loads skipped with a line on the server console only); the combinations offered for an unknown one put the stage's own fuel and oxidiser first (LOX/RP-1 for an RP-1 stage was left out); "Use 8.5 % of the ascent propellant" sets the fraction too, where it set only the method; "Two boosters" for none lights them on the ground; an SSO launched from too far north offers only the latitude, since it does not read the inclination. *Open:* with a wind file the gust moves no reported load when ground wind governs (only the governing case is returned); Saturn V landing with a user propellant diverges with no fix; the solid smallsat with liquid boosters.
- **Twenty-first review (review/REVIEW_21.md, 100 cases: 52 sized, 44 refused, 2 crashed, 1 timed out, 493 exports all good), and what it found fixed:** a propellant combination not in the library (or removed from it) is refused at its field with the library's combinations as fixes, not a Python trace; a tank mass fraction above 0.5 (assumed) is refused, since 1.5 ran the sizing away; the wind kind and gust, which only a profile read from a file uses, are said to be unread under Edberg & Costa's built-in envelope (WINDUNREAD; the loads were the same for every setting); the cost year can be set on a design without one; a library propellant may boil up to 1,000 K (kerosene's 450-540 K was refused), and one that boils above the loading temperature no longer shrinks its tank; a site too far north for the inclination also offers the latitude that reaches it (an SSO does not read the inclination it was offered); aggregate structure with strap-ons offers the itemised build-up; a landing fraction that leaves no usable propellant offers the usual 8.5 % or an expendable stage; the runaway message says the mass shown is the last iteration under 10^8 kg; "is not an oxidiser"; the pitch-programme notes no longer say the speed was bought with loads that did not change. *Open:* the sensitivity analysis on falcon9_recovered took over 600 s; Saturn V landing with a user propellant diverges with no fix.
- **Twentieth review (review/REVIEW_20.md, 100 cases: 56 sized, 44 refused, none crashed, 705 exports all good), and what it found fixed:** a converged sizing past 2 × 10^7 kg, or with a payload fraction under 0.1 % (assumed; Scout G-1, the lowest of the real vehicles, is 0.87 %), is diverged: three fix chains came back "sized" at 12-19 million kg for 4-10 t payloads, at lift-off T/W 0.06; the iterations themselves stop only past 10^8 kg, since a first guess can pass 2 × 10^7 kg on its way down (SLS Block 1). "Use 'air'" for a misspelt launched-from value, and "Dropped from an aircraft", now carry the release point and losses an air launch needs: the fix check had taken "Launch from the ground instead" after them, so the button for "Air" launched from the ground. A table of zeros with the engines off is said too. LOX as a fuel, or the same propellant twice, offers the usual propellants of the role. A wind setting on a design without a wind block creates the block (example_boosters). Pitch programme: a probe whose ascent does not close no longer keeps a limit in the search, so Pegasus XL's q·alpha limit is set aside and named, and it gets an answer (+332 m/s, +96 kg on the vehicle as built).
- **Nineteenth review (review/REVIEW_19.md, 100 cases: 52 sized, 48 refused, none crashed, 628 exports all good), and what it found fixed:** a sizing past 2 × 10^7 kg (20,000 t, assumed; it was 10^8 kg) is diverged, since a fix chain came back "sized" at 6.7 × 10^7 kg with a lift-off T/W of 0.02; `launched_from` must be ground or air (a capital "Air" was read as a ground launch, LAUNCHFROM); choosing air on a ground design offers one click for the whole air launch (Pegasus XL's 11,900 m, 242 m/s and simulated losses), where each fix cleared one of three refusals; the offered release speed is Pegasus XL's 242 m/s, not 240; the release flight-path angle is checked (−10 to 45 deg, assumed), and so is a negative fairing radial clearance; a drag table of zeros is said (DRAGZERO); a landing with a propellant fraction of 0 is refused; a fix that sizes a vehicle still breaking a check says which ("checked: it sizes, but still breaks TWLIFT"); GMAT names a perigee under the ground as such. Pitch programme: a set-aside limit is quoted as the limit, not as a held flight's value (two baselines read in one set of notes); the payload is priced against the limits the search used, and its absence explained; an optimum that loses payload is said to; limits a design does not set are named. *Open:* the booster fixes on the solid smallsat with liquid boosters; Firefly Alpha's landing fixes; Pegasus XL finds no programme within its q·alpha limit.
- **The results come in themes** (asked 2026-12-25): a row of themes - Overview (Summary, Checks), Vehicle (Stages, Masses, Geometry, Drawings, Recovery), Performance (Δv budget, Capability, Staging optimum), Flight (Trajectory, Pitch programme, Stability, Internal ballistics), Loads & structure (Loads, Structure, Payload environment), Trades (Compare designs, Sensitivity, Uncertainty), Programme (Cost), Outputs (Vehicle Poster, Report) - and under it the chosen theme's tabs, where there was one row of up to 21. A theme remembers the tab last open in it.
- **The Pitch programme tab is no longer empty on solid vehicles** (asked 2026-12-25, Scout G-1 and Minotaur I). Their axial load near burnout (20.2 g against a 15 g limit on Scout) breaks the design's limit whatever the steering, since a solid motor cannot throttle, so the search found nothing and the tab, which was not given its notes, showed nothing. A limit broken by every programme from the lowest hand-over in the search to the highest is now set aside and named, and the search runs with the others: Scout gains 1 m/s, Minotaur I 11 m/s. The tab shows the search's notes, and why when it finds nothing (Pegasus XL: its q·alpha limit, which not every programme breaks).
- **The drag table is typed in a window, with its curve drawn as you type** (asked 2026-12-25): the table is one row, *Your drag table*, summing up its points, and **Type the table…** (or **Edit the table…**) opens a large window with three columns (Mach, Cd engines on, Cd engines off), takes a block pasted from a spreadsheet, says what is still missing (rising Mach numbers, a Cd in every row), and writes the three inputs on *Use this table*; in dark mode its chart is drawn dark, as the page's other charts are. A table read from a CSV file opens there read-only with its curve (**View the table…**), and *Edit it as my own table* makes it a `table`. No design ships a drag table any more: the Titan II curve sampled as a placeholder, marked as from a published source, is gone from the default design, the examples and the validation cases (it was read by none of them, all flying their geometry), so *Your own table* starts empty and is refused until filled; choosing the CSV model clears a table that no file gave.
- **Pegasus XL checked against Northrop Grumman's Pegasus User's Guide** (Release 8.2, 2020; the 2010 Release 7.0 and the datasheet agree where they overlap). Wrong, and corrected: every motor's Isp, which Wikipedia had taken from the guide's N s/kg column divided by 10 instead of by g0 (284.6 / 283.8 / 281.7 s for 290.2 / 289.4 / 287.3 s); Minotaur I flies the same Orion 50XL and Orion 38 and carried the same two figures, also corrected; the published length, 16.9 m, not 17.6 m. From the guide where they had been assumed: the payload static envelope (115.3 cm by 213.8 cm, for 0.95 by 1.6 m), with the radial clearance it leaves inside the 127 cm fairing (5.85 cm); the motors' average chamber pressures; the release speed, Mach 0.82 at 11,900 m, 242 m/s (240 assumed); the 67 m/s guidance reserve the performance chart keeps; the fairing's nose length from its drawing (1.22 diameters, 1.4 assumed), its diameter and the Orion 38's. Confirmed: 450 kg to 200 km at 28.5 deg (read off Fig. 3-3), 23,130 kg, the stage masses, thrusts and burn times. As the app sizes it, Pegasus XL goes from −17.3 % to −20.3 % with its own losses and from −25.8 % to −27.2 % simulated; Minotaur I from −14.1 % to −10.7 % with its own losses and from −15.1 % to −18.3 % simulated. On its published masses Pegasus now flies with 227 m/s in hand, where it had 46.
- `docs/TECHNICAL_REPORT.md`, the v0.3 description of the model, is removed (asked 2026-12-25); `git show v1.9.0:docs/TECHNICAL_REPORT.md` has it.
- **The documents show their data's numbers, and a test holds them to it** (asked 2026-12-25: `VALIDATION_REPORT.md` and `VALIDATION_REPORT_DATA.md` disagreed, "otherwise we serve wrong data"). `tools/doc_tables.py` writes every results table in README, ACCURACY, VALIDATION_REPORT, ASCENT, DRAG, CEA and the user manual from the tracked data file it reports, and every result written in a sentence that is marked as one (`<!--v:NAME-->…<!--/v-->`); `tests/test_doc_tables.py` fails when any differs, and every tool that writes such a data file refreshes them. What was out of date when this was built: every table of `VALIDATION_REPORT.md`, still v0.3's (its v0.3 analysis was taken out; `git show v1.9.0:docs/VALIDATION_REPORT.md` has it); ACCURACY's headline (14.2 % and 14.1 % at the median, liquid and solid, not 13.2 % and 11.5 %) and its per-vehicle attribution, from 2026-12-18 (Vega C −21.2 %, not +4.6 %); the speeds in hand ASCENT quotes; DRAG's sized designs (Falcon 9's drag loss 60 m/s, not 33); CEA's whole-vehicle tables; and the pinned-architecture table, which the user manual and ACCURACY gave differently (now measured by `tools/measure_pinned_architecture.py`). New tracked data files: `docs/ERROR_ATTRIBUTION_DATA.md` (`tools/attribute_error.py`), `docs/SIMULATED_LOSSES_DATA.md` (`tools/measure_simulated_losses.py`), `docs/PINNED_ARCHITECTURE_DATA.md`. GMAT's tables stay dated records of runs in GMAT, which no data file here holds.
- **Ground or air launch is a choice in the Launch site fold** (asked 2026-12-25): *Launched from*, a pad or *Dropped from an aircraft* (`launch_site.launched_from`), with the release altitude, speed and flight path angle under it, shown only for an air launch. It is the fold's first field, as it governs the rest. A new design could not reach them before, and Pegasus XL showed them under *Payload*. Empty ones are asked for, with Pegasus XL's release as the one-click value and *Launch from the ground instead*; a file without the choice is air-launched when it has an `air_launch` block, as before. With simulated losses the warning now says the flight starts at the release point, so its benefit is in the losses. The default design flown with simulated losses: 349.1 t from the ground, 298.7 t dropped at 11,900 m and 240 m/s.
- **Eighteenth review (review/REVIEW_18.md, 71 of 100 cases before the deadline: 28 sized, 43 refused, none crashed), and what it found fixed:** a sizing whose lift-off mass passes 10^8 kg (100,000 t, assumed) is taken to have diverged; the limit was 10^10 kg, and fix chains came back "sized" at 7.9-9.4 × 10^9 kg (Ariane 5 ECA at a 90 % stage-1 share, a frozen stage in REVIEW_16); a recovery input the chosen method does not read is not checked (-5 kg left under *simulated* refused the fix that chose it). *Open:* on the solid smallsat with liquid boosters the booster fixes repeat their refusal.
- **Seventeenth review (review/REVIEW_17.md, 50 of 100 cases before the deadline: 19 sized, 31 refused, none crashed), and what it found fixed:** *Give stage 1 X %* is not offered when it is the share the stage already has (at the 90 % ceiling it offered itself again, Ariane 5 ECA); a recovery input with no usual value offers *Simulate the landing instead* rather than *Leave it blank*, which the method then refused; the recovery propellant fraction is at most 0.5 (assumed; 1.0 left no usable propellant, with no fix); a solid motor's thrust input that the thrust mode does not read is no longer checked (it blocked *From burn time instead*). *Open:* Firefly Alpha's landing fixes all repeat a diverging ascent whose cause is the vehicle's thrust; `example_boosters` has no wind block, so its gust cannot be set; the nearest-name engine fix does not filter by propellant.
- **Sixteenth review (review/REVIEW_16.md, 100 cases: 53 sized, 47 refused, none crashed, 672 exports all good), and what it found fixed:** an unknown engine or motor name points at its row and offers the nearest names in the database and *Name no engine*; a solid motor's thrust inputs must be above 0 (a T/W of -1 was accepted); with one stage left open by frozen ones, the orbit miss no longer offers the split search on the simulated flight (applied, it came back as a 9.4 × 10^9 kg vehicle); the air-launch release is range-checked, above 0 and at most 25 km and 900 m/s (assumed), with Pegasus XL's 11.9 km and 240 m/s as fixes; `example_solid_smallsat`'s loading margin no longer reads "None". *Open:* the fix check does not chain Falcon Heavy's and Ariane 62's share steps into one button within its 15 s budget.
- **Fifteenth review (review/REVIEW_15.md, 100 cases: 43 sized, 56 refused, 1 crashed), and what it found fixed:** an engine or motor name not in the database is refused with its message, not a Python trace; an ignition T/W of 0 or less is refused at its field (TWZERO, with 1.3 for stage 1 or 0.8 above it, assumed), where it had been refused later as "the strap-on boosters alone..." on vehicles with none; `/api/compare_designs` refuses a parameter id it does not know instead of returning nothing; *Give stage 1 X % of the delta-v* for "the boosters give this stage more than its share" now aims past the limit's own rise (LIMIT_FOLLOWS = 0.5, assumed from one measurement of 0.53): Delta IV Heavy (case 39) now clears in one step at 67.2 %, 688.5 t, where it took two; Falcon Heavy with two 2.4 MN boosters (case 74) still takes three (47 → 60 → 64 %), as its limit rises faster.
- **Fourteenth review (review/REVIEW_14.md, 100 cases: 47 sized, 53 refused, none crashed), and what it found fixed:** a csv drag model with no file loaded flies the table in its fields, as asked, and now says so (DRAGCSV, a warning with *Use the drag from this vehicle's geometry*); a `Cd_off` column is read as engines off; a design with no adapter-method entry gets the row, so *Mass I give* can be chosen; a landing refusal with no values to apply (an unburned fraction that leaves no usable propellant, an ascent time that diverges) now offers *Land on a ship*, *Use 8.5 % of the ascent propellant* and *Make the stage expendable*; the landing search, when the offered split is refused because the strap-ons already give stage 1 more, tries shares stepping up to the design's own; the PAFUSER fix is the automatic method's value (Electron 30 kg, not 65), and an adapter more than 10 times the payload (assumed bound) is refused; the failed-sample note reads *under 0.1 %* and *None of the N samples sized*; the engines-off table sits under the engines-on one. *Measured and left:* on Atlas V and Delta IV Heavy no split from the offered 34 % up to the design's own lands its core on a ship, so the search is refused there; the H3 and Falcon Heavy ascent-time divergence with a landing core stays open, now with the landing fixes offered.
- **"Let MERLIN find a split that lands" works on a core with strap-ons** (REVIEW_12 B3). When the design's own split cannot land, the search now starts from the landing flown at the split the refusal offers ("Give stage 1 X %"), not from the first guess, which was 2.7 times the landing propellant the core of `example_boosters` burns coming back to the site. Measured 2026-12-25 on that case: refused at all 201 splits before; now it lands at 29.1 % / 70.9 %, 534.7 t (a typed 28 % gives 539.0 t), in 176 s.
- *Total delta-v required (override)* is the last row of the Orbit fold.
- **Payload adapter mass is a method, *Mass I give*** (asked 2026-12-25): choosing it in *Payload adapter mass method* brings in the mass row, as a tank's *Mass I give* does; under the other methods the mass is not read. With no mass it is refused (PAFUSER), offered the Table 8.8 value for the payload. A file that gives a mass and names no method is read as before. No shipped design sets an adapter mass, so no result moves.
- **Total delta-v required (override)** is in the *Orbit* fold; *Payload and orbit* is now *Payload*.
- **Drag tables say engines on and engines off**; a CSV drag model with a table already in its fields flies it, file or not (refused before, though the table was in view); with no table at all it is refused at the load row.
- **The CSV drag table is a choice in the drag model dropdown** (asked 2026-12-25): *A table of Cd against Mach from a CSV file* (`drag_model: csv`) brings in a **CSV file** row with a *Load a CSV file…* button, as *Your own table* brings in its table rows; the file's values go into `mach_table` and `cd_table`, its name into `csv_file`. With no table at all, it is refused at that row. Before, the loader was a link beside the dropdown.
- **The payload adapter's inputs are in one fold**, *Payload adapter* on the Vehicle & fairing tab (reported 2026-12-25): its mass had been under Mission, its mass method and height under Vehicle. The design file is unchanged; the mass row is labelled *(empty: from the method)*.
- **Uncertainty: the share of samples that did not size is said beside the percentiles** (the owner's choice, 2026-12-25). The percentiles stay those of the samples that sized; when any did not, the Uncertainty tab, the report and the command line say, for example, *12 % of samples did not size (24 of 200). The percentiles are of the 176 that did*. Before, the count was a row in the table and the report, with no share and nothing beside the percentiles.

- **Thirteenth review (review/REVIEW_13.md, 34 cases before the deadline: 11 converged, 23 refused, none crashed):** a
  fixed allocation replaced by the split optimiser is now said in the optimiser's own Summary line too (the warning
  alone went unseen); a tank wider than its stage is offered *Tanks as wide as the stage* and *Widen the stage*.
  *Still open from it:* seven fixes that are refused again without a note (a fairing narrower than the top stage, an
  inclination below the site latitude, latitude -95, pressure feed with pump tank methods, an over-wide tank), and
  refusals with no fix for an unknown propellant, an Isp of 0 and a tank barrel shorter than its shared bulkhead.

- **Twelfth review (review/REVIEW_12.md, 90 cases: 54 converged, 32 refused, 4 crashed through the API only), and what
  it found fixed:** compare-designs takes plain paths; the uncertainty sample count is a whole number from 2 to 5,000
  ('many' raised, 0 ran 200, -5 ran nothing); a bad stage index on the stage-type route is refused; a fixed delta-v
  allocation replaced by the split optimiser is said (OPTFIXED, with a button to use the fixed values); the strap-on
  'fraction instead' fix sets a fraction (0.12, assumed) as well as the method; the tank-relation refusal points at a
  library propellant's own tank coefficient; a tank material's joint efficiency is above 0 and at most 1.
  *Still open:* H3 with a stage-1 return to the launch site is refused with an ascent time of 5,322 s and no fix; the
  split search on the simulated flight is refused on vehicles with strap-ons; uncertainty percentiles leave failed
  samples out (the count is reported).

- **Eleventh review (review/REVIEW_11.md, 100 cases on the least-tested designs and side routes: 44 converged, 1 did
  not converge, 48 refused, 7 crashed), and what it found fixed:**
  - *Crashes:* a gimbal method 'user' with no gimbal mass (GIMB, with Table 8.9 or no gimbal as fixes); strap-ons
    sized by an inert fraction with none given (BOOSTINERT, with 0.12, assumed, as the fix); fixed stage delta-v values
    that do not add up to the need, which follows the losses (a refusal offering the last stage the rest, or the same
    proportions as fractions); a bad stage index or type on the stage-type route.
  - *No orbit verdict on a result that did not converge:* a 19,351 t M-V that did not converge had been called
    'reached'.
  - *Library checks* now cover a tank material's safety factor (1 or more), a propellant density's upper bound
    (5,000 kg/m^3, assumed), the solid propellants the vehicle burns, and the reference Isp of a combination a stage
    names.
  - *Rows:* every design gets the atmosphere model and the maximum dynamic pressure rows.

- **Tenth review (review/REVIEW_10.md, 100 designs across the whole app through the GUI's routes: 77 converged, 23
  refused, none crashed; 2,273 export calls without a crash), and what it found fixed:**
  - *Library values* the stages use (a propellant's density, a tank material's allowable stress and density) are numbers
    above 0 (LIBVAL), checked before anything uses them: RP-1 density 'abc' had raised a raw TypeError. The fix puts
    the shipped value back.
  - *Fixes checked with the optimiser on:* a refusal of the inputs now has its fixes checked against the input checks
    on the 36 of 38 shipped designs that use the split optimiser (they went out unchecked; two unknown cycles gave four
    buttons, none of which passed). Their notes say they were checked against the inputs, not sized.
  - *Wind and cost year:* an unknown wind kind, a negative gust (WIND) and a cost year outside 1960-2100 (COSTYEAR)
    are refused; the Cost tab no longer turns a year of 0 into 2010 silently.
  - *CSV drag tables:* a column named exactly Mach wins (a m/s column was read as Mach), a total Cd is preferred to its
    parts, a lone power-off column is said, a blank power-off cell drops that table instead of refusing the file, and
    headerless decimal commas get the decimal-comma message. Every design gets the power-off drag row.
  - *Messages:* the tank-method refusal names the tank and lists the methods (user_mass among them); the ballistics
    note says it covers solid stages, not strap-on boosters; the wind route says to run the loads analysis first.

- **Ninth review (review/REVIEW_9.md, 100 designs: 70 converged, 29 refused, 1 crashed), and what it found fixed:**
  - *Length limits:* text such as `12,5` crashed the sizing, 0 was ignored and -5 reported 'over its -5 m limit'.
    All three limits are now numbers above 0 or empty (LENLIMIT, with *Set it to 12.5 m* and *No limit*), and the
    empty rows are typed as numbers. A booster limit no longer stops the split optimiser (no split can change a
    booster's length; Delta II had grown from 222.5 to 281.4 t); a search stopped by a stage or vehicle limit says so
    instead of 'cannot fly this mission'. When no wider stage or booster fits, the refusal says why (domes leave no
    barrel, or a wider solid stage is longer as its skirts and interstage grow).
  - *Drag:* a Cd above 10 (assumed ceiling) is refused in the CSV reader and the drag inputs; 1e10 had sized with no
    orbit verdict and an IndexError from the GMAT export. The CSV reader takes more headers (M_inf, Mach No., cw, CA,
    Drag coeff., quoted names), a power-on/power-off pair (filling the power-off table), Excel's `sep=` line, title
    lines and a units row, and refuses decimal commas in a comma-separated file instead of misreading them. A CSV
    load always replaces the power-off table. The four examples with no aerodynamics block get the drag rows.
  - *Engine database rows* are spelt `stages[N]` like every other, so a database engine's cycle is one row, not two.
  - *Fixes:* two unknown cycles gave a duplicate button, the first setting stage 2 to a gas generator.
  - *Found while fixing:* a second `_num` in validation.py shadowed the formatter, so the ENGDBOVR and ENGDBSKIP
    messages printed True/False instead of the values.

- **A drag table from a CSV file:** *load a CSV table*, beside the drag model, reads Mach and Cd (or Cx) columns,
  with or without a header, comma- or semicolon-separated (decimal commas read), and sets the model to the table. A file
  it cannot read is refused with the row at fault (`drag_csv.py`, `/api/drag_csv`). The geometry drag model's surface
  roughness, nose shape and nose tip bluntness now fold with the assumed values (asked 2026-12-24).
- **Length limits for a vehicle carried in pieces:** each stage's *Maximum stage length* (under the stage's
  Layout) now offers fixes when it is broken: a higher limit, and a wider stage that fits, found by sizing (the default
  design's stage 1 at a 30 m limit: 4.56 m wide, 29.79 m long). The interstage above a stage counts with it, and the
  refusal says so. *Maximum booster length* was offered on the Boosters tab and read by nothing; it is now checked
  (BOOSTLEN) with the same two fixes, and every design with boosters has the row. The vehicle limit (VEHLEN) offers a
  higher limit.
- **Electric pumps are no longer a power-cycle choice**, at the owner's request: their battery and motor masses
  are not in Edberg & Costa. The cycle and its 10-60 bar band are gone from the engine database; the Rutherford row
  keeps its figures with the cycle left blank. A design that still names `electric_pump`, or any cycle the database
  does not know, is refused (CYCLE) with *No power cycle* and *Gas generator* as fixes; before, an unknown cycle
  passed silently. The M56 band list in the method register now matches the database.

- **Review of 1,056 generated designs (review/REVIEW.md), and what it found fixed:**
  - *Every stage frozen:* no second ERROR (DVSUM) beside the verdict; a vehicle whose lift-off T/W is below 1 is said to
    be unable to leave the pad and lifts nothing, and the payload it lifts is capped where its T/W would fall below 1;
    the payload button sets the figure the sentence gives. With simulated losses it settles: the flown loss is now the
    stages' own delta-v less the ideal and the speed in hand, so it no longer depends on the loss sized with (it came
    out at -344 m/s and was refused).
  - *Strap-ons set by thrust:* a misspelt *How to set the booster thrust* is refused instead of ignored, and a thrust
    whose burn would be outside 5-600 s (1 N gave 45 million seconds) is refused with the nearest thrust inside.
  - *One-click fixes that land:* strap-ons stronger than the whole lift-off are offered less strap-on thrust, sized
    before it is offered ("Lift off harder" never landed: 0 of 15). A core that cannot outlast its strap-ons is offered
    a throttle-down while they burn, sized first, and "carry less propellant per booster" is sized too and taken
    further when the worked-out load still leaves the boosters too large (it used to settle, five clicks in, at a load
    that was still refused). An ascent too long for the loss regression names the stage that
    burns long - with strong strap-ons, the core - and offers the T/W for a 400 s burn. A lift-off T/W below the
    minimum is offered the thrust that clears it; a nozzle that does not fit, the stage diameter that fits it; an
    acceleration over the limit, the minimum throttle that holds it. In the GUI, a fix that leaves the next stage (or
    the other tank) with the same refusal takes that one on too, as one button: 54 tank-method refusals named both
    tanks and each fix changed one; a fix that has to go further on the same input is offered at the value that
    sizes. "Let the optimiser choose the split" is no longer offered for a delta-v share refusal: it was refused again
    every time. With every stage frozen, the Summary's orbit check no longer offers a new delta-v split.
  - *Refusals:* an impossible orbit or an unknown launch site reaches the page as a refusal with its fix, not as an
    unknown exception with a traceback. A geostationary orbit type no longer needs its apogee typed. The inclination
    refusal gives the range a site reaches, for southern sites and retrograde orbits too. An unknown site offers the
    nearest names. A bad recovery mode offers ship and return-to-site, not only expendable. A minimum throttle outside
    0-1 is refused.
  - *Messages:* the acceleration warning no longer says throttling is not modelled; the tank-material note is INFO,
    not a warning, so the untouched default design no longer warns about itself (521 of 597 converged results carried
    it). A nozzle exactly as wide as its stage fits. A cost f8 that is not used, or differs from your library's, says
    so. The optimiser says when neither its split nor yours reaches orbit. Every stage offers a database engine, also on
    the four shipped designs whose files predate the field. The stability budget no longer sends Infinity.
  - *Not fixed, measured in the review:* five shipped check cases (Ariane 5 ECA, Delta II 7920, Delta IV Heavy,
    Zhuque-2, Saturn V) do not reach orbit in the Summary's orbit check; the optimiser still gives 3- and 4-stage
    vehicles a first stage of about 6 % on the loss regression; stages added by the stage-count control keep the
    diameter of the stage below.
- **Eighth review, 100 more designs (review/REVIEW_8.md), and the findings left open since the third:** the delta-v
  ceiling refusal ("this vehicle needs the delta-v spread over more stages") offers a worked-out split, each stage at
  no more than 80 % of its own ceiling (assumed margin), where it named the field and set nothing. A booster thrust
  mode spelt in capitals ("Thrust") is the mode it names; it was refused, and its fix switched to the other mode. A
  flight too weak both at lift-off and in an upper stage gets one button for both, first: neither reached orbit alone.
  Still open, measured: the split search offered beside a thrust fix is refused where every split leaves a stage too
  weak (2 of 10); Delta II stays suborbital after its thrust fix; "Set the latitude to 90 deg" is refused next for the
  inclination, and says so. With each design's own optimiser setting, 6 of the 38 shipped designs miss their orbit
  when flown (Ariane 5 ECA, Delta II, Delta IV Heavy, Epsilon, Saturn V, Zhuque-2; 8 with the optimiser off).
- **Seventh review, 100 more designs (review/REVIEW_7.md), and what it found fixed:** a frozen upper stage too weak to
  fly that sets its thrust per engine is offered "Unfreeze stage N and raise each engine to X kN"; the plain unfreeze
  went back to the same thrust and reached orbit 0 times in 4. Where the orbit line offers both a stage's thrust and
  the split search, the thrust comes first: on CZ-12 with the optimiser off it reaches orbit, and the search is refused.
- **Sixth review, 100 more designs (review/REVIEW_6.md), and what it found fixed:**
  - *Drag inputs* are all checked when the design is read (DRAGMODEL), each refusal naming the input that is wrong: a
    constant Cd of 0 or below, a Mach table that does not rise, a missing or negative Cd in a table, a nose bluntness
    outside 0-1, a negative roughness or an unknown nose shape. These sized with no message, or left the orbit check
    without a verdict and crashed the GMAT export, which now also refuses any such error instead of raising.
  - *Engine names:* 33 liquid stages in 19 shipped check cases and examples were labelled "Generic LOX/RP-1 ... engine"
    on stages burning LH2, A-50, UDMH or methane, into the reports and the KSP part names. They are named from their
    own propellants, or after the database engine they name. Labels only: no mass moves.
  - *One-click fixes:* a fix whose sizing returns without converging says so (one came back diverged, 204,633 m long,
    shown as landing). "Unfreeze stage N" on a stage too weak to fly also lights it at a T/W of 0.5: unfrozen, it was
    sized back to the low T/W that left it too weak. Beside the split search, the weakest upper stage below a T/W of
    0.5 is offered more thrust, since the search is refused where every split leaves it too weak (CZ-12).
  - *Wording:* an input on a stage the design does not have is spelt stages[5], not stages.5, and the refusal gives
    the stages there are.
- **Fifth review, 100 more designs (review/REVIEW_5.md), and what it found fixed:**
  - *Crashes:* an input under a block the design does not have (`mission.wind.kind` on a design with no winds) raised
    `KeyError: 'wind'`; it is refused as an unknown input is. A drag table with more Mach points than drag
    coefficients was accepted, then left the orbit check without a verdict and crashed the GMAT export; it is refused
    when the design is read (DRAGMODEL), with "Use the drag from this vehicle's geometry", and the GMAT export turns
    such an error into a refusal.
  - *Missing orbit:* a frozen upper stage too weak to fly is offered more of its frozen thrust, or to be unfrozen, as
    stage 1 is. The thrust fix on a database engine says that the result is no longer that engine. The split optimiser,
    where it is offered, says it is not sized first and is refused when every split leaves a stage too weak (CZ-12).
  - *Pressure feed:* switching a stage to pressure feed raised two refusals, each fix clearing only its own (0 of 10
    sized); each fix now sets both the pressure-vessel method and the least tank pressure, as one button.
- **Fourth review, 100 more designs (review/REVIEW_4.md), and what it found fixed:**
  - *Slow refusals:* checking a refusal's fixes took 148 s and 217 s on two designs, because the fix that optimises
    the split on the simulated flight flies a whole split search. That fix is now offered unchecked, and says so; a fix
    left unchecked when the 15 s for checking runs out says so too ("Make the stage expendable" was refused with no
    note).
  - *Missing orbit with a stage too weak to fly:* the orbit line offered a new split on the simulated flight where an
    upper stage lights below a thrust-to-weight of 0.35 for over 10 minutes (or the lift-off T/W is below 1.05); it was
    refused in 7 of 7. It now offers that stage's thrust (an ignition T/W of 0.5, assumed and not sized first, which its
    note says) or the lift-off thrust, and gives the flight's own reason why it did not close. Its sentences start in
    capitals.
- **Third review, 200 more designs (review/REVIEW_3.md), and what it found fixed:**
  - *A solid top stage with the taper kept on it* (`fairing.boattail: stage`) lost the taper's mass when the stage is
    sized by a published stage-level relation (Kibbey): the vehicle came out 0.4-5.7 % lighter than with the taper on
    the fairing (6 of 6 pairs). The cone is now added beside the relation, which never held one. No shipped design keeps
    the taper on the stage, and before 2026-12-24 every wider fairing on such a stage lost it.
  - *One-click fixes:* a fix taken further that still does not size is labelled with the value it sets ("Shorten the
    booster burn to 108 s (taken further)" set 144 s). A fix that turns the split optimiser on is checked with the
    optimiser's split, as the sizing uses it: "Let MERLIN find a split that lands" was marked as not clearing the
    refusal and sized in 2 of 2.
  - *Wider fairing:* the note that the fairing tapers down to the stage is INFO, not a warning. It stood on 15 of the 38
    shipped designs with nothing to fix, and the fix offered when the taper is kept on the stage sized but left it there.
  - *Missing orbit when flown* is now a line on the Checks tab (ORBITMISS: an ERROR out of orbit, a WARNING in orbit
    but short of the target), with the Summary's fix, a split optimised on the simulated flight. The Summary said so
    and the Checks tab did not: shipped Epsilon sized short of orbit with no error there.
- **Second review, 500 more designs (review/REVIEW_2.md), and what it found fixed:**
  - *Crashes:* the delta-v ceiling refusal crashed the GUI's fix check ("KeyError: 'value'") on every multi-stage
    vehicle with the optimiser off, so the page showed a traceback; it now shows the refusal. A vehicle longer than about
    830 m sized and then could not be drawn (matplotlib's 65,536-pixel limit); the drawing is now capped in size.
  - *Every stage frozen:* with simulated losses, "Set the payload to X kg" left the vehicle 48-64 m/s short (4 of 7):
    the search held the losses of the payload asked for. The figure is now flown with its own losses.
  - *A frozen first stage* below the lift-off T/W was offered a T/W or engine thrust it ignores (11 of 11); it is now
    offered its frozen thrust, or to be unfrozen.
  - *Inputs:* a launch latitude beyond the poles is refused. A strap-on thrust outside the burn range offers the design's
    own burn time first (the range's edge was refused again in 7 of 13). A propellant given to a solid stage says the
    stage is solid. A nozzle a few millimetres wider than its stage is shown to the millimetre (M-V's computed exit is
    2.505 m in a 2.500 m interstage, so that refusal stands). An acceleration the throttle holds to within 0.005 g of
    the limit is not warned.
  - *One-click fixes:* in the GUI, a fix is now marked when it does not clear the refusal on its own, and goes last; one
    that clears it and meets another problem names it. A stage's fuel, oxidizer and the tank methods they need are one
    family of fixes, so a database engine that burns another pair is fixed in one button. The fixes on a refusal of the
    inputs themselves are checked too. A lower lift-off T/W is not offered where the strap-ons alone would exceed it.
    The optimiser says when it applies a split that does not reach orbit because your own does not size, and an input
    refused whatever the split (a latitude past the pole) is refused at once instead of after 201 splits.
  - *Inputs that change no mass (the first review's C11), measured again:* a solid motor's chamber pressure, c* and area
    ratio size its nozzle and nothing else; a strap-on's dome shape, casing volume factor and wall thickness set its
    length, and its nozzle the drawing and base drag, not its mass under a published casing relation. Their
    descriptions now say so. Insulating a tank whose propellant has no insulation figure (RP-1: 0 kg/m^2) adds
    nothing, and an INFO note now says so.
  - *Shape changes in the GUI:* switching a stage between liquid and solid, the stage count or the strap-ons loads a
    draft, so Reset put the values back to the draft and the counter, which counts values, said nothing had changed.
    The page now keeps the file it started from: the change is counted and highlighted, and Reset goes back to it.
- **Check cases from the manufacturers' user manuals** (Ariane 5, Ariane 6, Atlas V, Delta II, Delta IV, Electron,
  Epsilon, Falcon), each value citing its manual and section:
  - *Corrected:* Ariane 5's EAP burns 130 s, not 140, at 274.5 s; Atlas V's SRB vacuum Isp is 279.3 s, its payload
    orbit 28.5 deg; Delta II carries 5,030 kg (7920-9.5) with LOX at the bottom of stage 1; Falcon 9 is 3.66 m across,
    both its engines throttle (57 % and 64 %) and its fairing is the real 5.2 m composite one, not one forced to the
    stage diameter; the tanks share a common bulkhead on Centaur, the Delta II second stage and both Electron stages;
    Electron's Rutherford gives 24.9 kN. Epsilon is re-based on its manual (the M-35 second stage, every stage's
    published size and mass, the payload read off its chart at 250 x 2,000 km). Its split derived from those masses
    leaves the model's third stage 1 % short of a buildable casing, so the stored split is the optimiser's, as for
    Delta II and Ariane 5 ECA.
  - *Confirmed and now cited:* the orbits of Ariane 5 (250 km, 6 deg), Atlas V (200 km), Delta II (185 km) and Ariane 6
    (500 km SSO), and many stage figures.
  - *Measured effect (Edberg & Costa's loss regression, lift-off mass):* Ariane 5 ECA +0.8 to -0.0 %, Atlas V +6.7 to
    +5.9 %, Delta II -1.7 to -2.9 %, Electron +17.5 to +14.3 %, Falcon 9 +14.0 to +19.9 % (2.6 points from the real fairing and its adapter cone; the rest because the optimiser's
    split no longer reaches orbit when flown, so the case's own split derived from the published masses is sized),
    Epsilon -20.3 to -29.3 % (the manual's lighter payload to a higher orbit; its stages come out less than half their
    published empty mass), and Epsilon now misses orbit. Worse is the finding; nothing was adjusted to compensate.
    Delta II now flies to the end of its burn on a suborbital path, and Ariane 5 ECA is the case whose upper stage
    cannot hold itself up.
  - *Not modelled:* Electron's Kick Stage, which delivers its published payload (its propellant load and propellants
    are not published); its description and docs/ACCURACY.md say so.
  - *A second batch* (Firefly Alpha, H-IIA, Minotaur I, Vega C, SLS reference guide, Saturn V SA-504 flight manual,
    Project Gemini): Firefly Alpha's 836.3 kN and 73.0 kN vacuum thrusts and 2.2 m composite fairing; H-IIA's first
    stage with LH2 at the bottom, LE-7A Isp 440 s, LE-5B 448 s at mixture ratio 5.0, SRB-A 283 s; Minotaur I's
    composite fairing; Vega C's 2,250 kg to 500 km at 88 deg (its manual's one tabulated point), 2.45 kN AVUM+ with four
    tanks, CFRP fairing jettisoned in stage 3; SLS's core with LH2 at the bottom, mixture ratio 5.87 from its tank loads,
    boosters of 626.7 t propellant and 99.3 t empty, 2,608 t and 98.3 m; Saturn V's and Titan II's figures confirmed and
    cited. Measured (lift-off mass, Edberg & Costa losses): Firefly Alpha +5.6 to +10.8 %, H-IIA +0.2 to +0.7 %,
    Minotaur I -14.0 to -14.4 %, SLS -10.5 to -10.7 %, Vega C +32.6 to -4.0 % (and with simulated losses -2.9 to -17.1 %,
    now short of orbit). Vega C's lift-off T/W floor is 1.05, as Ariane 5 ECA's, because its P120C is modelled at its
    burn-average thrust.
  - *Overall, all 24 cases:* median lift-off mass error 13.4 to 12.0 % and mean 12.9 to 12.5 % with Edberg & Costa's
    losses; median 14.5 % unchanged and mean 13.5 to 14.2 % with simulated losses; one more case short of orbit under
    each. README and docs/ACCURACY.md carry the new tables, and ACCURACY.md section 1 measures why Falcon 9 and
    Epsilon got worse.
- **The taper under a wider fairing is the fairing's boattail** (new input `fairing.boattail`, on the Vehicle & fairing
  tab as *Taper down to a narrower stage*): it is part of the fairing, of the fairing's material, and dropped with it, as
  Edberg & Costa describe Atlas V's (p.5, item 25). It was a conical adapter built into the upper stage, which carried it
  to orbit; `stage` keeps that model, and its warning offers the boattail as a one-click fix. The fairing's mass, centre of
  mass and inertia, the drawings, the preview and the KSP export (the fairing base now sits at the stage's diameter and
  flares out) follow it; the vehicle's outline does not change. Measured on the twelve cases with a wider fairing (lift-off
  mass, Edberg & Costa losses): Falcon 9 +19.9 to +17.7 %, Vega +32.9 to +29.4 %, Firefly Alpha +10.8 to +5.0 %, Atlas V
  +5.9 to +3.7 %, Scout G-1 -12.7 to -10.8 %, Epsilon -29.3 to -27.8 %, Pegasus XL -18.1 to -17.3 %, Minotaur I -14.4 to
  -14.1 %, Vega C -4.0 to -10.8 %, Soyuz-2.1b -4.5 to -6.7 %, M-V -0.3 to -2.3 %, Delta II -2.9 to -4.1 %. Median over the 24
  12.0 to 11.1 % with Edberg & Costa's losses, 14.5 to 15.1 % with simulated ones; Vega C now reaches orbit with simulated
  losses. Designs saved before this have no such input and get the boattail; set it to `stage` to size them as before.
- **Stability tab:** rebuilt. It had only a picture; it now opens with the verdict (stable or not, and whether the
  engines can hold the vehicle), then the four control checks of Edberg & Costa Sec. 12.3.6 with pass or fail, the
  centre of pressure and centre of mass against time, the static margin, the controllability ratio and the trim
  deflection against their limits, the gimbal deflection budget, and the points behind the curves.
- **Added:** a plot of the drag coefficient against Mach number under the Trajectory tab's drag table, engines on and off.
  With strap-ons, the table and the plot give the shape without them as well, on the same reference area; four
  GEM-class strap-ons take the boosters example's Cd at Mach 1.2 from 0.75 to 0.97. The ascent already flew both shapes.
- **Added:** a country of your own for the cost estimate (*+ own* beside *Where it is developed and built*, or Library >
  Country), with its productivity factor f8. A design that uses one carries the f8, so it costs the same elsewhere.
- **Fixed:** changing a setting on the Cost tab marked the results as out of date, though the tab re-costs at once.
- **Changed: a vehicle with every stage frozen is flown as built instead of refused.** The Summary says what it delivers
  against what the mission needs and what payload it lifts to the orbit, with that payload as a one-click fix. Asked for
  to see what strap-ons add to built stages: the default two-stage design frozen at its own sizing lifts 12,066 kg with
  four GEM-class boosters, against the 10,000 kg it was sized for.
- **Boosters tab:** its inputs are split into five cards (*What kind of booster*, *How many, and where*, *Thrust and Isp*,
  *Propellant and mass*, *Shape*) instead of one long list, and a booster's defining numbers (count, propellant, Isp,
  burn time or thrust, diameter) are never folded among the assumed values. Before, the vacuum Isp could be folded away
  while the sea-level Isp showed.
- **Added:** strap-on boosters can be set by their vacuum thrust instead of their burn time (*How to set the booster
  thrust*). The burn time then follows from the propellant and the vacuum Isp. A one-click fix that would shorten the
  burn offers the matching thrust instead.
- **KSP export:** asks for Kerbal Joint Reinforcement Continued, and warns when it is missing that the craft will load and
  fly without it but wobble. Reported from a second PC: without it the real-scale stack bent in flight.
- **Added:** the engine estimate can expand the gas frozen at the throat as well as in shifting equilibrium (*Expansion*
  in the dialog). Frozen has its own efficiency, 0.98, measured on the same 24 engines; it predicts them less well
  (median 5.8 s off against 3.9 s), so shifting stays the default.
- **Added:** with a gas generator, the turbine gas can come from CEA instead of de Iaco Veris' table (*Turbine gas from*,
  under *Turbine and pumps*). The table stays the default: for kerosene CEA's equilibrium gas does about twice the work,
  so the turbine share comes out about half and the Isp about 6 s high on a Merlin-like engine.
- **Fixed:** in dark mode, the zero line in *How far to trust this* was nearly invisible.
- **Changed: the default Earth is WGS-84 with its equatorial bulge (J2) in the simulated ascent** (*Earth model*, under
  *Modelling assumptions*; method M127). Edberg & Costa's round Earth stays available as `book`, and WGS-84 on a round Earth
  as `wgs84`. On a round Earth the orbit MERLIN predicted was up to 11 km higher than the one GMAT flies with the Earth's
  gravity to degree 10; now the two agree within 0.4 km. For that the orbit is judged with the local pull of gravity, and
  the flight shown is aimed by flying it: MERLIN flies on for a revolution, moves the aim by what it missed by and flies again.
  The Trajectory tab gives the orbit as flown. Masses move by less than a per cent: the median error of the 24 check vehicles
  goes from 13.0 % to 13.4 % with Edberg & Costa's losses (from WGS-84's 0.08 % weaker gravity) and from 14.2 % to 14.5 % with
  simulated ones. Not modelled: the part of the bulge's pull across the orbit plane (a 0.04 deg turn of the plane for
  Falcon 9) and heights above the flattened Earth. Vega's orbit cannot be aimed with MERLIN's steering (its solid stages
  overshoot the lower first orbit) and stays at 697 to 713 km against 700 asked for. docs/ASCENT.md and docs/GMAT.md.
- **Fixed:** a landing first stage could be landed on fewer engines than it had the propellant for, and the search for its
  descent propellant could then go back and forth between one engine and two. On WGS-84's constants the RETALT1 example
  stopped sizing. A landing that burns more than the stage carries is no longer taken. RETALT1 now lands on two engines:
  730 t at lift-off instead of 768 t, 15 t of descent propellant instead of 28 t, and a 5.2 t landing burn against 9 to 11 t
  published (11.8 t before). The Falcon 9 example barely moves. docs/RECOVERY.md.
- **Changed:** `tools/validate_gmat_ascent.py` checks MERLIN's Earth with J2 too, reports the height over the next revolution,
  and puts a southbound launch on the southbound half of its orbit; the KSP trajectory check flies MERLIN on a round Earth,
  as KSP's planets are.

**What changed in v1.9.0 - first stages that land, a GMAT export, lengths closer to the real ones, and how far to trust a result**

In short:
- **Added:** a first stage that lands on a ship or flies back to the launch site (*Recovery and landing*, on the Stages tab).
  MERLIN flies it down to find the propellant it needs, and shows what recovery costs in payload and what reuse does to the
  cost per flight. Two examples to open: a Falcon 9 that lands, and RETALT1.
- **Added:** *How far to trust this* on the Summary: what the same calculation got wrong on real vehicles like yours.
- **Added:** tanks side by side in a ring, for small upper stages such as Vega's AVUM.
- **Added:** propellant to bring the last stage down after the mission.
- **Added:** *Export to GMAT*: the orbit the simulated ascent ends on, for NASA's mission analysis tool.
- **Changed:** stages stand inside each other as they do on real vehicles, so lengths are closer: a median error of 10 %
  instead of 15 % over 16 vehicles at their published propellant loads. Lift-off masses drop by a per cent or two, which
  makes the median error over the 24 check vehicles slightly worse, 13.0 % instead of 12.3 %.
- **Changed:** the tests run on GitHub on every push.
- **Fixed:** a named launch site's latitude showed empty, and the Summary's percentages did not say what they compared with.

**Your own designs come out a little shorter and lighter than in v1.8.0.** To get the old layout back, untick *Let stages stand inside
each other* under *Model assumptions*.

New methods, all SUPPLEMENTARY: M120 (nested stacking), M121 (the flight down), M122 (sizing with recovery), M123 (cost of
reuse), M124 (tanks side by side), M125 (de-orbit) and M126 (GMAT export). Tests: 1,504 passed and 1 skipped under pytest, 1,484 passed under the project's own runner, and the whole suite
passed on GitHub with the newest libraries.

*A first stage that lands.* The propellant for the way down is found by flying the ascent, flying the stage down from where
it is dropped (boostback, entry burn, fall and landing burn), and sizing again until the two agree. It can also be a
share of the ascent propellant or a mass you give. Legs, four grid fins and a 14 % reserve are added. The split optimiser
takes the landing into account: for Falcon 9 it drops the stage at 2,100 m/s to land on a ship and at 1,660 m/s to fly back. The
descent propellant is within 2 % of a published trajectory tool at the usual 100 kPa limit and up to 43 % off at others. Falcon 9 with 18.5 t and
its first stage landing sizes at 544 t against 549 t, though with a first stage 38 % too light when dry; RETALT1 comes
out 17 % light. [`RECOVERY.md`](RECOVERY.md) has all of it.

*Lengths.* An upper stage's nozzle now stands in the empty skirt below it, the payload adapter inside the cone under a wider
fairing, and the skirts of a stage with narrow bare tanks follow the tanks. 9 of 16 vehicles come within 10 %, where 5
did. [`LENGTH_VALIDATION.md`](LENGTH_VALIDATION.md). A tank up to 5 % bigger than its propellant needs is now accepted as extra
ullage instead of refused.

*How far to trust this.* All 24 check vehicles were sized the way *Size vehicle* does it, with both loss models, and their errors
are kept with the app. The Summary picks the ones of your vehicle's kind, shows how far lift-off mass, length and
stage masses were off, and says what your design has that none of them did. It is a record of measured errors, not a
prediction.

*Tanks side by side.* A third *Tank arrangement*: each propellant in two or more equal tanks, standing in a ring inside the
stage's skin. Vega's AVUM has four spherical tanks, and comes out 1.80 m tall against 1.74 m published; stacked it was 3.06 m.
Both Vega check cases use it now. The skin around the tanks makes them about 1.5 % heavier at lift-off, so their mass
error grows from 31 % to 33 % with Edberg & Costa's losses; with simulated losses Vega goes from 8 % to 12 % light and Vega C from 6 % to 3 %.

*The baseline.* The percentages under the Summary's figures now say which result they compare with, and *Clear baseline*
removes them. Before, nothing said where they came from.

*A launch site's latitude.* A design that names its launch site and leaves the latitude to the site list (Ariane 62 and 64,
Vega C) showed an empty *Launch site latitude*, with the value in a second row further down. The sizing always used
the right one. Now there is one row, showing it and the site it came from.

*On the drawing.* A stage that lands shows its folded legs and grid fins, in the preview and on the Drawings tab.

*De-orbit.* Tick *Bring the last stage down* under *Mission*. On a Falcon 9-like vehicle in a 200 km orbit it takes 110 kg of propellant and 0.4 %
more lift-off mass, with the payload unchanged; on a small launcher at 500 km, 2.6 %.

*Export to GMAT.* A button on the Summary writes a GMAT script with the orbit, the payload, the last stage with its engine and
leftover propellant, and the de-orbit burn. Run in GMAT R2026a on four vehicles: the orbit is the one MERLIN ends on, and the de-orbit burn
brings the perigee to 49 to 55 km where 50 is planned. [`GMAT.md`](GMAT.md). `tools/validate_gmat_ascent.py` flies MERLIN's ascent again in GMAT, with
MERLIN's thrust and drag: on the same Earth the flights agree within 4 m and 0.012 m/s at the last cutoff, for four vehicles.

**What changed in v1.8.0 - Isp estimates from NASA CEA, a core that throttles, and launchers sized closer to the real ones**

In short:
- **Added:** *Estimate the engine*, under *Pick a real engine* on the Stages tab, for an engine with no published
  figures ([`CEA.md`](CEA.md)). It works out the Isp with NASA CEA and plots it against mixture ratio. It also shows what
  a gas generator's turbine costs, whether the nozzle runs full at sea level, and the size of the chamber and nozzle.
- **Added:** a core that throttles down while its strap-ons burn, and a warning for an Isp above what the propellants
  can ideally give.
- **Changed:** the real-vehicle check cases carry better-sourced inputs (Zhuque-2, Electron and Delta IV Heavy above
  all); the README and [`ACCURACY.md`](ACCURACY.md) give the accuracy of what the app itself sizes: a median error of
  12.3 % in lift-off mass over 24 real vehicles, 19 of which reach orbit.
- **Changed:** what the app, its reports and the documents called "the book" is now named, *Edberg & Costa*, and the
  README lists the sources. Setting names such as `book_mer` are unchanged, so saved designs still open.
- **Fixed:** vehicles with a slow lift-off reported as having no ascent when one exists; a false warning that the
  thrust-to-weight search is off; *Reset* leaving an engine's notes, the diameter lock and the shared-engine setting behind.
- **Removed:** the drop-zone study, hidden since v1.5, and three documents (the roadmap, external mass relations and
  errata compliance).

Your own designs size as they did in v1.7.1, except where the corrected ascent search finds a flight it used to miss.

New methods: M116 (Isp from NASA CEA), M117 (gas-generator cycle), M118 (flow separation) and M119 (chamber and nozzle
size), all SUPPLEMENTARY; M96-M99 (drop zones) are gone. Tests: 1,449 passed and 1 skipped
under pytest, 1,429 passed under the project's own runner.

*Estimate an engine's Isp with NASA CEA* (asked for by a user). *Estimate the engine*, a row under *Pick a real engine* on
the Stages tab, opens a dialog that works out the Isp from the propellants, mixture ratio, chamber pressure and nozzle area ratio:
CEA's ideal times an efficiency of 0.94, the median over the 24 engines of the database that publish what CEA needs. It
gives the vacuum and sea-level Isp and c*, plots Isp against mixture ratio and offers the best one. Predicting each of
those engines from the others is typically 4 s off and at worst 15 s, so a published Isp stays better. The 19 real vehicles
with a liquid core stage size about as close to their published mass with it (median error 9.9 %) as with their own
Isp (10.3 %), though Firefly Alpha and Zhuque-2 come out clearly worse. A vacuum Isp
above the ideal now raises a warning with the estimate as its fix; no shipped design does. Sizing never calls CEA, so no
result changes. The package (`cea`, Apache-2.0) is bundled in the app and optional from source. Method M116,
SUPPLEMENTARY; [`CEA.md`](CEA.md).

*The estimate knows the power cycle, the nozzle at sea level and the engine's size* (prompted by the
engine-sizing scripts of [janstruzinski](https://github.com/janstruzinski); written afresh from the published equations). Every liquid stage has a *Power cycle* input. For a gas
generator the dialog balances the turbine against the pumps and gives the propellant it takes, the chamber's own mixture
ratio, and the Isp against chamber pressure. One efficiency, 0.95, then fits gas generators (0.954) and closed cycles
(0.949) alike; the Isp itself is predicted about as well as before (median error 3.8 s, worst 15.6 s). Turbine gas comes from a
published table, because CEA's equilibrium gives kerosene two to three times too much turbine work. A nozzle that would
separate at sea level gets no sea-level Isp, and stage 1 is offered the largest area ratio that runs full. Given a thrust,
the dialog draws and sizes the chamber and bell: over 13 real engines the exit diameter is within 8.2 %. Methods M117 to
M119; [`CEA.md`](CEA.md).

*The core can throttle down while the strap-ons burn.* Two new booster settings, *Core thrust while the boosters burn*
and *Core throttles down at*, run a liquid core at a fraction of its full thrust from a time after lift-off until the
last strap-on burns out, as Delta IV Heavy's does to outlast strap-ons of its own size. The parallel burn is split at
that time (Edberg & Costa Sec. 5.11, Eq. 5:66; the throttle itself is SUPPLEMENTARY), and the flight flies the core at that
thrust. Before, a design had to give the core a burn-averaged thrust.

*Validation inputs corrected against their sources.* The delta-v split of nine check cases is now derived from their
published stage and strap-on masses, where it was an assumed starting split: the app sizes that split whenever it
refuses the optimiser's, and the assumed ones gave Atlas V's Centaur 82 t of propellant against 20.8 t, too much to fly.
Atlas V now sizes within 7 % with either loss model and reaches orbit; Soyuz-2.1b goes from +16 % to -4 % on its own
split; Scout G-1 from +41 % to -9 %. Ariane 5 and Delta II keep assumed splits, each with the reason in the case
file. Delta IV Heavy is now flown to the 200 km, 28.7 deg orbit its 28,370 kg is published for (ULA), not an
assumed 400 km; H-IIA 202 carries JAXA's 10,000 kg to 300 km instead of a secondary 11,000 kg. Falcon 9's delta-v check
uses the sourced 92,670 kg stage 2 load (wevolver) instead of an unsourced 107.5 t estimate. [`ACCURACY.md`](ACCURACY.md) §1 has every vehicle.

*Zhuque-2's engine data is sourced.* Its three Isp values, mixture ratio and chamber pressure were assumptions
("TQ-12 Isp not found"); Wikipedia's TQ-12 page now publishes them: 284.5 s at sea level, 337 s for the vacuum engine,
O/F 2.92, 10.1 MPa. Stage 1's vacuum Isp, 322.1 s, is derived from the same page's sea-level and vacuum thrust of the
sea-level engine. The assumed Isp were 15-18 s too high, which is why the case came out 32 % light; with flight losses
it now sizes at 188.5 t against 219 t (−14 %) and reaches orbit; with Edberg & Costa's losses at 175.7 t (−20 %).
The 80 kN TQ-11 vernier on stage 2 is still not modelled.

*Electron carries its user's guide's payload.* 200 kg to a 500 km sun-synchronous orbit, from Rocket Lab's payload
user's guide, replaces 300 kg "to LEO" paired with a 500 km altitude from another site and an assumed 45 deg.

*Delta IV Heavy flies ULA's own figures.* From the Delta IV user's guide (June 2013): the RS-68A's 3,137 kN at sea
level and 411.9 s in vacuum (362 s at sea level from ULA's Delta IV page), its 21.5:1 nozzle, the core stepped down to
54.5 % at 46 s (the guide's 43-49 s ramp) while the strap-ons burn, and strap-on cutoff at 242 s. They replace a
burn-averaged 2,424 kN core. With them the published masses still fall about 250 m/s short of orbit, and the reason is
measured, not tuned: the guide's thrust and timeline need about 212 t of propellant per core, against the published
200,400 kg. With 212 t the same flight reaches orbit and cuts the core off at 327 s and 5.92 km/s, against the guide's
328 s and 5.84-6.11 km/s, but lifts off at 780 t against the published 733 t. The published figures disagree with each
other; the case keeps 200,400 kg and says so. A second steering arc was tried first and measured: no steering, with one
arc or two, gives the published-mass vehicle more than the equivalent of 7.53 of the 7.79 km/s it needs, so it was not
built.

*The documents carry the current numbers.* `ACCURACY.md`, `ASCENT.md`, `DRAG.md`, the README and the user
manual were re-measured on 2026-12-18 against this version, and `COST_VALIDATION.md` and `DRAG_VALIDATION_DATA.md`
regenerated. `ACCURACY.md` §3, which still described the solid vehicles with figures from before v0.26, is rewritten; the
analyses it keeps from earlier versions now say which version they were measured on. The user manual's claim that the
shared-engine option picks nine first-stage engines on Electron and Falcon 9 was out of date: it picks 10 and 11.

*Removed: three documents.* `ROADMAP.md`, `EXTERNAL_MERS.md` and `ERRATA_COMPLIANCE.md` are gone at the owner's request.
Older entries below still name them; `git show v1.7.1:docs/ROADMAP.md` (and likewise for the others) reads them.

*Removed: drop zones.* The jettison drop-zone study, hidden since v1.5, is gone at the owner's request: its three modules
(`debris`, `geodesy`, `hazard`), the `/api/hazard` and `/api/hazard_export` routes, the hidden tab, its KML and GeoJSON
exports and its four register entries (M96-M99). The launch-site longitude stays in
the design files for the launch-site library and the MATLAB export; the sizing never used it.

*Fixed: the ascent could not find the gravity turn of a slow lift-off.* At lift-off T/W near 1.1, the pitch kicks that
leave the atmosphere sit in a window narrower than the search grid's spacing: a smaller kick tips the climb over
backwards, a larger one noses it into the ground. The search refined the grid only next to a kick that worked, so it
never looked between those two failures and reported "no ascent". It now refines between a backward and a forward
failure too. Delta IV Heavy on its published masses now gets through the atmosphere, and its single steering arc
brings the DCSS to about 7.5 of the 7.8 km/s it needs.

*Fixed: the preview said the thrust-to-weight search was off when it was on.* The live preview holds the split as
entered, and its own switch set off a warning about the design's. A one-click fix that sets a field to the value the
file already has no longer marks the field as changed.

**What changed in v1.7.1 - dark mode, and stage 1 on stage 2's engines takes their propellants and Isp**

In short:
- **Added:** dark mode, with a sun/moon button in the header; the figures, drawings and report go dark on screen too.
- **Changed:** with *Use a multiple of the 2nd stage's engines* ticked, stage 1's fuel, oxidiser and Isp now follow
  stage 2's (set and greyed, like the mixture ratio). The Isp is carried to stage 1's own nozzle, and checked against
  Falcon 9's Merlin 1D under its Merlin Vacuum: 1.4 % high ([`SHARED_ENGINE.md`](SHARED_ENGINE.md)).
- **Fixed:** the *+ own* buttons beside the propellant dropdowns were invisible in the light theme.

Tests: on the files this release touches, 211 passed under each runner, and the full suite is run before the tag.

*Stage 1 on stage 2's engines takes their propellants and Isp too.* With *Use a multiple of the 2nd stage's engines*
ticked, stage 1's fuel and oxidiser (with their tank insulation) are set from stage 2's and greyed, like the mixture
ratio; a mismatch used to be refused instead. Its Isp is stage 2's carried to stage 1's own nozzle: the same chamber
behind a different expansion ratio, so the vacuum Isp scales with the thrust coefficient (book Eqs. 4:8, 4:9, 4:11,
with the isentropic area-Mach relation; gamma assumed 1.2, which moves it by about 1 %), and the sea-level Isp is that
less the back pressure on the exit. On the default design, 317.1 s in vacuum and 267.3 s at sea level from stage 2's
340 s, where stage 1 had its own 300 s and 270 s typed. Ticking writes these into stage 1's fields; unticking puts
them back.

*The Merlin check.* [`SHARED_ENGINE.md`](SHARED_ENGINE.md) has the method by which stage 1's Isp is carried from
stage 2's, and measures it on Falcon 9's engines, which share one core: from Merlin 1D Vacuum (348 s at expansion
ratio 165), it predicts Merlin 1D at 315.3 s in vacuum and 286.0 s at sea level, against the published 311 s and 282 s.
gamma is not fitted to the pair; `tests/test_engine_match.py` keeps the prediction within 2 %. The page also shows how
stage 2's expansion ratio reaches stage 1.

*The "+ own" buttons are visible.* The button beside each library dropdown (propellant combination, fuel, oxidiser)
used the header's white-on-transparent style, so on the white input panels it could not be seen; dark mode revealed it.
It has its own style now, blue and dashed, in either theme.

*Dark mode.* A sun/moon button in the header switches between light and dark; until it is first pressed, the theme
follows Windows' own setting. The choice is kept in `designs/gui_settings.json`, because the desktop window keeps no
browser storage between launches, and the page is served already in it, so the window opens dark with no white flash.
In dark mode the figures, drawings, the vehicle preview, the page's own charts and the report are shown inverted with
their hues turned back, so a red line stays red and a blue tank stays blue. That is on screen only: downloads, PDFs and
the report file are as they print. The Vehicle Poster preview keeps the colours chosen for it. The light theme is
unchanged.

**What changed in v1.7.0 - Vehicle Poster, frozen stages, a flight-checked optimiser, pressure-fed stages, KSP with ReStock and Sol**

In short:
- **Added:** a *Vehicle Poster* tab (an A4 engineering summary sheet, exported as PDF); *Freeze this stage*, to hold an
  existing stage's hardware and size the others around it; stage 1 on a multiple of stage 2's engines; structural,
  skinned or exposed tanks; pressure-fed stages; a total-thrust table per stage; an *out of date* banner on the Results
  tab when the inputs have changed since the last Size.
- **Changed:** the delta-v split optimiser flies its optimum and refuses one that cannot reach orbit, and every sizing
  in the GUI is flown, with the Summary saying when the vehicle does not reach its orbit; the capability curves work on
  the simulated losses; the accuracy tables say which validation vehicles fly.
- **Errors:** 78 of the 80 checks that refuse a design now offer a one-click fix; inputs a design needs are never folded
  away; clearer refusals for strap-on boosters and pressure-fed stages.
- **Fixed:** the optimiser looping on a tank that is too wide; *Lock all diameters* refusing on the payload's width;
  the Vehicle Poster failing in the desktop app.
- **KSP export:** works with ReStock installed, and accepts Sol as well as Real Solar System.

New methods: M112 (tank construction), M113 (pressure-fed stages), M114 (stage 1 on stage 2's engines), M115 (frozen
stage), all SUPPLEMENTARY. Tests: 1,465 passed and 1 skipped under pytest, 1,446 passed under the project's own runner.

#### New

*Vehicle Poster.* A new **Vehicle Poster** tab (`poster/`) draws an A4 portrait engineering summary sheet of the
sized vehicle. **Export PDF (A4)** writes it as a one-page vector PDF with the font embedded. The page has:
- the name, and the mission as a paragraph written from the design;
- a to-scale side elevation from the Drawings tab's outline, with its dimensions;
- the characteristics, a stage-by-stage propulsion table (sea-level and vacuum thrust and Isp kept apart), the
  payload capability and ascent plots, the mass at lift-off, and the flown ascent's headline figures.

Every value is read from the run and its analyses. The plots are drawn by the same functions as the Capability and
Trajectory tabs, which were split out of `charts.py` for this (`plot_capability_vs_altitude`,
`plot_capability_vs_inclination`, `plot_ground_track`). The vehicle outline is `schematic_2d.draw_hardware`.

The title, the mission text, three colour themes, the plot choices and the blocks can be changed on the tab; they
change the page only, never the design. A run without the capability curves or the ascent says so on the poster,
and *Run missing analyses* adds them. [`VEHICLE_POSTER.md`](VEHICLE_POSTER.md) has where every value comes from.

The desktop app now bundles matplotlib's SVG and PDF writers, which it loads only by name, so the build tool could not see them: the first build of this tab opened with "No module named matplotlib.backends.backend_svg". `tools/build_app.py` names them, and refuses to report a build that lacks them.

*Freeze a stage.* A Freeze row in the Stages table holds a stage's hardware (mission propellant, dry mass and vacuum
thrust, with its engines, diameter and propellants) and sizes the other stages around it. The three values are fields
under the switch: filled from the last Size, or typed from an existing stage's data before any Size. Its
delta-v follows from that hardware and the stack above it; the open stages share the rest, and the split optimiser
varies only them. Freezing a stage at its own sizing reproduces the vehicle exactly. Saved in the design file as
`stages[N].frozen`; method M115.

*Stage 1 on a multiple of stage 2's engines.* A new stage-1 option, *Use a multiple of the 2nd stage's engines*
(`engine_match.py`, SUPPLEMENTARY). Stage 1 gets stage 2's engine core (propellants, mixture ratio, mass flow per
engine) with its own sea-level nozzle. The number of engines is the multiple of stage 2's count closest to stage 1's
lift-off T/W target. The Summary says what was chosen and what the neighbouring counts give.

*Tank construction* (method M112). A liquid stage's tanks can be structural (the tank is the stage's skin), inside a
separate skin at the stage diameter (the skin's mass is added, book Table 8.8 line 1), or exposed (narrower than the
stage, nothing over it). Before, a tank narrower than its stage had no skin over it in the mass; the drawing showed one
dashed. A design file that does not say is sized exactly as before. Narrowing a structural tank in the GUI switches it
to a separate skin.

*Pressure-fed stages* (method M113). *Propellant feed: pressure-fed* sizes the tank walls from a tank pressure above
the chamber pressure, and replaces the pressurant fraction with helium (ideal-gas law, the book's constants) and its
COPV bottle (book Table 8.7). The engine keeps the pump-fed mass relation, with a warning: the book has none for a
pressure-fed engine. Electric-pump feed is not modelled, because its battery is not in the book.

*Total thrust per stage.* The Stages tab has a *Thrust* table: the engine count, the thrust of one engine at sea level
and in vacuum, and the stage total (thrust per engine times the number of engines), with strap-ons on a row of their
own.

*Results say when they are out of date.* After a Size vehicle, any change to the inputs turns the Results button amber
("Results (out of date)") and puts a banner on top of every results tab naming what changed, with a Size vehicle
button. What the sizing writes back itself (the optimised split, the shared engines) does not count as a change.

#### The optimiser and the flight check

*"Converged" no longer hides a vehicle that cannot fly.* On TRISTAGE-LOX-RP1-10t-LEO the split optimiser, working on
the book's loss regression, gave stage 1 6 % of the delta-v (a 38 s burn). Stage 2 then lit a few kilometres up at a
thrust-to-weight of 1.0 and the flight came back down, while the Summary said "Converged". With a formula loss model the
optimum is now flown before it is applied. If it does not reach orbit and the design's own split does, the own split is
sized, and the Summary offers *Optimise on losses from the simulated flight* (on this example: 34 / 25 / 41 %, and
lighter than the formula's optimum) or *Keep your own split*. Every GUI sizing now flies the vehicle once (about 2 s),
and the Summary leads with a red box when it does not reach its orbit.

*The optimiser no longer loops on a tank that is too wide.* With the simulated losses, the split optimiser's optimum
could sit a few millimetres past a tank whose domes only just leave a barrel. The run then failed, and narrowing the
tank as the error offered moved the optimum to the new edge, five times in a row on the default design at 3,000 kg.
`optimization.apply_optimum` now sizes the optimum exactly as the run will. If it fails, it steps back towards the
search's next-best splits, by bisection, to the nearest one that sizes, and says so. When no split sizes, the note
counts the reasons instead of "the vehicle would not size". A refusal of your own split, after the optimiser could not
apply, now says that it is your own split.

*The capability curves work on the simulated losses.* With `mission.losses.model: simulated`, which the new orbit
fixes switch to, every point of the payload capability curves came back empty ("loss model 'simulated' needs the flown
losses"). The flown loss at the design orbit is now carried to the other orbits by the book regression's trend
(Eq. 3:37), so the design point comes back exact. The plot and the report say so, with the offset from the
regression. The booster-count trade carries the same offset.

*The accuracy tables say which vehicles fly.* `tools/measure_simulated_losses.py` now flies each vehicle it sizes with the
design's loss method, and `docs/ASCENT.md` §5 and `docs/ACCURACY.md` §1-2 carry a *reaches orbit* column. With the split
optimised on the book's regression, 11 of the 24 validation vehicles do not reach orbit, among them five of the six smallest
errors (Delta IV Heavy, Delta II, Vega, Ariane 5 ECA, Vega C). The median error over the 13 that fly is 13.4 %, against
12.3 % over all 24: the headline barely moves, but the best-looking rows were partly the regression's blind spot.

#### Errors, fixes and the input panels

*Every refusal offers a fix.* Before, 11 of the 80 checks that refuse a design's inputs offered a one-click fix. Now
all of them do, except the two with no honest value to offer: the payload mass, and an air launch's release values.
The fixes are of four kinds:
- a choice set to its default (an unknown tank method becomes the volume relation, an unknown loss model the book's);
- a value pulled back to its legal range (the embed fraction, the parking altitude, the booster counts);
- a value the design or the library already holds (the combination's mixture ratio or c*, a neighbouring stage's
  diameter, the core's propellants for a liquid booster);
- switching off what demanded a missing input (vacuum Isp instead of weighted, no separate gimbal mass).

Where a refusal names a value you typed yourself, it also offers to put back the design file's value.
`tests/test_error_fixes.py` triggers each refusal, applies each fix, and requires one of them to clear it. One check
was wrong and is fixed: a zero engine size was refused even when the engine is sized from the book relations, which
never read the typed size.

*Fixes for the pressure-fed refusals.*
- **Tank pressures:** when both tanks are below the chamber pressure, one refusal names both, with one button that
  sets both to the minimum viable pressure (the chamber pressure, rounded up to the next 0.1 bar). Its note says this
  carries no injector or line losses. Before, two refusals joined by a semicolon read as one.
- **Chamber pressure:** a pressure-fed stage at a pump-fed chamber pressure gets a warning with a one-click fix: the
  top of the band pressure-fed engines fly at (35 bar), with the tanks just above it.
- **Multi-field fixes:** a fix can now set several fields at once.
- **Live preview:** it now shows each error, and each warning a change introduced, with its fix buttons.

*Inputs a design needs are no longer folded away.* Switching a stage to pressure-fed demanded both tank pressures,
and the oxidiser's could only be reached through the error's *Go to* button: it sat in the "assumed or unused" fold.
Across the 37 shipped designs, twelve inputs a check can refuse over were folded in most of them, among them the
delta-v split, the fairing diameter and the tank pressures. The panels now always show the design brief, every
dropdown, every input the current choices require, and every input a current refusal names. A refusal offers a *Go to*
button for each input it names. The sea-level Isp is in view whenever its stage (or the boosters) is sized on a
weighted Isp: a first stage on weighted Isp used to keep its sea-level Isp folded whenever the file gave a value.

*Boosters that outweigh a stage's share say so.* When strap-ons give a stage more delta-v than its share, the
refusal used to read "the core stage runs out of propellant 0 kg before the boosters burn out" and offered to change
the boosters. It now says that a core which outlasts its boosters already delivers more than the stage is allocated,
and offers what works. A core with a set thrust or burn time is offered the larger share it needs (a PSLV-like vehicle
settles in two clicks). A core sized from the lift-off T/W is offered a lower T/W, when that still leaves the pad,
because there a larger share only makes a bigger, thirstier core. When nothing works, the message says that the real
vehicles in this position (Falcon Heavy, Delta IV Heavy) throttle the core, which the model does not. The seed check
no longer refuses a boosted stage for a share only the boosters make reachable. "The boosters alone already exceed the
requested lift-off T/W" now offers fixes, and a booster casing that cannot be built is reported like any other
refusal instead of as a raw error.

*Lock all diameters keeps the fairing clear of the payload.* The lock is meant to leave the fairing at the narrowest
diameter that clears the payload when the locked diameter is narrower. It read the payload's width from an input that
does not exist, so it put the fairing at the lock, and the sizing refused with the payload's diameter, which the user had
not touched (Falcon 9 locked at 3.5 m: "3.60 m does not fit inside the 3.50 m fairing"). The lock also stays on now when
a stage is added or removed, switched between liquid and solid, or given boosters; before, that silently switched it off.

#### Kerbal Space Program export

*The KSP export works with ReStock.* On another PC the craft loaded with every part missing although its files were in
place: ReStock stops the stock models the parts are built on from loading, and KSP drops such parts. Confirmed by
installing ReStock. Every export now carries `restock.cfg`, a ModuleManager patch that moves the parts onto ReStock's
models of the same origin and size only when ReStock is installed, so one export loads with ReStock and without it.

*The KSP export accepts Sol as well as Real Solar System.* It checks the home planet the installed planet pack defines,
by its radius in the pack's Kopernicus file, whatever the pack's folder is called: a real-size Earth is accepted, and a
scaled-down one (Sol at quarter or stock scale) is flagged. It also checks that the three stock models the generated
parts are built on are in GameData.

**What changed in v1.6.0 - export to Kerbal Space Program, and MERLIN's flight checked against KSP's**

A sized vehicle can now be flown in Kerbal Space Program with MERLIN's own numbers. Three vehicles were flown in KSP
and compared with MERLIN's flight of each: the default rocket, Electron and Scout G-1. The comparison found and
fixed a mass error in the export.

*Export to Kerbal Space Program.* A new **Export to Kerbal Space Program** button on the Summary tab
(`ksp_export.py`) turns the sized vehicle into KSP parts of its own and a craft file, for KSP 1.12.5 with Real
Solar System. Every segment, tank load and engine is generated from the design, so KSP flies MERLIN's numbers:
- dry masses and usable propellant;
- vacuum thrust, vacuum Isp and the Isp-versus-pressure line;
- the mixture ratio.

The panel shows each beside MERLIN's before anything is written. The export is installed straight into a save of
the detected game, or downloaded as a zip.
- **Solid stages:** the casing holds the grain, and the nozzle is an engine that cannot be throttled or shut down,
  burning for MERLIN's burn time.
- **Launch clamps:** four stock clamps hold the vehicle on the pad.
- **Engine clusters:** each stage's engine is one part, placed once per engine on MERLIN's cluster ring, the copies
  linked as a symmetry group as a player would build them. That they open in the editor as one group has not been
  checked by eye.
- **Light parts:** KSP gives no part less than 2 kg. Any part lighter than that, such as a solid's nozzle (its mass
  is in the casing relation) or a small skirt, is raised to 2 kg, and the difference is taken from the heaviest part
  of its stage. Every stage keeps MERLIN's mass.
- **Not exported:** strap-on boosters are refused for now, with the reason.

[`KSP_EXPORT.md`](KSP_EXPORT.md) has the details and what the export does not show.

*MERLIN's flight against KSP's* (`tools/ksp_trajectory_check.py`, [`KSP_TRAJECTORY_CHECK.md`](KSP_TRAJECTORY_CHECK.md)).
The tool reads the launch pad from the game and sizes the vehicle from it, as *Size vehicle* does. It flies the
vehicle twice:
- **in MERLIN,** in its US76 atmosphere, the closer of its two to Real Solar System's;
- **in KSP** (Real Solar System and FAR), on MERLIN's profile: MERLIN's steering against time to the first cutoff,
  MERLIN's own cutoff rule, MERLIN's coasts, and the circularising burn at apoapsis.

`fly --hold-plane` steers along MERLIN's orbit plane instead of KSP's compass heading 90 deg. The flight file is
written as soon as the orbit is reached; an extra recorded revolution (about 20 minutes) is opt-in, with
`--revolution`.

Each vehicle gets a page under `docs/ksp_trajectory/` with these plots and tables:
- **Ascent plots:** altitude, speed, flight-path angle, angle of attack, dynamic pressure, q x alpha, thrust, the
  acceleration felt on board (g-load), mass and Mach.
- **Orbit plots:** altitude against downrange, inertial speed against altitude, the ground track with one revolution
  (propagated two-body after the last burn), and the flight drawn in its orbit plane.
- **Drag coefficient against Mach.** FAR's drag readout is close to nothing at subsonic speed, so it is shown, not
  used as a check.
- **Tables:** peaks, events, orbits, KSP's delta-v readout against MERLIN's, and the delta-v delivered and lost in
  flight. Delta-v delivered is summed the same way for both flights, completing the part of each burn that falls
  between samples.

Measured, the three vehicles each sized from KSP's pad (28.6 deg):
- **Default rocket** (397,322 kg, insertion at 185 km, coast to 400 km):
  - KSP's delta-v readout equals MERLIN's to the metre per second.
  - Maximum dynamic pressure is 35.02 kPa in KSP against 34.94 kPa. With MERLIN's default book atmosphere, 17.6 %
    thinner than the 1976 standard at 12 km, it is 28.27 kPa.
  - Final orbit 396.6 x 400.9 km against 400 x 400 km. Burnable propellant left 977 kg against 976 kg. Delta-v
    delivered 9,262 against 9,249 m/s.
- **Electron** (15,837 kg, nine engines from one part):
  - Final orbit 499.4 x 504.5 km against 500 x 500 km.
  - FAR's lower drag costs it 111 m/s against MERLIN's 168 m/s through stage 1, so it flies faster and higher.
- **Scout G-1** (15,157 kg): the first time solid stages and launch clamps have flown in KSP. The first flight ended
  108 m/s slow, on a 404 x 590 km orbit against MERLIN's 555 x 763 km. Two causes, both measured:
  - *The 2 kg floor.* Ten parts written with mass 0 came out at 2 kg each. KSP's readout did not show it, because it
    uses the written masses. 8 kg of it on the fourth stage, which burns out at 241 kg, cost about 63 m/s. Fixed in
    the export, as above.
  - *Heading 90 deg.* KSP's compass-heading-90 autopilot pushed 8 deg across the orbit plane when the fourth stage
    lit.

  With the export fixed and `--hold-plane`, Scout ends its last burn at 7,645 m/s inertial against MERLIN's 7,641,
  inclined at 28.57 against 28.61 deg. It finishes 30 km higher and still climbing, so its orbit is 562 x 891 km.
- **Inclination:** the default rocket and Electron were flown on compass heading 90 deg, so their orbits end
  0.2-0.4 deg below the pad's latitude.

The KSP flight is run by a script, outside the GUI, because it needs the game running with kRPC; the export itself
is on the Summary tab.

**What changed in v1.5.0 - the GUI reorganised, Compare designs, MATLAB export, thrust-to-weight optimisation**

*The configuration interface is reorganised by discipline.* Configure and Results are now two workspaces, each the
whole window, instead of a long input column beside a mostly empty results pane. Configure has a tab per discipline
(Mission, Vehicle & fairing, Stages, Boosters, Libraries, Model assumptions), each laying its topics out as panels
across the window, and a search that covers every tab. The number of stages and the strap-ons open the Vehicle &
fairing tab. *Stages* is one table with a column per stage, every cell the
full field (revert, lock, notes and fixes), instead of a tab per stage repeating the same inputs. A solid stage no
longer offers a liquid propellant combination, which the loader refuses on a solid stage anyway.

*A live, to-scale vehicle preview* sits beside the inputs: a side elevation with stage boundaries, diameters, lengths
and a scale bar, redrawn from a real sizing a moment after each change (about 0.1 s: the parsed design and assumptions
files are now kept while unchanged, which also cut opening the design list from 7-8 s to under 3 s the first time and
to nothing after). *Lock all diameters*, on the Stages tab beside *Stage diameter*, sets every stage and the fairing to
one master diameter, keeps strap-ons, deliberately narrower tanks and the fairing's payload clearance, and greys the
locked fields until it is unticked.

*Choices that contradict each other are neither offered nor accepted.* One rule set (`choice_rules.py`) disables the
incompatible options in the page, with the reason, and refuses a design that breaks one: the simple loss form with a
non-circular orbit, an oxidiser as fuel or the reverse, a named combination or real engine with other propellants, a
fixed delta-v per stage with the optimiser on, ground-launch losses for an air launch, and a tank on the propellant-mass relation (Table 8.6) for a propellant it
has no coefficient for (picking HTP-90 now greys that option and offers the volume or pressure-vessel relation). A
refusal in the live preview carries the same *Go to* and one-click fixes as a refused *Size vehicle*. The combination mismatch and the
fixed-split optimiser were warnings and are now errors. `examples/example_engine_database.yaml` broke one: its second
stage named the RL10C-1 and declared RP-1, a half-edited template sized on kerosene with a hydrogen engine's Isp; it
now burns LOX/LH2.

*Every field says what it is.* One table of meanings (`descriptions.py`) describes each parameter the same way in
every design; a description that only repeated the label ("Vacuum specific impulse") is gone, and what a design file
says about its own value is kept beneath as *In this design*. *Used as* in the propellant library is a Fuel/Oxidiser
dropdown, a library combination picks its fuel and oxidiser from the library, the stage-number fields (fairing
jettison, strap-on stage, last ascent stage) list the design's stages, and the Earth model names its constants (the book's R = 6,378 km and mu = g0 R^2 = 398,924 km^3/s^2,
Eq. 3:1 on p.156, checked against the PDF; or WGS-84). Vehicle & fairing flows its panels across the window. A tank
narrower than its stage (Ariane 62's, by the validation case's documented assumption) is drawn inside a dashed outline
at the stage diameter, in the preview and in the drawings. The Drawings tab is drawn to be read in place: the vehicle
(without the report's data panel) and each stage come in screen versions with enlarged lettering, side by side at one
magnification fitting the window's height, with a short segment's name inside it rather than over its neighbour; the
centre-of-mass chart follows underneath.

*Compare designs* replaces Trade & compare: pick any designs (including the one open, unsaved changes and all) and any
of 143 parameters from a categorised browser, group and order them, and the comparison appears - tables with units,
overlaid time histories and drag curves, mass build-ups as tables and bars - with missing values shown as not
available, never 0. Each design is sized once and kept until its file changes; comparisons can be saved. Parameter
sweeps from a trade-study file are still offered, folded at the bottom.

*Export to MATLAB* on the Summary tab writes the whole vehicle as one MATLAB struct in a `.mat` file: inputs with their
provenance, the stages with their propulsion and tanks, strap-ons, geometry, the mass ledger and mass properties, every
check, and every analysis run. `docs/MATLAB_EXPORT.md`, generated from the same schema, describes every field.

*The Cost tab names its model:* TRANSCOST 7.2 (Koelle, 2007), with a note that later editions exist - 8.0 (2010) and
8.2 (2013) - whose revised relations and data are not reflected. The calculation is unchanged.

*Optimise thrust-to-weight too* (Vehicle & fairing, method M111, SUPPLEMENTARY): with the split optimisation on, the
T/W of every stage sized by T/W joins the same search, within ranges that can be set (`vehicle.tw_liftoff_range`,
`vehicle.tw_upper_range`; stage 1 never below the minimum lift-off T/W). Stages with a fixed thrust keep it. The T/W
chosen is written back into each stage's field and shown on the Summary and Staging tabs; a T/W that ends on its bound
is reported. With the simulated losses the loss map now covers T/W as well as the split. With T/W free, the burnout
acceleration limit (`constraints.max_accel_g`, 6 g as shipped) binds; with the split alone it stays a warning, so the
split optimum and its accuracy figures do not move. Without the limit the search ran to lift-off T/W 2.2-2.5 and 8-9 g at
burnout, because the mass model charges thrust only through engine, gimbal and thrust-structure mass. Measured on the
With the simulated losses the maximum dynamic pressure (`constraints.max_dynamic_pressure_Pa`) binds as well: each
flight's peak is kept in the loss map and interpolated like the losses. With T/W optimised, a stage on the book's engine
relation is offered the calibrated one (x1.221, measured over the engine database). Measured on the default design, 6 g
and 44 kPa: the split alone 397,246 kg (book losses) and 349,165 kg (simulated); split and T/W 377,962 kg with the book's
losses (T/W 1.98 and 0.83, held by the 6 g limit) and 322,015 kg with the simulated ones (T/W 1.54 and 0.96, held by the
44 kPa limit; the flown peak 43.8 kPa against 43.9 kPa interpolated; 109 s); with calibrated engines 392,064 kg and
333,170 kg. The flown lift-off optimum, 1.54, is at the top of what real vehicles fly (1.2-1.5).

*The peak q-alpha in the design's winds binds too* (simulated losses): each flight's q x atan(gust / v), computed as the
Loads analysis does over the design's wind profiles, is kept in the loss map and limited by
`constraints.max_q_alpha_Pa_deg`. *Engines that can throttle* (`throttle_min_fraction` below 1) now ease off to hold the
acceleration limit in the sizing as well as in the flight (a longer burn, a capped acceleration), and through maximum
dynamic pressure in the simulated ascent. The loss map's interpolation no longer fails when a coordinate never varies.
On the default design with simulated losses the optimum is now T/W 1.40 / 0.96 at 332,416 kg, held by the air loads in
wind (the flown q-alpha 331,686 against the 331,800 Pa deg limit); with engines throttling to 60 %, 1.41 / 0.97 at
331,963 kg. The shipped engines do not throttle, so no shipped design's result moves.

*The engine database carries documented minimum throttle* for the engines whose pages give one (read 2026-11-30):
Merlin 1D 0.40, Merlin 1D Vacuum 0.39, RD-180 0.47, BE-4 0.40, RD-170 0.40, RS-68 0.58, SSME 109 % 0.615 (67 % of rated
power over the row's 109 %), LE-7A 0.72, RD-191 0.30, and RS-27A and LR87 as not throttleable. The rest publish none and
get none. Picking an engine writes its value into the stage; an engine with no figure puts back the design's own.

*The limits the T/W search holds are tick boxes* (acceleration, dynamic pressure, q-alpha, structure), all on.

*Structure follows the flight loads* (simulated losses): each flown candidate's shells are sized from its loads (book
Chapter 10) and its relation masses scaled by the required thickness against the design as entered, which keeps its own
masses exactly. A single calibration factor was measured over the check cases and rejected as too scattered (tanks 0.26
to 1.64, median 0.44). On the default design the term adds 2.9 t at an unchanged optimum T/W (1.87 with only the 6 g
limit held): the pad case sizes most shells and does not depend on the T/W.
Every limit to respect is now always in view in Vehicle & fairing, never folded among the assumed values.

*A wrong page number corrected.* Book Fig. 9.36 - the generic vehicle's 920 lbf/ft2 (44.0 kPa) and 6,930 lbf deg/ft2
(331,800 Pa deg), the defaults of the maximum dynamic pressure and q-alpha limits - is on p.574, not p.572 as the design
files and method M72 cited it (checked against the PDF; Fig. 9.35, the wind envelope, is on p.572 as cited). The check
cases were regenerated from the corrected source; no value changed.

**What changed in v1.4.0 - one vehicle on every tab, and the analysis tabs checked against the book**

Every tab now describes the vehicle on the Summary: the mass ledger, the sensitivity and uncertainty studies and the
hidden tabs all disagreed with it before. The Structure and Internal ballistics analyses were checked against the
book's PDF and corrected, the Payload environment, Structure, Staging and Uncertainty tabs show the numbers they compute
and explain them, every error points at the input to change, and the app has its own icon.

*The Masses tab added up to more than the lift-off mass*: 406,194 kg against 397,246 kg on the Summary, for one design.
The ledger lists the residual and reserve propellant left at burnout, which is already inside the loaded propellant, and
the tab and the report added it a second time (14 t on Falcon 9, 363 kg on Electron). It is now shown greyed and not
added, and the total is the lift-off mass. The workbook already counted it correctly.

*The Sensitivity tab measured its cases against a different vehicle.* Each case re-read the design file, losing the
optimised Δv split and any unsaved edits, so the 0 % case was not the Summary's vehicle. Every case is now the sized
vehicle with one input changed, keeping its split. The ranges are set about the design: Electron's payload study ran
from 5 to 15 t and now runs from 240 to 360 kg. Densities are offered only for the propellants the vehicle carries, the
tank-mass study compares against the method the design uses, and the configuration comparison names the upper stage's
own propellants. The hidden Architecture and Drop-zone tabs had the same fault and now work from the stored result too.

*The Payload environment tab* shows the load table by flight event (only the report had it), the free-molecular heating
at fairing jettison against the 1,135 W/m² criterion and the fall of outside pressure against 2.5 kPa/s, both from the
Ariane 6 User's Manual (new method M110), with a chart. Vibration, acoustics and shock, which this tool cannot compute,
are listed with Ariane 6's published figures as a reference.

*The wind settings and the pad height moved to the Loads tab*, the only analysis that reads them, and changing one
re-runs the loads without sizing again. *The Staging optimum tab* now shows both optima and the design's own split with
their masses, and explains how each optimum is found.

*Changing the orbit type sets the altitudes that follow from it*: a transfer or geostationary type puts the apogee at
35,786 km, LEO and SSO make the orbit circular, and the note under the field says what changed. A geostationary type at
a 400 km apogee used to fail only when sized, with a message that named no field.

*Every error and warning names the input that fixes it.* Twelve input checks, the post-sizing checks (lift-off
thrust-to-weight, stage and vehicle length, structural factor and others), the orbit errors and the loss-model errors
used to give a sentence and nothing to click. Orbit errors also offer the fix as a button: set the apogee to 35,786 km,
make the orbit circular, raise the inclination to the site's latitude. Two internal accounting checks stay without a
field, because nothing a user changes would fix them; a test fails if any other check forgets its field.

*The Structure tab was checked against the book (Chapter 10) and corrected.* A flight case loaded stages already
dropped: Falcon 9's maximum-acceleration case is at stage-2 burnout, and it filled stage 1's empty oxygen tank with 4.5
g of liquid head, asking for 13.9 mm walls (10.7 mm now, set by buckling on the pad). A vehicle with a solid first stage
stopped the analysis outright, so Vega had no Structure tab. Each shell is now checked in its own stage's material;
solid-motor casings are left out with a note, because the design carries no allowables for a steel or composite pressure
vessel; a tank narrower than its stage carries only its own pressure, because the stage's outer structure carries the
vehicle loads past it. The buckling margin is now taken against the whole compression, as Eq. 10.46 (p.653) does, so a
wall at the required thickness shows a margin of zero; it used to take the pressure relief off as well. A tank's sized
mass now includes its two domes, as the book's area does (p.654). Three page references were corrected. The tab shows
the shell-by-shell table and explains what a sized monocoque is.

*The Uncertainty analysis starts from the vehicle on the Summary*, with its edits and its optimised split; it re-read
the design file. Its tab now shows the lift-off mass range it computes; it showed only the chart, because the numbers
were looked up under the wrong names. It answers a different question from the Sensitivity tab (how far the model's own
mass relationships could be wrong, not what your choices cost), and both tabs now say so.

*Solid motor internal ballistics burns the whole grain.* Only the bore widened, so the propellant in the domes never
burned: on Scout's third stage the burn consumed 597 kg of a 985 kg grain and delivered 61 % of the sized impulse. The
bore's ends now burn into the domes as well, so the total impulse is the sized one, and the design pressure is matched
at the burning area averaged over the propellant, so neither the dying tail nor a motor whose propellant is mostly in
its domes skews it: across six solid vehicles the action time is 0.93-1.22 of the sized burn time. The tab and report
give the action time (until thrust falls below 10 % of its peak, an assumed convention), web burnout, the share burned
in the tail and the peak chamber pressure against the one the casing was sized for, and say which stages were left out
and why. Scout's first two stages used to vanish from it without a word: their propellant (PBAN) had the book's c* only
in a text note and no burn-rate exponent. PBAN and the ammonium-nitrate composite now carry c* from Table 4.7 (p.238)
and the same ASSUMED exponent, 0.35, as the HTPB entry; nothing in the sizing reads either value. The tab explains each
quantity.

*MERLIN has its own icon*: a rocket wearing a wizard's hat, as a black silhouette with a white outline so it shows on a
dark taskbar, on the app, its window and taskbar button, and the page's tab. `tools/make_icon.py` draws it.

*A constant-wind example profile* (20 m/s at every altitude) ships in examples/wind_profiles, and the Loads tab lists
the shipped profiles to pick from, with a box for your own file.

*The "report the apogee manoeuvre separately" option is gone.* It added an informational GTO-to-GEO line, asked near the
top of every design including LEO ones.

**What changed in v1.3.1 - the downloaded app opens**

*The app failed to open on a computer where the zip was downloaded and extracted with Explorer*, and said it needed WebView2.
Windows marks downloaded files, and .NET will not load a marked library. The app now ships .NET's setting that allows its own
(`MERLIN.exe.config`), and the error message names the cause instead of always blaming WebView2.

**What changed in v1.3.0 - trajectory and cost modules reworked**

This release changes two modules. **The trajectory module is rebuilt**: an ascent is now steered, staged, coasted and cut off
on the way to its orbit instead of being flown as one burn. **The cost module is corrected and reworked**: it calculates in
work-years and has its own tab. Trajectory and cost figures differ from v1.2.1. The sizing gives the same masses, except for
designs whose first stage gave no sea-level Isp, splits optimised for lowest development cost, and designs that choose the new
simulated-loss method.

*The ascent is flown to orbit.* It was one continuous burn, straight to the target altitude, on a gravity turn, on an Earth
that does not turn. It is now linear tangent steering above the air (book Eq. 6:59), solved to arrive level; the engine stops
when the orbit is reached and what is left is reported; orbits above 200 km are reached by inserting low, coasting and burning
again (book pp.372-373), or straight in if you choose; the Earth turns under the flight; a solid last stage coasts to the top
and fires level; an air launch starts from its carrier; engines that can throttle hold the acceleration limit; and GTO missions
are flown instead of refused. The way to orbit and the first altitude are inputs under Mission, Trajectory model. The shipped
default now reaches its orbit with speed to spare. Of the 24 check vehicles 14 reach their orbit, against 2 before.

*Checked against real vehicles* ([`ASCENT_VALIDATION.md`](ASCENT_VALIDATION.md)). Sixteen were flown on their published masses,
where a perfect model would leave nothing over: Falcon 9 +24 m/s, Titan II +8, Ariane 5 +21, Pegasus +39, H-IIA +72, Vega C +97,
Delta II +108; the rest is in the table, misses included. Nothing was tuned.

*Simulated losses in the sizing*, off unless chosen: an ascent-loss method that sizes the vehicle with the losses of its own
flight, and lets the split search see them ([`ASCENT.md`](ASCENT.md)).

*Ascent bugs fixed.* Vehicles with strap-ons had the core's back pressure charged twice. A first stage with no sea-level Isp
was sized as if its vacuum thrust lifted it off: `example_htp_kerolox` reported 1.35 and flew 0.92, and is now sized
for 1.35, with 31 % more thrust. Electron, which gives one Isp for both conditions, reported 1.49
and flew 1.15. A coast between stages no longer counts as a moment with no control authority.

*An ascent that does not close shows its closest attempt*, with how far it was from the first orbit. It showed the first one
tried, which could be nearly vertical.

*Corrections to the cost model.* Development cost was wrong in six ways. The engine relation was given the mass of a whole cluster
instead of one engine (2.4 times too much for six). The systems-engineering factor was 1.043 instead of 1.04 to the
number of stages. The fairing and payload adapter were left out. Pressure-fed engines were never recognised. Euro and
yen prices were treated as dollars. Zenit 3SL's GTO payload was listed as LEO. The default rocket goes from 47,500 to
37,700 work-years (as-written split), and "lowest development cost" as an optimiser target gives different answers.

*A Cost tab*, offered when Cost is picked in Analyses. Work-years first, dollars beside them: development element by
element with its share, the average team, production of one vehicle with learning, ground, mission and indirect cost,
cost per flight and per tonne. Every factor (f1, f2, f3, already developed, region, launch rate, number of flights,
assembly mode, utilisation, year) is set on the tab, re-costs at once without re-sizing, and is saved with the design.

*A second source.* Koelle's Handbook of Cost Engineering (TRANSCOST 7.2, 2007), which the book defers to, supplies the
factor values, the production relations, the learning charts and the operations relations (M106, M107). It also
settles Table 17.4: the book's copy of Koelle's Ariane 5 table is misprinted, and all five rows now reproduce.

*Drop zones hidden.* The tab, and the longitude field only it reads, are no longer offered. The map has no coastline, so
it could not say whether an area is over land. The calculation, its exports and its tests remain.

*Documentation.* The manual, README and roadmap were checked against the program. Every default-design figure in the manual
was measured again: many predated the optimised split being on.

*Checked against work-years* ([`COST_VALIDATION.md`](COST_VALIDATION.md)). Koelle's worked examples reproduce. Saturn V
development comes out 5 % high and Ariane 5 5 % low, partly by luck, since single parts are up to 41 % off. Cost per
flight runs high: a median of 1.7 times Koelle's tables for 13 vehicles.

**What changed in v1.2.1 - drawing and table fixes**

* **Common bulkheads.** The shared dome that bulges into the upper tank is now filled with the lower tank's colour,
  in the 2D drawings. It was outlined only, so part of the lower tank showed the upper propellant's colour.
* **Sorting by words.** A column of names sorts alphabetically, A to Z on the first click, with "Stage 2" before
  "Stage 10". Every word used to count as zero, so clicking did nothing.
* **Loads figure.** The vehicle beside the curves is drawn to scale. It had a fixed width, which made a slender
  vehicle look too fat (about 2.7 times, for the default rocket).

**What changed in v1.2.0 - your own propellants and materials, and the first user feedback**

*Your own propellants and tank materials.* A **Library...** button in the top bar, and a **+ own** button beside
every fuel, oxidiser, solid propellant, propellant combination and tank-material dropdown, open a form that adds
an entry of your own to `designs/my_library.yaml` (`user_library.py`). Four kinds can be added:

* a **fuel or oxidiser**: role and density, with the boiling point (blank means storable), insulation and a
  Table 8.6-style tank coefficient optional;
* a **propellant combination**: an oxidiser and a fuel that must both be in the library, and the mixture ratio
  the engines run at, which a stage takes when the combination is picked; reference Isp, c* and the rest optional;
* a **solid propellant**: the cast density, with c* and the burn-rate exponent optional but given together,
  since only the internal ballistics reads them;
* a **tank material**: density, minimum yield, minimum gauge, Young's modulus and thermal expansion, with a blank
  allowable taking 0.633 x yield, the basis every shipped material uses.

Entries are annotated `{v, u, d, s, t}` like the shipped library, every number is range-checked, a source is
required, and a shipped name is refused. They appear in the dropdowns marked "(my library)". A saved design carries
a copy of every entry it uses in a `library:` block, including the fuel and oxidiser a custom combination names, so
it opens on a computer that has never seen your library; the design's copy wins, so editing the library later does
not change a design already saved.

*Library values can be changed from the GUI.* Found while building the above: changing ANY value in the
Propellant library, Material library or Modelling assumptions sections made sizing fail with a KeyError, because
the change was written into the design instead of the library. It now reaches the library, and a saved design
keeps the changed field in its `library:` block rather than touching the shipped file.

*Checked by sizing with custom entries.* Clones of a shipped fuel, alloy, solid and combination size the same
vehicle to the kilogram. Denser fuel gives a shorter, lighter stage; tank volume follows the bulk density of the
combination (N2O/IPA needs 31 % more than LOX/RP-1, the inverse of their 1,026 and 786 kg/m^3 bulk densities);
pressure-vessel tank mass falls as allowable stress times weld efficiency over density rises, Al-Li 2195 lightest
and a 304-class steel heaviest. Solid density changes the motor's length but hardly its mass, because the
published casing relations work from propellant mass, not case volume; that is a property of those relations.

*Uninsulated cryogens are flagged.* Tank insulation is a switch on the stage, not a property of the propellant, so
moving a stage to a cryogen - the shipped LH2 or LCH4, or one of your own - left its tank bare and the vehicle too
light, with nothing said. A new warning, TANKINSUL, says so and offers a one-click switch. No shipped design
triggers it.

*Launch sites.* Two added at a user's request. **CPSP Ustka**, the Polish Air Force range on the Baltic used for
suborbital rockets, is marked suborbital-only and sits at the village of Wicko Morskie inside the range, because no
coordinate is published for the range or its pad. **SUAS Aerospace**, a proposed Irish spaceport whose site is not
yet chosen, sits at a stand-in coordinate (the company's base near Midleton, County Cork), which the row and the
dropdown both say. The site list is now grouped by continent, alphabetical within each, so Kourou is under South
America, and every entry names its country.

*Clearer fields.* "Credit Earth's rotation" is now "Include Earth's rotation". The winds-aloft profile says what it
is and that only the loads analysis reads it. When picking a site has to raise the orbit inclination, the note says
why in plain words, on the inclination field as well as on the site.

*Interactive tables.* Every results table with three or more rows sorts by a click on its heading (largest first,
smallest first, original order), with totals kept at the bottom. The mass ledger can be filtered to one stage or
one group, can leave the propellant out, and shows each item's share of what is shown and of the lift-off mass. Its
stage column names the payload, the fairing and the strap-ons instead of printing the internal numbers 0, -1 and -2,
where the fairing read as "stage -1"; the report's ledger, which called both the fairing and the boosters "upper",
does the same.

*Nothing in the engineering changed for an existing design.* The default design, the examples and the check cases
size to the same lift-off masses as v1.1.0: the TSTO example gives 397,246 kg with the optimised split and 410,003 kg
as written, under both versions.

*Saving to a folder on another drive no longer fails.* The first release run of this version failed on the GitHub
build machine, whose project is on drive D: and whose temporary folder is on C:: showing a saved design's path
relative to the project raised an error across drives. Such a path is now shown in full.

**What changed in v1.1.0 - drag from the vehicle's own geometry, and a vertical rise that is vertical**

*Drag is estimated from the shape being flown.* Every design used to fly on the Titan II curve of book Fig. 6.13,
whatever its shape. The default is now a component build-up from the sized geometry (M104, SUPPLEMENTARY: the
book gives no such method and points to Missile DATCOM, p.358): skin friction, pressure drag on the nose and on
every flare, boattail and base drag, for the core and for each strap-on while it is attached, with the shape
changing as strap-ons and stages leave. The Titan II curve, your own table of Cd against Mach, and a single fixed
Cd are still selectable; the table's `mach_table` and `cd_table` are now inputs in the design file and the GUI,
where before they could only be typed into the YAML by hand. **The ZOOM lift/drag file reader (M62) is removed**
at the owner's request, leaving 103 registered methods; a design that still asks for `zoom_ld` is told to use
`table`. In the GUI the drag model dropdown is always shown under Mission, Trajectory model, with only the inputs of the
model that is selected: tagging the choice `assumed` had folded the dropdown out of sight while the fixed Cd and the
table of the models not chosen stayed in view.

*GUI tidy-up.* The bars of the velocity budget never drew: the fill was an inline element, which ignores its
width, so each line showed an empty grey track. They now show each line against the largest line of the budget.
The **Model checks** and **Architecture & families** tabs are hidden at the owner's request; their code, their
server routes and the `architecture` and `family` commands are unchanged.

*Names and units a first-time user can read.* About sixty input labels were rewritten after an audit of the page
as a newcomer sees it: a bare "Diameter", "Length", "Material" or "Kind" now says of what, "User mass fuel", "Paf a"
and "Tol" are gone, and the "Mer" fold is "Mass-estimating relations". The page shows chamber and tank pressures in
bar, the dynamic-pressure limits in kPa, thrust in kN, allowable stresses in MPa and wall gauges in mm, and converts
back as you type; the design file, saved overrides and the engine are SI as before. Numbers are written one way
whatever the machine's locale (a decimal point, a thin space between thousands), where a Polish machine used to show
"7671,7 m/s" beside "54.87 m". The trajectory summary no longer prints raw keys such as "drag loss mps".

*Did it reach orbit?* The trajectory used to end on a burnout altitude and a speed and leave the reader to work out
what they meant. It now says (M105, SUPPLEMENTARY): the launch site's speed is added back to the flown burnout
state the way the delta-v budget took it out, the orbit that state is on follows from two-body energy and angular
momentum, and its perigee and apogee are set against the ones the mission asked for. The verdict is one of
reached, in orbit but short of the target, or not in orbit. The thresholds are assumptions and are stated where
the verdict is shown: within the larger of 10 km and 2 % of each target apsis, and a perigee above 100 km to count
as an orbit at all. A speed surplus shows as a high apogee, because this model has no cutoff on reaching the orbit.
The check is in the Trajectory tab, on the Summary tab under "What governs this design", and in the report.

*Events timeline.* The Trajectory tab and the report list the ascent in time order: lift-off, the pitch kick,
Mach 1, maximum dynamic pressure, peak acceleration, each burnout, ignition and jettison, with altitude, downrange,
speed, Mach number, flight path angle, dynamic pressure and mass at each.

*What the check finds.* It is a report of what the trajectory already computed, and it is not flattering to every
shipped design: the default two-stage design reaches 399 x 606 km against 400 x 400 km, while the Electron check
case burns out 1,054 m/s short and the strap-on example 528 m/s short. Those shortfalls were already in the
report as a negative speed margin; they are now stated as "not in orbit". Nothing was changed to make them pass.

*Picking a real engine fills the fields.* The pick used to blank the figures the engine supplies and leave the
database to fill them unseen when the design was sized, so the page showed empty boxes for the Isp and the area
ratio. It now writes them in: specific impulses, chamber pressure, area ratio, dimensions and mass where the
source gives them, and the stage's propellants and mixture ratio. A figure the source does not give keeps your
value and the note under the pick says which; the engine's thrust is not written into a stage that sets its thrust
from a thrust-to-weight ratio, and the note says that too. A published engine mass switches the engine mass method
to "mass I give", since that is the only method that reads it. A saved file records each value as the database's.

*Inputs that the chosen method does not read are no longer shown.* Thirty-four inputs now appear only under the
setting that reads them, directly beneath the choice they hang on: the engine length under "dimensions I give",
the tank mass under "mass I give", the three loss estimates under "my own loss estimates", and so on. Each rule
was checked against the code that reads the input. A field that the choice above has just made necessary and
that is still empty is marked.

*The characteristic velocity has a field.* Choosing "from the book relations" for the engine dimensions failed
with a message naming `cstar_mps`, an input no shipped design states and the page had no field for. The field now
appears under that choice, the error takes you to it, and it offers two ways out: the propellant combination
table's reference c* (a theoretical value, and said to be), or going back to typed dimensions.

*Errors and warnings point at their input.* About sixty checks raised a sentence with no field, so the page could
only print it. Each check code now maps to the input it is about (`validation.infer_field`), for errors and for
the warnings on the Checks tab alike. A check about no single input still names none.

*Every real engine was picked and sized.* All 35 liquid engines in the database were picked onto each stage of
the default design in the live page, 70 picks, and each offered fix applied as a user would. 68 end sized. Two
stop at an error that needs a number only the user has: Gamma-2 and BE-4 on stage 1, where the source gives one
specific impulse and not the other, so the design's own leftover value contradicts it. (BE-4 no longer stops
after the correction below.) Every error named an input
the page has and was showing. What that sweep fixed: "Go to" did nothing when the field sat in a closed fold, and
now opens every fold above it; a propellant with no coefficient in the propellant-mass tank relation (UDMH, N2O4,
A-50, LCH4, HTP) was refused in the middle of sizing with no field, and is now refused before sizing with a
button for each tank that needs another method; the sea-level-above-vacuum message gives both numbers and says
which one the database left to the design; and a field the source could not fill carries a note saying so at the
field itself.

*The BE-4 row's specific impulse was the wrong way round.* Its source page gives a single 340 s with no
altitude, and the row had recorded it as the sea-level value. It is now recorded as the vacuum value, with the
sea-level Isp unknown. The grounds are stated in the row: the only page found that names a condition gives 310 s
at sea level and 340 s in vacuum, and 340 s at sea level is more than methane engines at twice the chamber
pressure deliver there. No primary figure was found, so this remains a reading of an ambiguous number, marked
`approximate`, and the unsourced 310 s is not adopted. No validation case uses this engine.

*The delta-v split is optimised by default.* `vehicle.optimise_dv_split` is now on in the default design, the
examples and every check case, at the owner's request. The accuracy figures in `ACCURACY.md` have always been
for the optimised split, while the page sized a check case with its split as written, so Delta II opened in the
page gave 297 t against the documented 231 t and looked like a 28 % error where the documented one is -0.4 %.
The page now reproduces the documented figures. It costs between about 1 and 8 seconds per sizing on the shipped
designs. Where no split gives a vehicle that sizes (the peroxide example and Delta IV Heavy are two), the split
as written is used and the page says the optimisation was not applied, as before. A reference split taken from a
source, such as the Saturn V's from book Example 5.1, is likewise replaced unless the option is switched off.
`size_vehicle` itself is unchanged and still sizes exactly the split it is given; the option is applied by the
page and by the `run` command.

*Grouping.* The engine pick and the propellant combination lead their folds. The cost year has its own "Cost"
fold, the pad height sits with the winds it is used with, the avionics override with the other masses and the
stage length limit with the layout. Three new inputs: surface roughness, nose shape and nose bluntness. The Trajectory tab and the report
show the build-up term by term against Mach number. [`DRAG.md`](DRAG.md) has the sources and the measurements.

*Measured, not tuned.* Against the Saturn V's measured axial force at max-q, −6 %. Against the Vanguard
wind-tunnel curve, 18 % mean absolute error, 34-44 % high from Mach 0.8 to 1.0. Against the book's Titan II
curve, 35 % high, and 89 % high at Mach 5, where the curve falls below the pressure drag of that missile's own
re-entry vehicle. Apollo 11's first stage, flown from the book's masses and engine table, reaches Mach 1 at 64.0 s
against 66.3 s and is within 5 % on speed and 3 % on dynamic pressure at 83 s; that comparison checks the
integrator and cannot tell the two drag models apart. `tools/validate_drag.py` regenerates all of it.

*What moves.* The sizing loop does not: it takes its losses from the book's regression. Everything flown does.
Large vehicles lose 10-25 m/s of burnout speed. The 17-tonne Electron design loses 182 m/s, and most of that is
its `assumed` nose length of 0.8 diameters: at 2.0 the drag loss falls from 130 to 61 m/s.
`fairing.nose_length_over_D` used to affect only the drawing and the fairing mass and now decides a small
vehicle's drag.

*The vertical rise was not vertical.* Found while validating. Before the pitch kick the flight path angle was
left to Eq. 6:43, whose pitch rate is −(g/v) cos γ. In floating point cos(π/2) is 6e-17, not zero, and g/v is
enormous in the first second, so rounding error grew into a real tilt: under a thousandth of a degree at a
lift-off thrust-to-weight of 1.2, a tenth of a degree at 1.18, as large as the kick itself. The angle is now held
at 90 degrees until the kick. Shipped designs barely move, because their kicks were well above the noise.

*The pitch-programme optimiser's "what stopped me" check had a blind spot.* It probed only a lower handover
altitude, so an optimum already at the 1,000 m floor was compared with itself and reported that no limit was
binding, at 99 % of its q-alpha limit. It now also probes a larger steering angle.

**What changed in v1.0.0 - the first release**

No engineering method or result-producing calculation changed. The validation was re-run on NumPy 2.4 and SciPy
1.17 for this release, and all 24 vehicles in `ACCURACY.md` reproduced to the published decimal.

*Portability.* The test suite had only ever run on Linux, and the first run on Windows found two bugs.
`np.trapezoid` needs NumPy 2, while `requirements.txt` allowed 1.24: **the minimum is now NumPy 2.0 and SciPy
1.13.** Exports opened files in text mode with nothing specified, which on Windows meant CRLF line endings and
the ANSI code page, so a KML file could declare UTF-8 while not being UTF-8. Every text file the code opens now
names its encoding, the interchange exports always use LF, and `tests/test_text_files_portable.py` guards this.
A vehicle sheet that is not UTF-8 is now refused with an explanation instead of being read as garbled text.

*Desktop app.* `tools/build_app.py` builds a Windows folder with `MERLIN.exe`, which runs the full GUI in its own
window with no Python and no browser, using pywebview over Edge WebView2. The data folders sit beside the exe, so
the folder is the whole installation. To make that possible, seven modules that each worked out the project folder
from their own location now share `launch_vehicle.paths`. PDF export also tries Microsoft Edge, which ships with
Windows, so it works without Chrome or wkhtmltopdf. The app is distributed as a GitHub Release download, linked at
the top of the README: pushing a version tag runs `.github/workflows/release.yml`, which tests, builds and attaches
`MERLIN-<version>-windows.zip`. The built app is never committed to the repository.

*Name.* The tool is now **MERLIN**, Mass Estimation Relationships for Launch vehicle Initial sizing. The GUI,
reports and workbook say so. The Python package is still `launch_vehicle`.

*Licence.* MIT with an added attribution requirement, by Szymon Błażejewicz, replacing the all-rights-reserved placeholder,
plus a `CITATION.cff`.

*Git rather than archives.* The project now lives in a repository, so `tools/make_release.py` is gone. A
`.gitignore` takes over its exclusions, and `tests/test_project_metadata.py` keeps its version checks.

*Documentation.* This changelog moved out of the README, which is now a front page. Claims that had gone stale
were corrected, among them "no trajectory simulation, no loads" and the commands written as `lv ...`, which never
existed. The method register now ships in `outputs/`, where the docs always said it was. Leftover notes about a
transfer limit were removed.

**What changed in v0.29.0 — launch vehicle families, and the GUI panel v0.28.0 was missing**

*The architecture trade is now in the GUI.* v0.28.0 shipped the `/api/architecture` endpoint and five tests
for it, and no front end at all — the feature was reachable from a terminal and nowhere else, which for a tool
whose primary interface is the browser means it was not really shipped. There is now an **Architecture &
families** tab: pin the open design's stages and sweep the strap-on count, or re-size the core for a fixed
booster set instead. Two new tests guard the wiring rather than the drawing: every tab the page offers must
have something in `render()` that draws it, and every `/api/…` the page names must be a path the server
actually serves. Both would have caught v0.28.0's gap; neither existed.

*Launch vehicle families.* A family is a folder with a `family.yaml` in it, discovered under
`designs/families/`, `examples/families/` or `validation/families/` with nothing to register. **Delta II
7320/7420/7920** and **Ariane 62/64** ship as families, which also closes a gap v0.28.0 left: the Delta II
3- and 4-booster variants existed only as published numbers inside a test constant, openable by nobody. They
are now designs.

A variant is the base design **plus overrides**, never a copy. Three standalone YAMLs would duplicate three
hundred lines three times and let the "shared" core drift apart one edit at a time — the family property would
be an aspiration. Here the variants literally load the same file, so sharing is structural, and the overrides
are the dotted paths `deep_set` and the GUI already use, so a variant is openable with no new machinery. A
test asserts the A62 expressed as overrides on the A64 sizes to the same vehicle as the separately shipped
`validation/ariane62.yaml`, to one part in 10⁹ — the drift the format exists to prevent. Published figures per
variant are optional but, when present, must carry a source and be marked `reference`: a validation set that
accepts an assumption as a published value has started grading itself against its own guess, and the manifest
refuses it by name. The figures the architecture tests measure against are now **read from those manifests**
rather than hard-coded, so the numbers the tool is graded against live beside the designs they describe.

*And the measurement that came out of it.* A family is the one configuration where the shared-core limitation
is checkable rather than arguable, because the variants fly one core and each publishes its own figure. Both
of the tool's answers are wrong, in **opposite directions**:

| | sized on its own | reference core pinned |
|---|---|---|
| Delta II 7320 | −10.0 % GLOM | +23.1 % payload |
| Delta II 7420 | −6.9 % | +19.7 % |
| Ariane 62 | −23.6 % | +51.5 % |

One cause: the tool never carries a core that is **oversized for the mission being flown**. Sized alone, each
variant gets its own minimal core — the A62's comes out near 52,000 kg against the real shared LLPM's
140,000 kg, so it is far too light. Pinned, the A64's core is about 78,000 kg: bigger, still far short, and a
core lighter than the real one *flatters* the payload, because the strap-ons are never asked to lift
propellant this mission does not need. Real core mass runs tool-alone < pinned < real shared, and the published
payload sits below both estimates — the real A62 pays for sharing the A64's core and the tool never charges it.
That also explains why Ariane's errors are about twice Delta II's: the P120C/LLPM split puts far more of the
stack in the shared core. **Nothing is corrected** — two families and five points, with a mechanism that would
be fitted rather than derived, is the situation §6b and R32 already measured. The gain is that the measurement
is now reproducible on anyone's own vehicle: write a manifest, get both numbers. R38 records the experiment
that would split the bias into its two causes.

**What changed in v0.28.0 — pin a vehicle's stages and change its strap-ons**

*The trade a launcher family is built on.* One core, several booster counts, a published payload for each —
that is how Ariane 6, Delta II, H3 and H-IIA are actually sold. The tool could size each variant from scratch
but could not answer the question a designer asks: *take THIS core and upper stage exactly as they are, fit a
different number of strap-ons, what does it lift?* `python -m launch_vehicle.main architecture` answers it, and `--size-core` answers the
reverse — hold the booster set and let the sizing loop draw a core for it.

*Why the existing performance machinery could not do it.* `performance.FrozenVehicle` carries the parallel burn
as a single stored number and its docstring says the parallel phases "are not re-solved". On Ariane 64 that
number is about **−2,900 m/s**: not a contribution but the difference between the serial rocket equation
applied to the core and the phase model's answer for the same stage — a bookkeeping correction, and a property
of *four* boosters. Holding it fixed while removing two would have produced a confident, meaningless number.
`architecture.PinnedVehicle` subclasses `FrozenVehicle` and re-solves `boosters.phase_sequence` for the
requested count, so everything in `performance` that goes through `delta_v()` and `glom()` works on it
unchanged.

*Verified by round trip, then measured against data.* At its own booster count a pinned design reproduces the
sizing loop's per-stage Δv to one part in 10⁹, the same GLOM and the same lift-off T/W, on all six boosted
check vehicles, and the payload root-find returns the design's own payload to better than 0.1 %. Then the
honest part: pinning inherits the core-sizing error of whatever you pin, and against the two families that
publish a payload for several counts of one core it **over-predicts the smaller variants by 19–52 %** — Delta
II 7920's core with 3 GEM-40 gives 3,436 kg against a published 2,800 kg, Ariane 64's with 2 P120C gives
10,910 kg against 7,200 kg. Both families err in the same direction and the two pinned Ariane cores agree with
each other, so it is a model property, not scatter. **No correction is fitted** — §6b already measured that
fitted loss corrections do not survive leave-one-out, and this one would be absorbing a core-sizing error under
the name of a loss model. The bias is printed beside every sweep instead, and the open item it produced (R36,
per-configuration ascent time) names the avoidable half.

*Refusals that are refusals.* A count whose lift-off T/W is at or below 1.0 returns **no payload at all** —
Ariane 64's hydrolox core alone gives 983 kN against 1,518 kN of weight — with the Δv-feasible value moved to
a field that cannot be mistaken for a capability. A count whose boosters outlast the core's propellant comes
back with the phase model's own message and its two solved remedies.

*Also in this release.* An air-lit booster is lift-off mass and no lift-off thrust, so Delta II 7920's T/W
peaks at its six ground-lit boosters and falls after — the ignition-split rule now preserves a design's
ground-lit count rather than inventing an air-lit group a design never had. The R34 infeasible-geometry message
regained the word "infeasible" it lost in v0.27.

*A test that was asserting something its file format cannot carry.* `test_dxf_silhouette_matches_the_geometry`
compared DXF coordinates to 1 nm while the exporters write `{value:.6f}`, so it was only ever passing while
every profile coordinate happened to land on six decimals. It failed on 13.320160296483188 being stored as
"13.320160" — a 3.0 × 10⁻⁷ m rounding artifact, not a geometry error. Reproduced on the untouched v0.26.0
package before changing anything, so it was not a regression. The comparison now runs at half a unit in the
exporters' last decimal (5 × 10⁻⁷ m, half a micron, finer than any CAD tolerance a launch vehicle is built
to), which is the tightest bound the format can actually support; the way to tighten it further is to give the
writers more decimals, not to raise the number in the test.

*And the reason that test looked green: the two runners did not agree.* Chasing the above turned up something
worse than the test itself. The project ships `tools/mini_pytest` as an offline stand-in for pytest, and its
`approx` computed `max(abs, 1e-6 · |expected|)` in every case — so `approx(x, abs=…)` was always at least as
loose as a part-per-million relative check. Real pytest does the opposite: giving `abs` alone **suppresses**
the default relative tolerance. The suite calls that form **151 times across 29 files**, so every one of those
assertions was quietly weaker offline than it reads — `approx(13.32016, abs=1e-9)` was really a 1.3 × 10⁻⁵
check. A suite that is green under one runner and red under the other is worse than no suite, so the shim now
implements real pytest's three documented regimes exactly, including the 1 × 10⁻¹² absolute floor that applies
when only `rel` is given (dropping that floor broke a faceted-volume test offline while it passed under real
pytest — the same divergence in the other direction). `tests/test_python_compatibility.py` now **differentially
tests the shim against real pytest** on fourteen cases spanning all three regimes, and walks the whole suite's
AST for every `pytest.X` attribute the tests reach for. That scan immediately found two more gaps: `mark.
parametrize` was missing entirely, which stopped the offline runner dead on the first file that used it, and
there was no top-level `skip()`, so test_loads.py's two legitimate self-skips were being reported offline as
*failures*. Both are fixed, and the runner now prints `SKIP` for a skip.

Encouragingly, the 151 strict assertions all hold under the strict reading: **the whole suite passes under
both runners — 1,091 tests under real pytest, 1,081 under the offline shim, no failures either way.** The
difference is exactly the ten parametrized cases the shim collapses into their two wrappers, which is the
one behaviour it cannot reproduce without the runner expanding tests.

**What changed in v0.27.0 — two new check vehicles, and a case the tool cannot yet size**

*The payload/altitude confound is broken, and the v0.26 conclusion survives it.* `ACCURACY.md` §6b could not
calibrate an ascent-loss correction because every small-payload check case flew to 500–700 km SSO and every
large-payload one to about 200 km, so the two variables were indistinguishable. **Minotaur I** (580 kg to
**185 km**) is the small-payload/low-orbit example that was missing, and its masses close independently: the
four stage masses from one source plus the payload sum to 35,926 kg against a 36,200 kg lift-off mass
published by another, leaving 274 kg for fairing, avionics and adapter. **Long March 12** (12,000 kg to
200 km) adds the large-payload end. The low-orbit group now spans a forty-fold payload range and its Δv gaps
are −214, +247, −127 and −1,088 m/s — no monotonic relationship to either variable. Re-running leave-one-out
over all eight vehicles with published masses, **nothing still beats applying no correction** (481 m/s null,
best model 516). That is a stronger result than v0.26's: the earlier analysis could not tell the two
hypotheses apart, this one can and finds neither.

*Minotaur I is also the best independent check yet on the v0.26 casing decision.* It predicts stage inert to
a **mass bias of +2.2 %** across motors spanning 770 kg to 20,785 kg of propellant, using `book_steel` on its
two 1960s Minuteman stages and `kibbey_medium` on its two composite Orion motors — its real construction,
not a fitted choice.

*A regression worth admitting.* The v0.26 Kibbey change had been made by editing the generated YAML files
rather than the generator, so the first run of `tools/make_validation_cases.py` in this version silently
overwrote all six solid cases back to the book's constant. The change now lives in the generator, where
regeneration cannot undo it, together with the per-method source text and M-V's exemption reason.

*A whole vehicle class was unblocked, and then four of them added.* The tank geometry check ran at every
iteration **including the crude seed**, which under-fills a hydrolox core whose boosters carry most of the
lift-off impulse: iteration 1 asked a 5.4 m tank to hold 35 m³ where its end caps alone take 58 m³. It was
refusing designs that are feasible once converged. The checks now run inside
`tank_sizing.tolerate_oversized_tanks()` while iterating and the **converged** design is re-checked with the
tolerance released, so a genuinely unbuildable tank still fails identically. The core/booster phasing check
was deliberately left alone and still refuses a starved core. Recorded as **R34**.

That unblocked **Ariane 62, Ariane 64, SLS Block 1 and H3-24L**, and the four of them turn out to measure one
thing no single case can: how far a real core is oversized relative to its own mission, because a real core is
shared across a family.

| vehicle | the core is sized for | published | tool | error |
|---|---|---|---|---|
| **H3-24L** | its own class | 575,000 kg | 552,866 kg | **−3.8 %** |
| **Ariane 64** | itself | 860,000 kg | 779,654 kg | −9.3 % |
| **SLS Block 1** | Block 1B and 2 as well | 2,610,000 kg | 2,343,799 kg | −10.2 % |
| **Ariane 62** | the A64, not the A62 | 530,000 kg | 405,226 kg | **−23.5 %** |

Every one comes out light, and the ordering follows the explanation rather than the vehicle size. Two
independent checks make it more convincing than the lift-off masses alone: H3-24L's boosters come out at
exactly their published 67,200 kg, and SLS Block 1's length lands at 95.2 m against a published 98.1 m.
**Read an absolute mass from this tool as the mass of a minimum vehicle for the stated mission, not as a
prediction of what a manufacturer will build.**

*Long March 6A was rejected on data* — its four FG-112 boosters carry 67 % of lift-off thrust and no source
publishes their propellant mass, inert mass, Isp or burn time, so deriving it from the lift-off mass would
have meant fitting to the number under test.

*A reference-quality audit, prompted by Zhuque-2.* `tools/reference_quality.py` reports how much of each case
is sourced rather than assumed, and flags any case whose *critical* inputs — Isp, thrust, propellant load —
are assumptions. Zhuque-2's −31.7 % error turns out to measure an assumption, not the model: its three Isp
values are tagged `assumed` with source text reading "TQ-12 Isp not found", its engine is a named placeholder,
and a plausible 15 s Isp reduction moves its error to −19.0 %. Those values were **not** adjusted — picking an
Isp because it shrinks an error is tuning an input to match a vehicle. Long March 12 lands on the same list
(the uprated YF-100K's Isp is unpublished), which is the audit catching a case added in the same release.

**What changed in v0.26.0 — the solid mass model, and a calibration that was measured and then refused**

*The solid error is closed.* Composite-cased solid stages now use Kibbey's size-dependent NASA relation
instead of the book's flat casing constant (Eq. 8:18, k = 0.1154), which carries no scale term and so
predicts the same inert fraction for a 141-tonne P120C as for a 215 kg Altair. Measured on the 16 published
solid stages at their published propellant loads, mean absolute stage-inert error falls **51 % → 23 %** and
median bias **+52 % → −8 %**; across all eighteen check vehicles with everything else held constant, mean
absolute GLOM error **on the as-written splits** falls **37.8 % → 18.0 %** with every liquid vehicle
unchanged to the kilogram (that comparison holds the split fixed so the casing relation is the only variable;
with the split re-optimised the same 18 vehicles average 11.4 %). With the
split re-optimised, the solid group goes from a median \|error\| of **33.4 % to 8.0 %**. Vega and Vega C now
land at +0.5 % and +4.6 %. **Steel cases were deliberately left on the book constant** — Kibbey on a
segmented-steel case is 45–49 % light, where the book's steel k is within −2 % to +5 %. Two honest
consequences: solid estimates are no longer reliably conservative (Scout, Pegasus and Epsilon now
*under*-predict), and motors below about a tonne of propellant are still badly served by every relation.

*A loss-model correction was fitted, tested, and not shipped.* The Δv gap against each vehicle's own
published masses looks like a clean small-vehicle bias, and it is not: payload and altitude are perfectly
confounded across the check set, and M-V — the only vehicle with a small payload to a *low* orbit — refutes
both a payload fit (out by 1,209 m/s) and an altitude fit (1,034 m/s). Leave-one-out, **every candidate
correction is worse than applying none**. It only looked good with M-V deleted, and M-V was deleted on an
assumption its own design file refutes. [`docs/ACCURACY.md`](ACCURACY.md) §6b records the whole
attempt, including what data would make it calibratable.

*The ascent module no longer reports what it cannot model.* A GTO or GEO mission is not flown at all now,
because the real vehicles fly those as burn–coast–restart (Atlas V 551 uses three Centaur burns around a
508 s and a 9,000 s coast; Delta IV Heavy three DCSS burns through a 117 × 851 nmi parking orbit) and this
model burns every stage continuously to depletion. The Trajectory tab says "not simulated for this mission
class" rather than presenting a failed shoot as a diagnosis. Ariane 5 ECA is the case that proves this is
about the profile and not the orbit: its ESC-A is **not** restartable (945 s, one burn, direct ascent), and
its ascent failed because the tool gives it twice the real propellant.

*An offered one-click fix sat exactly on a boundary.* The suggested casing diameter was 0.5 mm inside the
feasibility limit, which does not survive the design re-converging — narrowing a stage changes its mass,
which moves the limit. Measured: 0.5 mm failed, 1 % failed, 2 % was the first that settled; the offer now
carries 5 %, verified on all 14 solid stages in the check set.

**What changed in v0.25.1 — a session spent using the GUI, and five things it turned up**

Not a feature release: this is what came out of building vehicles in the browser rather than testing modules.
All 31 shipped designs open and size through the GUI with no script errors, Save and reopen round-trips to
the kilogram, and every download works — but five real defects surfaced, four of them invisible from the
command line.

*A failed analysis was presented as a result.* Ariane 5 ECA, Delta IV Heavy and Atlas V 551 do not converge
their ascent trajectory — the shooting method cannot fly a stage that burns continuously for 1,300–1,900 s,
which is what the model builds for a mission the real vehicle flies with a coast and a restart
([`ACCURACY.md`](ACCURACY.md) §9 has the measured breakdown across all 24 check cases). The
Trajectory tab rendered that failure as though it were an answer: **burnout altitude −0.22 km** (the vehicle
had hit the ground), **max-q 4,833 kPa** (fifty times reality), under four authoritative-looking charts, with
"Converged: false" as the first of four unremarkable table rows. It now leads with a red banner saying the
analysis did not converge, **why** (the shooting status, which was not reported at all before), that the
figures below describe the failed attempt rather than the vehicle, and which other analyses produced nothing
as a result. A design whose trajectory does converge gets no banner.

*Naming a real engine did nothing.* Pick "Merlin 1D" for stage 1 and the lift-off mass came back identical
to the kilogram, because the database never overrides a value the design file states — a deliberate,
documented contract, warned about three times, but only in the Checks tab. At the dropdown itself nothing
happened, which reads as a broken control. The pick now **clears the figures that engine supplies**, exactly
as picking a propellant combination sets the fuel and oxidiser, and says what it cleared. Merlin 1D now takes
the shipped default from 410,003 kg to 382,231 kg, RD-180 to 332,231 kg.

*Any stage past the second opened collapsed.* `OPEN_SECTIONS` named "Stage 1" and "Stage 2" literally,
written when every design had two. So Scout's four stages opened with two of them folded away, and a stage
added with the new stage-count control arrived collapsed — with the fields the note had just told the user to
fill hidden behind a disclosure. Every stage a design has now opens.

*The liquid/solid switch was filed under housekeeping.* A liquid design does not spell out `stage_type`, so
the row is synthesised and honestly tagged `assumed` — and the panel folds assumptions away, which put the
one control that turns a stage into a solid motor behind a disclosure reading "N assumed or unused values".
A control that changes the shape of the design is not an assumption, and is no longer treated as one.

*Validation errors pointed nowhere.* The geometry and sizing errors have named their field for several
versions; `validate_spec` still raised a bare sentence, so the fairing being too narrow, the payload envelope
not fitting and a jettison stage out of range left the user to find the input themselves among several
hundred. Those now carry a field and computed one-click fixes — "Widen the fairing to 3.00 m", "Or shrink the
payload envelope to 2.80 m" — each verified to resolve in a single click. Warnings carry them too, so the
Checks tab offers the same jumps and buttons a hard refusal does.

Also: several dropdowns clipped the value you had *chosen* ("Geostationary tran…", "None - core stage…"), so
the select column is wider.

**What changed in v0.25 — the optimiser stopped being a footnote, and was caught failing silently**

*It was optimising nothing you could act on.* The report printed an optimal delta-v split beside a vehicle
sized from **your** split — two different rockets in one document, with the better one reachable only by
reading the number off the report and typing it back in by hand. `vehicle.optimise_dv_split` now replaces
the allocation **before** sizing, so the mass, geometry, loads, drawing and cost all describe the same
vehicle as the split that is reported. Off by default, because the staging split is a decision the user
makes; when it is on the GUI writes the applied split into the panel with its revert arrow, and the design
file is untouched until you save.

*And it was silently returning the wrong answer.* On `examples/example_3stage_leo.yaml` the equal split does
not size at all. Every neighbouring point in the simplex is equally infeasible, so the local search saw a
flat penalty with no gradient, **gave up after 11 evaluations and returned the equal split it started from —
reporting it as the optimum**. Nothing checked the `success` flag, so the GUI would have written that worse
split into the design and announced it as roughly a trillion kilograms lighter. A multi-start finds
**338,329 kg against that design's own 355,389 kg**. The search now samples the allocation simplex first,
keeps the feasible points and refines from the best of them; the spread between starts is reported rather
than claimed away; and a search that finds nothing comes back as a failure with the reasons counted.

*Three objectives, and one of them was a trap.* `glom`, `cost` and `payload` are now selectable. `cost`
means **development** cost, because the chapter's cost per flight is a rule of thumb on payload mass that
was measured not to move by a single dollar across a 28 % spread of lift-off mass — an objective blind to
what it is optimising. The development CERs are mass-driven and do respond, and they give a genuinely
different answer: on the shipped default, lightest is near 35/65 and cheapest to develop near 46/54.

*The sizing loop's own seed was checked while we were at it*, prompted by Balesdent (2011) App. B, which
found a fixed-point iteration landing on different optima from different seeds. Swept over s = 0.05–0.18 on
five designs, our converged GLOM is **identical to ~1e-8** — one fixed point, and now a test. No trajectory
quantity enters any objective, deliberately: the drag model is a single C_D(M) curve and there is no
throttle profile. The whole thing is written up in [`docs/OPTIMISATION.md`](OPTIMISATION.md).

**What changed in v0.24.1 — strap-on boosters became an input too**

*Same gap, same shape.* The model has flown strap-ons since Ariane 5 ECA, Atlas V 551, Delta II 7920, Delta
IV Heavy, H-IIA 202 and Soyuz-2.1b became check cases, and the GUI renders all 32 booster fields — but only
for a design whose file already carried a `boosters:` block. A design without one had no way to get them;
Ariane 5 had no way to lose them. There is now a **Strap-on boosters** control beside the stage count:
none, solid, or liquid.

The donors are chosen by measurement, not by obviousness. Solid comes from the generic GEM-class motor in
`examples/example_boosters.yaml`, liquid from **Soyuz-2.1b** — and explicitly not from Delta IV Heavy, whose
Common Booster Cores carry 200 t each at 5.1 m and drive any smaller core out of propellant before they burn
out. That was the one graft of four tried that would not size. Removing the block touches nothing else:
`attach_stage` is pinned to stage 1, so there is no index to clamp and no delta-v split to rebalance.

*Three defects found by building it.* The booster path called the solid-motor casing sizer, which names its
way out as a bare `diameter_m` — a serial stage completes that to `stages[N].…`, but nothing completed it
for a booster, so the GUI was handed a path resolving to nothing and the one-click fix died with "unknown
parameter path". The "no thrust left for the core" refusal carried no field at all; it now says the boosters
alone already produce a lift-off T/W of *x* against the *y* asked for, and offers the T/W that makes room.
And the "core runs out of propellant" fix **oscillated**: shortening the burn moves the very limit it is
solving, so a 2 % margin has the user clicking forever. It is 10 % now, because 10 % is what converges — and
when the boosters dwarf the core the refusal leads with shrinking them instead, since retiming is the wrong
lever there. An offered fix that loops looks like progress and is worse than none.

*A result worth knowing:* take the EAPs off Ariane 5 ECA and the tool sizes it at **738 t, lighter than the
855 t with them**, with the core nearly tripling. Not a bug — the EAPs run at about 275 s against the
cryogenic core's ~430 s, so core propulsion buys the same delta-v for less propellant. Strap-ons are for
thrust off the pad and a smaller core, not for efficiency. The first test written for this asserted the
naive opposite and was wrong.

**What changed in v0.24 — the number of stages became an input**

*It never was one.* The stage count was the LENGTH of the `stages:` list in the YAML, so a new design was
two-stage because the shipped default has two stages, and a three-stage vehicle meant editing YAML by hand.
Staging is the first decision in conceptual design. It is now the first control in the input panel, above the
sections, because it is the shape of the design rather than one of its values — and like the liquid/solid
switch it rewrites the document rather than setting an override, because adding a stage adds a whole
annotated sub-document.

What makes it safe rather than merely possible is that nothing moves silently. A new stage is **grafted from
the uppermost stage of the shipped example** of the same type, so it arrives with real units, descriptions,
sources and provenance tags; the donor's *upper* stage is used and not its first, because a first stage
carries a sea-level nozzle and a first-stage thrust-to-weight that above the atmosphere would quietly cost
delta-v. It goes on top, takes the cross-section of the stage below it, and the **delta-v split follows with
the existing stages kept in proportion** — a 44/56 decision stays a 44/56 decision — re-tagged `assumed`,
because whatever the user chose, it was not this. The fairing jettison stage and `last_ascent_stage` are
pulled back inside the new count, and the fairing is widened if removing a stage left it narrower than the
new top stage. Every one of those is named in the note shown against the control.

*Asking for one stage to orbit now gets an explanation instead of `mu*s >= 1`.* The seeding failure is the
rocket equation — one stage at 10 % structure cannot exceed Isp·g₀·ln 10, about 6,550 m/s at 290 s — and it
is one click away now that the count is a control. It says what the stage was asked for, what the ceiling is
at that Isp, and that the delta-v needs spreading over more stages, with a button that goes to the control.
`gotoField` used to bail out silently on a field with no input row behind it, which would have made that
button do nothing.

*An outside MER compilation was evaluated and rejected, with the measurement published.* Rohrschneider's 2002
Georgia Tech database was checked for solid-motor relations: it has none — its 28 sections are a winged-RLV
breakdown (Wing, Tail, TPS, Landing Gear, Crew & Gear) and its only solid content is an SRB attach-structure
coefficient. Where it does overlap, it was measured rather than assumed: its engine relations come out at
42–67 % mean absolute error against the 16 engines in the database, against **31.9 % for the book's
Table 8.9**, because a thrust-proportional rule fixes installed T/W at ~49 and overpredicts small
high-expansion engines fourfold. Its avionics relation predicts 663 kg of avionics on Vega's 147 kg AVUM. All
of it is in [`docs/EXTERNAL_MERS.md`](EXTERNAL_MERS.md) with the arithmetic to reproduce it.

*Packaging is a script now, and a checked one.* `tools/make_release.py` builds the archive, excludes
residuals by declared reason (bytecode, GUI drafts, saved designs, generated outputs), and **refuses to write
an archive that is missing anything the tool needs to run**. That check immediately found a file this
project's own documentation referred to and that has never existed. It also warns, on every build, that the
all-rights-reserved LICENSE still names `<COPYRIGHT HOLDER>` — a gap only the owner can fill, so it is
stated rather than invented. Section 7 of the user manual was renumbered: this session's additions had
collided into three duplicate numbers and the contents list was missing half the subsections.

**What changed in v0.23.1 — a syntax error on older Pythons, and the staging field made legible**

*It would not run at all on Python 3.11.* `report.py` had a backslash inside an f-string EXPRESSION, which
is PEP 701 syntax accepted only from 3.12; before that it is a hard `SyntaxError` and the module never
loads. The project declares support for 3.10. A guard for this existed and checked two PEP 701 forms but
not this one — and the first fix for THAT was written as an `elif` after the nested-quote test, so the very
token carrying the backslash was consumed before it could be examined. Both are fixed, and since an older
interpreter turned out to be installed, the suite now **compiles every file with the oldest Python on PATH**
and differential-tests the detector against it over twelve constructs, legal look-alikes included.

*The tank geometry error told users to set a field that did not exist.* `tank.diameter_m` is read by the
sizing code and documented as method M47, but appeared in no shipped design file, so it was in no form and
could not be set. Added to all 50 tank blocks. That error now carries the field and a **"Narrow this
stage's tanks to 1.12 m"** button, like the solid-casing one; where flattening the domes would need an
aspect ratio of 27, the tool says so instead of offering a flat plate as a fix.

*A GUI audit, done by method rather than by eye.* Comparing every key the loader reads against every field
any shipped design exposes found four inputs that existed only in the loader: `tank.diameter_m`,
`tank.user_mass_fuel_kg`/`_oxidizer_kg`, `engine.geometry_method`, plus `avionics_mass_override_kg` and
`max_length_m`. The worst was `user_mass`: **selectable in the tank-method dropdown**, and without its
fields it sized the tanks at zero, silently, for a vehicle 5 % light. That is now a hard error naming the
field, and the check is a permanent test. The **sensitivity studies and configuration comparison** — which
ran in the CLI by default and reached the Excel workbook — had no way in from the browser at all, and are
now a tab of their own.

*The delta-v split is no longer a list of fractions in a text box.* It was the most consequential input in
the design and read like a debug field. It is now one percentage per stage, each showing the m/s it buys, a
running total that says when it does not add up, and **"Find the lightest split"** — the optimiser that was
already in the engine with no button anywhere. On the shipped default it finds a split 73.9 t lighter.

**What changed in v0.23 — six faults found by using it, and three more materials**

*Eight shipped designs could not be sized in the GUI at all.* Saturn V, Falcon 9, Titan II, Vega C, Epsilon,
M-V, Zhuque-2 and one example returned `is not valid JSON`. The cause was one line: Python writes `NaN` and
`Infinity` into JSON, which `JSON.parse` rejects **for the whole document**, so a single legitimate
not-a-number — a trim deflection for a stage with no gimbal authority — lost the entire response. Non-finite
values now travel as `null`, with a note saying which case it was, and a test sizes every shipped design and
parses the result strictly.

*Picking a launch site broke sizing.* The site dropdown pushed a longitude into a field **no design had**, so
the tool refused with `unknown parameter path 'mission.launch_site.longitude_deg'` — which read as it
demanding a longitude it had just been given. Every design now carries `site` and `longitude_deg` leaves, and
a check case that names a site no longer reports its library-filled latitude as an empty field.

*Save on a new configuration raised a raw `TypeError` and left a broken file behind.* It wrote the file, then
validated it by loading it, and a deliberately blank field failed the load after the write. Saving is now
atomic — temp file, validate, move — and a part-filled design is refused by name: "Fill in 'mission > payload
mass kg' and 13 other(s)".

*Errors now point at the field and offer the fix.* An impossible solid casing used to say "reduce the
diameter or add propellant"; it now solves both exactly and offers **"Make this stage no wider than
0.554 m"** as a button that sets the value, beside the field it belongs to. A test applies the suggested
number and asserts the design then sizes.

*The Open dialog offered a trade-study file as if it were a vehicle.* It is listed by content now, not by
name.

*Three more structural materials*: stainless 301 full-hard, stainless 304L and Ti-6Al-4V, each with sourced
properties and all derated on **the same 0.633-of-minimum-yield basis** as the existing aluminium, so a
material trade is decided by metallurgy rather than bookkeeping. A `MATUNUSED` warning fires when a design
names a material that its own tank mass method ignores — which is most of them, and was previously silent.

**What changed in v0.22 — drop zones, and a release pass**

*Where each jettisoned item comes down.* A new `Drop zones` tab and three new modules: each spent stage,
fairing and strap-on is flown from its separation state down to the surface, and the result is an impact
point with an along-track dispersion interval, exportable as **KML** (Google Earth) or **GeoJSON** (QGIS).

*An item that does not come down is not given a landing.* The orbital test is done in inertial terms, adding
the rotating surface's eastward speed, so an upper stage released near orbital speed is reported as staying
up rather than having an impact point invented for it.

*What sets the size of a hazard area — measured, and not what the first guess said.* Sweeping a tumbling
stage's drag coefficient over its whole plausible range moves the impact point **12 km out of 1,084**, about
1 %, because nearly all the downrange is flown in vacuum. A **5 % error in separation speed moves it 100 km**.
The drop zones are therefore downstream of the mass model: at roughly 20 km per percent of separation speed,
the 33 % solid-vehicle mass error in `ACCURACY.md` is worth a hundred kilometres or more of impact point.

*An item that cannot be placed is not placed.* A stage separating near orbital speed has a dispersion corner
that never comes down; integrating it anyway yields a "hazard area" 36,000 km long. Such items are reported as
**not localisable** — nominal point, no box. On Vega C that gives three drawn zones, one marginal stage and
one that stays in orbit.

*Three things that were command-line only are now in the GUI.* A **Trade & compare** tab runs declared
trade-study sweeps and sizes several designs side by side, showing the same table the CLI and the report use;
the Report tab gained a **Download PDF** button. `import-vehicles` is still command-line only.

*The release pass found four defects worth naming.* Two GUI checkboxes ran nothing at all — the ascent
optimisation was requested under the key its RESULT comes back as, and stability was offered without the
trajectory it is computed from. `pandas` was a declared dependency that nothing imports. And the version in
`pyproject.toml` had been left behind at 0.21.0. All four are fixed and the first two now have tests that
compare the browser's study vocabulary against the keys the engine actually gates on.

*The width of every box is an assumption, stated as one.* A pitch-plane trajectory has no cross-range state
at all, so nothing here predicts it. The drawn half-width is floored at the Coriolis cross-range the descent
model omits (40–92 km), so the area is never narrower than an error known to be missing from it.

**What changed in v0.21 — an accuracy document, and two more solid vehicles**

*[`docs/ACCURACY.md`](ACCURACY.md) is the new headline.* It answers the two questions the validation
report only answered in pieces: how far off is each of the eighteen check cases, and **which part of the
model put it there**. Each vehicle's error is attributed to a delta-v part, a mass part measured at the
published propellant load, and a measured `dGLOM/dInert` sensitivity.

*The headline numbers.* All-liquid vehicles: **9.4 % median absolute GLOM error** over twelve cases.
Vehicles with serial solid stages: **33.4 %** over six.

*And the explanation.* The gap is not one mistake. It is two model errors that land on the same population
multiplied by a sensitivity three times higher there — liquid vehicles sit at `dGLOM/dInert` of 0.11–0.79,
solids at **1.16–1.87**. The solid mass model is worse *and* it matters more.

*Two new check cases, both with authoritative data.* **M-V** (ISAS/JAXA's own configuration page — the only
case sourced from the agency that built the vehicle) and **Vega C**. That takes the serial-solid sample from
four to six, and moved the median from 43.7 % to 33.4 %.

*M-V is the most interesting vehicle in the set, because it breaks the pattern.* Its first stage is
**heavier** than the book's constant — inert/propellant 0.153 against k = 0.1154 — where every other solid
here is lighter. It lands at **+3.9 %**, the best solid result in the suite, and it does so because a
−1,058 m/s delta-v surplus cancels a +34.2 % mass bias. Two large errors in opposite directions. The book
is not conservative about solids; it is uncalibrated, and which way it errs depends on the vehicle.

*Three bugs found while doing this.* The delta-v optimiser ignores casing geometry and can starve a stage
below what its own diameter holds (M-V's 2.2 m third stage); the full-outputs step forced the optimised
fractions regardless of feasibility, which killed the whole run; and Vega C's stage inert masses differ by
**20–54 %** between two sources for the same three motors, which is now reported rather than averaged away.

*One error that is not a bug.* Scout and M-V raise `ENGFIT` on their as-published split: the nozzle is
computed from the thrust the *sized* vehicle needs, and a nozzle for a 54 t Scout does not fit a 1.14 m
case. That is a true statement about an oversized design, so it is left in rather than suppressed by
quietly lowering an assumed expansion ratio.

**What changed in v0.20 — solid motors, measured instead of assumed**

*The question that started it: why do solid stages disagree with real data?* The answer turned out to be
four separate things, and the first one is that the tool was comparing a **motor** coefficient against
**stage** figures. The book's k_SRM covers a case, insulation, nozzle, thrust structure and TVC. A published
"stage inert mass" covers those plus skirts, interstage, avionics and separation hardware — and on Scout's
third stage that gap is **237 kg against a 98 kg motor**.

*55 motors, measured.* `solid_inert.MOTOR_DATASET` holds the STAR family, whose loaded and burnout masses
are published together, so the difference is motor inert with nothing else in it. They span 25–4,590 kg of
propellant. What they show is that **motor inert fraction is not constant**: it falls from ~0.18 at 30 kg
toward a floor near 0.060, so the book's single k = 0.1154 crosses the real curve near 150–200 kg and is
**36 % low below 100 kg and 26 %, 44 % and 51 % high** in the bands above it.

*A relation fitted to them.* `star_motor`: f = 0.0602 + 0.0051 (m_p/4536)^(−2/3), MAPE 14 %, bias +2 %. Two
independent checks — the fitted floor lands on the 0.060 Kibbey published from different data, and on
**Star 31, absent from the dataset and sourced from Thiokol rather than Wikipedia**, the book is +51.0 % and
this relation is **−5.8 %**.

*Eleven real motors in the database*, Star 17A through Star 63F, each with its own published
inert/propellant ratio — 0.0616 to 0.125, where the book uses 0.1154 for every one of them.

*Why nobody noticed.* Two errors were cancelling: the book over-predicts the motor while the build-up
under-charges the stage equipment. Across twelve stages the book's stage-level bias is only +1.3 % median —
against 24.5 % MAPE. **The cancellation is accidental and size-dependent**, so it protects nothing on a
smaller vehicle.

*A latent bug, found and fixed.* Naming a real motor loaded its published k into `casing_mass_fraction` and
then a stage stating `book_composite` ignored it — 148 kg of book motor against 98 kg of real motor, while
the user believed they had selected real hardware. That now warns, and every solid stage declares whether it
is a **real motor** or a **notional** one.

*What it is worth.* A three-stage solid carrying 150 kg to 500 km polar comes out at **45,148 kg** with the
book's coefficient and **34,945 kg** with the real Star 37FM — **29 % apart**, which is larger than the
margin most liquid-versus-solid trades turn on.

*Scoping, honestly.* `star_motor` is fitted to apogee-kick motors — no TVC, no flight structure — and runs
31 % light against real launch-vehicle stages. Those are two populations about 40 % apart, so it is scoped
to upper-stage class and says so in every source string it emits. Two things were tried and rejected: a pure
power law (no floor, misses the big motors by 25 %) and a size-dependent LV-stage relation (18.8 % MAPE
against Zandbergen's 19.9 % on N = 17 is noise, and its steel form predicts f > 1.0 at 215 kg).

12 new tests, 825 in total, all passing.

**What changed in v0.19 — Scout G-1, and what a four-stage solid exposes**

*A new check case, chosen to break things.* The NASA/LTV **Scout G-1** is the smallest vehicle in the
validation set and the only one whose **per-stage inert masses are published by the manufacturer** — from
Tanck & Williams (LTV Missiles and Electronics Group), citing the **SCOUT Planning Guide** (LTV, May 1987).
Its four solid stages run from 12,817 kg of propellant down to **215 kg**, which is 14× below the smallest
stage the published inert relations were fitted to. Two of the four are independently corroborated:
Zandbergen's table already carried Scout stages 1 and 2 at exactly these figures, and Thiokol's own catalogue
gives the Star-31 a propellant load 1.0 % from LTV's.

*It broke four things, which is what it was for.*

1. **The published relations under-predict small stages badly.** Given Scout's published propellant and asked
   only for inert mass — no delta-v, no Isp, nothing that could absorb the error — every applicable relation
   came out 30–75 % low on the two small upper stages, against an in-sample bias of −3 % to +1 %. Both stages
   are below the fitted floor of every Zandbergen relation. They are now kept in
   `solid_inert.OUT_OF_SAMPLE`, deliberately **apart** from `DATASET`, because adding them to the fitting set
   would quietly change what "fitted to 34 stages" means.
2. **An affine relation must never be extrapolated downwards.** `zandbergen_steel_S2` is
   `0.1689 m_p + 509 kg`; on a 215 kg stage the constant alone is 509 kg, giving an effective k of **2.54**
   and a vehicle **378 %** too heavy. The tool already says `EXTRAPOLATED` in the source string and warns —
   nothing acts on it. Now roadmap **R30**.
3. **The validation report's own "published casing k" column double-counts.** It feeds a *stage-level*
   published ratio into a *motor-level* input, after which the build-up adds skirts, avionics and margin on
   top. At Pegasus' k = 0.091 it hides; at Scout's stage-2 ratio of **0.282** it produces 72 t against a
   published 21.7 t. Scout is excluded from that column and the Pegasus/Vega entries are now flagged as not
   to be quoted. Roadmap **R31**.
4. **A third of the error is not the mass model at all.** Scout's own published masses and Isp give
   **9,087 m/s** of ideal delta-v; the tool asks for **9,738 m/s**, against an ascent-loss regression whose
   stated RMS error is ~260 m/s. Roughly **35 of Scout's 55 points of GLOM error are the loss model and 19
   are the mass model** — and every previous solid case in the report had attributed the whole error to the
   casing MER. Roadmap **R32**.

*And it corrected a claim this project had been making.* "Solid stages come out 1.2–1.6× heavy" was true of
every modern filament-wound motor in the set and is **not** a general statement. Scout's four stages come out
at 1.05, **0.73**, **0.66** and 1.34: a 1960s stage carrying its guidance section is *heavier* than the book's
coefficient, not lighter. The coefficient describes Shuttle-SRB-era steel hardware and is wrong in both
directions once you leave that era.

Scout itself lands at **+62 %** on the optimised split — the worst case in the set, and the smallest vehicle
in it. The six legitimate in-range relation combinations span −21 % to +5 %, bracketing the published 21.7 t.
Median absolute error over all sixteen cases is now **15.0 %**.

11 new tests, 813 in total, all passing.

**What changed in v0.18 — the user-experience pass**

*You can say where it launches from.* `config/launch_sites.yaml` holds **28 real launch sites** with sourced
coordinates — American, Russian and Kazakh, Chinese, European including **Andøya, Esrange and SaxaVord**, and
the rest — grouped by region in a dropdown. Picking one fills the latitude and then does the thing that
actually matters: a direct ascent cannot reach an inclination below the site latitude, because
`sin β = cos i / cos φ` has no solution there, so an inclination under that floor is **raised to the floor with
a note saying why**. Picking Kennedy (28.6082°) on the shipped default (28.5°) would otherwise have put the
mission one tenth of a degree under its own floor, and the user would have met that as an infeasibility on
pressing **Size**. The library deliberately holds **no pad altitudes** — the sources give none — and **no
range-safety azimuth corridors**, which are per-pad, per-vehicle and per-year; none were invented to fill the
gap, and the file, the module and the manual all say the floor is a *necessary* condition for a direct ascent,
never a sufficient one.

*There is a New button, and it clears the brief rather than the file.* What a new design asks for is the
payload, the orbit, the site, the diameters, the staging split, the engines and the Isp. What it leaves alone
is everything the method owns. The obvious rule — clear every leaf tagged `provenance: user` — was tried and is
**wrong**: it picks up `throttle_min_fraction` (1.0, meaning no throttling) and `launch_site.altitude_m` (0.0,
sea level), and clearing the first makes the design unsizable. So the brief is a written-down list with a
reason per field, shown under each cleared field. Sections holding a cleared field open themselves, the header
counts what is still empty, and **sizing an incomplete design leads with the empty fields** instead of with
whatever arithmetic reached the `null` first — which for a blank payload envelope was a bare
`TypeError: unsupported operand type(s) for *: 'NoneType' and 'float'`.

*Save means save.* Once a design is bound to a file of its own, **Save** overwrites that file — same path, no
dialog, no second copy — and the header says which file it is. **Save as** takes a new name and switches to it,
asking before replacing anything. Neither can touch a shipped file: `config/`, `examples/` and `validation/`
are reference material, and a check case quietly edited is a check case that no longer checks anything.

*A stage can be switched between liquid and solid.* This is the one edit that cannot be an override, because
the two are different documents — fuel, oxidiser, engine and tanks against propellant and motor. The new block
is **grafted from the shipped design of that type** rather than from a template written for the purpose, so it
arrives annotated with its own sources and nothing has to be kept in step with the book twice. Your name,
diameter, structure mode, separation hardware, margins and layout ratios survive; the three genuinely
type-dependent values (residual, loading margin, start-up time — zero for a cast grain, book p.489) come across
with the block. Building it found that `layout` is **not** type-agnostic: a liquid stage needs
`intertank_over_D` and a solid stage has no such key, so the block is merged rather than replaced. The proof it
is faithful is a round trip — stage 1 of the default *is* the liquid donor, so liquid → solid → liquid
reproduces the shipped design to the kilogram (410,003 kg).

*And one bug found on the way in.* `config/launch_sites.yaml` sits in a directory the GUI scans for designs, so
the new library promptly appeared in the **Open** dialog as a vehicle called "launch_sites". Libraries are now
named as such in one place.

64 new tests, 802 in total, all passing.

**What changed in v0.17 — six things found in one sitting with the GUI**

*The libraries were one wall of rows.* Propellant combinations were **132 rows in a single fold** with "O/F
as actually flown" appearing twelve times and nothing saying which pair each belonged to; the propellant
library was 75 rows with "Density" fifteen times. Each entry now gets its own fold — **Propellant
combinations → LOX/RP-1**, **Propellant library → LOX** — and every field is labelled in words
("Tank mass per kg of this propellant", not "Tank mer per").

*That flat list also caused a false alarm worth recording.* Scrolling to the first "Density" and reading
"Liquid oxygen density for tank sizing" makes it look as though tanks are always sized for LOX. **They are
not** — sizing the same vehicle with LOX, N2O4 and HTP-98 gives tank volumes implying exactly 1,140,
1,450 and 1,431 kg/m3, each the chosen oxidiser's own figure. The calculation was right; the presentation
made it look wrong, which is its own kind of bug.

*The fuel box offered LOX.* Every propellant now declares a `role`, and the two dropdowns are split by it:
11 fuels, 4 oxidisers, no overlap, nothing unreachable. A propellant with no role tag appears in both rather
than vanishing.

*Picking a combination left the propellants behind.* Choosing "LOX/LH2" now sets the stage's fuel, oxidiser
and mixture ratio too, as ordinary overrides you can still change on purpose. Before, the combination and the
fuel box could disagree and the sizing loop would resolve it and then warn — a contradiction the GUI
should never have let you build.

*Tank order was a text field.* It is a choice of two: "Fuel at the bottom, oxidiser above" or the reverse.

*And on whether that matters under a common bulkhead — it does, but less visibly than it should.* Swapping
the order leaves stage length and tank mass **identical**, which is why it looks inert. What it changes is
which tank is aft: the load model's aftmost panel becomes the fuel tank (3.12–13.32 m) instead of the
oxidiser tank (3.12–20.94 m), taking the whole mass distribution with it. A common bulkhead does not
remove that — it adds a second effect, deciding which tank owns the shared dome. The GUI now says so in
the Checks tab, citing the book's own S-II example (p.633), where moving the heavier tank forward took the
pre-launch wind running load from 140.4 to 290.5 kN/m.

*The analyses dialog was eleven loose checkboxes.* Now three named groups — how it flies, what the flight
does to it, what it is worth — with each dependency spelled out underneath.

**v0.16.1 — a syntax error that only existed on the Pythons we claim to support**

`main.py` held an f-string whose expression spanned two source lines. That is PEP 701 syntax, accepted only
from **Python 3.12**, while this project declares `requires-python = ">=3.10"`. The container the whole
725-test suite runs in is 3.13, so every test passed and the file shipped unparseable for anyone on 3.10 or
3.11 — and because the GUI's sizing path imports `main`, clicking **Size** failed on every vehicle with
`SyntaxError: unterminated string literal`. A syntax error is invisible to behavioural tests: the module
never loads, so there is nothing to test.

Fixed, and guarded. `tests/test_python_compatibility.py` reads the declared minimum out of `pyproject.toml`,
then walks every file in `src/`, `tools/` and `tests/` looking for the two PEP 701-only constructs — an
expression spanning lines inside a single-quoted f-string, and a nested string reusing the f-string's own
quote. It works in both directions: on 3.12+ the tokeniser makes those visible, which is a new interpreter
proving the code still suits an old one; on 3.10 or 3.11 the compile check catches it directly. One of its
tests feeds it the exact line that broke, because a guard nobody has seen fail is not a guard.

A sweep for other version-specific constructs (`tomllib`, `itertools.batched`, `datetime.UTC`, `except*`,
`match`, PEP 604 annotations without the future import) found nothing else, so **3.10 really is the floor**.

**What changed in v0.16 — more engines, two awkward new vehicles, and a correction to v0.15**

*R22a — seven engines, five of them because the new check cases needed them.* LE-7A and LE-5B (H-IIA),
RD-107A, RD-108A and RD-0124 (Soyuz-2), plus the two most conspicuous modern absences, **RD-191** and
**BE-4**. The BE-4 row is deliberately full of nulls: its page gives no vacuum thrust, no expansion ratio and
no mixture ratio, and quotes a single Isp without an altitude, so those stay unknown rather than being
invented. Adding the LE-5B also meant adding the **expander-bleed** cycle, which the book does not cover; its
pressure band is set from its own flown examples rather than assumed, as the electric-pump band already was.

**This overturned v0.15's R20 verdict, which is worth saying plainly.** At ten engines the engine-mass
relation looked merely scattered — mean −7 %, no structure — and the conclusion was "do not refit".
At sixteen it is clearly **biased low**: 14 of 16 come out light, median −24 %. A small sample hid a
systematic offset. There is now an opt-in `mer_calibrated` method applying a factor of 1.22 measured in log
space, and the honest caveat is built into it: the factor helps the typical engine (median −24 % →
−7 %) and makes the two exceptional ones — Merlin 1D, RD-253 — **worse**, because no single scale
factor fixes a distribution with one-sided outliers. The book's coefficients remain the default.

*R23 — two check cases chosen to break things.* **H-IIA 202**: composite solid strap-ons on a hydrolox
core, and its SRB-A is one of the 34 stages the R18 relations are fitted to, so the comparison is unusually
direct. It lands **+6.0 %** on lift-off mass as declared and **−0.2 %** with an optimised Δv split —
the second-best case in the set. **Soyuz-2.1b**: four strap-ons that are *tapered cylinders*, and this tool
gives a booster one diameter. It was added precisely because it does not fit. The sizing holds up
(−10.5 % optimised) and the geometry does not: the modelled booster is 17.3 m against a real 19.6 m and
the span is 18 % narrow. Both facts are asserted in tests, so if anyone later teaches the tool about tapered
boosters, the test tells them it mattered.

*And the R18 relations now reach strap-ons.* Most of the 34 stages they were fitted to ARE strap-on
boosters — the Shuttle SRB, Ariane's EAP, the H-IIA's own SRB-A — but v0.15 only applied them to serial
solid stages, so four vehicles never got the comparison. Across all seven solid-bearing check cases the
median lift-off-mass error falls from **28.3 % to 6.6 %**: Delta II 7920 +28.3 % → −0.7 %, H-IIA
+6.0 % → −5.5 %, Ariane 5 +9.7 % → +6.6 %. One gets **worse** — Atlas V 551, −8.2 % →
−17.9 %, because it was already light and a lighter relation makes it lighter still — and that is in the
validation report rather than averaged away.

*A recurring failure finally made actionable.* Four vehicles in a row (Ariane 5's ESC-A, Delta IV Heavy's
DCSS, and now both new cases) hit the same wall: a tank whose volume is smaller than its own end caps. The
error now computes and names **the largest diameter that would work**, and says that a stage whose tanks do
not fill its envelope is normal rather than a mistake.

*All of it is in the GUI.* The seven engines and the calibrated engine method appear in their dropdowns, both
vehicles are in Open → Check cases, and a new **Model checks** tab shows the three things v0.15 and v0.16
measured — engine-out and cluster reliability for the sized vehicle, the engine-mass relation against all
16 real engines with the outliers highlighted, and the solid-stage relations against all 34 flown stages.
Verified by driving a real browser, not by reading the code.

**What changed in v0.15 — the model gets measured against published data instead of trusted**

Three roadmap items from Phase F, all of them about accuracy rather than capability.

*R18 — solid stages stop being 50-120 % too heavy.* The diagnosis first: the book's COMPOSITE casing
coefficient, k = 0.1154, is a **motor-level** figure as large as the measured **stage-level** inert fraction
of real composite-cased stages (0.111). Everything the tool adds on top — skirts, avionics, margin —
therefore overshoots, and because sizing is a fixed point a 39 % heavy casing made Vega **122 %** heavy. The
fix is two published sources, not a number invented here: Zandbergen (TU Delft, 2026) regresses 17 steel and
17 composite flight stages, and Kibbey (NASA MSFC, NTRS 20190027424) gives a size-dependent form. Both are
selectable as casing methods, both carry their own error statistics, and because they predict a WHOLE STAGE
the component build-up is switched off rather than stacked on top. **Pegasus XL goes from +59.6 % to
−4.1 %, Epsilon from +58.4 % to −10.4 %.** Every published coefficient was re-fitted from the source's
own tabulated stages before being used — the steel one reproduces exactly at 0.1707 — which is also how
an ambiguously printed constant was resolved as tonnes rather than kilograms. NASA's own technology
parameters turn out to under-predict those 34 flown stages by 22-58 %, and that is recorded, not smoothed.

Vega still lands +11.8 %, and the remaining error is a **different** relation: the book's two-value avionics
step (75 kg under a 1 t payload, 350 kg over) puts 280 kg on Vega's AVUM, whose entire real dry mass is
147 kg. That is now the top item on the roadmap, and it is exactly the subsystem NASA's own small-launch-
vehicle study names as needing refinement.

*R24 — `n_engines` finally means something.* The book's Sec. 15.2.6 k-of-n binomial, verified against both
of its worked examples (3-of-5 at 95 % → 99.88 %, 7-of-9 → 99.164 %), with the engine-out thrust-to-weight
beside it. Redundancy is only **credited** where the stage can still fly with an engine shut down. Two
additions to what the book prints: its Table 15.4 reports two engines as 100 % reliable on records of 0/207
and 0/65, so the exact Clopper-Pearson lower bound is given beside the point estimate (98.6 % and 95.5 %);
and the default design's standing claim that six engines give one-engine-out margin is now **tested** — T/W
falls from 1.30 to 1.08, so it holds, but only just.

*R20 — a measurement that changed nothing, which is the point.* Table 8.9's engine-mass relation was run
against every database engine publishing a dry mass. Mean error −7 %, **standard deviation 45 %**, and the
trend with engine size (+15 %) is smaller than that scatter — so refitting on this sample would fit noise,
and the book's coefficients are kept. What did change: the uncertainty study's 1-sigma on engine mass was an
assumed 0.15 and is now the measured **0.45**, tagged `t: reference`. The two outliers are the ones the book
itself explains — the RS-68 is 55 % heavier than the relation because of its ablative nozzle, the Merlin 1D
104 % lighter because it has the highest thrust-to-weight ever flown.

**What changed in v0.14 — 3MF everywhere, and STEP for anyone who installs a kernel**

*3MF, with no new dependency.* `--cad` now writes **`cad/vehicle.3mf`** beside the DXF, STL and OBJ. It carries
the same triangles as the STL but fixes the two things STL cannot do: it **records the unit** its coordinates
are in (`unit="meter"`, so nobody has to guess whether a 70 m vehicle is 70 mm) and it **keeps one named object
per part**, where STL fuses airframe, nozzles and strap-ons into one anonymous shell. It is an OPC zip of XML
written straight from the 3MF Core Specification, so it compresses to about an eighth of the STL's size, and it
is read back in the tests by a parser written from that specification — structure, namespaces, zero-based
indices, outward winding, and the unit scaling for all six permitted units. The two OPC strings it needs were
confirmed against a package this project itself produces rather than quoted from memory. **Prefer it to STL.**

*Exact solids through an optional geometry kernel.* `pip install cadquery` and `--cad` additionally writes
**`cad/vehicle.step`** — exact B-rep cylinders and cones, one named and coloured part per mesh part, so the
CAD tree reads like the DXF layers — plus BREP and glTF on request (`--cad-formats`). Without the kernel
nothing changes and nothing fails: the faceted files are still written, and the GUI greys out the solid
buttons with the reason in the tooltip. The kernel is asked only for what it alone can do, and deliberately
does *not* re-export STL or 3MF: these meridians are piecewise linear, so `--cad-facets` already controls the
only curvature there is, and two routes writing one file name means one is unreachable.

**How much to trust the kernel route, stated plainly.** CadQuery could not be installed in the environment this
was written in — no network at all — so **no call in that module has ever reached a real OpenCASCADE
kernel.** Rather than hand that uncertainty over, the module checks itself on your machine: every solid's volume
as the kernel reports it is compared against a closed-form frustum sum that involves no kernel, and against the
bounding box the profile implies, and **a solid that disagrees by more than one part in a million is never
written** — the export raises instead. A wrong API convention therefore fails loudly rather than producing a
plausible STEP file with the wrong geometry in it. `--verify-kernel` prints that check part by part. The tests
exercise it against a stub that computes each volume by Pappus' theorem from the points and axis actually
passed, including a deliberately wrong axis to prove the guard rejects it — but a stub is not OpenCASCADE,
and that distinction is recorded at the top of `tests/test_cad_kernel.py` rather than glossed over.

*Liquid strap-on boosters, exercised for the first time.* `boosters.type: liquid` had been accepted by the
schema and handled in the mass budget since v0.5, but no shipped design used it and **no test covered it**.
`validation/delta4_heavy.yaml` is now the case that does: Delta IV Heavy, three identical Common Booster
Cores. It converges to within **0.4 % of the published 733 t** lift-off mass — the best of the four
strap-on cases — though 62 % of that mass is typed in from published booster figures, and the core's own
dry mass still comes out 24 % light. Exercising it turned up two defects: a liquid booster was being given a
solid motor's **cast-grain bore**, so the schematic drew a hatched propellant grain down the middle of a
liquid hydrogen tank and the DXF put it on the grain layer; and `ascent_time_override_s` — the field the
sizing loop *names* when a low-thrust upper stage puts the loss regression out of range, which a hydrolox
upper stage reliably does — was missing from the default design, so it had no row in the GUI and a GUI
user had no way to set what the error told them to set. Both fixed, with six tests on the liquid path.

Also: the report's Drawings section now states what the CAD export gives and what it costs — the 0.161 %
volume deficit of a 64-facet mesh, and whether a kernel was available — so nobody mistakes a mesh for a
solid model.

**What changed in v0.13 — the GUI becomes the way to use the tool**

Everything built since v0.4 was reachable only from the command line. A person sizing a vehicle should not be
hand-typing a nine-hundred-line YAML file, so the GUI now carries the whole tool.

*Configurations have names, and you can save them.* **Open…** lists every design grouped — your own saved work,
the starting points, the examples, and the **check cases**, the seventeen real vehicles the tool is validated
against. **Save** writes a complete annotated design file into `designs/`, with your changed values re-tagged
`t: user` and sourced to you rather than inheriting the book's provenance; it is reloaded to prove it parses
before you are told it saved, and it runs from the command line like any other design.

*The inputs are organised the way you would ask about them.* Section → topic → field, with **the specification
shown and the assumptions folded away**. The fold is not by provenance tag: on a check case every published
figure is tagged `reference`, so grouping by "user" would have hidden Electron's payload mass and shown nothing
but empty overrides. What shows is what you changed, what has a value from a person or a source, and any empty
dropdown — an empty dropdown being an invitation rather than clutter.

*Dropdowns instead of typing.* Around thirty fields now offer their valid values: propellants, propellant
combinations, tank materials, real engines and motors, tank mass methods, Isp modes, orbit types, loss and drag
models. The lists are read live from the libraries, so adding a propellant or an engine to the YAML makes it
appear in the GUI with no code change — and the tests check every offered value against the validator that
enforces it, because a dropdown offering something the model rejects is worse than a text box.

*Human labels.* "Vacuum specific impulse", not `stages.0.engine.isp_vac_s`. Click a label for its description,
its source and the path, which is what you need to set it from the command line.

*All eleven analyses, in the GUI.* Pick them from **Analyses…**; anything a study depends on comes with it. Each
gets its own tab with its chart and headline numbers, the summary gains the **what governs this design** table,
and the report, workbook and CAD exports (DXF, STL, OBJ, 3MF, plus STEP with an optional kernel) download from there.

**It also found a real bug.** Every per-stage edit in the GUI had been failing with a bare `KeyError`: the input
register spells stage paths `stages[0].engine.isp_vac_s`, the browser sent back exactly what the server gave it,
and `deep_set` only ever walked the dotted form. Both spellings are now accepted, with the test that catches it.
Changing a stage value in the GUI has never worked until now.

**What changed in v0.12 — the loads diagram reads like the book's, the wind is yours, and the report has a front page**

*The vehicle is drawn beside its loads.* The loads chart is now vertical, with the inboard profile upright on
the left and axial force, shear and bending moment sharing its axis — the way Fig. 9.26 presents the Saturn V's
own distributions. Stage joints and the fairing base rule across all three panels, and the station that sizes
the structure is circled and named. It is the same silhouette the general arrangement draws, not a second
outline that could disagree with it.

*One axial coordinate, tool-wide.* `z`, upward from the stage-1 nozzle exit plane, is now what every chart and
table is plotted and sorted against — drawings, mass ledger, CM travel, CAD export, loads diagram, loads
tables and the workbook. The loads chart previously used station-from-the-nose, which put the one diagram you
most want to read against the vehicle on the opposite convention to the vehicle. The book's station is still
carried beside `z` wherever the book's own tables use it.

*Winds aloft from the launch site.* §9.1.6.3 step 4 says to use the launch site's winds-aloft profile; the tool
hard-coded the book's Atlantic Missile Range curve, so every vehicle was designed for Cape Canaveral. A design
can now name a CSV or Excel profile, a glob, or a list. Three things the implementation refuses to fudge:
**steady wind and gust envelope are different inputs** (an envelope already contains the gust; a sounding does
not, so a `steady` profile without an explicit gust increment is refused rather than defaulted);
**one profile is not a design wind**, so several are flown as an ensemble and the case kept is the one that
*bends the vehicle hardest*, not the one with the fastest wind; and every kept case records which profile
produced it, with the report listing what it was chosen from.
Wiring it up also found the feature inert: the profile reached the recorded wind speed but not the angle of
attack or the instant selection, so a calm profile and a 76 m/s one produced identical bending moments. Fixed,
with the test that catches it.
Note the limit: there is still **no wind in the trajectory** — the gust is imposed at the altitude the
trajectory reached without it.

*The report has a front page.* Twenty sections and no summary. Now it opens with the mission, the vehicle, a
**what governs this design** table — governing bending moment and where, thickest shell and what drove it,
max-q, peak acceleration, worst control margin, payload load factors — and the warnings, each row linked to the
section that derives it. The two acceleration figures that used to appear to contradict each other on the same
page (5.62 g flown against a 6.22 g burnout warning) are now reconciled in the row that quotes them.

**What changed in v0.11 — more propellants, real mixture ratios, and a leaner report**

*Propellants and mixture ratios.* The propellant library goes from 7 entries to 15 — the book's remaining
Table 4.5/4.6 entries (propane, MMH, hydrazine, ethanol, methanol, nitromethane) plus two grades of high-test
peroxide, **HTP-90 and HTP-98**. On top of that a new **propellant-combination library** of 12 oxidiser/fuel
pairs: name one from a stage and it supplies the fuel, the oxidiser and the mixture ratio.
Each combination carries **two mixture ratios**, because they are not the same number: the one that maximises
Isp, and the one engines actually fly. For LOX/LH2 that is 4.02 against the J-2's 5.50 — hydrogen engines run
fuel-rich to keep turbine temperatures down — and a library that reported only the optimum would quietly
mis-size every hydrogen stage. The flown ratio is what a stage gets, and each one names the engine it came from.
The theoretical Isp, c*, chamber temperature and mixture density come too, and the report shows them beside the
design's own numbers — but the reference Isp is **never** filled into a stage, because Table 4.10's condition
(1,000 psia expanded to sea level) is one a vacuum nozzle legitimately beats.
Bulk density is computed rather than stored, and **that check found a book error independently**: recomputing
each Table 4.10 row's printed specific gravity from its component densities reproduces six of seven inside 2 %,
and the Aerozine-50 row only closes with a fuel density of ~903 kg/m³ — not the 1,450 kg/m³ Table 4.6 prints,
which duplicates the N2O4 row directly above it. Two of the book's own tables contradict each other, and the
arithmetic says which one is right.

*Real engines.* The engine database grows from 13 rows to 33, most of them now the book's own tables — the
eighteen-engine summary of Table 4.14, the F-1, the J-2 and the RS-68 — plus three peroxide engines from
published papers. Naming an engine now also supplies its **propellants and mixture ratio**, so `from_database:
RD-180` gives you LOX/RP-1 at O/F 2.72 rather than leaving a generic default in place beside a named engine.
Two things this surfaced and did not paper over: the book's Table 4.14 prints the RD-170 with a *vacuum* thrust
below its sea-level thrust, which is impossible, so that field is left empty rather than carried over; and four
real staged-combustion engines sit below the 150 bar floor the cycle band assumed, so the band was recalibrated
from the data — a band that flags its own flown engines is miscalibrated.
Worked example: `examples/example_htp_kerolox.yaml`, a two-stage HTP-98/RP-1 vehicle using both libraries.

*Report.* The 3-D isometric view is out of the report — it showed the same outer mould line the dimensioned
general arrangement already shows, and it still ships beside the DXF and meshes where it serves as a check on
that export. The component-mass-versus-axial-position scatter is out too: forty dots on a log axis said less
than the mass ledger table says exactly. Its other half, the centre-of-mass travel through the flight events,
is kept and promoted to a figure of its own — the CM moves nearly the length of the vehicle, which is what the
static margin has to be read against. The payload-versus-inclination chart now sweeps below the launch-site
latitude and **shades the band a direct ascent cannot reach**, which both moves the design point off the left
edge and says something the old chart did not.

**What changed in v0.10 — the layout into CAD, and vehicles in without typing YAML**

*CAD export (R15, `--cad`).* Three files and a picture. *(Superseded in v0.14: 3MF was added, and STEP is
available with an optional kernel — see the v0.14 notes above.)* A **layered DXF R12 inboard profile** — outer mould
line, stations, tank walls and domes, solid grain and bore, nozzles, strap-ons, payload envelope and overall
dimensions, each on its own layer — written straight from the published group-code format, so no dependency is
added. The **outer mould line revolved into closed triangle meshes** and written as **STL and OBJ**: one part
for the airframe, one per nozzle, one per strap-on, each individually watertight. And an **isometric view**
rendered from those very meshes, so the picture in the report is a check on the export rather than a separate
drawing.
**No STEP file.** A STEP B-rep must be generated *and verified* with a geometry kernel, and none can be
installed here; shipping an unverified solid model would be worse than shipping none. What is delivered is
verified instead: each mesh's volume is checked against the exact closed form for a faceted solid of
revolution, every edge must be shared by exactly two oppositely-wound triangles (with a deliberately holed mesh
in the tests to prove the check can fail), and the DXF is parsed back by a group-code reader written from the
format spec rather than from the writer. What none of that shows is that the files open correctly in a CAD
application — **that check has not been run.**

*Vehicle importer (R16, `import-vehicles`).* A declared CSV or JSON sheet of published figures becomes a full
annotated design YAML: every imported leaf tagged `t: reference` with its own source string, everything else
left at the base design's value and **listed in an import report** that says how many of each there are. The
shipped example imports Electron and Falcon 9 and sizes them to within 17 % and 8 % of the hand-written
validation cases for the same vehicles — the residual being the fields no public source carries.
Two things this row promised that turned out not to exist. **launchercalculator.com publishes no dataset**: it
is a calculator you type parameters into, with no download, endpoint or API, so there was nothing to import.
And **Wikipedia infoboxes cannot be imported blind** — a single cell routinely describes several vehicles
("FT: 549,000 kg; v1.1: 506,000 kg"), so the infobox path refuses any field that does not reduce to one figure
and lists it as ambiguous for a person to settle. Taking the first number would have fabricated a
specification for a variant nobody chose.
The importer also warns about its own likeliest failure: **absolute mass assumptions do not scale.** Cloning a
stage template from the 10 t-class default base carries 100 kg of equipment, 60 kg of separation hardware and
25 kg per engine of feed system into every stage — noise on a Falcon 9, and roughly double the inert mass of an
Electron. Whenever the payload masses differ by more than 3×, the report names every such leaf.

**What changed in v0.9 — cost, payload environment, and running the tool over many vehicles**

*Cost (R11, `--cost`).* The five TRANSCOST development CERs Chapter 17 prints on its figures, with the
f-factors, Table 17.3's work-year values and Eq. 17.1's inflation. **All five rows of the book's own Ariane 5
verification table are re-run in the tests**: both engine CERs reproduce exactly, and the three that do not are
each pinned — the SRB's printed CER value is 10 % below what its own formula gives while the table's *final*
column matches the formula exactly, so the printed value looks like a typo; the third-stage row is internally
consistent but 50 % from the vehicle CER; the vehicle-and-shroud row closes on neither. End to end the
programme comes out 6.1 % above what ESA actually spent, inside TRANSCOST's stated ±20 %.
**Cost per flight is not a CER** and is not presented as one: the production submodel, learning curve and
operations model are all deferred to the book's reference, so per-flight cost is §17.5.3's rule of thumb,
reported with the factor-of-60 range that rule supports and beside real prices from the book's Table 17.5.

*Payload environment (R13, `--payload-env`).* The quasi-static load factor table a payload customer is handed,
by flight event, in the format of the two real planners' guides the book prints — both shown beside it. The
default design comes out at 7.2 g axial and 2.0 g lateral, inside the book's 4–8 g and 1.5–3 g expectation.
The **steady** half is computed; the **dynamic** half is not, and says so on every row — it needs a
coupled-loads analysis. No acoustic or shock specification is produced, because Chapter 11 gives no prediction
method for any of them.

*Trade studies and comparison (R17 and R14).* `trade` runs a sweep declared in YAML — grid or one-at-a-time
over any dotted parameter path — and `compare` sizes several designs side by side; both write a CSV, a chart
and a page. **Failed cases stay in the table**: a 3.6 m stage 1 cannot fit its engines, and that row appears
with its ENGFIT error rather than disappearing. The generated page carries the caveat that matters: the
diameter sweep moves GLOM by 0.4 % while the Monte-Carlo puts the model's own uncertainty at tens of per cent,
so a trade with a spread that small is telling you about the model, not the vehicles.

**What changed in v0.8 — Phase C complete ([`docs/ROADMAP.md`](ROADMAP.md) R6, R7, R9)**

*Static stability and control authority (R9).* The three rules of thumb of §12.3.6, evaluated at the worst
instant of the ascent: controllability ratio M_δ/M_A ≥ 2, time to double > 0.5 s (Eq. 12.4), steady-state gimbal
deflection ≤ 2°, plus the Table 12.4 deflection budget. The book's Saturn V example — 3.31 s at max-q — is
reproduced from its own printed inertia and moment, and **two slips in it are pinned by tests**: the finless
moment is printed as "37 kNm" where 37 MN·m is needed for its own stated 3.15 s, and the text reads that case as
giving "slightly more time" when its numbers give 160 ms *less* — the direction that matches §9.2.7's argument
for why the fins were there. Table 12.4's printed RSS totals are also ~13 % above the root-sum-square of its own
rows, while its arithmetic totals match exactly. **Slosh is withdrawn rather than delivered**: Chapter 12
declines slosh analysis outright (p.778) and gives no bending or POGO equation either.

*Solid-motor internal ballistics (R6, `--ballistics`).* Burning area from grain regression, equilibrium chamber
pressure P_c = [ρ a c* A_b/A_t]^(1/(1−n)) assembled from Eqs. 4:32, 4:33 and Table 4.4, and the thrust-time
curve. The burning-rate coefficient is **calibrated to each motor's own design pressure**, not invented — the
book gives none for any propellant. The finding: a plain cylindrical bore is progressive, so thrust climbs **5×**
through the burn and chamber pressure reaches 11.1 MPa against a 6.0 MPa design. That is the book's own
prediction, and it says the constant-thrust sizing needs a shaped grain Fig. 4.12 draws but never dimensions.

**Phase C: stress and buckling (R7)**

*Shell stress, buckling and required thickness (`--structure`, implies `--loads`).* Chapter 10 in full: axial
and bending stress, hoop from ullage pressure and the head of accelerating liquid, buckling allowables both
pressurised and unpressurised, the NASA SP-8019 frustum criterion for tapering skirts, and the wall thickness
each shell needs — the larger of axial strength, hoop strength, elastic stability and minimum gauge, over every
load case. **All five of Chapter 10's worked examples reproduce**, including the ones that pin the buckling
coefficients (K₀ = 0.05249 and 0.08630, σ_c = 10.63 and 9.16 MPa, 5.4× and 3.7× the unpressurised values).

* **Buckling sizes almost everything**, as it must for a monocoque launch vehicle — the book's own example tanks
  buckle at 288–364 psi, "hardly anything" (p.637).
* **The pad case sizes the tanks**, because the book runs ground loads with *no* tank pressure by rule (p.650),
  so on the pad the tanks get neither the axial relief nor the stabilisation that pressure gives them in flight.
* **The mass comparison is the point.** Sized as monocoque the shells come to 11,946 kg against the 5,858 kg the
  Chapter 8 relationships carry for the same hardware — a factor of **2.04**. Neither is wrong: the
  relationships are fitted to real vehicles, real vehicles are not monocoque, and the gap is what rings,
  stringers, waffle and isogrid buy back. That is the honest measure of the tool's largest known error, and it
  is **not** a correction to apply.
* **Eq. 10.43's sign.** Its bracket goes negative when pressure more than cancels the compression; the book
  reads that correctly in its text but prints the magnitude (0.41 mm) just above. Using the magnitude would make
  *more* pressure demand a *thicker* wall, inverting the chapter's own argument, so the requirement is floored
  at zero and a test pins the direction.
* **What is not sized**, and the roadmap row that promised it has been corrected: the stiffened constructions of
  §10.3.3 (honeycomb, stringers, isogrid) are named by the book without allowables or mass-per-area laws, so
  they are not sized; nothing is fed back into the sizing loop, so the vehicle in the report is still the
  MER-sized one; and the fairing is skipped rather than run through an aluminium criterion it does not obey.

**What changed in v0.7 — the rest of Phase B, and the start of Phase C ([`docs/ROADMAP.md`](ROADMAP.md))**

*Pitch-programme optimisation (R5b, `--optimise-ascent`).* The book poses this in §6.7 and declines to solve it
— *"the mathematics behind the theory of optimization is relatively complicated and will not be presented
here"* (p.383) — but §6.10 states the trade exactly, so the objective and constraints are its and the pattern
search is the tool's own. Three guidance parameters are searched with the pitch kick re-solved by shooting
inside every evaluation, so every candidate reaches the target altitude exactly. On the default design the
optimised profile is worth **+93 m/s and +430 kg of payload (+4.1 %)**, priced by flying the vehicle heavier
until burnout speed just meets the orbit. The optimum sits **on the qα limit, not at a stationary point** —
steering over earlier always pays until the air loads stop it — so the limits decide the answer and the report
says so: the defaults are what the book's own generic vehicle reached in Fig. 9.36, not certified limits.
One finding worth stating: with the kick re-solved, the vertical rise time barely matters (5 s and 20 s differ
by under 5 m/s); the hand-over altitude is the parameter that does the work.

*Normal force and centre of pressure (R5c).* Built up panel by panel over the outer mold line, with static
margin and the pitching-moment slope through the whole atmospheric ascent. Checked against the book's own
Saturn V force list (Fig. 9.65): CP at 55.95 m, 2.13 calibers unstable, and removing the fins' 126 kN moves it
0.41 calibers forward — which is §9.2.7's claim that the fins added stability, as a number. The default design
runs at −5.5 calibers, unstable throughout, which is the normal state for a finless launch vehicle (p.357).
The report states what the build-up omits — viscous crossflow on the cylinders, which biases the CP forward and
makes the margin pessimistic — and warns that static margin is unsafe to read when reverse tapers drive the
total slope through zero, where the moment slope is the measure that stays correct.

*Ground and flight loads (R8, `--loads`).*
* axial force, shear and bending moment marched station by station
  along the vehicle, for five conditions — clamped to the pad in a ground wind with tanks full and
  unpressurised, lift-off in that same wind, and in flight at max-q, max-qα and maximum axial acceleration,
  each at the angle of attack a horizontal gust forces on it, trimmed with engine gimbal side force and
  relieved by d'Alembert inertia at every mass.
* **which case governs is computed, not assumed.** The book says outright that max-q versus max-qα cannot be
  decided before a trajectory exists (p.572); on the default design max-qα arrives 6 s earlier and bends the
  vehicle 21 % harder, while bending overall is governed by the ground wind and axial load by max-q — not by
  the 6.2 g at burnout, because by then the stage is empty and there is little mass left to compress it.
* **every case closes against an identity.** On the ground the axial curve must equal the vehicle's weight and
  the shear the total wind force; in flight the axial curve must close on the thrust, the shear on zero, and the
  bending moment must be zero at *both* ends because the vehicle is a free-free beam (p.606). All hold to
  floating-point noise, and the report prints the residuals.
* **verified against the book's own Saturn V worked examples**, Tables 9.5, 9.8 and 9.11, from its published
  inputs: every ground-wind side area, wind speed, dynamic pressure and drag force within 1 %, the shear column
  within 0.3 %, the gimbal trim within 0.4 %, and all eighteen rows of the max-q axial running total within
  3 kN of 40,018. Three internal inconsistencies in the book's Chapter 9 were found in the process — a skirt
  area-centroid formula that contradicts the book's own cone entry, two moment rows that exceed their own
  geometric bound, and an axial load factor computed from a drag 2.5× smaller than the one its own table sums
  to. All three are documented with the arithmetic in [`docs/VALIDATION_REPORT.md`](VALIDATION_REPORT.md) §6
  and asserted in `tests/test_loads.py`.
* **the report tells the truth about itself.** The limitations banner no longer claims "no structural analysis"
  when the load cases were computed; it says what is now known and what is still missing (shell stresses,
  buckling, pressurisation relief, margins of safety — and that structural masses were *not* re-sized to carry
  these loads).

**What changed in v0.6 — Phase B, the trajectory ([`docs/ROADMAP.md`](ROADMAP.md) R5)**
* **3-DoF ascent trajectory** (`--trajectory`): the book's Table 6.1 equations of motion integrated with RK4
  through an atmosphere, with Cd a function of Mach number. Guidance is the book's gravity turn (Sec. 6.4.7)
  with the pitch kick found by shooting (Fig. 6.18) — 0.31° for the default design — handing over above the
  atmosphere to a commanded flight path angle.
* **The ascent losses are now computed, not fitted.** Gravity, drag, propulsion (back pressure) and steering come
  out of the Eq. 6:58 integrals, and the four plus the burnout speed reconstruct the vacuum ideal Δv to better
  than 1e-6 m/s. On the default design the integration gives 2,204 m/s against the regression's 2,145 m/s — a
  2.8 % difference, inside the regression's own ±260 m/s RMS error. Titan II comes out at gravity 1,360 m/s and
  drag 49 m/s, both inside the book's Table 3.4 ranges, with max-q at 79 s (the book says 50–90 s).
* **Drag**: the book's Titan II curve from Fig. 6.13, printed there as analytic equations, so it is exact rather
  than digitised. Plus a constant, a user table, and **a reader for ZOOM lift/drag aerodynamic files** (ZOOM User
  Manual v1602 §19) so real aero data can be flown here — with a detector that flags the manual's own example
  file, which is a format demonstration rather than data.
* **Atmosphere**: the book's exponential model (Eqs. 6:50/6:53), with US Standard Atmosphere 1976 supplying the
  temperature and speed of sound the book's Cd(M) needs and the exponential model does not have.

**What changed in v0.5** (roadmap items R1–R4, [`docs/ROADMAP.md`](ROADMAP.md))
* **Performance curves** (`--performance`): what the *built* vehicle lifts to other orbits — payload against
  altitude and inclination, plus GTO (book Sec. 3.8). Freezes the hardware and bisects the payload, so a full
  envelope costs no re-sizing; the design point falls on the curve by construction and is printed as a self-check.
* **Uncertainty** (`--uncertainty`): every MER gets a documented 1-sigma scatter and the sizing loop is resampled.
  The default design comes out **372 / 415 / 474 t** at the 5 / 50 / 95 percentiles, with residual propellant and
  delivered Isp the biggest contributors — an interval instead of false precision.
* **Analytical staging optimum** (`--staging`): the book's Lagrange closed form (Eqs. 5:32–5:33) beside the
  numerical search, with the gap between them pricing its fixed-sigma assumption. Eq. 5:40 reproduces the book's
  Fig. 5.11 exactly, which is the honest answer to "is another stage worth it".
* **Real engines** (`config/engine_database.yaml`): 13 sourced engines and motors a design can reference with
  `from_database`. A row is a default, never an override — a value you wrote always wins, and the disagreement is
  reported rather than silently flown.
* Drawings in the report are page-shaped: **one continuous vehicle per printed page**, drawn at the largest
  scale that fits the page height, with the dimensions on the left and each stage's data beside the stage it
  describes. The report also writes symbols as real characters.

**What changed in v0.4**
* **The published errata applied** (1st ed., rev. 2023-01-12): the Pegasus drag loss corrected to the measured
  322 m/s, the small-payload PAF rule (`0.15 m_PL`), two further book loss models (Eq. 3:32 and Eqs. 3:33–3:34)
  alongside the existing regression, and new plausibility checks. Item-by-item table with the measured effect of
  each change: [`docs/ERRATA_COMPLIANCE.md`](ERRATA_COMPLIANCE.md).
* **A single-file design report** (`design_report.html`, `--pdf` to convert): every input with its units,
  description, source and provenance, the Δv budget line by line, the full mass statement and ledger, the
  geometry, the drawings, the checks and the complete method register — self-contained, no network, with an A4
  print stylesheet.
* **A local GUI** (`python tools/gui.py`): browse and edit all ~230 annotated inputs, size, compare against a
  frozen baseline, read the drawings and the report, download the workbook, the report and the overrides as
  reproducible YAML. Standard library only; nothing leaves the machine.
* **A roadmap and a chapter-by-chapter comparison with the book**:
  [`docs/ROADMAP.md`](ROADMAP.md).

**What changed in v0.3**
* **Solid rocket motors** as serial stages: book Sec. 8.5 (Eqs. 8:17–8:24) — casing MER, 1.12 × grain volume,
  hemispherical domes, centre-perforated grain, implied burn-rate check, no start-up/residual propellant.
* **Strap-on boosters** burning in parallel ("stage 0"): book Sec. 5.11 (Eqs. 5:65–5:66, Fig. 5.21), including
  a second air-lit group (Delta II style), jettison events, and off-axis mass properties.
* **Engine and nozzle dimensioning** from the book's own relations (Eqs. 8:28–8:33) instead of assumed sizes.
* **Redrawn schematics**: proper dimension lines (witness lines, arrowheads, compact labels), a separate data
  panel so numbers never cover the vehicle, solid-motor grain and strap-on boosters drawn to scale.
* **Validation against 12 real vehicles**, weighted toward small launchers (Electron, Pegasus XL, Vega,
  Epsilon, Firefly Alpha) plus Falcon 9, Titan II, Saturn V, Zhuque-2, Delta II 7920, Atlas V 551, Ariane 5 ECA
  — see [`docs/VALIDATION_REPORT.md`](VALIDATION_REPORT.md).
* Fairings wider than the upper stage (conical adapter), tanks narrower than their stage, air-launch release
  credit, and a workbook formula verifier that recalculates the file in LibreOffice.
