"""Regenerate geometry checks, masks and presentation renders from the config.

    python -m omv.regenerate            # masks + geometry checks + renders
    python -m omv.regenerate --masks    # skip presentation renders

Requires numba and scipy in addition to the evaluation dependencies. Not needed to
reproduce the evaluation, which reads the committed masks.
"""
import argparse
import json

import numpy as np
from PIL import Image
from scipy import ndimage

from .config import ROOT, list_views, load_experiment, write_json
from .scene import MAT_BAND, build_design, measure_clearance, solid_voxels, trace
from .shade import shade


def gap_in_profile(mask, n, frame_mm, target_z, band_top):
    """Measure the background run under the culet on the centre column of the side mask."""
    s = frame_mm / n
    runs = []
    for col in (n // 2 - 1, n // 2):
        c = mask[:, col]
        row_band = int(round(n / 2 - 0.5 - (band_top - target_z) / s))
        j = row_band
        while j > 0 and c[j]:  # step up out of the band
            j -= 1
        top = j
        while top > 0 and not c[top]:
            top -= 1
        runs.append((j - top) * s)
    return max(runs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--masks", action="store_true", help="skip presentation renders")
    ap.add_argument("--renders", action="store_true", help="skip masks and geometry checks")
    args = ap.parse_args()

    cfg = load_experiment()
    g, cam = cfg["geometry"], cfg["camera"]
    heldout = json.loads((ROOT / "config" / "heldout.json").read_text())["references"]
    views = list_views(cfg)
    n, frame, target = cam["mask_px"], cam["frame_mm"], cam["target"]

    designs = [("candidates", c["id"], c["setting_height"]) for c in cfg["candidates"]]
    designs += [("references", r["id"], r["setting_height"]) for r in heldout]

    checks = []
    for kind, did, h in ([] if args.renders else designs):
        d = build_design(g, h)
        ray_h, hit_mat = measure_clearance(d)
        _, ncomp = ndimage.label(solid_voxels(d))
        out = ROOT / "data" / kind / did
        out.mkdir(parents=True, exist_ok=True)
        for v in views:
            mat, _, _, _ = trace(d, v["elevation"], v["azimuth"], n, frame, target)
            if kind == "candidates":
                # 0 background, 1 band, 2 head (stone, prongs, rail): labels let the evaluator
                # derive a setting window from candidate geometry alone.
                lab = np.where(mat == 0, 0, np.where(mat == MAT_BAND, 1, 2)).astype(np.uint8)
                Image.fromarray(lab, "L").save(out / f"{v['id']}.png", optimize=True)
            else:
                Image.fromarray(mat > 0).save(out / f"{v['id']}.png", optimize=True)
            if v["id"] == cfg["baseline_view"]:
                gap = gap_in_profile(mat > 0, n, frame, target[2], d["band_top_point"][2])
        checks.append({
            "id": did, "set": kind, "setting_height_param": h,
            "ray_measured_clearance": round(ray_h, 4), "ray_hit_is_stone": int(hit_mat) == 3,
            "side_mask_gap": round(gap, 4), "side_mask_px_mm": frame / n,
            "solid_components": int(ncomp),
        })
        print(checks[-1])
    if not args.renders:
        write_json(ROOT / "data" / "geometry_checks.json", {
            "reference_points": cfg["setting_height_definition"], "voxel_mm": 0.06,
            "designs": checks})

    if args.masks:
        return
    rn, ss = cam["render_px"], cam["render_supersample"]
    for r in heldout:
        d = build_design(g, r["setting_height"])
        out = ROOT / "docs" / "renders" / r["id"]
        out.mkdir(parents=True, exist_ok=True)
        for v in views:
            mat, pos, nrm, f = trace(d, v["elevation"], v["azimuth"], rn * ss, frame, target)
            rgb, a = shade(mat, nrm, f, pos, d["planes"])
            rgba = np.concatenate([rgb * a[..., None], a[..., None]], -1)
            rgba = rgba.reshape(rn, ss, rn, ss, 4).mean((1, 3))
            rgba[..., :3] /= np.maximum(rgba[..., 3:], 1e-6)
            img = Image.fromarray((np.clip(rgba, 0, 1) * 255).round().astype(np.uint8), "RGBA")
            img.save(out / f"{v['id']}.webp", quality=86, method=6)
        print("rendered", r["id"])


if __name__ == "__main__":
    main()
