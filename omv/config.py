import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_experiment():
    return json.loads((ROOT / "config" / "experiment.json").read_text())


def view_id(elevation, azimuth):
    if elevation >= 90:
        return "e90"
    return f"e{int(elevation):02d}a{int(round(azimuth * 10)):03d}"


def list_views(cfg):
    """All camera positions, overhead first, as dicts with id, elevation, azimuth."""
    o = cfg["views"]["overhead"]
    views = [{"id": o["id"], "elevation": o["elevation"], "azimuth": o["azimuth"]}]
    for el in cfg["views"]["elevations"]:
        for az in cfg["views"]["azimuths"]:
            views.append({"id": view_id(el, az), "elevation": el, "azimuth": az})
    return views


def write_json(path, obj, compact=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fmt = {"separators": (",", ":")} if compact else {"indent": 1}
    path.write_text(json.dumps(obj, sort_keys=True, **fmt) + "\n", encoding="utf-8", newline="\n")
