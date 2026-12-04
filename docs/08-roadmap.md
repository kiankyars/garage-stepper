# 08. Roadmap: from stepper to fab

## The stepper

| Stage | What | Status |
|---|---|---|
| v0 | Design study, optics calculator, diffraction sim, full control stack with a simulated rig, CI tests | **done (this repo)** |
| v1 | Build the reference design (GS-1). Characterize E0, focus offset, FEM, resolution, overlay | next |
| v1.1 | Hardware-timed exposure: a microcontroller gates the exposure LED (±1 ms instead of ±1 frame). Live camera + click-to-move GUI. Flat-field from camera. | |
| v1.2 | Stitching layouts larger than one field. Zero-layer marks are printed first; each later field is placed by camera-measured offsets to its neighbours' marks. The code path is the same as per-die alignment. | |
| v2 | **σ-matched illuminator**: a UV LED and condenser sized to the objective's DMD-side NA (~0.03) instead of the projector's f/2.4. That cuts DMD irradiance ~40–60x for the same wafer dose. The DMD UV rating stops being the binding limit, so the LED can run at full power (shorter exposures), and coherence (σ) becomes a design knob. | |
| v2 | 20x / 0.40 objective option: ~0.6 µm features over a ~0.5 mm field | |
| v2 | Custom DMD board (DLP301S/DLPC-class, like Hacker Fab's planned projector), if engine supply dries up | |
| v3 | Higher NA (a 0.4–0.5 NA long-working-distance objective) and optical proximity correction, using the gray-level rasterizer already in `patterns.rasterize`. | research |

## The fab (tool by tool)

Hacker Fab's open process reached a 5 µm-gate NMOS with 952 transistors per chip at
94% yield, using a handful of tools. That's the template.

| Tool | Garage version | Rough cost | Notes |
|---|---|---|---|
| Stepper | this repo | <$1k | patterning |
| Spin coater | drone BLDC + ESC (open "Maasi" design) | ~$85 | |
| Hotplate | PID aluminium block | ~$60 | |
| Oxidation / anneal furnace | tube furnace, 1100 °C, quartz tube | $500–1,500 | gate oxide, drive-in |
| Doping | spin-on dopants (phosphorus/boron) + the furnace | ~$200 | |
| Wet etch | BOE for oxide (**HF: serious hazard**), KOH for Si, Al etchant | ~$200 + PPE | needs a proper chemical setup |
| Metal | Al by thermal evaporation (bell jar + diffusion pump) or sputter | $1–3k (used) | biggest capex item |
| Inspection | the stepper itself is a microscope; a cheap metallurgical scope | ~$200 | |
| Electrical test | probe station (manipulators + a scope camera) + SMU (or Keithley 2400, used) | $300–800 | |

**Order of attack:**
1. stepper, spin, bake
2. oxide + wet etch: pattern SiO₂ on Si (the first "real" fab step and a great episode)
3. metal lift-off
4. diffusion
5. a single MOSFET
6. an inverter
7. a ring oscillator

**Safety gate before step 2:** HF and hot furnaces need ventilation, PPE, calcium
gluconate on hand, and a written procedure. Don't do it on camera until that exists.
