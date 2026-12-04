# 04. Bill of materials

The machine-readable version is [bom/gs1.csv](../bom/gs1.csv), with a source link for
every quoted price. Prices were checked in Dec 2026.
- **quoted**: read from a vendor or distributor page.
- **estimate**: a typical street price I could not pin to one listing. Treat it as ±50%.

## GS-1 (reference)

| Subsystem | Item | Qty | Price | Status |
|---|---|---|---|---|
| Light engine | TI **DLPDLCR230NPEVM** (DLP230NP, 960×540 at 5.4 µm) | 1 | $358.80 | quoted (DigiKey; TI list $299) |
| Frame, Z, XY | Used upright microscope stand with a mechanical stage, coaxial XY knobs and fine focus | 1 | $150 | estimate ($100–250) |
| Projection | 10x/0.25 plan objective, 160 mm finite (DIN) | 1 | $60 | estimate; often comes with the stand |
| Beamsplitter | 20 mm non-polarizing cube, 10:90 or 50:50 | 1 | $30 | estimate |
| Camera | Raspberry Pi HQ Camera, lens and mount removed | 1 | $55 | quoted |
| Compute | Raspberry Pi 4 (4 GB) + PSU + microSD | 1 | $75 | estimate |
| Motion | Arduino Uno + CNC Shield + 3× TMC2209 (GRBL) | 1 | $30 | estimate |
| Motion | NEMA 17 steppers | 3 | $36 | estimate |
| Motion | GT2 belts + 20T pulleys (60T knob pulleys are printed) | 1 | $15 | estimate |
| Power | 12–24 V 5 A supply | 1 | $15 | estimate |
| Printed parts | PETG, ~150 g | 1 | $5 | estimate |
| Hardware | screws, set screw, cables | 1 | $20 | estimate |
| Cooling | 40 mm fan on the engine (DMD under 30 °C) | 1 | $5 | estimate |
| Exposure LED | Luminus SST-10-UV G405, for the blue-LED swap | 2 | $10.80 | quoted |
| | **Total** | | **~$866** | |

## Variants

| Build | Change | Total |
|---|---|---|
| **GS-1 budget** | DLPDLCR2000EVM ($99) instead of the 230NP | **~$606** |
| GS-1 in-stock | DLP3010EVM-LC ($838.95, orderable now) instead of the 230NP | ~$1,346 |
| + field upgrade (v1.1) | infinity 10x/0.25 ($76.99) + 150 mm achromat ($95.34): 1.8x the field | +$172 |
| Hacker Fab V2, for comparison | | $3,015 |

## Where the savings come from

| Hacker Fab V2 line | Cost | GS-1 replacement | Cost | Saved |
|---|---|---|---|---|
| DLPDLCR471TPEVM | $999–1,329 | DLPDLCR230NPEVM | $359 | ~$640–970 |
| Thorlabs tubes, cage cube, BSN10R | $737–773 | printed head + generic cube | $35 | ~$700–740 |
| Basler acA1920-40uc | $609 | Raspberry Pi HQ | $55 | $554 |
| XYZ micrometer stage, steppers, GRBL electronics, frame | ~$350 | used stand + steppers, belts, GRBL board, PSU | ~$246 | ~$100 |
| Edmund 10x DIN plan | $159 | the stand's objective, or a generic one | ~$60 | ~$100 |

Hacker Fab's BOM doesn't include a computer and ours does ($75). Neither includes
process equipment (spin coater, hotplate, resist, developer, wafers). That's in
[06-process.md](06-process.md).

## Buying notes

- **Order the engine first.** It has the longest lead time, and it sets two CAD
  dimensions (`ENGINE_HOLE_SPACING`, `DMD_ABOVE_ENGINE_FACE`) and the `shape` in
  `rig.toml`.
- **Stand checklist:**
  - mechanical stage with coaxial XY knobs
  - fine focus with no wobble (rock the stage gently while looking through the eyepiece)
  - a dovetail head mount
  - a finite 160 mm optical system (most older lab stands)
- **Objective:** it must be *plan*. An achromat's field curvature eats the depth of
  focus at the edge of the field.
- **A radiometer is optional.** The E0 ladder in 06-process.md calibrates dose in
  seconds of exposure directly. A meter only lets you compare with datasheet doses
  in mJ/cm².
- **Don't buy a dichroic** for the camera port. 02-design-space.md (§4) explains why
  it can't work with red light that comes through the DMD.
