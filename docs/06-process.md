# 06. Resist process and how to characterize the tool

The stepper is half of lithography. The other half is chemistry. This page gives a
starting process, the numbers it rests on, and the experiments that turn "it printed
something" into "I know my process window."

Sources are tagged [R#] (list at the bottom). **DERIVED** means my own calculation.
**UNVERIFIED** means I could not confirm it from a source.

## Wavelength: what the resist can see

| Resist | at 405 nm | at 450 nm (stock blue LED) | at 460 nm |
|---|---|---|---|
| S1813 (DNQ, g-line) | yes | yes, ~2.3x the 405 dose | ~12x: impractical |
| AZ 1512 HS / 1518 | yes | ~4.5x | ~11x |
| AZ 1500 (Merck datasheet) | yes | ~11x: poor | no |
| AZ ECI 3012 | yes (best at h-line) | unknown | unknown |
| AZ MiR 701 | yes | ~6x | ~14x |
| AZ nLOF 2020 (negative) | ≥450 mJ/cm² | no | no |
| SU-8 | high dose | no | no |

The multipliers are **DERIVED** from datasheet absorbance × λ [R1, R3, R5, R13].
Measure your own: expose E0 ladders at both wavelengths on one wafer.

- **Use 400–420 nm for exposure.** A stock 450 nm blue projector works only with
  S1813-class resist, at 2–12x longer exposures, and is sensitive to exactly where
  the LED's spectrum sits.
- **Red (620+ nm) is safe for alignment and focus.** Every Merck datasheet lists
  k = 0 at 633 nm [R1–R4]. Two DIY DLP systems and Hacker Fab align in red
  [R26–R28]. Do one check: illuminate a half-covered coated wafer with your red for
  a day and compare dark erosion [R8]. Also check the red channel for blue leakage.

## The DMD's UV rating

TI rates visible DMDs such as the DLP2010 at **≤10 mW/cm² for light below 410 nm**.
In the 410–475 nm band the limit is 8.3 W/cm². Above the UV limit, lifetime
drops [R32]. Hacker Fab runs 400–410 nm LEDs on a visible DMD anyway.

How this design deals with it:

1. **Conservation of radiance means the DMD sees about as much irradiance as the
   wafer** (`stepper calc`: E_wafer ≈ 0.8 × E_dmd with a projector engine). Keep the
   DMD at ≤10 mW/cm² and you get ~8 mW/cm² at the wafer. At 150 mJ/cm² that's a
   **~19 s exposure. Fine for a garage fab.**
2. **Better: an LED at 410–420 nm.** It is inside the visible rating, and DNQ resists
   still absorb there, at ~1.2x (S1813) to ~2x (AZ 1500) the 405 dose (**DERIVED**).
3. **Best: an engine whose DMD is rated for 405 nm.** These are 3D-printer DMDs and
   engines (see the design space doc).
4. **Don't overfill.** A projector illuminates the DMD at f/2.4 (NA 0.2), but the
   objective only accepts NA ≈ 0.025–0.033 from the DMD side. About 98% of the
   light on the DMD never reaches the wafer; it only heats and ages the chip. A
   custom illuminator matched to the objective (σ ≈ 1) would cut DMD irradiance
   ~40–60x for the same wafer dose. That is a v2 item (roadmap).

## Starting recipe: AZ 1512 HS or S1813, ~1.3 µm, on Si

| Step | AZ 1512 HS | S1813 | Notes |
|---|---|---|---|
| Clean | acetone → IPA → DI, N₂ dry, 120 °C dehydrate 2 min | same | |
| Adhesion | **HMDS vapor prime** on a hot (75–120 °C) dry wafer | same | **Never spin HMDS.** Excess releases NH₃ in the soft bake and stops full development [R12]. A drop of HMDS in a petri dish with the wafer on a hotplate is fine. |
| Spin | 4000 rpm → ~1.3 µm [R1, R42] | 4000 rpm/60 s → ~1.3 µm [R5, R21] | Thickness matters: E0 swings ±25–30% with thickness under monochromatic light [R3, R5]. Keep rpm, time and resist temperature fixed. |
| Soft bake | 100 °C, 30 s + 30 s/µm (~70 s) [R14] | 110–115 °C, 60 s [R5, R21] | Resist flash point is 40–46 °C: spin first, then bake, with ventilation [R33]. |
| Rehydrate | wait ≥1 min at 38–48% RH [R13, R14] | same | Dry air lowers sensitivity. |
| Expose (405 nm) | ~50–60 mJ/cm² (MLA150 at 405, 1.1–1.5 µm) [R14] | ~140–150 mJ/cm² [R5, R21] | Run a FEM to find yours. Add 1.5–3x on glass or metal [R6, R21]. |
| Develop | AZ 726 MIF, 20–30 s/µm [R14]; or AZ 351B 1:4 [R10] | MF-319, 60–70 s [R20, R21] | Developer exhausts at ~1‰ dissolved resist [R11]. Use fresh developer for test wafers. |
| Rinse, dry, inspect | DI, N₂ | same | Under red or yellow light only. |

### Exposure time

`t = dose × wavelength multiplier × substrate factor / E_wafer`

Measure E_wafer with a photodiode power meter at the wafer plane: all mirrors on,
exposure channel at 1.0, then divide by the field area. **DERIVED** example: S1813
at 405 nm, 150 mJ/cm², 10 mW/cm² → 15 s.

Published DIY numbers for comparison:
- Hacker Fab: 8 s with AZ P4210 [R28].
- Galiullin et al.: ~1–4 s per frame at 450 nm with AZ 1512 HS, 20x–50x [R27].
- Back-calculated: these imply tens of µW delivered to the field (**DERIVED**).

### Where to get resist (Dec 2026)

- **MicroChemicals** sells AZ 1512 HS, AZ 1518 and AZ ECI 3012 in 250 mL bottles,
  rebottled in a cleanroom; prices after registration [R41–R44]. Whether they sell
  to individuals outside Europe is **UNVERIFIED**.
- **S1813** lists at ~$1,250/qt at Fisher [R39]. Too expensive. Buy AZ.
- MG Chemicals positive boards and 418 developer are **discontinued** [R45].
- **PCB dry film** (~$16–21 for 30 cm × 5 m) [R47] is the cheapest. Industrial dry
  films reach ~11–20 µm in 20–25 µm films [R49, R50]. Good for first-light and
  MEMS-scale demos (great video material), not for 2 µm.

## Safety (read this one)

- **Developers are TMAH (MF-319, AZ 726 MIF).** Signal word DANGER: toxic through
  the skin; repeated skin contact damages liver and thymus [R34]. Wear nitrile or
  butyl gloves and goggles. Wash skin for 15 min on contact. The NaOH/KOH-based
  developers (AZ 351B, 400K) are corrosive but far less toxic [R10]. **Prefer them
  at home.**
- **Resist solvent is PGMEA**: flammable, flash point 40–46 °C. Ventilate and keep
  it away from open hotplate elements [R33].
- **HMDS** is highly flammable (flash point ~20 °C), toxic, and releases ammonia
  [R35, R36]. Use tiny amounts in a fume-extracted space.
- **Eyes and 405 nm light.** Never look into the beam path. The objective
  concentrates the engine's output into a sub-mm spot. Put a cover over the wafer area.

## Minimum equipment

| Item | DIY option | Cost |
|---|---|---|
| Spin coater | drone BLDC + ESC (e.g. "Maasi" open design: 300–8000 rpm, ≤80 mm) [R37] | ~$85 |
| Hotplate | lab hotplate or PID-controlled aluminium block, ±1 °C at 90–120 °C | $40–150 |
| Lighting | yellow film blocking <520 nm, or red LEDs [R8] | $20 |
| Power meter | photodiode with a 405 nm calibration (or a cheap UV meter, cross-checked) | $30–150 |
| Glassware, PPE | beakers, tweezers, wash bottles, nitrile, goggles | $50 |

## Characterizing the tool: the experiment ladder

Run these in order. Each one is a video.

1. **E0 ladder (dose-to-clear).** Big open pads (100 µm) at doses stepping ×1.15.
   The first pad that clears to bare Si gives E0. Plot remaining thickness against
   log dose to get the resist contrast γ (S1813 datasheet: 2.3) [R5, R13].
2. **Red-to-exposure focus offset.** Autofocus in red, then expose a column of fields
   at z offsets of −20 to +20 µm in 2 µm steps. The sharpest field sets
   `focus_offset_um`. Hacker Fab measured 60–70 µm on their objective; expect tens
   of µm on any achromat.
3. **Focus-exposure matrix (FEM).** A 2-D grid: dose steps of ~10% in x, focus steps
   of 1 µm in y, around the step-2 optimum. Each field holds the
   [`reticle_layer1`](../src/stepper/patterns.py) ladders (0.6–5 µm L/S, both
   orientations) and a Siemens star.
   - Pick the **centre** of the good window, not the single best die [R19].
   - Plot CD vs focus per dose (Bossung plot, cf. [figure](figures/bossung_2um.png)).
4. **Uniformity.** Expose an open field at E0 × 1.05. Where it fails to clear shows
   the illumination non-uniformity. Feed a camera image of the red field into
   `flatfield.gain_map` and repeat. Published DIY systems went from ~60% to ~95%
   usable field [R26].
5. **Resolution.** At the FEM optimum, find the smallest L/S group that resolves in
   both orientations, and the Siemens-star blur radius. Half-pitch at radius r is
   π·r/N for N spoke pairs (**DERIVED**). Target: **≤1.5 µm** (simulation predicts
   ~1 µm aerial-image limit).
6. **Overlay.** Expose `reticle_layer1`, develop, then hard bake (or etch). Recoat,
   reload at a random rotation, and expose `reticle_layer2` aligned.
   - Read the box-in-box: overlay_x = (left gap − right gap)/2.
   - Read the 4.0 vs 4.2 µm vernier: 0.2 µm per bar.
   - Target: **≤1 µm** (simulation: ≤0.7 µm worst die). Hacker Fab's documented
     figure is 5 µm.

## References

The full annotated list (URLs) is in [`docs/sources.md`](sources.md#process). Key ones:

- [R1] Merck AZ 1500 TDS · [R3] Merck AZ MiR 701 TDS · [R5] Microposit S1800 G2 datasheet
- [R8] MicroChemicals, storage/lighting · [R12] MicroChemicals, HMDS · [R13] DTU litho resist package
- [R14] EPFL CMi AZ 1512 HS · [R19] UCSB, analyzing a FEM · [R21] U. Miami S1813 process
- [R26] Musgraves et al., Am. J. Phys. 2005 · [R27] Galiullin et al., Micromachines 2023 · [R28] Hacker Fab, arXiv 2510.15082
- [R32] TI DLP2010 datasheet (UV illumination limit) · [R34] MF-319 SDS · [R35] HMDS SDS · [R37] Maasi spin coater
- [R39] Fisher S1813 listing · [R41–R44] MicroChemicals · [R45] MG Chemicals discontinued · [R47] eBay dry film · [R49–R50] dry film TDS
