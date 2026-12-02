# One More View

**Live demo: https://wv-anterola.github.io/one-more-view/**

A customer sends a top-down picture of a solitaire ring. Several CAD settings could have produced
it: one holds the stone close to the band, another leaves more room beneath it. Given those
candidates, can software choose the next camera angle that tells them apart, and does that choice
beat the obvious instruction, "send a side photo"?

The demo replays the selector scoring all 30 candidate angles, then reveals the withheld photo and
drops the candidates one by one, worst match first. Drag the plate (or use the arrow keys on it) to
move the camera to any angle; the withheld photo is only shown after the reveal. The plate is
drawn as a comparator screen: millimetre graduations on the crosshair at the image scale, and a
protractor ring whose index reads the camera azimuth.

![The live demo: the selector scores each possible second photo while the best so far climbs to the level side view, then the withheld photo is revealed and the candidates drop out until 1.20 mm remains](figures/demo.gif)

![Top view with six coinciding candidate outlines; predicted disagreement at the chosen angle; withheld photo from that angle with the closest candidate outlined](figures/comparison.png)

## What happened

In this synthetic test the selector did not beat the side photo. It chose the side photo.

- From directly above, the six candidate settings (0.30 to 2.55 mm between the culet and the
  band) produce identical silhouettes, pixel for pixel. The top view alone leaves all six.
- Scoring 30 possible second views, the selector picked **elevation 0°, azimuth 0°**: level and
  perpendicular to the finger, which is the fixed side photo. Its score was 14.8 mm² of mean
  pairwise disagreement, ahead of the through-the-finger view (14.0 mm²). Every tilted view scored
  lower, falling to 2.1 to 3.9 mm² at 75°.
- Because both two-photo methods used the same photo, they gave the same answers. On the three
  held-out rings (0.50, 1.40 and 1.95 mm, none on the candidate grid) each was narrowed to one
  candidate: the nearest grid value every time, mean error 0.18 mm, which is the grid's own spacing
  error.
- Checked after all choices were logged: a second photo from any angle up to 30° above level, from
  any side, would also have resolved all three rings. From 45° and above, some rings were left
  with two neighbouring candidates tied.

![Mean pairwise disagreement for each of the 30 possible second photos, plotted against camera height: scores fall from about 14.8 mm² when level to about 2 to 4 mm² at 75°, and every view at 45° or higher leaves a tie for at least one ring](figures/height.png)

So for one unknown that moves the stone straight up, "send a side photo, camera level" is already
the right instruction, and the selector reproduces it rather than improving on it. Camera height
mattered far more than which side the photo was taken from.

## How the next view was chosen

Three steps with explicit data boundaries (`omv/inference.py`, `omv/evaluator.py`):

1. **Interpret the top view.** Each candidate's predicted silhouette is compared with the observed
   one inside a window around the setting: mismatch = 1 - intersection over union. Candidates within
   0.01 of the best stay plausible. All six scored 0.
2. **Choose the next view.** For each unused camera position, count the pixels where each pair of
   plausible candidates disagrees and average over pairs. All views share one orthographic scale
   (0.04 mm per pixel), so a score is an area in mm². The window around the setting comes from the
   candidates' own geometry (the bounding box of every candidate's stone and prongs, plus 1 mm) and
   only bounds the region; it never rescales pixels, so a tighter crop cannot raise a score. The
   highest score wins; views within 0.05 mm² of it are reported as tied (there were none). The
   selector receives candidate IDs and predicted masks only.
3. **Reveal and combine.** Only after the choice is logged does the evaluator release the held-out
   silhouette from that angle. Mismatch is summed over both photos, and candidates within 0.01 of
   the best are reported as tied. The fixed side photo goes through the same rule with the same
   two-photo budget.

What the algorithm could see: binary silhouettes from a known orthographic camera at a known
scale. No shading, texture or perspective.

| Photos | Rings narrowed to one | Mean error | Worst error |
|---|---|---|---|
| Top only | 0 of 3 (all 6 remain) | undecided | up to 2.05 mm |
| Top + fixed side photo | 3 of 3 | 0.18 mm | 0.20 mm |
| Top + chosen view | 3 of 3 | 0.18 mm | 0.20 mm |

**Sensitivity.** With masks 2× coarser (0.08 mm per pixel) nothing changes. At 4× coarser
(0.16 mm per pixel) the selector still picks the side view, but ring A (0.50 mm) ends with two
tied candidates, 0.30 and 0.75 mm. Both two-photo methods change identically.

**Registration check (added after the main result).** A real photo is never registered
perfectly, so every observed silhouette of a ring (the top view and the second photo) was
shifted by 1 to 3 pixels (0.04 to 0.12 mm) in four directions, or rotated by 0.5° to 2° either
way, and the unchanged pipeline ran again: 54 trials in all, set in
`config/registration_check.json`. In every trial the top view still left all six candidates,
the selector still chose the side view, and both two-photo methods agreed on a single
candidate. Rotations never changed the answer. Shifts changed it in 8 of 36 trials, all of
them vertical: the answer moved to the other candidate bracketing the true height (0.75 mm for
ring A, 1.65 mm for rings B and C), and the worst error rose from 0.20 to 0.30 mm. The held-out
rings sit near the middle of a 0.45 mm grid step, so a 0.04 mm vertical offset is enough to
change which neighbour wins, and the method still reports one answer when it does. That is a
real weakness of the combine rule: its confidence does not reflect registration error.

**Selection-rule check (added after the main result).** The mean pairwise score is dominated by
far-apart candidates, while resolving a ring depends on the closest pair. Scoring the same 30
predicted silhouettes by their worst pair instead (maximin: the smallest pairwise disagreement)
picks the same view, elev 0° azim 0° at 6.74 mm², ahead of elev 0° azim 90° at 6.54 mm²; the
steep elev 75° azim 22.5° view is again last, at 0.91 mm². The outcome does not depend on this
choice of selection rule.

**Between candidates (added after the main result).** The candidates sit 0.45 mm apart, so
choosing one cannot beat the grid: every error in the main result (0.15 to 0.20 mm) is grid
error. The combined mismatch grows roughly linearly with height error, which is the setting for
equiangular (V-shaped) interpolation, a standard sub-pixel step in stereo matching.
`omv.inference.subgrid` fits s(h) = a|h − d| + c exactly through the three lowest combined
mismatches and returns the vertex d; it reads the scores only, never the truth. On the three
rings it gives 0.493, 1.400 and 1.961 mm (true 0.50, 1.40, 1.95): mean error 0.006 mm against
0.183 mm for the grid answer. Across the 54 registration trials the mean error is 0.040 mm
against 0.194 mm, and the worst case grows with the shift (0.07, 0.13 and 0.19 mm at 1, 2 and 3
px). Three rings is a small test and the rule was chosen after seeing the main result, so this
is a direction rather than a measured gain.

## What this supports, and what it does not

It supports a narrow claim: with a known camera and a candidate library that varies only setting
height, a disagreement-maximizing selector recovers the standard side-photo instruction, and the
answer is stable to mask resolution.

The assumption that most limits interpretation is the idealized camera: known pose, orthographic
projection, fixed scale and clean silhouettes. The top view is perfectly ambiguous only because
the projection is orthographic; a real phone photo carries perspective and shading cues. The
registration check covers small in-plane shifts and rotations only; error in the camera's angle
would need new renders and is not tested. The candidate library
also contains a single parameter. With several unknowns (prong spacing, gallery height, shank
shape) the most informative angle need not be the side, which is where a selector could earn its
keep. This repository does not test that.

## Reproduce

Python 3.11 or newer. The evaluation reads only the committed masks and config; Blender is not
used anywhere.

```sh
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m omv.evaluate           # rewrites results/results.json and docs/data/
git status --short                # expect no output: same results, byte for byte
python -m pytest -q
```

CI runs the same commands on every push and refuses to deploy if the recomputed JSON differs from
the committed one.

### Regenerate the geometry, masks and renders

```sh
pip install -r requirements-render.txt   # adds numba and scipy
python -m omv.regenerate                 # masks, geometry checks, presentation renders
python -m omv.evaluate
python -m omv.figure                     # figures/*.png and docs/og.png
```

`omv/scene.py` builds the ring as a signed distance field and sphere-traces it orthographically.
Setting height is the vertical distance from the band's outer top point on the shank centreline to
the stone's culet. `data/geometry_checks.json` verifies it for every design in two ways: a ray marched
up from the band (matches the parameter to 0.0001 mm) and the gap measured on the side mask (within
one 0.04 mm pixel). A voxel check confirms that band, prongs, rail and stone form one connected
solid.

## Layout

```
config/experiment.json   candidates, cameras, baseline view, tolerances (committed before the first run)
config/heldout.json      held-out heights; read only by the regenerator and the evaluator
config/registration_check.json   perturbation grid, added after the main result
data/                    candidate label masks, reference masks, geometry checks
omv/                     geometry, renderer, inference steps, evaluator, evaluation entry point
results/results.json     measured results
docs/                    the static demo; it reads docs/data/results.json
tests/                   reference exclusion, ties, empty masks, projections, resolved cases,
                         reference substitution, independent score recomputation, registration perturbations
```

## Attribution

Ring dimensions come from the `solitaire_diamond` preset of
[KashishDesai/jewelry-blender-cad](https://github.com/KashishDesai/jewelry-blender-cad) (MIT, revision
`a054dc6`). Geometry, renderer and images are original. Fonts: IBM Plex (SIL OFL 1.1). Details in
[ATTRIBUTION.md](ATTRIBUTION.md). Code is MIT licensed.
