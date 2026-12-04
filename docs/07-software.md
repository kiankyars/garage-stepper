# 07. Software

Everything is in `src/stepper/`. It's Python with numpy and Pillow, plus optional
hardware extras. Every hardware call has a simulated twin, so the whole stack runs
and is tested before you own a single part.

```
uv sync                 # install (Python 3.12 is picked automatically)
uv run pytest           # 23 tests, ~40 s, includes two full simulated wafers
uv run stepper --help
```

## Commands

| Command | What it does |
|---|---|
| `stepper calc` | First-order optics for every preset: reduction, wafer pixel, field, Rayleigh limit, printable half-pitch, DOF, sigma. Add `--dose 150 --irradiance 1000 --duty 0.3` for exposure times. Use `--dmd/--objective/--tube` for a custom combination. `--list` shows the catalog. |
| `stepper sim` | Diffraction simulation: line/space contrast vs width, and edge displacement vs gray level. Flags: `--na`, `--pixel`, `--wavelength`, `--sigma`. |
| `stepper pattern layer1 --out f.png` | Renders the built-in test reticle into a DMD frame. |
| `stepper demo --out dir` | Simulated two-layer run: calibrate, layer 1, develop, reload the wafer at a random offset and rotation, align, layer 2, measure box-in-box overlay. |
| `stepper figures` | Regenerates `docs/figures/` (needs matplotlib). |
| `stepper calibrate --rig rig.toml` | Calibrates the real camera and DMD and writes `calibration.json`. |
| `stepper run job.toml --rig rig.toml` | Exposes a layer on real hardware. |

Examples are in [`examples/`](../examples).

## Modules

| Module | Role |
|---|---|
| `optics.py` | Part catalogs (DMDs, objectives) and first-order design math, including radiometry by conservation of radiance. |
| `imaging.py` | Scalar diffraction: incoherent (default; a projector overfills the pupil about 8x) or Abbe partially coherent. Adds defocus, a threshold resist, and CD/NILS metrology on cuts. Gray mirrors are treated as time-averaged PWM. |
| `geometry.py` | Affine transforms, least-squares fits, and the `Calibration` record. Defines the coordinate frames (wafer, stage, optic, DMD, camera). |
| `patterns.py` | Layouts as polygons in wafer µm. Exact centre-sampled polygon fill with supersampled gray edges. Test reticle, marks, verniers, GDS import. |
| `alignment.py` | NCC template match, then a bar-centroid refinement. The refinement fixes pixel-locking: 0.25 px error drops below 0.1 px. Also phase correlation and similarity/affine solves. |
| `autofocus.py` | Contrast metrics, coarse-to-fine scan with log-parabola peak refinement, and the focus plane fit. |
| `flatfield.py` | Gain map from a measured field. Applied as gray levels (HDMI) or binary sub-exposures (pattern mode). |
| `calibrate.py` | Camera map from long chained stage moves. DMD to camera from projected red spots. Per-die DMD drift tracking. |
| `job.py` | The layer runner: global alignment, focus plane, then per die: measure marks, track drift, render, expose. |
| `hardware/` | `base.py` (protocols), `sim.py` (simulated rig), `grbl.py`, `display.py` (HDMI/DPI engine, optional gray LUT and pixel-shift `input_scale`), `picamera.py` (Pi HQ camera via Picamera2), `camera.py` (USB cameras via OpenCV). |
| `demo.py`, `figures.py`, `cli.py` | Glue. |

## The one idea in the code

Precision lives in the light and in the camera, not in the stage. For every die:

```
camera sees layer-1 marks  ->  sub-pixel positions  ->  affine fit wafer->stage
        (at the exposure position: stage error cancels)
red fiducials from the DMD ->  where the DMD lands *right now* (drift cancels)
layout polygons -> wafer->stage->optic->DMD transform -> gray-edged frame -> expose
```

The stage only has to put the die somewhere inside the camera's capture range
(±15 µm per die after global alignment) and then hold still for a few seconds. It
needs no encoder, no backlash compensation beyond a one-sided approach, and no
theta axis.

Overlay does not depend on the absolute camera or DMD scale. Both come from the same
camera map, so "mark seen at camera pixel c" maps to "the DMD mirror that lands on c"
exactly, even if the µm/pixel calibration is 1% off. (The test suite checks this.)

## Simulation results (what the tests assert)

- Calibration with no reference artifact recovers the DMD pixel scale to about 1%
  and rotation to about 0.3°. A 3 µm (1σ) random-error stage is used throughout.
- Two-layer overlay after a random reload (±60 µm, ±0.6°): **worst die 0.71 µm**
  over 72 simulated dies. Mean per-run 3σ is about 0.5 µm. Hacker Fab's documented
  overlay is 5 µm.
- With a projector that creeps 0.5 µm per exposure, overlay is over 1.5 µm without
  drift tracking and under 1 µm with it.

The simulated camera is 1 µm/px and the dose map is on a 0.5 µm grid. Both are
coarser than the real hardware (about 0.2 µm/px), so these overlay numbers are
conservative on mark-finding. They are optimistic on everything not modelled:
vibration during exposure, lens distortion beyond affine, and resist effects.
Treat them as "the control loop is sound", not as a guarantee.

## Hardware config (`rig.toml`)

```toml
[stage]
port = "/dev/tty.usbserial-1410"   # GRBL / FluidNC
feed_mm_min = 300
approach_um = 30                   # one-sided approach (anti-backlash)

[projector]
shape = [540, 960]                 # DMD rows, cols (DLP230NP): frames are drawn 1:1
input_scale = 1                    # 2 if the engine pixel-shifts and wants 1080p input
screen_x = 1920                    # x offset of the engine's display
expose_channel = "blue"            # which LED drives exposure (405 nm after a swap)
align_channel = "red"

[camera]
kind = "picamera2"                 # or "opencv" with index = 0
exposure_us = 20000
channel = "red"
```

Set `sim = true` at the top level to run any job against the simulator instead.

## What's deliberately not here yet

- **Stitching patterns larger than one field.** The v1 rule is die ≤ field. See the roadmap.
- **DLP pattern-mode / hardware-timed exposure.** HDMI plus software timing is ±1 frame
  (17 ms). Over a multi-second exposure that's under 1% dose error.
- **A GUI.** CLI plus a live camera window (planned). A Jupyter notebook is a fine
  console in the meantime.
