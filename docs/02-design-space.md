# 02. Design space

For each subsystem, the options, the trade, and what we pick. The guiding principle
comes first, because it drives most of the picks.

## The principle: put precision in light and silicon, not in mechanics

A DMD stepper already has two precise instruments: a **pixel grid** (the DMD) and a
**metrology grid** (the camera), looking through the same objective at the same
wafer. Mechanics are expensive to make precise. Pixels and camera frames are
precise for free. So:

| Job | Conventional stepper | This design |
|---|---|---|
| Put layer 2 on layer 1 (overlay) | precision XY stage + interferometers | camera measures the layer-1 marks *at the exposure position*; the pattern is re-rendered through that measurement. The stage's error cancels. |
| Correct wafer rotation | θ stage | rotate the rendered pattern (Hacker Fab does this too) |
| Sub-pixel placement | finer stage / smaller pixels | gray mirrors: a mirror at 50% duty moves the printed edge ~half a pixel ([figure](figures/edge_shift_vs_gray.png)) |
| Projector drifting on its mount | stiff, temperature-controlled mount | project red fiducials before each exposure, measure them, absorb the drift |
| Illumination non-uniformity | fly's-eye homogenizer | measure once, pre-compensate with gray levels |
| Focus | autofocus sensor | the camera *is* the focus sensor: red pattern through the same optics; one calibrated red→UV offset |

So the XY stage only has to (a) put the die within ±15 µm of where we asked, and
(b) hold still for ~10 s. A $3 belt on a microscope's stage knob does that. **Z is
the one axis that needs real precision** (DOF is ±3 µm), and microscope fine-focus
mechanisms are built for exactly that.

The simulator tests this whole chain end to end. A stage with 3 µm random error, a
wafer reloaded ±60 µm / ±0.6° off, and a projector creeping 0.5 µm per exposure
still give **≤0.7 µm worst-case overlay** across 72 simulated dies (docs/07-software.md).

---

## 1. Exposure wavelength

| Option | Pros | Cons |
|---|---|---|
| 450–460 nm (stock projector blue) | no modification | 2–12x longer exposures; only S1813-class resists; very sensitive to the LED's exact spectrum |
| **400–410 nm** (h-line) | every DNQ positive resist works at its normal dose | above TI's ≤10 mW/cm² UV limit on visible DMDs: run gently, or use a 405-rated DMD |
| **410–420 nm** | inside the DMD's *visible* rating; DNQ still absorbs (~1.2–2x the 405 dose) | LEDs less common |
| 365 nm (i-line) | standard fab line; negative resists (nLOF, SU-8) | DMD windows and visible optics absorb; LED and objective costs rise; out of scope for v1 |

**Pick:** 400–420 nm. Red (≥620 nm) for alignment and focus. See 06-process.md for
the per-resist data.

## 2. Light engine (the big one)

See the [Light engine](#light-engine) section below, which covers the options found,
prices, and the pick.

## 3. Projection optics

The DMD image is reduced through a microscope objective used backwards. The choices
are which objective and which reduction.

**Resolution comes from NA. Field comes from reduction. Choose them separately.**

At NA 0.25 / 405 nm the incoherent cutoff is a half-pitch of λ/(2NA) = 0.81 µm.
Mirrors finer than that at the wafer just aren't resolved. Hacker Fab's 0.54 µm
mirrors (10x) are oversampled. Their team said the same about their optics.

The diffraction sim ([figure](figures/contrast_vs_linewidth.png)) shows the 10x/0.25
objective with a **150 mm tube lens (7.5x, 0.72 µm mirrors)** prints the same as at
10x. But the field is **1.78x larger in area**, so there are fewer steps per chip. The
mirror grid is still below the cutoff, so it never prints, and gray-edge placement
still works (0.72 µm mirror → ~70 nm edge steps).

| Option | Reduction | Wafer pixel (5.4 µm DMD) | Resolution (k1=0.6) | DOF | Cost | Notes |
|---|---|---|---|---|---|---|
| 160 mm finite 10x/0.25 plan, DMD at image plane (Hacker Fab) | 10x | 0.54 µm | ~1.0 µm | 6.5 µm | $40–160 | fewest parts; oversampled |
| **Infinity 10x/0.25 plan + 150 mm achromat tube lens** | 7.5x | 0.72 µm | ~1.0 µm | 6.5 µm | $60–200 | 1.78x the field for one cheap lens |
| Infinity 4x/0.10 + 200 mm | 4x | 1.35 µm | ~2.4 µm | 40 µm | $40–100 | huge DOF: forgiving first-light config |
| Infinity 10x/0.25 plan + 100 mm achromat | 5x | 1.08 µm | ~1.1 µm (pixel-limited) | 6.5 µm | $60–200 | **Hacker Fab's field** (1.04 × 0.58 mm) from a DLP230NP. Gray-edge placement gets slightly S-shaped (sim: a 25% mirror moves the edge 0.14 px, not 0.25) |
| Mitutoyo 10x/0.28 (used) + 200 mm | 10x | 0.54 µm | ~0.87 µm | 5.2 µm | $350–460 used | 33 mm working distance |
| 20x/0.40 plan + 200 mm | 20x | 0.27 µm | ~0.6 µm | 2.5 µm | $60–300 | sub-micron, tiny field, needs good Z |

Must-haves for any objective:
- **plan**: a flat field. Achromat field curvature eats the DOF at the field edge.
- reasonable transmission at 405 nm. Most visible objectives are fine; check the
  datasheet if it's an apochromat with special glasses.

**Pick:**
- **Reference:** the stand's 160 mm finite 10x/0.25 plan objective, with the DMD at
  its image plane. Same as Hacker Fab, and zero extra lenses on a finite stand.
- **Upgrade:** an infinity 10x plan with a 150 mm tube lens for the larger field.
  Do it if the stand is infinity-corrected, or as v1.1.

## 4. Beam splitter and camera

Both ride in the low-NA space between DMD and objective. NA there is only about
0.025–0.033, so a glass cube adds negligible aberration; it just shifts focus by
t(1−1/n) ≈ 6.8 mm for a 20 mm cube. The camera sits at the DMD's conjugate on the
other port, so **no camera lens is needed**: the objective images the wafer onto the
sensor at the same reduction as the DMD.

| Option | Cost | Notes |
|---|---|---|
| Thorlabs SM1 tubes + cage cube + BSN10R (Hacker Fab) | ~$750 | great parts; overkill |
| **Generic 20 mm non-polarizing cube + printed head** | ~$20–40 + filament | the cube is the only optic |
| Pellicle | ~$100+ | no ghosting; fragile; unnecessary at this NA |

Splitter ratio:
- 10R:90T (Hacker Fab) keeps 90% of the exposure light.
- 50:50 gives the camera 5x more red light, at half the exposure light.

**Pick:** 10:90 if available, else 50:50. Exposure time is rarely the bottleneck;
the UV limit is.

**Why not a dichroic** (e.g. a 425 nm longpass)? The red alignment light comes *from
the DMD*. It goes down to the wafer and comes back up the same path, so it has the
same colour both ways. A dichroic that sends red to the wafer also sends all the
returning red back to the DMD, and the camera gets nothing. A partial reflector is
required. A dichroic only makes sense with a separate alignment illuminator.

| Camera | Wafer px at 10x | FOV vs field | Cost | Notes |
|---|---|---|---|---|
| Basler acA1920-40uc (Hacker Fab) | 0.59 µm | ok | $609 | |
| **Raspberry Pi HQ camera (IMX477, 1.55 µm px, bare board)** | 0.155 µm | 0.63 × 0.47 mm: covers the DLP2010/3010 field | ~$50 | rolling shutter is fine (static scenes); remove the C-mount, sensor at the conjugate |
| Pi Global Shutter (IMX296, 3.45 µm) | 0.35 µm | 0.50 × 0.38 mm | ~$50 | smaller FOV |
| USB IMX290/IMX462 board cams | 0.29 µm | ~0.56 × 0.31 mm | $30–60 | plug-and-play UVC |

**Pick:** Raspberry Pi HQ camera. The finer camera pixel (0.155 µm vs the simulated
1 µm) makes mark-finding *better* than the simulation assumes.

## 5. Frame, Z and XY

| Option | Z quality | XY | Rigidity | Cost | Effort |
|---|---|---|---|---|---|
| Thorlabs/aluminium frame + micrometer XYZ + steppers (Hacker Fab V2) | "functionally unusable" (their words) | ~10 µm backlash | vibration 1.2 µm p-p | ~$450 | medium |
| Delta nanopositioner (Hacker Fab 2026) | ~0.15 µm repeatability | same | | ? | a month, fragile |
| OpenFlexure-style printed flexure | ~50–100 nm steps | 12×12 mm travel | ok | ~$100 | medium; small travel |
| **Used upright microscope stand** | fine focus: 1–2 µm graduations, ~0.2 mm/rev; motorized ≈ 0.02–0.04 µm/µstep | rack-and-pinion stage, coaxial knobs, 50–75 mm travel | designed for this | $100–250 used | low |

**Pick: a used upright lab microscope with a mechanical stage and fine focus.**
A microscope is a vibration-damped, temperature-tolerant precision Z axis with a
coarse XY stage and an objective mount, refined over a century. We remove the head,
put our optical head on its dovetail, and belt-drive the knobs.

- Rack-and-pinion backlash (tens of µm) doesn't matter: XY only needs ±15 µm, and the
  camera closes the loop.
- Fine-focus backlash is handled by always approaching from one direction (the
  software does this).

**What to look for:**
- a finite 160 mm stand (Olympus CH-series, Nikon Alphaphot/Labophot, AO, Leitz SM;
  or a new AmScope-class stand with a mechanical stage)
- a working fine focus with no wobble
- a mechanical stage with coaxial XY knobs
- a 10x plan objective, or budget one separately

## 6. Motion control electronics

| Option | Cost | Notes |
|---|---|---|
| **Arduino Uno + CNC shield + 3× TMC2209 + GRBL 1.1** | ~$30 | what Hacker Fab uses; known quantity |
| ESP32 + FluidNC | ~$30 | Wi-Fi, more steps/s |
| Old 3D printer board (Marlin/Klipper) | $0–30 | fine, but G-code status reporting differs |

**Pick:** GRBL on an Uno + CNC shield, with TMC2209s (silent, smooth microstepping
means less vibration). The `GrblStage` driver also speaks to FluidNC and grblHAL.

## 7. Compute

**Pick:** a Raspberry Pi 4. The DLP230NP EVM plugs onto its 40-pin header (DPI
video), the HQ camera goes on CSI, and GRBL on USB. TI documents the EVM with a Pi 4;
a Pi 5 should work but its DPI setup for this EVM is unverified. The software is pure
Python + numpy; a laptop also works with an HDMI engine and a USB camera.

## 8. Alignment strategy

| Option | Accuracy | Notes |
|---|---|---|
| Learned detector (YOLO / RF-DETR, Hacker Fab) | 5 µm (their number) | flexible but needs training data; no sub-pixel model |
| **Fixed cross marks + NCC + bar-centroid refinement** | <0.1 px (test suite); ~15 nm at 0.155 µm/px | marks are ours, so we know exactly what to look for |
| Global only (fit once, step blindly) | limited by the stage: ±several µm | |
| **Global + per-die at the exposure position** | stage error cancels | **pick**: what `job.expose_layer` does |

## 9. Design rule for v1: one die = one field

v1 designs chips that fit inside one exposure field. Then there is never a stitch
inside a die, and stepping only replicates dies. Stitching larger layouts is v1.2:
same code path, with marks printed on a zero layer.

Field size with the reference configuration:
- DLP2010-class engine at 10x: 0.46 × 0.26 mm
- DLP2010-class engine at 7.5x: 0.61 × 0.35 mm
- 1080p engine at 10x: 1.04 × 0.58 mm

Hacker Fab's 952-transistor NMOS chip used 5 µm gates. Plenty of transistors fit in
half a millimetre.

---

## Light engine

The engine is the part that is hard to buy. It was 40% of Hacker Fab's cost and
often backordered. So GS-1 is **engine-agnostic by construction**:
- The software drives the engine as an ordinary HDMI/DPI monitor. It needs only the
  mirror count and pitch (`[projector] shape` and `optics.py`).
- The CAD needs only the bolt pattern (`ENGINE_HOLE_SPACING` in `cad/parts.py`).

Whatever TI pico engine you can actually get this month will work.

### The constraint: what the DMD datasheets allow below 445 nm

| DMD | below 410 nm | 410–445 nm | Source |
|---|---|---|---|
| DLP2010 / DLP3010 / DLP230NP (pico) | ≤10 mW/cm² | ≤1.5 W/cm² | TI datasheets |
| DLP4710 / DLP471TP | ≤10 mW/cm² | ≤1.2 W/cm² | TI datasheets |
| DLP4500, DLP6500FYE (LightCrafter class) | ≤0.68 mW/cm² (below 420 nm) | — | TI datasheets |
| DLP300S (resin-printer part) | 450 mW/cm² (390–400 nm) | 3 W/cm² (400–550 nm) | TI datasheet |

What follows from it:

- **The cheap pico DMDs are the most UV-tolerant visible parts.** The LightCrafter
  research boards are ~15x *stricter* below 420 nm. Paying more makes 405 nm worse.
- **At ≤10 mW/cm² on the DMD you get ~8 mW/cm² at the wafer.** Conservation of
  radiance gives that (06-process.md, `stepper calc`). That's 12–19 s for
  100–150 mJ/cm².
  - A naive "irradiance × reduction²" estimate gives ~100x more. It is wrong: the
    objective accepts only NA ≈ 0.025 of the engine's f/2.4 illumination cone.
- **At 410–445 nm the DMD allows ~150x more.** The LED becomes the limit, not the
  chip. That is why the exposure band is 400–420 nm, preferably 415–420.
- **TI supports this use.** Its app note DLPA052 describes ~1 µm DMD lithography at
  405 nm on its 400 nm-rated parts. It gives four rules worth following on any DMD:
  - keep the array under 30 °C (a fan on the engine)
  - aim for ~50/50 mirror duty over time (don't park a static frame for hours)
  - shutter the *source*, not the DMD (turn the LED off between exposures)
  - filter out light below 400 nm (a 405–420 nm LED, not a 395 nm one)

### Options

| Engine | DMD | Price (Dec 2026) | At 10x: pixel / field | Notes | Verdict |
|---|---|---|---|---|---|
| **TI DLPDLCR230NPEVM** | DLP230NP, 960×540 at 5.4 µm | $299 list; **$358.80 DigiKey**, ~12 wk | 0.54 µm / 0.52 × 0.29 mm | Raspberry Pi host (DPI). Shows 1080p by pixel shifting; see below | **GS-1 pick** |
| **TI DLPDLCR2000EVM** | DLP2000, 640×360 at 7.56 µm | **$99**, TI.com | 0.76 µm / 0.49 × 0.27 mm | Native resolution, BeagleBone/DPI host. The DLP2000 product page now 404s (lifecycle unverified). UV limits not checked | **Budget pick**: same field, a third of the price |
| TI DLP3010EVM-LC | DLP3010, 1280×720 at 5.4 µm | $838.95, orderable on TI.com | 0.54 µm / 0.69 × 0.39 mm | Native 720p, trigger I/O | If you want it in stock today |
| DLP2010 pico projector (salvage) | 854×480 at 5.4 µm | varies; Galiullin 2023 paid $500 for one | 0.54 µm / 0.46 × 0.26 mm | Remove the lens; menus must allow 1:1 | Fine if you already own one |
| Resin-printer DLP engine (e.g. Anycubic Photon Ultra) | DLP300S, 1280×720 | was $599; end of life, used only | 0.54 µm / 0.69 × 0.39 mm | **405 nm native and in-spec.** Needs openMLA's Raspberry Pi controller board | Best 405 nm part; hard to find |
| TI DLP4710 / DLP471TP EVMs (Hacker Fab) | 1920×1080 at 5.4 µm | $1,196–2,082 | 0.54 µm / 1.04 × 0.58 mm | Hacker Fab's field at 10x | Costs more than the rest of GS-1 |
| LightCrafter 4500 / 6500 | 912×1140 / 1920×1080 | $820–1,800 | — | 4–10 kHz pattern mode | No: strictest UV limit, and pattern mode buys nothing here |
| UV DMD EVMs (DLP7000UV, 9000XUV, 991UUV) | rated 355–420 nm | $7k–24k | — | | No |
| Mono-LCD (resin-printer screen) | 17–18 µm pixels | $100–300 | — | Measured ~20 µm in contact; LCDs degrade in UV | No: not a 1 µm path |

**We don't need pattern or trigger mode.** Exposures are seconds long. Software timing
is ±1 video frame (17 ms), under 1% of the dose. The research boards' kHz binary
patterns buy nothing at these doses.

**Pixel shift on the DLP230NP.** TI lists it as a 960×540 array shown as 1080p by
pixel shifting. How it shifts, and whether it can be turned off, is not documented
(unverified). If it can't be turned off, set `input_scale = 2` in `rig.toml`. Each
mirror is then drawn as a 2×2 block of input pixels, so every shifted sub-frame
carries the same pattern. What's left is a fixed sub-mirror offset, which calibration
absorbs, plus a blur far below the optical cutoff. The Phase 3 checkerboard test in
05-build-guide.md tells you which case you're in.

**Exposure wavelength on the pick.**
1. **First light: the stock blue LED** (~450–460 nm), with S1813 or AZ 1512 HS. It
   needs no modification. Galiullin et al. printed 2 µm this way with AZ 1512 HS.
2. **Then swap the blue LED for a 405–420 nm emitter**, gated off between exposures:
   - At 415–420 nm the DMD stays inside its 1.5 W/cm² rating.
   - At 405 nm, keep the DMD at ≤10 mW/cm² (05-build-guide.md, Phase 7).
   - Candidate parts: Luminus SST-10-UV G405, $5.40, a 1 mm² die that suits a small
     DMD's étendue; or a 410 nm 3 W star, $28.80.
   - The swap is engine-specific (package, polarity, forward voltage). It is not yet
     verified on this EVM. If it proves impractical, stay on blue for v1. The v2
     σ-matched external illuminator (08-roadmap.md) replaces the engine's LEDs anyway.

**Pick:**
- **GS-1: DLPDLCR230NPEVM.** Its UV limits are documented, it has a Pi host and a
  native 5.4 µm grid, and it costs about a third of Hacker Fab's engine.
- **Budget: DLPDLCR2000EVM ($99).** Same field. Change `shape` and two CAD dimensions.
- **Field parity with Hacker Fab:** either engine plus the 5x tube-lens option
  (projection optics, above), or a DLP4710-class engine at 10x.
