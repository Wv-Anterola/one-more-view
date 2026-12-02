"""Recompute the experiment from the committed masks.

    python -m omv.evaluate           # writes results/results.json and docs/data/
    python -m omv.evaluate --check   # also fails if results/results.json changed

Depends on numpy, Pillow and contourpy only.
"""
import argparse
import hashlib
import json
import sys

import contourpy
import numpy as np
from PIL import Image

from .config import ROOT, list_views, load_experiment, write_json
from .evaluator import Evaluator
from .inference import choose_view, combine, disagreement, interpret, setting_windows, subgrid
from .masks import load_labels

METHODS = ("overhead_only", "fixed_side", "selected")


def load_library(cfg, k):
    """Candidate predictions {view: {cand: silhouette}} and head masks for the windows."""
    sil, head = {}, {}
    for v in list_views(cfg):
        sil[v["id"]], head[v["id"]] = {}, {}
        for c in cfg["candidates"]:
            s, h = load_labels(ROOT / "data" / "candidates" / c["id"] / f"{v['id']}.png", k)
            sil[v["id"]][c["id"]], head[v["id"]][c["id"]] = s, h
    return sil, head


def run(cfg, k=1, ref_dir=None, heldout_path=None, perturb=None):
    n = cfg["camera"]["mask_px"] // k
    px_mm = cfg["camera"]["frame_mm"] / n
    px_area = px_mm ** 2
    heights = {c["id"]: c["setting_height"] for c in cfg["candidates"]}
    overhead = cfg["views"]["overhead"]["id"]
    baseline = cfg["baseline_view"]

    preds, heads = load_library(cfg, k)
    windows = setting_windows(heads, int(round(cfg["window_margin_mm"] / px_mm)))
    ev = Evaluator(overhead, METHODS, downsample=k, ref_dir=ref_dir, heldout_path=heldout_path,
                   perturb=perturb)

    cases = []
    for case in ev.cases:
        obs0 = ev.overhead(case)
        first = interpret(obs0, preds[overhead], windows[overhead], cfg["interpret_tolerance"])
        plausible = first["plausible"]
        sel = choose_view(plausible, preds, windows, {overhead}, px_area,
                          cfg["view_tie_tolerance_mm2"])

        ev.commit(case, "overhead_only", None)
        ev.commit(case, "fixed_side", baseline)
        ev.commit(case, "selected", sel["chosen"])

        methods = {}
        for m in METHODS:
            obs = {overhead: obs0, **ev.reveal(case, m)}
            out = combine(obs, preds, windows, plausible, cfg["combine_tolerance"])
            out["views"] = sorted(obs, key=lambda v: v != overhead)
            methods[m] = out

        truth = ev.truth(case)
        # Post-hoc only: what each possible second view would have decided. Allowed once every
        # method has committed, and never fed back into the choice.
        sweep = {}
        for v in preds:
            if v == overhead:
                continue
            out = combine({overhead: obs0, v: ev.reveal_after_commit(case, v)}, preds, windows,
                          plausible, cfg["combine_tolerance"])
            hs = [heights[c] for c in out["tied"]]
            sweep[v] = {"best": out["best"], "remaining": len(out["tied"]), "tied": out["tied"],
                        "worst_tied_error": round(max(abs(h - truth) for h in hs), 4)}
        for out in methods.values():
            hs = [heights[c] for c in out["tied"]]
            # With several candidates tied, "best" is only a tie-break, so no error is claimed.
            resolved = len(out["tied"]) == 1
            out["best_height"] = heights[out["best"]] if resolved else None
            out["height_error"] = round(abs(heights[out["best"]] - truth), 4) if resolved else None
            out["worst_tied_error"] = round(max(abs(h - truth) for h in hs), 4)
            out["remaining"] = len(out["tied"])
            # Added after the main result: a continuous estimate between grid candidates.
            out["subgrid_height"] = round(subgrid(heights, out["scores"]), 4) if resolved else None
            out["subgrid_error"] = (round(abs(out["subgrid_height"] - truth), 4) if resolved
                                    else None)
            out["tied_span"] = round(max(hs) - min(hs), 4)
            out["scores"] = {c: round(s, 5) for c, s in out["scores"].items()}

        cases.append({
            "id": case, "true_height": truth,
            "overhead": {"scores": {c: round(s, 5) for c, s in first["scores"].items()},
                         "plausible": plausible},
            "selection": {"chosen": sel["chosen"], "tied": sel["tied"], "reason": sel["reason"],
                          "scores_mm2": {v: round(s, 4) for v, s in sel["scores"].items()}},
            "methods": methods,
            "posthoc_second_view": sweep,
        })

    summary = {}
    for m in METHODS:
        errs = [c["methods"][m]["height_error"] for c in cases]
        done = None not in errs
        summary[m] = {
            "mean_height_error": round(float(np.mean(errs)), 4) if done else None,
            "max_height_error": round(float(np.max(errs)), 4) if done else None,
            "mean_worst_tied_error": round(float(np.mean(
                [c["methods"][m]["worst_tied_error"] for c in cases])), 4),
            "mean_remaining": round(float(np.mean([c["methods"][m]["remaining"] for c in cases])), 3),
            "resolved_to_one": sum(c["methods"][m]["remaining"] == 1 for c in cases),
            "mean_subgrid_error": (round(float(np.mean(
                [c["methods"][m]["subgrid_error"] for c in cases])), 4) if done else None),
        }
    summary["selected_equals_baseline"] = [c["selection"]["chosen"] == baseline for c in cases]
    summary["baseline_in_tied_views"] = [baseline in c["selection"]["tied"] for c in cases]
    return {"cases": cases, "summary": summary, "commit_log": ev.log,
            "px_mm": px_mm, "mask_px": n}, preds, windows


def simplify(points, tol):
    """Douglas-Peucker on an (N, 2) array."""
    if len(points) < 3:
        return points
    a, b = points[0], points[-1]
    ab = b - a
    norm = np.hypot(*ab)
    rel = points - a
    d = (np.abs(ab[0] * rel[:, 1] - ab[1] * rel[:, 0]) / norm if norm > 0
         else np.hypot(rel[:, 0], rel[:, 1]))
    i = int(np.argmax(d))
    if d[i] <= tol:
        return np.array([a, b])
    return np.vstack([simplify(points[: i + 1], tol)[:-1], simplify(points[i:], tol)])


def outlines(mask, window, n):
    """Silhouette outlines inside the window, in frame fractions (0..1)."""
    r0, r1, c0, c1 = window
    crop = mask[r0:r1, c0:c1].astype(float)
    lines = contourpy.contour_generator(z=crop, name="serial").lines(0.5)
    out = []
    for ln in lines:
        ln = simplify(ln, 0.45)
        pts = [[round((c0 + x + 0.5) / n, 4), round((r0 + y + 0.5) / n, 4)] for x, y in ln]
        out.append(pts)
    return out


def site_payload(cfg, res, preds, windows):
    n = res["mask_px"]
    views = list_views(cfg)
    data_dir = ROOT / "docs" / "data"
    sets = {}
    for case in res["cases"]:
        key = hashlib.sha1(",".join(case["overhead"]["plausible"]).encode()).hexdigest()[:8]
        case["plausible_key"] = key
        sets[key] = case["overhead"]["plausible"]
    for key, plaus in sets.items():
        n_pairs = len(plaus) * (len(plaus) - 1) // 2
        for v in views:
            w = windows[v["id"]]
            counts = disagreement(plaus, preds[v["id"]], w) if n_pairs else None
            alpha = np.zeros((n, n), np.uint8)
            if counts is not None:
                alpha[w[0]:w[1], w[2]:w[3]] = np.round(255 * counts / n_pairs).astype(np.uint8)
            rgba = np.zeros((n, n, 4), np.uint8)
            rgba[..., :3] = 255
            rgba[..., 3] = alpha
            p = data_dir / "disagreement" / key / f"{v['id']}.png"
            p.parent.mkdir(parents=True, exist_ok=True)
            Image.fromarray(rgba, "RGBA").save(p, optimize=True)
    return {
        "candidates": cfg["candidates"],
        "views": views,
        "overhead_view": cfg["views"]["overhead"]["id"],
        "baseline_view": cfg["baseline_view"],
        "frame_mm": cfg["camera"]["frame_mm"],
        "mask_px": n,
        "windows": {v: [round(x / n, 4) for x in w] for v, w in windows.items()},
        "outlines": {v["id"]: {c["id"]: outlines(preds[v["id"]][c["id"]], windows[v["id"]], n)
                               for c in cfg["candidates"]} for v in views},
        "tolerances": {k: cfg[k] for k in ("interpret_tolerance", "combine_tolerance",
                                           "view_tie_tolerance_mm2")},
        "plausible_sets": sets,
        "results": res,
        "sensitivity": res.pop("sensitivity"),
    }


def shift(dx, dy):
    def f(m):
        out = np.zeros_like(m)
        h, w = m.shape
        out[max(dy, 0):h + min(dy, 0), max(dx, 0):w + min(dx, 0)] =             m[max(-dy, 0):h + min(-dy, 0), max(-dx, 0):w + min(-dx, 0)]
        return out
    return f


def rotate(deg):
    def f(m):
        im = Image.fromarray(m.astype(np.uint8) * 255).rotate(deg, resample=Image.NEAREST)
        return np.asarray(im) > 127
    return f


def registration_check(cfg, base):
    """Rerun the unchanged pipeline on silhouettes shifted or rotated in the image plane."""
    rc = json.loads((ROOT / "config" / "registration_check.json").read_text())
    trials = [("shift", m, [d[0] * m, d[1] * m], shift(d[0] * m, d[1] * m))
              for m in rc["shift_px"] for d in rc["shift_directions"]]
    trials += [("rotation", a, s * a, rotate(s * a)) for a in rc["rotation_deg"] for s in (1, -1)]
    ref = {c["id"]: c for c in base["cases"]}
    rows, groups = [], {}
    for kind, mag, param, f in trials:
        r, _, _ = run(cfg, perturb=f)
        for c in r["cases"]:
            o, b = c["methods"]["selected"], ref[c["id"]]
            row = {"kind": kind, "magnitude": mag, "param": param, "case": c["id"],
                   "plausible_after_top": len(c["overhead"]["plausible"]),
                   "chosen": c["selection"]["chosen"],
                   "fixed_side_tied": c["methods"]["fixed_side"]["tied"],
                   "selected_tied": o["tied"],
                   "same_answer": o["tied"] == b["methods"]["selected"]["tied"],
                   "worst_tied_error": o["worst_tied_error"],
                   "subgrid_error": o["subgrid_error"]}
            rows.append(row)
            groups.setdefault((kind, mag), []).append(row)
    summary = [{"kind": k, "magnitude": m, "trials": len(g),
                "px_mm": cfg["camera"]["frame_mm"] / cfg["camera"]["mask_px"],
                "all_plausible_after_top": sum(x["plausible_after_top"] == len(cfg["candidates"]) for x in g),
                "chose_side_view": sum(x["chosen"] == cfg["baseline_view"] for x in g),
                "methods_agree": sum(x["fixed_side_tied"] == x["selected_tied"] for x in g),
                "resolved_to_one": sum(len(x["selected_tied"]) == 1 for x in g),
                "same_answer_as_unperturbed": sum(x["same_answer"] for x in g),
                "mean_worst_tied_error": round(float(np.mean([x["worst_tied_error"] for x in g])), 4),
                "max_subgrid_error": max(x["subgrid_error"] for x in g)}
               for (k, m), g in groups.items()]
    return {"note": rc["note"], "summary": summary, "trials": rows}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="exit non-zero if results/results.json differs from the recomputation")
    args = ap.parse_args()
    cfg = load_experiment()

    res, preds, windows = run(cfg)
    res["sensitivity"] = {}
    for k in cfg["sensitivity_downsample"]:
        r, _, _ = run(cfg, k)
        res["sensitivity"][f"downsample_{k}"] = {
            "px_mm": r["px_mm"],
            "chosen": {c["id"]: c["selection"]["chosen"] for c in r["cases"]},
            "tied_views": {c["id"]: c["selection"]["tied"] for c in r["cases"]},
            "best": {c["id"]: {m: c["methods"][m]["best"] for m in METHODS} for c in r["cases"]},
            "summary": r["summary"],
        }

    res["registration_check"] = registration_check(cfg, res)

    results_path = ROOT / "results" / "results.json"
    before = results_path.read_text() if results_path.exists() else None
    write_json(results_path, res)
    write_json(ROOT / "docs" / "data" / "results.json",
               site_payload(cfg, json.loads(results_path.read_text()), preds, windows), compact=True)

    s = res["summary"]
    for c in res["cases"]:
        print(f"{c['id']}: true {c['true_height']:.2f} mm | plausible after overhead "
              f"{len(c['overhead']['plausible'])} | chose {c['selection']['chosen']} "
              f"(tied: {', '.join(c['selection']['tied'])})")
        for m in METHODS:
            o = c["methods"][m]
            print(f"   {m:14s} {o['remaining']} remaining, worst tied error "
                  f"{o['worst_tied_error']:.2f} mm, error {o['height_error']}")
    for m in METHODS:
        print(m, s[m])
    if args.check and before is not None and before != results_path.read_text():
        print("results/results.json changed", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
