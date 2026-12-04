# garage-stepper

An open, sub-$1k maskless photolithography stepper for a garage chip fab. It is the
first tool of a home semiconductor fab, and it's built in public.

It aims to match the [Hacker Fab](https://docs.hackerfab.org) ~$3k stepper on
resolution, beat it on overlay, and cost about 3.5x less.

> **Not EUV.** Hacker Fab's stepper, and this one, expose with ~405 nm near-UV light
> through a microscope objective. EUV is 13.5 nm light in $100M+ ASML machines. 405 nm
> DMD projection is the right physics for a garage: ~1 µm features, enough for
> real transistors.

<p align="center">
  <img src="docs/figures/demo_die.png" width="720" alt="Simulated two-layer die: layer 2 aligned onto a reloaded, rotated layer 1">
</p>

## The idea

**Put the precision in light and silicon, not in mechanics.** A DMD stepper already
has two precise grids: the mirror array and the camera, both looking through the same
objective. So:
- the camera measures the layer-1 marks *at the exposure position*, and the pattern
  is re-rendered to fit. The stage's error cancels.
- gray mirrors place edges in ~50 nm steps.
- red fiducials track projector drift before every exposure.
- gray levels flatten the illumination.

The XY stage then only has to land within ±15 µm and hold still. A used lab
microscope with belt-driven knobs does that. Its fine focus is the one axis that needs
real precision, and it was built for exactly that.

## GS-1 at a glance

| | Hacker Fab V2 | **GS-1** |
|---|---|---|
| Cost (stepper) | $3,015 | **~$866** (budget variant ~$606) |
| Light engine | DLP471TP EVM, $999–1,329, often backordered | DLP230NP EVM, $359 (or a $99 DLP2000 EVM) |
| Optics | 10x/0.25 plan, 160 mm | same |
| Resolution | ~1 µm optical, 2 µm demonstrated | ~1 µm optical; *sim:* 1.1 µm lines at 0.69 modulation |
| Overlay | 5 µm | target ≤1 µm; *sim:* ≤0.71 µm worst over 72 dies |
| Frame / Z / XY | micrometer stage; Z "functionally unusable" | used microscope stand, fine focus ~0.02 µm/step |
| Optomechanics + camera | Thorlabs + Basler, ~$1,350 | one printed head, $30 cube, $55 Pi HQ camera |
| Field per exposure | 1.04 × 0.58 mm | 0.52 × 0.29 mm (1.04 × 0.58 mm with the 5x tube-lens option) |

**Status:** designed and simulated end to end, not built yet. Simulation numbers are
labelled *sim*. The build is the content series ([content/plan.md](content/plan.md)).

## Quick start (no hardware)

```bash
uv sync
uv run pytest                       # 24 tests, incl. full two-layer runs on a simulated rig
uv run stepper calc                 # optics for every preset (gs1, gs1-5x, budget, hackerfab, ...)
uv run stepper demo --out /tmp/demo # calibrate, print, reload crooked, align, print, measure overlay
uv run stepper figures --out docs/figures
```

On hardware: [docs/05-build-guide.md](docs/05-build-guide.md), from Phase 6 on.

## Docs

| | |
|---|---|
| [01 Hacker Fab baseline](docs/01-hackerfab-baseline.md) | what it is, what it achieves, where it hurts |
| [02 Design space](docs/02-design-space.md) | every subsystem: options, trades, picks |
| [03 GS-1 reference design](docs/03-reference-design.md) | specs, focus and overlay budgets, risks |
| [04 BOM](docs/04-bom.md) | prices with sources ([CSV](bom/gs1.csv)) |
| [05 Build guide](docs/05-build-guide.md) | 10 phases, each ending in a visible check |
| [06 Process](docs/06-process.md) | resist, dose, and the characterization ladder |
| [07 Software](docs/07-software.md) | architecture, coordinate frames, CLI |
| [08 Roadmap](docs/08-roadmap.md) | from stepper to transistors |
| [Sources](docs/sources.md) | everything the numbers rest on |

## Repo map

```
src/stepper/   optics model, diffraction sim, alignment, autofocus, calibration, job runner
  hardware/    GRBL stage, HDMI/DPI light engine, Pi/USB cameras, and a full simulated rig
cad/           build123d parametric parts -> stl/ and renders/
bom/           gs1.csv
docs/          design docs and figures
content/       YouTube / X plan
examples/      rig.toml and two-layer job files
```

## License

MIT. Hacker Fab's work is credited throughout. This project builds on their open
design, docs and paper.
