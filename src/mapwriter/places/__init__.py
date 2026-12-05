"""Whole-place generators (v0.5): a short description becomes ordinary scene data.

Each generator turns a few lines in a scene file (``buildings:`` now; dungeons, caves
and villages later) into plain rooms, doors, windows, props and lights before the
scene is read. Everything after that (plan, sketch, painting, exports) sees ordinary
rooms, so the maps and the Foundry files always agree, and ``mapwriter expand``
can write the result out as a scene file to edit by hand.
"""
from __future__ import annotations

from .building import BuildingError, generate  # noqa: F401


def expand(data: dict) -> dict:
    """Scene data with every ``buildings:`` entry turned into rooms, props and lights.

    Returns the data unchanged when it has no generators in it."""
    if not isinstance(data, dict) or not data.get("buildings"):
        return data
    blds = data["buildings"]
    if not isinstance(blds, list):
        raise BuildingError("buildings: should be a list, e.g. buildings: [{ kind: house, box: [2, 2, 14, 10] }]")
    out = {k: v for k, v in data.items() if k != "buildings"}
    taken = {str(r.get("name", "")).lower() for r in (data.get("rooms") or []) if isinstance(r, dict)}
    seed = int(data.get("seed", 1) or 1)
    grid = data.get("grid") or {}
    try:
        size = (int(grid["width"]), int(grid["height"]))
    except (KeyError, TypeError, ValueError):
        size = None
    made = {key: list(out.get(key) or []) for key in ("rooms", "props", "scatter", "lights", "paths", "notes")}
    for i, b in enumerate(blds):
        res = generate(b, seed=seed * 1000 + i, map_size=size, prefix=len(blds) > 1, taken=taken)
        for key in made:
            made[key] += res.get(key, [])
        taken |= {r["name"].lower() for r in res["rooms"]}
    for key, v in made.items():
        if v:
            out[key] = v
    return out
