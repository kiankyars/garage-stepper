# Content plan: YouTube + X

The build is the series. Each milestone in [`docs/05-build-guide.md`](../docs/05-build-guide.md)
is one episode, and every episode ends on a number you can verify on camera.

**The hook for the whole series:** ASML sells lithography machines for $100M+. Hacker Fab
showed a university team can build a working one for $3k. Can one person build a better one
for under $1k, in a garage, in public?

**A natural cross-over with the channel's interview format:** the Hacker Fab paper is on
arXiv (2510.15082). An author interview ("How students built a $3k chip fab tool") makes
a strong episode 0.5: you screen-share their paper, then show your sim of their design
next to yours.

## Episodes

| # | Working title | What happens | Money shot | The number |
|---|---|---|---|---|
| 0 | I'm building a chip fab. Step 1 is a $1k lithography machine | Why lithography is the hard part. Hacker Fab's stepper. The plan. The simulator running a full two-layer wafer before any parts arrive. | `stepper demo`: the wafer reloads crooked, and the software finds it and prints layer 2 dead on | 0.7 µm simulated overlay vs 5 µm baseline |
| 1 | Simulate before you solder | The optics calculator. Why their 0.54 µm pixels are wasted. Swap in a 150 mm tube lens for 1.8x the field at the same resolution. Gray mirrors move edges in 50 nm steps. | contrast-vs-linewidth chart; gray-edge animation | ~1 µm limit, 1.8x the field for free |
| 2 | Gutting a projector for its mirror chip | Light-engine teardown, the DMD under a microscope, the LED swap, red vs UV channels, UV safety | macro shot of 400k mirrors flipping | 5.4 µm mirrors |
| 3 | A $150 microscope is a precision machine | Why the stage can be dumb. Motorizing the knobs with $3 belts. The fine-focus knob as a 30 nm Z axis. | dial indicator vs. camera tracking | Z step in nm |
| 4 | First light | Head assembly, parfocal setup, red focus on a bare wafer, calibration with projected spots | a sharp red grid on silicon through the camera | DMD to camera calibration residual |
| 5 | My first micron | Spin coater, resist, E0 ladder, FEM, develop under red light | developed line ladders under the microscope | smallest resolved L/S |
| 6 | Layer two | Overlay: reload the chip crooked on purpose, align, print, read the vernier | box-in-box closing up | measured overlay vs Hacker Fab's 5 µm |
| 7 | From stepper to fab | What's next: oxide, etch, metal, a first transistor | the tool list | cost so far |

Shorts / X clips (30–60 s each), cut from the long videos:
- the DMD close-up
- a pattern appearing on the wafer in red
- "the wafer is 0.6° crooked and it doesn't matter"
- the gray-mirror edge trick
- the price reveal of the BOM

## X / Twitter

One thread per episode. Structure:
1. hook with the number
2. a GIF or image
3. the one idea (e.g. "the stage can be dumb")
4. a chart from `docs/figures`
5. the link to the repo and video

Tag @TheHackerFab on the baseline comparison. Be generous: their design is the
shoulders this stands on.

## Assets that already exist in the repo

- `docs/figures/contrast_vs_linewidth.png`: the "what can each config resolve" chart
- `docs/figures/edge_shift_vs_gray.png`: the sub-pixel edge trick
- `docs/figures/bossung_2um.png`: the focus/dose window
- `docs/figures/aerial_and_print.png`: mirrors → light → resist, in one picture
- `docs/figures/demo_wafer.png`, `demo_die.png`: the simulated two-layer wafer
- `cad/renders/*.png`: printed parts

## Rules for the series

- **Every claim on camera is either measured on camera or labelled "simulated."**
- **Show failures.** The first FEM will be ugly. That's the episode.
- **Keep a running BOM total on screen.** It's the scoreboard.
- **Turn the repo public before episode 0 goes out**, so the link works.
