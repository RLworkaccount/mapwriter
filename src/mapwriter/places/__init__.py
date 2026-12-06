"""Whole-place generators (v0.5): a short description becomes ordinary scene data.

Each generator turns a few lines in a scene file (``buildings:`` now; dungeons, caves
and villages later) into plain rooms, doors, windows, props and lights before the
scene is read. Everything after that (plan, sketch, painting, exports) sees ordinary
rooms, so the maps and the Foundry files always agree, and ``mapwriter expand``
can write the result out as a scene file to edit by hand.
"""
from __future__ import annotations

from .building import BuildingError, floor_title, floors_of, generate, _floor_order  # noqa: F401
from . import dungeon

# Kept on every floor's map; everything else in the scene (ground, paths, trees, props
# outside the buildings) belongs to the ground floor.
ALL_FLOORS = ("name", "grid", "seed", "style", "lighting")


def floors(data: dict) -> list[str]:
    """Every floor any building in the scene has, bottom to top: ['ground'] for most scenes."""
    if not isinstance(data, dict) or not isinstance(data.get("buildings"), list):
        return ["ground"]
    names = {"ground"}
    for b in data["buildings"]:
        names |= set(floors_of(b))
    return sorted(names, key=_floor_order)


def expand(data: dict, floor: str = "ground") -> dict:
    """Scene data with every ``buildings:`` entry turned into rooms, props and lights.

    ``floor`` picks which floor to lay out: the ground floor keeps the rest of the scene;
    another floor is a map of the buildings' rooms on that floor alone, on the same grid,
    so the floors line up. Returns the data unchanged when it has no generators in it."""
    if not isinstance(data, dict) or not (data.get("buildings") or data.get("dungeons")):
        return data
    data = _dungeons(data) if data.get("dungeons") else data
    if not data.get("buildings"):
        return data
    blds = data["buildings"]
    if not isinstance(blds, list):
        raise BuildingError("buildings: should be a list, e.g. buildings: [{ kind: house, box: [2, 2, 14, 10] }]")
    if floor == "ground":
        out = {k: v for k, v in data.items() if k != "buildings"}
    else:
        out = {k: v for k, v in data.items() if k in ALL_FLOORS}
        out["name"] = f"{data.get('name', 'Untitled map')} ({floor_title(floor).lower()})"
        out["ground"] = None
    taken = {str(r.get("name", "")).lower() for r in (data.get("rooms") or []) if isinstance(r, dict)}
    seed = int(data.get("seed", 1) or 1)
    grid = data.get("grid") or {}
    try:
        size = (int(grid["width"]), int(grid["height"]))
    except (KeyError, TypeError, ValueError):
        size = None
    made = {key: list(out.get(key) or []) for key in ("rooms", "props", "scatter", "lights", "paths", "notes")}
    if floor != "ground" and floor not in floors(data):
        raise BuildingError(f"No building in this scene has a floor called '{floor}'. Floors: {', '.join(floors(data))}.")
    for i, b in enumerate(blds):
        res = generate(b, seed=seed * 1000 + i, map_size=size, prefix=len(blds) > 1, taken=taken, floor=floor)
        for key in made:
            made[key] += res.get(key, [])
        taken |= {r["name"].lower() for r in res.get("rooms", [])}
    for key, v in made.items():
        if v:
            out[key] = v
    return out


def _dungeons(data: dict) -> dict:
    """Scene data with every ``dungeons:`` entry turned into rooms, corridors, props and notes."""
    dgs = data["dungeons"]
    if not isinstance(dgs, list):
        raise BuildingError("dungeons: should be a list, e.g. dungeons: [{ theme: crypt, box: [1, 1, 31, 23] }]")
    out = {k: v for k, v in data.items() if k != "dungeons"}
    seed = int(data.get("seed", 1) or 1)
    grid = data.get("grid") or {}
    try:
        size = (int(grid["width"]), int(grid["height"]))
    except (KeyError, TypeError, ValueError):
        size = None
    taken = {str(r.get("name", "")).lower() for r in (data.get("rooms") or []) if isinstance(r, dict)}
    made = {key: list(out.get(key) or []) for key in ("rooms", "props", "lights", "notes")}
    for i, d in enumerate(dgs):
        try:
            res = dungeon.generate(d, seed=seed * 1000 + 500 + i, map_size=size, prefix=len(dgs) > 1, taken=taken)
        except dungeon.DungeonError as e:
            raise BuildingError(str(e)) from None
        for key in made:
            made[key] += res.get(key, [])
    for key, v in made.items():
        if v:
            out[key] = v
    return out
