# 03. GS-1: the reference design

GS-1 ("garage stepper 1") is the configuration this repo recommends you build. Every
pick is argued in [02-design-space.md](02-design-space.md). This page puts the picks
together, sets the specs, and does the error budgets.

**Status:** designed and simulated end to end. Not built yet. Numbers marked *sim*
come from the simulator in this repo, not from hardware.

## In one picture

```
        ┌──────────────────────────┐
        │  TI DLPDLCR230NPEVM      │  projection lens removed; the DMD sits at the
        │  (DMD faces down)        │  objective's image plane. Red = align, blue/405 = expose
        └────────────┬─────────────┘
                     │   68.8 mm cube centre → DMD (incl. 6.8 mm glass shift)
               ┌─────┴─────┐
  Pi HQ  ◄─────┤ 20 mm cube│  non-polarizing 10:90 or 50:50
  camera       │           │  camera sensor at the DMD's conjugate: no camera lens
  (bare)       └─────┬─────┘
          printed head (PETG) sits on the stand's dovetail
                     │
              ┌──────┴──────┐
              │ 10x / 0.25  │  160 mm finite plan objective, in the stand's nosepiece
              └──────┬──────┘
                     ▼
           ══════════════════   wafer piece on the stand's mechanical stage
           used upright microscope stand: XY knobs + fine focus, each belt-driven
           (GT2 20T:60T) by a NEMA 17 on GRBL
```

CAD: [cad/parts.py](../cad/parts.py) generates the head, engine shims, knob pulleys and
motor brackets. Renders are in [cad/renders/](../cad/renders/).

## Specs vs Hacker Fab

| | Hacker Fab V2 | **GS-1** | GS-1 budget |
|---|---|---|---|
| Cost, stepper only | $3,015 | **~$860** | ~$600 |
| Light engine | DLPDLCR471TPEVM, $999–1,329, often backordered | DLPDLCR230NPEVM, $359 | DLPDLCR2000EVM, $99 |
| Exposure wavelength | 400–410 nm (LED swap) | stock blue first; then 405–420 nm swap | same |
| Projection | 10x/0.25 plan, 160 mm, no tube lens | same | same |
| Wafer pixel | 0.54 µm | 0.54 µm | 0.76 µm |
| Field per exposure | 1.04 × 0.58 mm | 0.52 × 0.29 mm; **1.04 × 0.58 mm** with the 5x tube-lens option | 0.49 × 0.27 mm |
| Optical resolution (0.61 λ/NA, 405 nm) | ~1.0 µm | ~1.0 µm | ~1.0 µm |
| Printed features | 2 µm (demonstrated) | *sim:* 1.1 µm lines at modulation 0.69; 2.2 µm at 0.85 | same |
| Depth of focus (λ/NA²) | ±3.2 µm | ±3.2 µm | ±3.2 µm |
| Z | micrometer stage, "functionally unusable"; later a delta stage | microscope fine focus, ~0.02 µm per microstep, one-sided approach | same |
| XY | micrometer stage, ~10 µm backlash | the stand's mechanical stage; the camera closes the loop | same |
| Camera at the wafer | 0.59 µm/px (Basler, $609) | 0.155 µm/px full res, 0.31 binned (Pi HQ, $55) | same |
| Alignment | learned detector, global fit | fixed crosses, NCC + bar centroid, **per die at the exposure position**, DMD drift tracking | same |
| Overlay | 5 µm (documented) | target ≤1 µm; *sim:* ≤0.71 µm worst over 72 dies | same |
| Flat-field correction | not implemented | gray-level pre-compensation | same |
| Optomechanics | Thorlabs tubes and cube, $737–773 | one printed head + a $30 cube | same |

Compare these yourself with `uv run stepper calc` (presets `gs1`, `gs1-7.5x`, `gs1-5x`,
`budget`, `hackerfab`).

**Where GS-1 is worse:** a quarter of the field per exposure at 10x. v1 works around
it with the one-die-one-field rule. Two cheap ways to match Hacker Fab's field:
- the 5x option: an infinity 10x plan plus a 100 mm achromat (~$95 for the lens).
  Resolution becomes pixel-limited at ~1.1 µm.
- a DLP4710-class engine at 10x, at Hacker Fab's engine price.

## Configurations

| Preset | Optics | Pixel | Field | Min feature | Use it for |
|---|---|---|---|---|---|
| `gs1` | DLP230NP at the image plane of a 160 mm 10x/0.25 | 0.54 µm | 0.52 × 0.29 mm | ~1.0 µm (optics) | the reference |
| `gs1-7.5x` | infinity 10x/0.25 + 150 mm achromat | 0.72 µm | 0.69 × 0.39 mm | ~1.0 µm (optics) | 1.8x the field, same prints (*sim*) |
| `gs1-5x` | infinity 10x/0.25 + 100 mm achromat | 1.08 µm | 1.04 × 0.58 mm | ~1.1 µm (pixels) | Hacker Fab's field |
| `budget` | DLP2000 at 10x | 0.76 µm | 0.49 × 0.27 mm | ~1.0 µm (optics) | cheapest start |

Simulated modulation of equal lines/spaces (NA 0.25, 405 nm, incoherent):

| Line width | 0.54 µm px | 0.72 µm px | 1.08 µm px |
|---|---|---|---|
| ~0.7 µm | — | 0.41 | — |
| ~1.1 µm | 0.69 | — | 0.67 |
| ~1.5 µm | 0.82 | 0.80 | — |
| ~2.2 µm | 0.85 | 0.85 | 0.85 |

Gray-level edge placement stays monotonic in all three. At 5x it's slightly S-shaped:
a 25% mirror moves the edge 0.14 px instead of 0.25. `calibrate.gray_lut` can absorb
that if you need fine edge control.

## Exposure

Radiometry is in [06-process.md](06-process.md). Summary for a projector engine
(illumination NA ≈ 0.2, 50% throughput, objective NA 0.25): wafer irradiance ≈ 0.8 ×
DMD irradiance.

| Exposure light | DMD limit | Wafer irradiance | Dose (S1813-class) | Time |
|---|---|---|---|---|
| Stock blue, ~450 nm | 1.5 W/cm² (LED-limited) | measure | ~2.3x the 405 dose | seconds to tens of seconds; measure |
| 405 nm, in spec | ≤10 mW/cm² | ~8 mW/cm² | 100–150 mJ/cm² | **13–19 s** |
| 415–420 nm | ≤1.5 W/cm² (LED-limited) | e.g. ~80 mW/cm² at 100 mW/cm² on the DMD | ~1.2x the 405 dose | ~2 s |

Hacker Fab runs 8 s. Any of these is fine for a garage fab; exposure time is not the
bottleneck. Alignment and focus take longer than the exposure.

## Focus budget

Depth of focus at NA 0.25 / 405 nm is λ/NA² = 6.5 µm, or ±3.2 µm. The process window
for 2 µm lines is plotted in [figures/bossung_2um.png](figures/bossung_2um.png).

| Contributor | Estimate (1σ) | Basis |
|---|---|---|
| Red autofocus repeatability | 0.3 µm | test suite: Brenner metric, 0.5 µm fine steps, parabola fit |
| Red → exposure offset calibration | 0.5 µm | focus-offset ladder at 1 µm steps (06-process) |
| Focus-plane fit residual + wafer flatness under one die | 0.3 µm | 4-point plane per wafer; Si is flat to well under 1 µm over 0.5 mm |
| Tilt residual across one field | 0.26 µm | 1 mrad residual × half of 0.52 mm |
| Fine-focus repeatability (one-sided approach) | 0.5 µm | unverified; measure in Phase 6 |
| Field curvature (plan objective) | 0.2 µm | plan objectives over 0.5 mm |
| Resist thickness (focus mid-film) | 0.4 µm | 1.3 µm film, n ≈ 1.7 |
| Drift during one exposure | 0.1 µm | 10–20 s on a microscope stand |
| **RSS** | **~1.0 µm** | vs ±3.2 µm DOF: ~3x margin |

The weakest numbers are the two unverified mechanical ones. Phase 6 of the build guide
measures them (repeat autofocus 20 times; take the spread).

## Overlay budget

Layer 2 is aligned to layer 1 **at the exposure position**. The stage's XY error
never enters, because the marks are measured where the stage actually stopped.
Absolute camera scale cancels too, and so does lens distortion, because each die is
printed at the same place in the field on both layers.

| Contributor | Estimate (1σ) | Basis |
|---|---|---|
| Mark centroids, 4 marks per die | 0.05 µm | <0.1 px in tests; 0.155–0.31 µm camera px |
| DMD → camera calibration (9 spots) | 0.02 µm | fit residual |
| DMD drift after tracking | 0.05 µm | red fiducials re-measured every die (*sim*) |
| Stage drift / vibration during exposure | 0.2 µm | microscope stand; unverified, measure in Phase 6 |
| XY shift during the red → exposure Z move | 0.1 µm after correction | see risk 3 |
| Gray-level edge placement | 0.05 µm | symmetric errors cancel in centroids |
| Process (development bias, mark edge roughness) | 0.1 µm | |
| **RSS** | **~0.26 µm** | target ≤1 µm worst case |

The simulator models the dominant mechanical terms and gives 0.54 µm median worst-die
and 0.71 µm worst over 72 dies. It uses pessimistic settings: a 1 µm camera pixel, 3 µm
stage error, ±60 µm / ±0.6° reloads, and 0.5 µm projector drift per exposure.
Hacker Fab's documented overlay is 5 µm.

## Risks, and what retires each one

| # | Risk | What retires it | Fallback |
|---|---|---|---|
| 1 | The DLP230NP's pixel shift can't be disabled | Phase 3: 1-mirror checkerboard | `input_scale = 2` (02, Light engine) |
| 2 | The 405–420 nm LED swap is impractical on this EVM | Open it up and measure the LED footprint | stay on stock blue for v1; v2 external illuminator |
| 3 | The red → exposure focus offset is large. Hacker Fab saw 60–70 µm. The Z move then shifts XY through fine-focus run-out | measure the XY shift per µm of Z in red: defocused marks still centroid | apply it as a fixed correction; or pick an objective with less colour shift |
| 4 | Vibration in a garage | Phase 6: frame-to-frame mark jitter in the camera | a heavier base, sorbothane feet, longer `settle_s` |
| 5 | A cheap 160 mm objective transmits or focuses poorly at 405 nm | E0 ladders at 405 and red-to-405 focus ladders | a different 10x plan; most are fine |
| 6 | DMD lifetime at 405 nm | follow DLPA052's rules; it's a $359 part | 415–420 nm keeps the DMD in spec |

Risk 3 is not in the simulator yet. It's the first thing to add once there's hardware
data.

## Upgrade path

- **v1.1, field:** a tube lens (`gs1-7.5x` / `gs1-5x`) for 1.8x or 4x the field.
- **v1.2, stitching:** chips larger than one field. The same code path, with alignment
  marks printed on a zero layer.
- **v2, illumination:** a σ-matched 415 nm illuminator. That's ~40–60x less light on
  the DMD for the same dose, and no engine LED swap.

The rest of the roadmap is in [08-roadmap.md](08-roadmap.md).
