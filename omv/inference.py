"""The three inference steps. Inputs are arrays and candidate IDs only.

Nothing here reads files or knows the held-out designs: the overhead observation enters
`interpret`, the selector `choose_view` sees only candidate predictions, and observations
from the chosen view reach `combine` through the evaluator after the choice is logged.
"""
from itertools import combinations

import numpy as np


def setting_windows(head_masks, margin_px):
    """Per view, the bounding box of every candidate's head (stone, prongs, rail), grown by a margin.

    head_masks: {view: {candidate: bool array}}. Returns {view: (r0, r1, c0, c1)}.
    """
    out = {}
    for view, per_cand in head_masks.items():
        union = np.logical_or.reduce(list(per_cand.values()))
        rows, cols = np.nonzero(union)
        n_r, n_c = union.shape
        if rows.size == 0:
            out[view] = (0, n_r, 0, n_c)
            continue
        out[view] = (max(rows.min() - margin_px, 0), min(rows.max() + 1 + margin_px, n_r),
                     max(cols.min() - margin_px, 0), min(cols.max() + 1 + margin_px, n_c))
    return out


def _crop(a, w):
    return a[w[0]:w[1], w[2]:w[3]]


def mismatch(obs, pred, window):
    """Normalized silhouette mismatch inside the window: |obs xor pred| / |obs or pred| (1 - IoU)."""
    o, p = _crop(obs, window), _crop(pred, window)
    union = np.count_nonzero(o | p)
    if union == 0:
        return 0.0
    return np.count_nonzero(o ^ p) / union


def _tied(scores, tol):
    best = min(scores.values())
    return sorted(c for c, s in scores.items() if s <= best + tol)


def interpret(obs, predictions, window, tol):
    """Rank candidates against one observation. Keep every candidate within tol of the best."""
    scores = {c: mismatch(obs, m, window) for c, m in predictions.items()}
    return {"scores": scores, "plausible": _tied(scores, tol)}


def disagreement(plausible, predictions, window):
    """Per-pixel count of candidate pairs that disagree, inside the window."""
    crops = [_crop(predictions[c], window) for c in plausible]
    counts = np.zeros(crops[0].shape, np.int32)
    for a, b in combinations(crops, 2):
        counts += a ^ b
    return counts


def choose_view(plausible, predictions, windows, used, px_area_mm2, tie_tol_mm2):
    """Pick the unused view where the plausible candidates disagree most.

    Score: mean pairwise silhouette disagreement in mm^2 at a fixed physical scale. The window
    only bounds the region; it never rescales pixels, so a tighter window cannot raise a score.
    The view with the highest score is chosen (exact ties: first in view order); every view
    within tie_tol_mm2 of the best is reported as tied.
    predictions: {view: {candidate: bool array}}. Returns None for the choice when resolved.
    """
    if len(plausible) < 2:
        return {"chosen": None, "tied": [], "scores": {}, "reason": "resolved"}
    n_pairs = len(plausible) * (len(plausible) - 1) / 2
    scores = {}
    for view, preds in predictions.items():
        if view in used:
            continue
        counts = disagreement(plausible, preds, windows[view])
        scores[view] = float(counts.sum()) / n_pairs * px_area_mm2
    best = max(scores.values())
    tied = [v for v in scores if scores[v] >= best - tie_tol_mm2]
    chosen = max(scores, key=scores.get)
    return {"chosen": chosen, "tied": tied, "scores": scores, "reason": "max disagreement"}


def subgrid(heights, scores):
    """Equiangular (V-shaped) interpolation of a matching cost between grid candidates.

    Takes the three consecutive candidates around the lowest score, fits s(h) = a|h - d| + c
    exactly through them, and returns the vertex d. Uses scores only, never the truth.
    """
    ids = sorted(scores, key=lambda c: heights[c])
    k = min(max(min(range(len(ids)), key=lambda i: scores[ids[i]]) - 1, 0), len(ids) - 3)
    (x0, x1, x2), (s0, s1, s2) = ([heights[c] for c in ids[k:k + 3]],
                                  [scores[c] for c in ids[k:k + 3]])
    if s0 >= s2:  # vertex right of the middle point: slope from the left pair
        a = (s0 - s1) / (x1 - x0)
        d = (x1 + x2) / 2 - (s2 - s1) / (2 * a) if a > 0 else x1
    else:  # vertex left of the middle point: slope from the right pair
        a = (s2 - s1) / (x2 - x1)
        d = (x0 + x1) / 2 + (s0 - s1) / (2 * a) if a > 0 else x1
    return min(max(d, x0), x2)


def combine(observations, predictions, windows, plausible, tol):
    """Sum the normalized mismatch over every observed view; keep candidates within tol of the best."""
    totals = {c: 0.0 for c in plausible}
    for view, obs in observations.items():
        for c in plausible:
            totals[c] += mismatch(obs, predictions[view][c], windows[view])
    tied = _tied(totals, tol)
    best = min(tied, key=lambda c: (totals[c], c))
    return {"scores": totals, "best": best, "tied": tied}
