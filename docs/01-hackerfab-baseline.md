# 01. The baseline: Hacker Fab's ~$3k stepper

This is the machine we're trying to beat. One correction first: **it is not EUV.** EUV
is 13.5 nm light, and the tools are ASML scanners costing well over $100M. The Hacker
Fab stepper exposes at **~410 nm** (near-UV/violet; "h-line"). It's a DLP projector
with a UV LED, looking backwards through a microscope objective. That's the right
category for a garage fab, and it's ours too.

Source key at the bottom. Facts were read from Hacker Fab's docs, BOM CSVs, code and
paper in Dec 2026. Anything I couldn't confirm is marked (unverified).

## What it is (V2 / V2.1, the current build)

| Subsystem | What they use | Cost |
|---|---|---|
| Light engine | TI **DLPDLCR471TPEVM**: DLP471TP DMD, 1920×1080 at 5.4 µm. The blue LED board is swapped for 2× Lumileds 400–410 nm LEDs. Red channel is used for alignment, blue (now UV) for exposure. | $999–1,329 (frequently out of stock) |
| Projection optics | **No tube lens.** A 160 mm finite DIN **10x / 0.25 plan objective**, with the DMD placed at its image plane. That gives 10x reduction and 0.54 µm pixels. | $159 |
| Beam splitter + tubes | Thorlabs SM1 lens tubes, cage cube, BSN10R 10:90 splitter. The camera sits on the reflected port. | $737–773 |
| Camera | Basler acA1920-40uc (1/1.2", 5.86 µm pixels). That's about 0.6 µm per pixel at the wafer. | $609 |
| Stage | Amazon 40 mm XYZ micrometer stage, NEMA steppers on 3D-printed couplers, Arduino + CNC shield + GRBL. | ~$300 incl. electronics |
| Frame | Thorlabs posts and an acrylic plate (V2.1). PLA print (2026). | ~$50 |
| **Total** | | **$3,015** (V2 BOM). The V2.1 page says $3,012, but its line items sum to $3,212. |

Field per exposure: **1.04 × 0.58 mm**. Exposure: **8 s**. Chips up to 1×1 cm.

## How well it works (their numbers)

| Metric | Stated | Notes |
|---|---|---|
| Optical resolution | 1 µm theoretical (0.61 λ/NA) | |
| Developed features | **2 µm** | 2–2.5 µm lines still showed resist residue in the paper |
| Devices | NMOS, 5 µm gate, 952 transistors/chip, 94% yield | genuinely impressive |
| Overlay (layer to layer) | **5 µm** | "sub-micron" in the abstract is a stage claim, not demonstrated overlay |
| Stitching / tiling | 5 µm; validated down to 10 µm lines | multi-layer tiling not merged to main |
| Stage (micrometer V2) | Backlash under 10 µm after fixes. **Z "functionally unusable".** Steps under 10 µm inconsistent. | dial-indicator test |
| Stage (2026 delta) | 0.15 µm repeatability on short moves; 2–9% absolute error | took over a month to build, fragile |
| Vibration | 1.2 µm p-p on an optical table, 1.8 µm with hands on the table | |
| Red-to-UV focus offset | 60–70 µm | the objective's chromatic shift |

## Where it hurts (their own issue list, paraphrased)

1. **The light engine is 40% of the cost and often unobtainable.** The DLP471TP EVM
   is backordered for months. The UV-modded engine leaks UV even when idle. It
   rotates on its mount and needs a bracket. HDMI pop-ups have been exposed onto chips.
2. **The optics can't use the pixels.** Their own Spring 2025 analysis says so. The
   pixel is 0.54 µm, but NA 0.25 at 410 nm can only resolve ~1 µm. Half the DMD's
   linear resolution is wasted, which means ~3/4 of the potential field area.
3. **The stage is the weak point.** Backlash, coupler wear (~15 µm), an unusable Z,
   chips slipping, and vibration. Fixing it meant building a closed-loop delta
   nanopositioner (fragile, a month of work).
4. **Overlay is 5 µm.** Alignment is a learned (YOLO / RF-DETR) mark detector plus
   stage moves. Rotation is corrected by rotating the image (good), but there is no
   per-field re-measurement at the exposure position.
5. **Flat-field correction is not implemented** (the code passes `None` with a TODO).
   Exposure is timed in software.
6. **Thorlabs parts cost $737–773** for what is mechanically a few tubes and a cube.

## What they got right (and we keep)

- **Maskless DMD projection through a reversed microscope objective.** This is the
  correct architecture for a garage fab.
- **A finite 160 mm objective with no tube lens.** Fewest possible lenses.
- **Red for alignment, blue/UV for exposure, through the same DMD.** No separate
  illuminator and no mask aligner.
- **Rotation corrected digitally.** No theta stage needed.
- **GRBL**: commodity motion control.
- **Open everything.** MIT software, public docs, published BOM.

## Sources

- Paper: arXiv 2510.15082 (v1 Oct 2025, v2 Sep 2026). https://arxiv.org/abs/2510.15082v2
- V2 build: https://docs.hackerfab.org/home/fab-toolkit/lithography-stepper/lithography-stepper-v2-build-work-in-progress
- V2.1 build: https://docs.hackerfab.org/home/fab-toolkit/lithography-stepper/lithography-stepper-v2.1+-build
  (and its subpages: current-issues-and-next-steps, additional-projector-options, homing-and-autofocus)
- V1: https://docs.hackerfab.org/home/fab-toolkit/lithography-stepper/photolithography-stepper-v1
- Multi-layer tiling: https://docs.hackerfab.org/home/fab-toolkit/lithography-stepper/multi-layer-tiling
- Nanopositioner: https://docs.hackerfab.org/home/fab-toolkit/nanopositioner
- Patterning SOP (V2): https://docs.hackerfab.org/home/standard-operating-procedures/patterning-sop-stepper-v2
- Spring 2025 patterning analysis: https://docs.hackerfab.org/home/archive/patterning-tasks-spring-2025
- Current capabilities (NMOS): https://docs.hackerfab.org/home/processes/current-fab-capabilities
- Thorlabs BOM CSVs: https://github.com/hacker-fab/gitbook/tree/main/.gitbook/assets (StepperV2_Thorlabs_BOM.csv, v2.1-thorlabs.csv)
- Software: https://github.com/hacker-fab/stepper
- TI DLP471TP: https://www.ti.com/product/DLP471TP and EVM: https://www.ti.com/tool/DLPDLCR471TPEVM
- Objective (Edmund 10X DIN plan): https://www.edmundoptics.com/p/10x-din-plan-commercial-grade-objective/5386/
