"""Procedural solitaire ring as a signed distance field, plus an orthographic sphere tracer.

Used only to regenerate the committed masks and renders (needs numba). The evaluation
reads the committed PNGs and does not import this module.

Coordinates in mm. The finger axis is y, the band circle lies in the x-z plane, and the
stone points toward +z.
"""
import math

import numpy as np
from numba import njit, prange

MAT_NONE, MAT_BAND, MAT_METAL, MAT_STONE = 0, 1, 2, 3


def build_design(g, setting_height):
    """Return the numeric description of one design and its reference points."""
    inner_r = g["band_inner_diameter"] / 2
    t = g["band_thickness"]
    band_top = inner_r + t
    band = np.array([inner_r + t / 2, t / 2, g["band_width"] / 2, g["band_edge_radius"]])

    R = g["stone_diameter"] / 2
    a_p = math.radians(g["pavilion_angle"])
    a_c = math.radians(g["crown_angle"])
    pav_depth = R * math.tan(a_p)
    crown_h = (R - R * g["table_fraction"]) * math.tan(a_c)
    girdle = g["stone_depth"] - pav_depth - crown_h

    z_culet = band_top + setting_height
    z_g0 = z_culet + pav_depth
    z_g1 = z_g0 + girdle
    z_table = z_g1 + crown_h

    planes = []
    for k in range(16):
        phi = 2 * math.pi * (k + 0.5) / 16
        n = np.array([math.cos(phi) * math.sin(a_p), math.sin(phi) * math.sin(a_p), -math.cos(a_p)])
        planes.append([*n, n @ np.array([0.0, 0.0, z_culet])])
        n = np.array([math.cos(phi) * math.sin(a_c), math.sin(phi) * math.sin(a_c), math.cos(a_c)])
        q = np.array([R * math.cos(phi), R * math.sin(phi), z_g1])
        planes.append([*n, n @ q])
    for k in range(32):
        phi = 2 * math.pi * k / 32
        planes.append([math.cos(phi), math.sin(phi), 0.0, R])
    planes.append([0.0, 0.0, 1.0, z_table])
    planes = np.array(planes)
    stone_bound = np.array([0.0, 0.0, (z_culet + z_table) / 2, math.hypot(R, (z_table - z_culet) / 2)])

    pr = g["prong_radius"]
    r_axis = R + g["prong_axis_offset"]
    r_tip = R - g["prong_tip_inset"]
    z_rail = z_g0 - g["rail_below_girdle"]
    z_tip = z_g1 + g["prong_tip_above_girdle"]
    z_base = band_top - g["prong_base_embed"]
    caps = []
    for k in range(g["prong_count"]):
        phi = math.radians(g["prong_angle_offset"] + 360 * k / g["prong_count"])
        c, s = math.cos(phi), math.sin(phi)
        caps.append([r_axis * c, r_axis * s, z_rail, r_tip * c, r_tip * s, z_tip, pr])
        caps.append([r_axis * c, r_axis * s, z_rail, g["prong_base_radius"] * c,
                     g["prong_base_radius"] * s, z_base, pr])
    caps = np.array(caps)
    rail = np.array([z_rail, r_axis, g["rail_radius"]])

    return {
        "band": band, "planes": planes, "stone_bound": stone_bound, "caps": caps, "rail": rail,
        "band_top_point": (0.0, 0.0, band_top), "culet_point": (0.0, 0.0, z_culet),
        "setting_height": setting_height,
    }


@njit(cache=True, fastmath=True)
def _scene(x, y, z, band, planes, sb, caps, rail):
    # band: rounded rectangle revolved about y
    qx = math.sqrt(x * x + z * z) - band[0]
    qy = y
    dx = abs(qx) - band[1] + band[3]
    dy = abs(qy) - band[2] + band[3]
    ox = max(dx, 0.0)
    oy = max(dy, 0.0)
    d_band = math.sqrt(ox * ox + oy * oy) + min(max(dx, dy), 0.0) - band[3]
    d = d_band
    mat = MAT_BAND

    # stone: convex polyhedron, skipped when far from its bounding sphere
    ex, ey, ez = x - sb[0], y - sb[1], z - sb[2]
    d_sph = math.sqrt(ex * ex + ey * ey + ez * ez) - sb[3]
    if d_sph > 0.3:
        d_stone = d_sph
    else:
        d_stone = -1e9
        for i in range(planes.shape[0]):
            v = planes[i, 0] * x + planes[i, 1] * y + planes[i, 2] * z - planes[i, 3]
            if v > d_stone:
                d_stone = v
    if d_stone < d:
        d = d_stone
        mat = MAT_STONE

    # prongs: capsules
    for i in range(caps.shape[0]):
        ax, ay, az = caps[i, 0], caps[i, 1], caps[i, 2]
        bx, by, bz = caps[i, 3] - ax, caps[i, 4] - ay, caps[i, 5] - az
        px, py, pz = x - ax, y - ay, z - az
        h = (px * bx + py * by + pz * bz) / (bx * bx + by * by + bz * bz)
        h = min(max(h, 0.0), 1.0)
        cx, cy, cz = px - bx * h, py - by * h, pz - bz * h
        dc = math.sqrt(cx * cx + cy * cy + cz * cz) - caps[i, 6]
        if dc < d:
            d = dc
            mat = MAT_METAL

    # gallery rail: torus about z
    tq = math.sqrt(x * x + y * y) - rail[1]
    tz = z - rail[0]
    dr = math.sqrt(tq * tq + tz * tz) - rail[2]
    if dr < d:
        d = dr
        mat = MAT_METAL
    return d, mat


def camera_basis(elevation, azimuth):
    """Orthographic camera basis: forward, right, up. Overhead uses right=+x, up=+y."""
    el, az = math.radians(elevation), math.radians(azimuth)
    f = -np.array([math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)])
    if elevation >= 90:
        r = np.array([1.0, 0.0, 0.0])
    else:
        r = np.array([-math.sin(az), math.cos(az), 0.0])
    u = np.cross(r, f)
    return f, r, u / np.linalg.norm(u)


@njit(parallel=True, cache=True, fastmath=True)
def _trace(n, scale, target, f, r, u, band, planes, sb, caps, rail, out_mat, out_pos, out_nrm):
    back = 40.0
    for j in prange(n):
        for i in range(n):
            sx = (i + 0.5 - n / 2) * scale
            sy = (n / 2 - j - 0.5) * scale
            ox = target[0] + sx * r[0] + sy * u[0] - back * f[0]
            oy = target[1] + sx * r[1] + sy * u[1] - back * f[1]
            oz = target[2] + sx * r[2] + sy * u[2] - back * f[2]
            t = 0.0
            hit = 0
            for _ in range(600):
                x, y, z = ox + t * f[0], oy + t * f[1], oz + t * f[2]
                d, m = _scene(x, y, z, band, planes, sb, caps, rail)
                if d < 1e-4:
                    hit = m
                    break
                t += d
                if t > 2 * back:
                    break
            out_mat[j, i] = hit
            if hit:
                out_pos[j, i, 0], out_pos[j, i, 1], out_pos[j, i, 2] = x, y, z
                e = 1e-3
                d1, _ = _scene(x + e, y - e, z - e, band, planes, sb, caps, rail)
                d2, _ = _scene(x - e, y - e, z + e, band, planes, sb, caps, rail)
                d3, _ = _scene(x - e, y + e, z - e, band, planes, sb, caps, rail)
                d4, _ = _scene(x + e, y + e, z + e, band, planes, sb, caps, rail)
                nx = d1 - d2 - d3 + d4
                ny = -d1 - d2 + d3 + d4
                nz = -d1 + d2 - d3 + d4
                ln = math.sqrt(nx * nx + ny * ny + nz * nz) + 1e-12
                out_nrm[j, i, 0], out_nrm[j, i, 1], out_nrm[j, i, 2] = nx / ln, ny / ln, nz / ln


@njit(cache=True, fastmath=True)
def scene_distance(x, y, z, band, planes, sb, caps, rail):
    return _scene(x, y, z, band, planes, sb, caps, rail)


def trace(design, elevation, azimuth, n, frame_mm, target):
    f, r, u = camera_basis(elevation, azimuth)
    mat = np.zeros((n, n), np.int8)
    pos = np.zeros((n, n, 3))
    nrm = np.zeros((n, n, 3))
    _trace(n, frame_mm / n, np.asarray(target, float), f, r, u, design["band"], design["planes"],
           design["stone_bound"], design["caps"], design["rail"], mat, pos, nrm)
    return mat, pos, nrm, f


def measure_clearance(design):
    """March a ray up the z axis from the band's top point; distance to the first stone hit."""
    x, y, z0 = design["band_top_point"]
    z = z0 + 1e-3
    for _ in range(2000):
        d, m = scene_distance(x, y, z, design["band"], design["planes"], design["stone_bound"],
                              design["caps"], design["rail"])
        if d < 1e-6:
            return z - z0, m
        z += d
    return float("nan"), 0


@njit(parallel=True, cache=True)
def _voxels(xs, ys, zs, band, planes, sb, caps, rail, out):
    for i in prange(xs.shape[0]):
        for j in range(ys.shape[0]):
            for k in range(zs.shape[0]):
                d, _ = _scene(xs[i], ys[j], zs[k], band, planes, sb, caps, rail)
                out[i, j, k] = d < 0.0


def solid_voxels(design, step=0.06):
    xs = np.arange(-11.0, 11.0, step)
    ys = np.arange(-4.0, 4.0, step)
    zs = np.arange(-11.0, 18.5, step)
    out = np.zeros((xs.size, ys.size, zs.size), np.bool_)
    _voxels(xs, ys, zs, design["band"], design["planes"], design["stone_bound"], design["caps"],
            design["rail"], out)
    return out
