"""Presentation shading for traced hits. Studio-style environment lighting, no refraction."""
import numpy as np

from .scene import MAT_BAND, MAT_METAL, MAT_STONE

GOLD = np.array([0.93, 0.74, 0.44])


def _smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def _studio(d):
    """Environment radiance for direction d: a large softbox overhead, a strip light on +x, dim floor."""
    top = _smooth(0.35, 0.85, d[..., 2])
    strip = _smooth(0.55, 0.9, d[..., 0]) * _smooth(-0.4, 0.2, d[..., 2]) * 0.8
    side = _smooth(0.6, 0.95, -d[..., 1]) * 0.45
    floor = 0.06 + 0.10 * _smooth(-1.0, 0.0, d[..., 2])
    return np.clip(floor + top + strip + side, 0, 1.4)


_BOXES = np.array([[0.6, 0.3, 0.74], [-0.5, 0.55, 0.67], [0.2, -0.75, 0.63],
                   [-0.7, -0.4, 0.59], [0.9, -0.2, 0.39], [-0.2, 0.95, 0.24]])
_BOXES = _BOXES / np.linalg.norm(_BOXES, axis=1, keepdims=True)


def _boxes(d):
    cos = np.einsum("...k,bk->...b", d, _BOXES)
    return np.clip((cos.max(-1) - 0.86) / 0.04, 0, 1)


def shade(mat, nrm, f, pos=None, planes=None):
    v = -np.asarray(f)
    ndv = np.clip((nrm * v).sum(-1), 0, 1)
    refl = 2 * ndv[..., None] * nrm - v
    env = _studio(refl)
    rgb = np.zeros(mat.shape + (3,))

    metal = (mat == MAT_BAND) | (mat == MAT_METAL)
    fres = 0.75 + 0.25 * (1 - ndv) ** 3
    m = (0.10 + 0.95 * env * fres)[..., None] * GOLD
    rgb[metal] = m[metal]

    key = np.array([0.35, -0.45, 0.82])
    key = key / np.linalg.norm(key)
    lam = np.clip((nrm * key).sum(-1), 0, 1)
    m = m + (0.18 * lam)[..., None] * GOLD
    rgb[metal] = m[metal]

    stone = mat == MAT_STONE
    s = np.zeros(mat.shape)
    if stone.any():
        # The SDF gradient is smoothed across facet edges, so look up the facet plane directly:
        # on the surface, the plane with the largest signed distance is the one being hit.
        p = pos[stone]
        fid = (p @ planes[:, :3].T - planes[:, 3]).argmax(1)
        fn = planes[fid, :3]
        dv = (fn * v).sum(-1)
        rf = 2 * np.clip(dv, 0, 1)[:, None] * fn - v
        # Light returned through the pavilion, approximated by mirroring the view about the facet.
        through = -rf
        through[:, 2] = np.abs(through[:, 2])
        tone = 0.5 + 0.5 * np.cos(fid * 2.399)
        val = 0.06 + 0.7 * _boxes(rf) + 0.45 * _boxes(through) + 0.14 * tone * (0.4 + 0.6 * dv)
        # Through the table you see the 16 pavilion facets, split where they reflect into each
        # other: an alternating sector pattern rather than a flat disc.
        table = fid == len(planes) - 1
        if table.any():
            q = p[table]
            ang = np.arctan2(q[:, 1], q[:, 0]) / (2 * np.pi) * 16
            r = np.hypot(q[:, 0], q[:, 1])
            ring = (r > 0.55 * r.max()).astype(int)
            k = (np.floor(ang + 0.5 * ring).astype(int) + ring) % 2
            val[table] = 0.5 * val[table] + 0.14 + 0.42 * k * (0.5 + 0.5 * dv[table])
        girdle = (fid >= 32) & (fid < 64)  # build_design order: 16 x (pavilion, crown), 32 girdle, table
        val[girdle] = 0.5 + 0.15 * dv[girdle]
        s[stone] = np.clip(val, 0, 0.92)
        grid = np.full(mat.shape, -1)
        grid[stone] = fid
        edge = np.zeros(mat.shape, bool)
        for ax in (0, 1):
            g = np.swapaxes(grid, 0, ax)
            e = (g[:-1] != g[1:]) & (g[:-1] >= 0) & (g[1:] >= 0)
            np.swapaxes(edge, 0, ax)[:-1] |= e
        s = np.where(edge & stone, s * 0.45 + 0.04, s)
    srgb = s[..., None] * np.array([0.92, 0.95, 1.0])
    rgb[stone] = srgb[stone]

    rgb = np.clip(rgb, 0, 1) ** (1 / 1.6)
    alpha = (mat > 0).astype(float)
    return rgb, alpha
