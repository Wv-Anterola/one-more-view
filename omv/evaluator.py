"""Holds the held-out reference designs. The only way to see a reference is through this class.

The overhead observation is public. Any other view is released only for a choice that was
logged first, and the true setting height only after every method for a case has committed.
"""
import json

from .config import ROOT
from .masks import load_mask


class Evaluator:
    def __init__(self, overhead_view, methods, downsample=1, ref_dir=None, heldout_path=None,
                 perturb=None):
        self._ref_dir = ref_dir or ROOT / "data" / "references"
        heldout_path = heldout_path or ROOT / "config" / "heldout.json"
        heldout = json.loads(heldout_path.read_text())["references"]
        self._truth = {r["id"]: r["setting_height"] for r in heldout}
        self._overhead = overhead_view
        self._methods = set(methods)
        self._k = downsample
        self._perturb = perturb
        self._choices = {}
        self.log = []

    @property
    def cases(self):
        return sorted(self._truth)

    def _mask(self, case, view):
        m = load_mask(self._ref_dir / case / f"{view}.png", self._k)
        return self._perturb(m) if self._perturb else m

    def overhead(self, case):
        return self._mask(case, self._overhead)

    def commit(self, case, method, view):
        if (case, method) in self._choices:
            raise RuntimeError(f"{method} already committed a view for {case}")
        self._choices[(case, method)] = view
        self.log.append({"case": case, "method": method, "view": view})

    def reveal(self, case, method):
        view = self._choices[(case, method)]
        if view is None:
            return {}
        return {view: self._mask(case, view)}

    def _require_all_committed(self, case):
        done = {m for (c, m) in self._choices if c == case}
        if done != self._methods:
            raise RuntimeError(f"{case}: withheld data requested before all methods committed")

    def truth(self, case):
        self._require_all_committed(case)
        return self._truth[case]

    def reveal_after_commit(self, case, view):
        """Any view of a case, for post-hoc analysis once every method has committed."""
        self._require_all_committed(case)
        return self._mask(case, view)
