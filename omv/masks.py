import numpy as np
from PIL import Image


def _block(a, k):
    n = a.shape[0] // k
    return a[: n * k, : n * k].reshape(n, k, n, k)


def load_mask(path, downsample=1):
    """Binary silhouette. Downsampling keeps a pixel when at least half of its block is set."""
    m = np.asarray(Image.open(path).convert("L")) > 0
    if downsample > 1:
        m = _block(m, downsample).mean((1, 3)) >= 0.5
    return m


def load_labels(path, downsample=1):
    """Candidate label image: returns (silhouette, head) boolean arrays."""
    lab = np.asarray(Image.open(path))
    sil, head = lab > 0, lab == 2
    if downsample > 1:
        sil = _block(sil, downsample).mean((1, 3)) >= 0.5
        head = _block(head, downsample).any((1, 3))
    return sil, head
