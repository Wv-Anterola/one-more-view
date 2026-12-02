"""Compose the README comparison figure and the share image from committed renders and results.

    python -m omv.figure
"""
import json

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .config import ROOT

PLATE = (18, 19, 20)
PAPER = (236, 238, 237)
INK = (27, 27, 25)
INK2 = (79, 77, 71)
ACCENT = (47, 111, 232)
TONE = [(244, 239, 228), (230, 220, 203), (214, 200, 176), (200, 180, 147), (184, 160, 122), (168, 140, 100)]
DASH = [None, (18, 9), (7, 7), (1, 6), (20, 7, 3, 7), (34, 8)]
CROP = (0.17, 0.10, 0.83, 0.76)  # frame fractions: x0, y0, x1, y1
FONT = ROOT / "docs" / "fonts" / "ibm-plex-sans-latin.woff2"


def font(size, weight="Regular"):
    f = ImageFont.truetype(str(FONT), size)
    try:
        f.set_variation_by_name(weight)
    except (OSError, ValueError):
        pass
    return f


def to_px(pt, size):
    x0, y0, x1, y1 = CROP
    return ((pt[0] - x0) / (x1 - x0) * size, (pt[1] - y0) / (y1 - y0) * size)


def dashed(draw, pts, fill, width, dash, scale):
    if dash is None:
        draw.line(pts, fill=fill, width=width, joint="curve")
        return
    pattern = [d * scale for d in dash]
    k, left, on = 0, pattern[0], True
    for a, b in zip(pts[:-1], pts[1:]):
        seg = np.hypot(b[0] - a[0], b[1] - a[1])
        t = 0.0
        while t < seg:
            step = min(left, seg - t)
            if on:
                p = (a[0] + (b[0] - a[0]) * t / seg, a[1] + (b[1] - a[1]) * t / seg)
                q = (a[0] + (b[0] - a[0]) * (t + step) / seg, a[1] + (b[1] - a[1]) * (t + step) / seg)
                draw.line([p, q], fill=fill, width=width)
            t += step
            left -= step
            if left <= 1e-9:
                k = (k + 1) % len(pattern)
                left, on = pattern[k], not on


def plate(size, data, case, view, render=True, diff=False, winner=None):
    img = Image.new("RGB", (size, size), PLATE)
    x0, y0, x1, y1 = CROP
    if render:
        r = Image.open(ROOT / "docs" / "renders" / case["id"] / f"{view}.webp")
        n = r.width
        r = r.crop((int(x0 * n), int(y0 * n), int(x1 * n), int(y1 * n))).resize((size, size), Image.LANCZOS)
        img.paste(r, (0, 0), r)
    if diff:
        m = Image.open(ROOT / "docs" / "data" / "disagreement" / case["plausible_key"] / f"{view}.png")
        n = m.width
        a = m.getchannel("A").crop((int(x0 * n), int(y0 * n), int(x1 * n), int(y1 * n))).resize((size, size), Image.BILINEAR)
        img.paste(Image.new("RGB", (size, size), ACCENT), (0, 0), a)
    d = ImageDraw.Draw(img)
    for i, c in enumerate(data["candidates"]):
        if winner and c["id"] != winner:
            continue
        for line in data["outlines"][view][c["id"]]:
            pts = [to_px(p, size) for p in line]
            dashed(d, pts, (0, 0, 0), 5, DASH[i] if not winner else None, size / 520)
            dashed(d, pts, TONE[i], 2 if not winner else 3, DASH[i] if not winner else None, size / 520)
    return img


def main():
    data = json.loads((ROOT / "docs" / "data" / "results.json").read_text())
    cases = {c["id"]: c for c in data["results"]["cases"]}
    case = cases["case_b"]
    sel, top = case["selection"]["chosen"], data["overhead_view"]
    m = case["methods"]
    h = {c["id"]: c["setting_height"] for c in data["candidates"]}

    P, G, M = 480, 24, 40
    W = M * 2 + P * 3 + G * 2
    H = M + 36 + P + 150
    fig = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(fig)
    titles = ["Top-down photo: six outlines coincide", "Prediction at the chosen angle",
              "Withheld photo, same angle"]
    panels = [plate(P, data, case, top), plate(P, data, case, sel, render=False, diff=True),
              plate(P, data, case, sel, winner=m["selected"]["best"])]
    for i, (t, p) in enumerate(zip(titles, panels)):
        x = M + i * (P + G)
        d.text((x, M), t, font=font(22, "SemiBold"), fill=INK)
        fig.paste(p, (x, M + 36))
    lo, hi = min(h.values()), max(h.values())
    y = M + 36 + P + 18
    lines = [
        f"Top view only: all {m['overhead_only']['remaining']} candidates remain ({lo:.2f} to {hi:.2f} mm clearance).",
        f"The selector chose elevation 0°, azimuth 0°, the same angle as a plain side photo. Blue marks where candidates disagree.",
        f"Top + chosen view = top + side photo: 1 candidate remains, {m['selected']['best_height']:.2f} mm "
        f"(held-out truth {case['true_height']:.2f} mm). Synthetic renders, ring B of 3.",
    ]
    for i, t in enumerate(lines):
        d.text((M, y + i * 30), t, font=font(20), fill=INK if i == 0 else INK2)
    (ROOT / "figures").mkdir(exist_ok=True)
    fig.save(ROOT / "figures" / "comparison.png", optimize=True)

    og = Image.new("RGB", (1200, 630), PAPER)
    d = ImageDraw.Draw(og)
    q = 500
    og.paste(plate(q, data, case, sel, render=False, diff=True).resize((q, q)), (90, 90))
    og.paste(plate(q, data, case, sel, winner=m["selected"]["best"]), (90 + q + 20, 90))
    d.text((90, 30), "One More View", font=font(34, "SemiBold"), fill=INK)
    d.text((380, 40), "Which next camera angle settles a ring's setting height?", font=font(22), fill=INK2)
    d.text((90, 600), "Prediction (blue: candidates disagree) and the withheld photo from the same angle. Synthetic renders.",
           font=font(17), fill=INK2)
    og.save(ROOT / "docs" / "og.png", optimize=True)


if __name__ == "__main__":
    main()
