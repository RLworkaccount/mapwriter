"""The keys a scene file may use, so a misspelt one gets a warning instead of being ignored.

``check_keys`` looks over the raw YAML before it is parsed. A value of the wrong type is a
SceneError that names the place; a key nobody reads is a warning with the nearest real key.
Keep these lists in step with docs/scene-format.md (a test compares them).
"""
from __future__ import annotations

import difflib

_OPENING = {"wall", "at", "width", "kind", "want", "file", "open", "from", "to"}
KEYS = {
    "": {"name", "grid", "seed", "ground", "style", "areas", "paths", "water", "scatter", "buildings", "dungeons",
         "rooms", "walls", "doors", "windows", "arches", "props", "lights", "notes", "lighting"},
    "grid": {"width", "height", "px_per_square"},
    "style": {"walls", "doors", "windows", "pack", "match"},
    "areas": {"name", "box", "shape", "circle", "floor", "soft", "rough", "smooth"},
    "paths": {"name", "points", "floor", "width", "soft", "rough", "curve"},
    "water": {"name", "floor", "circle", "box", "shape", "points", "width", "curve", "bank", "rough", "smooth", "soft"},
    "scatter": {"want", "in", "count", "density", "cover", "cluster", "spread", "gap", "turn", "scale", "size", "vary",
                "avoid", "layer", "label"},
    "buildings": {"name", "kind", "box", "front", "door", "path", "rooms", "passage", "hallway", "walls", "floor",
                  "furnish", "back_door", "floors", "seed"},
    "dungeons": {"name", "theme", "kind", "box", "rooms", "entrance", "loops", "secret", "secret_doors", "locked", "traps",
                 "shapes", "floor", "corridor_floor", "walls", "door", "furnish", "seed"},
    "rooms": {"name", "box", "shape", "floor", "walls", "label", "doors", "windows", "arches", "see_through",
              "wall_thickness"},
    "walls": {"from", "to", "points", "style", "see_through", "thickness"},
    "doors": _OPENING, "windows": _OPENING, "arches": _OPENING,
    "props": {"want", "file", "at", "centre", "size", "rot", "in", "along", "count", "label", "light", "scale", "layer",
              "vary", "shadow", "flip", "top", "overlap", "snug"},
    "lights": {"at", "radius", "colour", "color", "intensity", "when", "room"},
    "notes": {"at", "text"},
}
LISTS = [k for k in KEYS if k not in ("", "grid", "style")]
# Words people reach for that are too far from the real key to be found by spelling.
MEANT = {"rotation": "rot", "rotate": "rot", "angle": "rot", "position": "at", "pos": "at", "location": "at",
         "center": "centre", "room": "in", "within": "in", "type": "kind", "brightness": "intensity", "range": "radius",
         "asset": "want", "item": "want", "furniture": "props", "objects": "props", "dimensions": "size",
         "material": "floor", "texture": "floor", "title": "name", "roads": "paths", "trees": "scatter"}
NUMBERS = {"seed", "soft", "rough", "width", "height", "px_per_square", "density", "cover", "cluster", "spread", "gap",
           "wall_thickness", "thickness", "rot", "radius", "intensity", "count", "layer"}
WORDS = {"want", "file", "floor", "ground", "theme", "front", "entrance", "along", "when", "turn"}
OPENING_KINDS = {"door", "double", "secret", "window", "arch"}


def nearest(key: str, known) -> str | None:
    k = str(key).lower()
    if MEANT.get(k) in known:
        return MEANT[k]
    got = difflib.get_close_matches(k, sorted(known), n=1, cutoff=0.7)
    return got[0] if got else None


def _is_number(v) -> bool:
    if isinstance(v, bool) or v is None:
        return False
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False


def check_keys(data: dict) -> list[str]:
    """Warnings for keys that nothing reads. Raises ValueError for a value of the wrong type."""
    warnings: list[str] = []

    def look(d, section, where):
        known = KEYS[section]
        at = f"{where}: " if where else ""
        for k, v in d.items():
            if k not in known:
                hint = nearest(k, known)
                warnings.append(f"{at}'{k}' is not a key MapWriter knows, so it was ignored."
                                + (f" Did you mean '{hint}'?" if hint else f" It knows: {', '.join(sorted(known))}."))
            elif k in NUMBERS and not _is_number(v) and v is not None:
                raise ValueError(f"{at}{k} should be a number, got {v!r}")
            elif k in WORDS and v is not None and not isinstance(v, str):
                raise ValueError(f"{at}{k} should be words, got {v!r}")
        if "kind" in d and section in ("doors", "windows", "arches") and d["kind"] not in OPENING_KINDS:
            raise ValueError(f"{at}kind should be one of {', '.join(sorted(OPENING_KINDS))}, got {d['kind']!r}. "
                             "For the art, use want: (want: iron door)")

    def items(rows, section, where):
        if rows is None:
            return
        if not isinstance(rows, list):
            raise ValueError(f"{where} should be a list, with a dash (-) before each entry")
        for i, r in enumerate(rows):
            name = r.get("name") or r.get("want") if isinstance(r, dict) else None
            w = f"{where}[{i}]" + (f" ({name})" if name else "")
            if not isinstance(r, dict):
                if section == "walls":
                    continue                     # [x0, y0, x1, y1] is fine for a free wall
                raise ValueError(f"{w} should be a mapping such as {{ key: value }}, got {r!r}")
            look(r, section, w)
            if section == "rooms":
                for key in ("doors", "windows", "arches"):
                    items(r.get(key), key, f"{w} {key}")

    look(data, "", "")
    for section in ("grid", "style"):
        v = data.get(section)
        if v is not None and not isinstance(v, dict):
            raise ValueError(f"{section} should be a mapping such as {{ key: value }}, got {v!r}")
        look(v or {}, section, section)
    for section in LISTS:
        items(data.get(section), section, section)
    return warnings
