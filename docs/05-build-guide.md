# 05. Build and bring-up guide

Ten phases. Each phase ends with a check you can see. Don't start the next phase
until the check passes. Each phase is also roughly one video (see `content/plan.md`).

> **Safety.** The light engine puts a few mW of 405 nm light into a sub-millimetre
> spot. Never look down the optical path while it's on. Keep the wafer area covered
> during exposures. Resist and developer safety: [06-process.md](06-process.md#safety-read-this-one).

## Phase 0: run it in simulation (no hardware)

```bash
uv sync && uv run pytest
uv run stepper calc
uv run stepper demo --out /tmp/demo
```

✅ The demo prints an overlay under 1 µm. `stepper calc` shows the field and pixel size
for your planned engine and objective. Pick a configuration before buying anything.

## Phase 1: buy parts

Use [04-bom.md](04-bom.md). Order the light engine first: it has the longest lead time
and decides everything downstream.

## Phase 2: the stand (frame, Z, XY)

1. Remove the stand's head (eyepieces, prism). Keep the nosepiece and the 10x objective seat.
2. Check the fine focus for play. Rock the stage gently while watching a dial
   indicator, or a scratch through any 40x eyepiece. Under 1 µm is good.
3. **Z drive.** Print `knob_pulley_60T` sized to the fine-focus knob and
   `nema17_bracket`. Run a GT2 belt from a 20T motor pulley to the knob pulley (3:1).
   Put a little tension on it: belt slop is backlash, and the software always
   approaches from below.
4. **XY drive.** Do the same on the stage's coaxial knobs, one pulley per knob.
   Precision here does not matter.
5. Wire the motors to a GRBL board (Arduino + CNC shield, or FluidNC). Set steps/mm
   for each axis (see below).

✅ `G1 Z0.010` moves the stage visibly (through any eyepiece) by about the right amount.
`G1 X1` moves about 1 mm.

**Steps per mm.** Measure the knob's travel per turn. Then:
`steps_per_mm = 200 × microsteps × (60/20) / (mm per knob turn)`.
Example: fine focus 0.2 mm/turn at 1/16 microstepping gives 48 000 steps/mm, about
0.02 µm per step. GRBL caps the step rate (~30 kHz), so set the Z max rate to about
30 mm/min.

## Phase 3: the light engine

1. Power it up with HDMI from the computer. Set the output to the DMD's native
   resolution. Frames must map 1:1 to mirrors.
2. Turn off everything in the menu that touches the image: keystone, sharpness,
   dynamic contrast, "brilliant color", and pixel shift / XPR if you can.
3. Remove the projection lens. Leave the illumination and TIR prism alone.
4. If you're swapping the blue LED to 400–420 nm (engine-specific; see 02-design-space):
   - match polarity (a reversed LED shuts some engines off)
   - match the forward voltage
   - start at low current

✅ `uv run stepper pattern layer1 --out f.png`, shown fullscreen, appears on a sheet of
paper held at the DMD with every line crisp. Check that a 1-pixel checkerboard isn't
smeared, which would mean scaling is on.

**Pixel-shifting engines (DLP230NP):** a 1-mirror checkerboard that comes out gray or
doubled means the shift is active. If the controller won't turn it off, set
`input_scale = 2` in `rig.toml` (see 02-design-space.md, Light engine).

## Phase 4: the optical head

1. Edit the measured dimensions at the top of `cad/parts.py`:
   - objective shoulder to seat
   - dovetail OD
   - engine bolt pattern
   - camera hole square
2. Run it, and print `head` and a stack of `engine_spacer` shims in PETG.
3. Drop in the beamsplitter cube with its coating diagonal running from top-left to
   bottom-right as seen from the loading slot. Light from the engine goes straight
   down; the camera sees the reflection.
4. Bolt the camera board on: the sensor faces the cube, with the lens and holder
   removed.
5. Seat the head on the stand's dovetail and tighten the set screw. Mount the engine
   on top with roughly half the shim stack.

✅ The script prints "cube centre → DMD/camera ~69 mm" (for the defaults). The printed
part should measure the same.

## Phase 5: parfocal alignment (camera ↔ DMD)

You want three things in focus at once: the DMD (via its image on the wafer), the
wafer surface, and the camera.

1. Put a bare, clean Si piece on the stage. Project a red grid with
   `calibrate.grid_frame`, using `projector.show(grid, "align")`.
2. Focus Z until the grid looks sharpest on the camera.
3. Move the camera along its slot until wafer surface features (a scratch, a dust
   speck, the cleaved edge) are sharpest.
4. Repeat steps 2–3 until both are sharp at the same Z. Then lock the camera.
5. Adjust engine shims so the DMD image is centred in the camera frame, and the best
   grid focus sits near mid-travel of the fine focus.

✅ A grid line 1 mirror wide (0.54 µm at the wafer) is visible in the camera.

## Phase 6: software bring-up and calibration

```bash
uv sync --extra hardware             # on a Pi: uv venv --system-site-packages first (Picamera2)
cp examples/rig.toml rig.toml        # edit port, screen offset, camera
uv run stepper calibrate --rig rig.toml --out calibration.json
```

The calibration:
- autofocuses in red
- projects 9 spots and fits DMD → camera
- moves the stage ±250 µm in chained steps and fits camera → stage

✅ The printed `dmd_to_optic` scale is about `pitch / reduction`. For a DLP2010 at 10x
that's ~0.54 µm, within a few %. The rotation is whatever your mounting gave you;
the software doesn't care.

## Phase 7: radiometry

1. Put a photodiode power meter at the wafer plane and show an all-on frame on the
   exposure channel.
2. Irradiance = power / field area. Field area comes from `stepper calc`, or measure
   it in the camera.
3. If you're running ~405 nm on a *visible* DMD, keep the irradiance **at the DMD**
   ≤10 mW/cm². That's about 8 mW/cm² at the wafer for a projector engine (see
   06-process.md). Turn the LED current down if needed. Longer exposures are fine.

✅ You have a number in mW/cm². Put it in your job file as `irradiance_mw_cm2`.

No power meter? Skip this phase. The E0 ladder in Phase 8 gives the dose-to-clear in
seconds directly. You lose only the comparison with datasheet doses. In that case keep
the 405 nm LED current low, so the DMD stays inside its rating.

## Phase 8: first exposures

Follow [06-process.md](06-process.md#characterizing-the-tool-the-experiment-ladder) in order:

1. E0 ladder
2. red-to-exposure focus offset (enter it into `calibration.json` as `focus_offset_um`)
3. focus-exposure matrix
4. uniformity and flat-field
5. resolution

✅ Developed 2 µm lines/spaces in both orientations. Then push toward 1–1.5 µm.

## Phase 9: overlay

```bash
uv run stepper run examples/job_layer1.toml --rig rig.toml   # develop + hard bake after
uv run stepper run examples/job_layer2.toml --rig rig.toml   # reload the chip crooked on purpose
```

✅ Box-in-box and vernier readout ≤1 µm. Hacker Fab's documented overlay is 5 µm.

## Phase 10: make it yours

Load a real GDS (`[layer] gds = "chip.gds"`), put alignment crosses in the four
corners of each die (the defaults expect them 45 µm in from each corner), and start
on the fab roadmap (08-roadmap.md).

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| Grid sharp in camera but prints blurry | `focus_offset_um` wrong: redo the focus-offset ladder |
| Prints fine in the centre, fails at the corners | illumination non-uniformity (flat-field), or field curvature (use a *plan* objective) |
| Mark search fails after reload | the chip is >120 µm off the parked position: park closer or raise `search_um` |
| Overlay good on the first dies, worse later | engine thermal drift: confirm `track_dmd_drift = true`. Warm the engine up 10 min first. |
| Random 1–2 µm errors | vibration: check the "settle_s" time, the table, and the belts |
| Faint exposure everywhere, even unexposed | UV leaking during red alignment (LED driver), or room light: check with a half-covered dark-erosion test |
