import inspect
import json
import shutil

import numpy as np
import pytest
from PIL import Image

from omv import inference
from omv.config import ROOT, list_views, load_experiment
from omv.evaluate import run
from omv.evaluator import Evaluator
from omv.inference import choose_view, combine, interpret, mismatch, setting_windows

CFG = load_experiment()
COMMITTED = json.loads((ROOT / "results" / "results.json").read_text())


@pytest.fixture(scope="module")
def baseline_run():
    res, preds, windows = run(CFG)
    return res, preds, windows


def test_heldout_heights_are_not_candidates():
    heldout = json.loads((ROOT / "config" / "heldout.json").read_text())["references"]
    cand = {c["setting_height"] for c in CFG["candidates"]}
    ids = {c["id"] for c in CFG["candidates"]}
    for r in heldout:
        assert r["setting_height"] not in cand and r["id"] not in ids
        lo = max(h for h in cand if h < r["setting_height"])
        hi = min(h for h in cand if h > r["setting_height"])
        assert lo < r["setting_height"] < hi


def test_inference_cannot_reach_references():
    src = inspect.getsource(inference)
    for word in ("heldout", "references", "open(", "Evaluator", "Path"):
        assert word not in src
    assert list(inspect.signature(choose_view).parameters) == [
        "plausible", "predictions", "windows", "used", "px_area_mm2", "tie_tol_mm2"]


def test_substituted_reference_cannot_change_recorded_choice(tmp_path, baseline_run):
    """Blank every withheld view and scramble the true heights: the logged choice must not move."""
    res, _, _ = baseline_run
    ref = tmp_path / "references"
    shutil.copytree(ROOT / "data" / "references", ref)
    overhead = CFG["views"]["overhead"]["id"]
    for case_dir in ref.iterdir():
        for png in case_dir.glob("*.png"):
            if png.stem != overhead:
                Image.fromarray(np.zeros_like(np.asarray(Image.open(png)))).save(png)
    heldout = json.loads((ROOT / "config" / "heldout.json").read_text())
    for r, h in zip(heldout["references"], (2.40, 0.10, 0.90)):
        r["setting_height"] = h
    heldout_path = tmp_path / "heldout.json"
    heldout_path.write_text(json.dumps(heldout))

    swapped, _, _ = run(CFG, ref_dir=ref, heldout_path=heldout_path)
    for a, b in zip(res["cases"], swapped["cases"]):
        assert a["true_height"] != b["true_height"]
        assert a["methods"]["selected"]["scores"] != b["methods"]["selected"]["scores"]
        assert a["selection"] == b["selection"]
    assert res["commit_log"] == swapped["commit_log"]


def test_truth_requires_every_commit():
    ev = Evaluator("e90", ("a", "b"))
    case = ev.cases[0]
    ev.commit(case, "a", "e00a000")
    with pytest.raises(RuntimeError):
        ev.truth(case)
    with pytest.raises(RuntimeError):
        ev.reveal_after_commit(case, "e00a450")
    with pytest.raises(RuntimeError):
        ev.commit(case, "a", "e00a900")
    ev.commit(case, "b", None)
    assert ev.reveal(case, "b") == {}
    assert isinstance(ev.truth(case), float)


def test_overhead_is_ambiguous_and_views_differ(baseline_run):
    _, preds, _ = baseline_run
    top = list(preds["e90"].values())
    assert all(np.array_equal(top[0], m) for m in top[1:])
    a = preds["e00a000"]["h120"]
    assert not np.array_equal(a, preds["e00a900"]["h120"])
    assert not np.array_equal(a, preds["e00a000"]["h165"])


def test_ties_and_resolved_cases():
    m = np.zeros((20, 20), bool)
    m[5:15, 5:15] = True
    preds = {"v1": {"a": m, "b": m.copy()}, "v2": {"a": m, "b": m.copy()}}
    win = setting_windows(preds, 2)
    sel = choose_view(["a", "b"], preds, win, set(), 1.0, 0.05)
    assert sel["scores"] == {"v1": 0.0, "v2": 0.0} and sel["tied"] == ["v1", "v2"]
    out = combine({"v1": m}, preds, win, ["a", "b"], 0.01)
    assert out["tied"] == ["a", "b"]
    resolved = choose_view(["a"], preds, win, set(), 1.0, 0.05)
    assert resolved["chosen"] is None
    assert interpret(m, preds["v1"], win["v1"], 0.01)["plausible"] == ["a", "b"]


def test_empty_masks():
    e = np.zeros((10, 10), bool)
    win = setting_windows({"v": {"a": e, "b": e}}, 1)
    assert win["v"] == (0, 10, 0, 10)
    assert mismatch(e, e, win["v"]) == 0.0
    full = np.ones((10, 10), bool)
    assert mismatch(e, full, win["v"]) == 1.0
    assert choose_view(["a", "b"], {"v": {"a": e, "b": e}}, win, set(), 1.0, 0.05)["scores"] == {"v": 0.0}


def test_independent_score_recompute():
    """Recompute the baseline view's selection score straight from the PNGs, without omv code."""
    view = CFG["baseline_view"]
    n = CFG["camera"]["mask_px"]
    px_area = (CFG["camera"]["frame_mm"] / n) ** 2
    ids = [c["id"] for c in CFG["candidates"]]
    sil = {c: np.asarray(Image.open(ROOT / "data" / "candidates" / c / f"{view}.png")) > 0 for c in ids}
    total, pairs = 0, 0
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            total += int((sil[ids[i]] != sil[ids[j]]).sum())
            pairs += 1
    expected = total / pairs * px_area
    got = COMMITTED["cases"][0]["selection"]["scores_mm2"][view]
    assert abs(expected - got) < 1e-3


def test_same_view_gives_same_answer():
    for c in COMMITTED["cases"]:
        if c["selection"]["chosen"] == CFG["baseline_view"]:
            a, b = c["methods"]["fixed_side"], c["methods"]["selected"]
            assert a["scores"] == b["scores"] and a["best"] == b["best"] and a["tied"] == b["tied"]


def test_committed_results_reproduce(baseline_run):
    res, _, _ = baseline_run
    fresh = json.loads(json.dumps(res))
    committed = {k: v for k, v in COMMITTED.items() if k not in ("sensitivity", "registration_check")}
    assert fresh == committed


def test_view_list_matches_masks():
    for v in list_views(CFG):
        for c in CFG["candidates"]:
            assert (ROOT / "data" / "candidates" / c["id"] / f"{v['id']}.png").exists()


def test_registration_perturbations(baseline_run):
    from omv.evaluate import rotate, shift
    m = np.zeros((5, 5), bool)
    m[2, 2] = True
    assert shift(1, -1)(m)[1, 3] and shift(1, -1)(m).sum() == 1
    assert (rotate(0)(m) == m).all()
    res, _, _ = baseline_run
    same, _, _ = run(CFG, perturb=shift(0, 0))
    assert same["cases"] == res["cases"]


@pytest.mark.parametrize("d", [0.31, 0.5, 0.74, 1.4, 1.95, 2.54])
def test_subgrid_recovers_a_v_vertex(d):
    heights = {f"h{i}": 0.3 + 0.45 * i for i in range(6)}
    scores = {c: 0.8 * abs(h - d) + 0.05 for c, h in heights.items()}
    assert inference.subgrid(heights, scores) == pytest.approx(d, abs=1e-9)


def test_subgrid_ignores_truth_and_stays_on_the_grid():
    assert "truth" not in inspect.signature(inference.subgrid).parameters
    heights = {"a": 0.3, "b": 0.75, "c": 1.2}
    assert inference.subgrid(heights, {"a": 0.2, "b": 0.2, "c": 0.2}) == 0.75
    assert 0.3 <= inference.subgrid(heights, {"a": 0.0, "b": 0.9, "c": 1.0}) <= 1.2
