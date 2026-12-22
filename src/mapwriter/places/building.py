"""Buildings: a footprint and a kind become rooms, a hallway, doors, windows and furniture.

A scene can say::

    buildings:
      - { name: Ashford Manor, kind: manor, box: [3, 3, 27, 19], front: south }

and this file lays out the rooms (public rooms by the front door, bedrooms at the back,
a hallway when there are many rooms), joins them with doors so nobody walks through a
bedroom to reach the kitchen, puts windows on the outer walls and furnishes each room
for what it is. The result is ordinary scene data: rooms with doors and windows, props,
scatter rules and lights.

Layouts are tried many times with different cuts and the most sensible one is kept:
rooms near their usual size, not too long and thin, private rooms as dead ends,
kitchens beside the rooms they serve, bedrooms with a window.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

SIDES = ("north", "east", "south", "west")
OPP = {"north": "south", "south": "north", "east": "west", "west": "east"}
STEP = {"north": (0, -1), "south": (0, 1), "east": (1, 0), "west": (-1, 0)}
ROT = {"north": 0, "east": 90, "south": 180, "west": 270}     # back against this wall


class BuildingError(ValueError):
    pass


@dataclass(frozen=True)
class RoomType:
    key: str
    area: float               # usual floor area, squares
    least: int                # shortest side it can have, squares
    rank: int                 # 0 by the front door ... 4 most private
    floor: str
    windows: int = 4          # one window for this many squares of outer wall; 0 for none
    hub: bool = False         # other rooms open off it
    leaf: bool = False        # a dead end: nobody should walk through it
    most: float | None = None # largest it should grow, squares
    door: str | None = None   # door words, such as "iron door"


T = RoomType
TYPES = {t.key: t for t in [
    T("passage", 0, 1, 0, "grey flagstones", 0, hub=True),
    T("hall", 16, 3, 0, "grey flagstones", 4, hub=True, most=30),
    T("main room", 30, 4, 0, "light wood planks", 4, hub=True),
    T("common room", 70, 6, 0, "walnut wood planks", 4, hub=True),
    T("shop", 30, 4, 0, "walnut wood planks", 3, hub=True),
    T("nave", 60, 5, 0, "grey flagstones", 3, hub=True),
    T("guard room", 20, 4, 0, "grey flagstones", 4, hub=True),
    T("forge", 26, 4, 0, "grey flagstones", 4, hub=True),
    T("dining room", 24, 4, 1, "walnut wood planks", 4),
    T("parlour", 18, 3, 1, "red wood planks", 4, most=28),
    T("workshop", 20, 4, 1, "ashen wood planks", 4),
    T("chapel", 16, 3, 2, "stone tiles", 4, most=30),
    T("kitchen", 20, 4, 2, "stone tiles", 5, most=36),
    T("study", 12, 3, 2, "walnut wood planks", 4, leaf=True, most=20),
    T("library", 20, 4, 2, "walnut wood planks", 5, leaf=True, most=36),
    T("armoury", 10, 3, 3, "grey flagstones", 0, leaf=True, most=16),
    T("pantry", 6, 2, 3, "grey flagstones", 0, leaf=True, most=9),
    T("store room", 12, 3, 3, "grey flagstones", 0, leaf=True, most=24),
    T("vestry", 8, 2, 3, "stone tiles", 4, leaf=True, most=14),
    T("barracks", 30, 4, 3, "ashen wood planks", 5, leaf=True),
    T("servants' room", 10, 3, 3, "light wood planks", 4, leaf=True, most=15),
    T("bedroom", 14, 3, 4, "light wood planks", 4, leaf=True, most=24),
    T("master bedroom", 22, 4, 4, "walnut wood planks", 4, leaf=True, most=32),
    T("cell", 4, 2, 4, "grey flagstones", 0, leaf=True, most=6, door="iron door"),
    T("privy", 3, 1, 4, "grey flagstones", 0, leaf=True, most=4),
    T("bath", 8, 2, 4, "stone tiles", 0, leaf=True, most=12),
    T("landing", 12, 3, 0, "walnut wood planks", 4, hub=True),
    T("cellar", 20, 3, 0, "grey flagstones", 0, hub=True),
    T("wine cellar", 14, 3, 3, "grey flagstones", 0, leaf=True),
]}
ROOM_ALIASES = {
    "entrance hall": "hall", "entry": "hall", "foyer": "hall", "living room": "main room", "main": "main room",
    "corridor": "passage", "hallway": "passage", "taproom": "common room", "tap room": "common room",
    "bar": "common room", "larder": "pantry", "storeroom": "store room", "store": "store room",
    "storage": "store room", "office": "study", "smithy": "forge", "armory": "armoury", "parlor": "parlour",
    "sitting room": "parlour", "lounge": "parlour", "drawing room": "parlour", "guest room": "bedroom",
    "bedchamber": "bedroom", "dormitory": "barracks", "bunk room": "barracks", "jail": "cell",
    "prison cell": "cell", "latrine": "privy", "toilet": "privy", "bathroom": "bath", "sanctuary": "nave",
    "shrine": "chapel", "shop floor": "shop", "dining hall": "dining room", "great hall": "dining room",
    "servants quarters": "servants' room", "servants room": "servants' room", "servant's room": "servants' room",
    "lord's bedroom": "master bedroom", "main bedroom": "master bedroom",
}

# Words that name a room better than its type does (a guest room is a bedroom, but say so).
NAMED_ALIASES = {"guest room", "taproom", "larder", "office", "great hall", "dining hall", "dormitory", "jail",
                 "shrine", "bedchamber", "sitting room", "drawing room", "entrance hall", "bathroom"}

# What each kind of building holds: rooms it always has, rooms added while there is space
# (in this order), a room repeated to fill a big footprint, and whether it gets a hallway.
KINDS = {
    "house": dict(core=["main room", "bedroom"], optional=["kitchen", "pantry", "bedroom"], extra="bedroom",
                  passage="auto", back_door=True),
    "farmhouse": dict(core=["main room", "kitchen", "bedroom"],
                      optional=["pantry", "store room", "bedroom", "bedroom"], extra="store room",
                      passage="auto", back_door=True),
    "manor": dict(core=["dining room", "kitchen", "master bedroom"],
                  optional=["parlour", "pantry", "study", "bedroom", "library", "bedroom", "servants' room",
                            "store room"], extra="bedroom", passage=True, back_door=True),
    "tavern": dict(core=["common room", "kitchen"], optional=["store room", "pantry", "bedroom"],
                   extra="bedroom", passage=False, back_door=True),
    "shop": dict(core=["shop", "store room"], optional=["workshop", "bedroom", "kitchen"], extra=None,
                 passage=False, back_door=True),
    "smithy": dict(core=["forge", "store room"], optional=["workshop", "bedroom", "kitchen"], extra=None,
                   passage=False, back_door=True),
    "temple": dict(core=["nave"], optional=["vestry", "chapel", "store room", "bedroom"], extra=None,
                   passage=False, back_door=True),
    "guardhouse": dict(core=["guard room", "cell", "cell"], optional=["armoury", "barracks", "store room", "cell"],
                       extra="cell", most_extra=3, passage="auto", back_door=False),
}
KIND_ALIASES = {
    "cottage": "house", "home": "house", "hut": "house", "farm": "farmhouse", "mansion": "manor",
    "manor house": "manor", "townhouse": "manor", "inn": "tavern", "pub": "tavern", "alehouse": "tavern",
    "store": "shop", "blacksmith": "smithy", "forge": "smithy", "church": "temple", "chapel": "temple",
    "shrine": "temple", "barracks": "guardhouse", "guard house": "guardhouse", "watch house": "guardhouse",
    "jail": "guardhouse", "gaol": "guardhouse",
}
# Rooms that work best side by side.
GOOD_PAIRS = {frozenset(p) for p in [("kitchen", "dining room"), ("kitchen", "common room"), ("kitchen", "main room"),
                                     ("kitchen", "pantry"), ("shop", "workshop"), ("forge", "workshop"),
                                     ("nave", "vestry"), ("guard room", "armoury"), ("guard room", "cell"),
                                     ("master bedroom", "privy"), ("master bedroom", "bath"), ("store room", "kitchen")]}
# Rooms that belong next to another room.
NEAR = {"pantry": "kitchen", "vestry": "nave", "armoury": "guard room", "privy": "master bedroom"}
# Big rooms that get lights hung from the ceiling, as well as their lamps and hearths.
HUNG_LIGHTS = {"common room", "nave", "dining room", "hall", "main room", "guard room", "forge", "shop",
               "barracks", "library", "workshop"}
# Rooms that may share a door even when the door plan already reaches both.
SHORTCUTS = {frozenset(p) for p in [("kitchen", "dining room"), ("kitchen", "common room"), ("kitchen", "main room"),
                                    ("shop", "workshop"), ("forge", "workshop"), ("parlour", "dining room")]}


def kinds() -> list[str]:
    return list(KINDS)


def kind_of(word) -> str:
    k = str(word or "house").strip().lower()
    k = KIND_ALIASES.get(k, k)
    if k not in KINDS:
        raise BuildingError(f"No kind of building called '{word}'. Kinds: {', '.join(KINDS)}.")
    return k


def room_type(word: str) -> RoomType:
    w = " ".join(str(word).strip().lower().replace("_", " ").split())
    for cand in (w, w[:-1] if w.endswith("s") else w, w[:-2] if w.endswith("es") else w):
        cand = ROOM_ALIASES.get(cand, cand)
        if cand in TYPES:
            return TYPES[cand]
    return RoomType(w, 14, 3, 2, "light wood planks", 4)      # a room we have no rules for


@dataclass
class Want:
    """One room the building should have."""
    t: RoomType
    name: str | None = None
    floor: str | None = None
    area: float = 0.0
    idx: int = -1             # its place in the building's room list, for names
    word: str | None = None   # the word asked for (guest room), when it names the room better than the type


@dataclass
class Made:
    t: RoomType
    name: str
    floor: str | None
    squares: set
    target: float = 0.0
    box: tuple | None = None          # (x0, y0, x1, y1) for a rectangular room
    doors: list = field(default_factory=list)     # (edge, width, kind, want)
    word: str | None = None
    windows: list = field(default_factory=list)   # edges


# ---------------------------------------------------------------- reading the spec
def _wants(spec_rooms, what) -> list[Want]:
    if not isinstance(spec_rooms, list):
        raise BuildingError(f"{what}: rooms should be a list, such as [kitchen, bedroom x2, study]")
    out = []
    for i, r in enumerate(spec_rooms):
        count = 1
        if isinstance(r, dict):
            word = r.get("type") or r.get("name")
            if not word:
                raise BuildingError(f"{what} rooms[{i}]: give a type (bedroom, kitchen ...) or a name")
            t = room_type(word)
            count = int(r.get("count", 1))
            area = r.get("size", r.get("area"))
            for k in range(count):
                name = r.get("name")
                if name and count > 1:
                    name = f"{name} {k + 1}"
                out.append(Want(t, name, r.get("floor"), float(area) if area else t.area))
            continue
        s = str(r).strip()
        parts = s.replace("×", "x").rsplit(" x", 1)
        if len(parts) == 2 and parts[1].strip().isdigit():
            s, count = parts[0], int(parts[1])
        else:
            head = s.split(" ", 1)
            if len(head) == 2 and head[0].isdigit():
                count, s = int(head[0]), head[1]
        t = room_type(s)
        word = " ".join(s.strip().lower().split())
        word = word if word != t.key and word in ROOM_ALIASES and ROOM_ALIASES[word] == t.key and word in NAMED_ALIASES else None
        out += [Want(t, None, None, t.area, word=word) for _ in range(max(1, count))]
    if not out:
        raise BuildingError(f"{what}: rooms is empty")
    return out


def _programme(kind: str, area: float) -> list[Want]:
    k = KINDS[kind]
    out = [Want(TYPES[t], area=TYPES[t].area) for t in k["core"]]
    used = sum(w.area for w in out)
    for t in k["optional"]:
        if used + TYPES[t].area <= area * 1.05:
            out.append(Want(TYPES[t], area=TYPES[t].area)); used += TYPES[t].area
    if k.get("extra"):
        extra = TYPES[k["extra"]]
        n = 0
        while used + extra.area <= area * 0.75 and n < k.get("most_extra", 2):
            out.append(Want(extra, area=extra.area)); used += extra.area; n += 1
    return out


def _inn_rooms(wants: list[Want], frame: Frame, wing) -> list[Want]:
    """An inn's rooms once it has a guest corridor: enough bedrooms to fill the corridor, and
    in a big inn a dining room and snugs, so the common room doesn't swell into a barn."""
    side, depth, pw = wing
    along, across = (frame.W, frame.D) if side == "back" else (frame.D, frame.W)
    n = max(2, min(8, round(along / (4 if depth <= 4 else 4.5))))
    bed = TYPES["bedroom"]
    out = [w for w in wants if w.t.rank < 4]
    out += [Want(bed, area=bed.area, word="guest room") for _ in range(n)]
    front = along * (across - depth - pw)
    for word, need in (("dining room", 190), ("parlour", 240), ("study", 300), ("store room", 360)):
        if front >= need:
            t = TYPES[word]
            out.append(Want(t, area=t.area * (1.6 if word == "dining room" else 1)))
    return out


def _title(key: str) -> str:
    return key[:1].upper() + key[1:]


def _name_rooms(wants: list[Want]) -> list[str]:
    counts: dict[str, int] = {}
    for w in wants:
        if not w.name:
            counts[w.word or w.t.key] = counts.get(w.word or w.t.key, 0) + 1
    seen: dict[str, int] = {}
    names = []
    for w in wants:
        if w.name:
            names.append(str(w.name)); continue
        key = w.word or w.t.key
        seen[key] = seen.get(key, 0) + 1
        names.append(_title(key) + (f" {seen[key]}" if counts[key] > 1 else ""))
    return names


# ---------------------------------------------------------------- the frame
class Frame:
    """Layouts are worked out with the front door on the south side of a W x D box at
    (0, 0); this maps them onto the real box and front side."""

    def __init__(self, box, front):
        self.X0, self.Y0, self.X1, self.Y1 = box
        self.front = front
        if front in ("north", "south"):
            self.W, self.D = self.X1 - self.X0, self.Y1 - self.Y0
        else:
            self.W, self.D = self.Y1 - self.Y0, self.X1 - self.X0

    def pt(self, x, y):
        f = self.front
        if f == "south":
            return self.X0 + x, self.Y0 + y
        if f == "north":
            return self.X0 + x, self.Y1 - y
        if f == "east":
            return self.X0 + y, self.Y0 + x
        return self.X1 - y, self.Y0 + x

    def box(self, b):
        (ax, ay), (bx, by) = self.pt(b[0], b[1]), self.pt(b[2], b[3])
        return (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))

    def squares(self, b):
        x0, y0, x1, y1 = self.box(b)
        return {(x, y) for x in range(x0, x1) for y in range(y0, y1)}


# ---------------------------------------------------------------- cutting boxes into rooms
def _split(box, rooms: list[Want], toward: str, rnd, strip: bool, out: list, dropped: list):
    """Cut ``box`` (front door to the south) into one box per room, keeping the list's
    order from ``toward`` (the side people come in from) outwards."""
    if not rooms:
        return
    if len(rooms) == 1:
        out.append((rooms[0], box)); return
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    total = sum(r.area for r in rooms) or 1
    acc, best = 0.0, None
    for k in range(1, len(rooms)):
        acc += rooms[k - 1].area
        d = abs(acc / total - 0.5)
        if best is None or d < best[0] - 1e-9:
            best = (d, k, acc / total)
    _, k, a = best
    g1, g2 = rooms[:k], rooms[k:]

    def least(g, along=False):
        if len(g) == 1:
            return g[0].t.least
        if along and all(r.t.leaf for r in g):
            return sum(r.t.least for r in g)   # dead-end rooms need room to sit side by side
        return 2

    ns = toward in ("north", "south")
    side = w if ns else h
    if all(r.t.leaf for r in rooms) and side >= sum(r.t.least for r in rooms):
        strip = True                # dead-end rooms side by side, each with its own way in
    if strip:
        orders = ["x", "y"] if ns else ["y", "x"]
    else:
        first = "x" if (w > h or (w == h and rnd.random() < 0.5)) else "y"
        orders = [first, "y" if first == "x" else "x"]
    for o in orders:
        L = w if o == "x" else h
        along = strip and (o == "x") == ns
        m1, m2 = least(g1, along), least(g2, along)
        if L < m1 + m2:
            continue
        cut = max(m1, min(L - m2, round(L * a + rnd.uniform(-0.4, 0.4))))
        parallel = (o == "y") == ns             # the cut runs parallel to the side people come in from
        if parallel:
            first_low = toward in ("north", "west")
        elif o == "y":
            first_low = False                   # front (south) end first
        else:
            first_low = rnd.random() < 0.5
        if o == "x":
            lo, hi = (x0, y0, x0 + cut, y1), (x0 + cut, y0, x1, y1)
            if not first_low:
                lo, hi = (x0, y0, x1 - cut, y1), (x1 - cut, y0, x1, y1)
        else:
            lo, hi = (x0, y0, x1, y0 + cut), (x0, y0 + cut, x1, y1)
            if not first_low:
                lo, hi = (x0, y0, x1, y1 - cut), (x0, y1 - cut, x1, y1)
        b1, b2 = (lo, hi) if first_low else (hi, lo)
        sub_strip = strip
        _split(b1, g1, toward, rnd, sub_strip, out, dropped)
        _split(b2, g2, toward, rnd, sub_strip, out, dropped)
        return
    out.append((rooms[0], box))
    dropped += rooms[1:]


def _depth(box, toward):
    x0, y0, x1, y1 = box
    return (y1 - y0) if toward in ("north", "south") else (x1 - x0)


def _share(rooms: list[Want], zones: list, rnd) -> list[list[Want]]:
    """Hand rooms (in order) to zones so each zone fills to about its share of the area."""
    caps = [(z[2] - z[0]) * (z[3] - z[1]) for z, _ in zones]
    total_cap = sum(caps) or 1
    total = sum(r.area for r in rooms) or 1
    got = [[] for _ in zones]
    used = [0.0] * len(zones)
    for r in rooms:
        # the zone that is least full for its size, by front zones first on ties
        i = min(range(len(zones)), key=lambda j: (used[j] / (caps[j] * total / total_cap), j + rnd.random() * 0.5))
        got[i].append(r); used[i] += r.area
    for i, g in enumerate(got):           # no empty zones: borrow a room from the fullest
        if not g:
            j = max(range(len(got)), key=lambda q: len(got[q]))
            if len(got[j]) > 1:
                got[i].append(got[j].pop())
    return got


def _wing(W: int, D: int) -> list[tuple[str, int, int]]:
    """Ways to give an inn a row of guest rooms along its own corridor: (side, depth of the
    rooms, width of the corridor). The common room side keeps at least 8 squares."""
    out = []
    for side, along, across in (("back", W, D), ("side", D, W)):
        if along < 9:
            continue
        pw = 2 if across >= 20 else 1
        depth = min(6, max(3, round(across * 0.24)))
        while depth > 3 and across - depth - pw < 8:
            depth -= 1
        if across - depth - pw >= 8:
            out.append((side, depth, pw))
    return out


def _layout(frame: Frame, wants: list[Want], passage: bool, rnd, wing=None):
    """One try: canonical boxes for each room and the hallway squares."""
    W, D = frame.W, frame.D
    zones = []
    hall = set()
    pw = 0
    if wing:
        side, depth, pw = wing
        if side == "back":
            hall = {(x, y) for x in range(W) for y in range(depth, depth + pw)}
            zones = [((0, depth + pw, W, D), "south"), ((0, 0, W, depth), "south")]
        elif rnd.random() < 0.5:
            hall = {(x, y) for x in range(depth, depth + pw) for y in range(D)}
            zones = [((depth + pw, 0, W, D), "south"), ((0, 0, depth, D), "east")]
        else:
            hall = {(x, y) for x in range(W - depth - pw, W - depth) for y in range(D)}
            zones = [((0, 0, W - depth - pw, D), "south"), ((W - depth, 0, W, D), "west")]
    elif passage and W >= 8 and D >= 5:
        sw = 1 if W < 12 else 2
        if W >= 22 and rnd.random() < 0.5:
            sw = 3
        sx = round((W - sw) / 2 + rnd.choice([-1, 0, 0, 1]))
        sx = max(3, min(W - sw - 3, sx))
        tee = D >= 11 and W >= 14 and (W >= 20 or rnd.random() < 0.6)
        if tee:
            pw = 1 if W < 12 else 2
            bd = max(3, min(D - pw - 4, round(D * rnd.uniform(0.33, 0.45))))
            hall |= {(x, y) for x in range(W) for y in range(bd, bd + pw)}
            hall |= {(x, y) for x in range(sx, sx + sw) for y in range(bd + pw, D)}
            zones = [((0, bd + pw, sx, D), "east"), ((sx + sw, bd + pw, W, D), "west"), ((0, 0, W, bd), "south")]
        else:
            hall |= {(x, y) for x in range(sx, sx + sw) for y in range(D)}
            zones = [((0, 0, sx, D), "east"), ((sx + sw, 0, W, D), "west")]
    else:
        zones = [((0, 0, W, D), "south")]
    order = sorted(wants, key=lambda w: (w.t.rank, rnd.random() * 0.6))
    if wing:
        groups = [[w for w in order if w.t.rank < 4], [w for w in order if w.t.rank >= 4]]
    elif len(zones) == 3:
        # front zones take the public rooms, the zone behind the cross passage the private ones
        front_cap = sum((z[2] - z[0]) * (z[3] - z[1]) for z, _ in zones[:2])
        all_cap = front_cap + (zones[2][0][2] - zones[2][0][0]) * (zones[2][0][3] - zones[2][0][1])
        total = sum(w.area for w in order)
        acc, cut = 0.0, 0
        for i, w in enumerate(order):
            if acc + w.area / 2 > total * front_cap / all_cap:
                break
            acc += w.area; cut = i + 1
        cut = max(1, min(len(order) - 1, cut))
        groups = _share(order[:cut], zones[:2], rnd) + [order[cut:]]
    else:
        groups = _share(order, zones, rnd)
    placed, dropped = [], []
    for (zbox, toward), group in zip(zones, groups):
        # scale the rooms in the zone to fill it, keeping small rooms small
        cap = (zbox[2] - zbox[0]) * (zbox[3] - zbox[1])
        sized = _fill(group, cap)
        _split(zbox, sized, toward, rnd, _depth(zbox, toward) <= 8, placed, dropped)
    return placed, hall, dropped


def _fill(group: list[Want], cap: float) -> list[Want]:
    areas = [max(1.0, w.area) for w in group]
    fixed = [False] * len(group)
    for _ in range(4):
        free = sum(a for a, f in zip(areas, fixed) if not f)
        left = cap - sum(a for a, f in zip(areas, fixed) if f)
        if free <= 0:
            break
        k = left / free
        changed = False
        for i, w in enumerate(group):
            if fixed[i]:
                continue
            areas[i] *= k
            if w.t.most and areas[i] > w.t.most and any(not f for j, f in enumerate(fixed) if j != i):
                areas[i] = w.t.most; fixed[i] = True; changed = True
        if not changed:
            break
    return [Want(w.t, w.name, w.floor, a, w.idx, w.word) for w, a in zip(group, areas)]


# ---------------------------------------------------------------- edges, doors, windows
def _owner(rooms: list[Made]) -> dict:
    own = {}
    for i, r in enumerate(rooms):
        for s in r.squares:
            own[s] = i
    return own


def _runs(edges):
    """Group unit edges ('v', x, y) / ('h', x, y) into straight runs: [(dir, line, lo, hi)]."""
    by = {}
    for d, x, y in edges:
        line, t = (x, y) if d == "v" else (y, x)
        by.setdefault((d, line), []).append(t)
    out = []
    for (d, line), ts in by.items():
        ts.sort()
        lo = prev = ts[0]
        for t in ts[1:] + [None]:
            if t is not None and t == prev + 1:
                prev = t; continue
            out.append((d, line, lo, prev + 1))
            if t is not None:
                lo = prev = t
    return out


def _shared_edges(rooms: list[Made], own: dict) -> dict:
    pairs: dict = {}
    for (x, y), a in own.items():
        b = own.get((x + 1, y))
        if b is not None and b != a:
            pairs.setdefault(frozenset((a, b)), []).append(("v", x + 1, y))
        b = own.get((x, y + 1))
        if b is not None and b != a:
            pairs.setdefault(frozenset((a, b)), []).append(("h", x, y + 1))
    return {k: _runs(v) for k, v in pairs.items()}


def _outer_edges(room: Made, own: dict) -> dict:
    """Outer unit edges of a room, by side: {side: [edge]}."""
    out = {s: [] for s in SIDES}
    for (x, y) in room.squares:
        for side, (dx, dy) in STEP.items():
            if (x + dx, y + dy) not in own:
                if side == "north":
                    out[side].append(("h", x, y))
                elif side == "south":
                    out[side].append(("h", x, y + 1))
                elif side == "west":
                    out[side].append(("v", x, y))
                else:
                    out[side].append(("v", x + 1, y))
    return out


def _pick_on_run(run, width, rnd, taken=(), keep_ends=True):
    d, line, lo, hi = run
    n = hi - lo
    if n < width:
        return None
    first, last = lo, hi - width
    if keep_ends and n >= width + 2:
        first, last = lo + 1, hi - width - 1
    cands = [t for t in range(first, last + 1)
             if all(abs(t - u) > width for (dd, ll, u) in taken if dd == d and ll == line)]
    if not cands:
        return None
    mid = (lo + hi - width) / 2
    cands.sort(key=lambda t: abs(t - mid) + rnd.uniform(0, 1.2))
    return cands[0]


def _door_plan(rooms: list[Made], own: dict, start: int, rnd):
    """Doors along a tree from the entrance: hubs first, dead-end rooms last."""
    shared = _shared_edges(rooms, own)
    tree = {start}
    links = []
    degree = [0] * len(rooms)
    while len(tree) < len(rooms):
        best = None
        for pair, runs in shared.items():
            a, b = tuple(pair)
            if (a in tree) == (b in tree):
                continue
            u, v = (a, b) if a in tree else (b, a)
            if max(hi - lo for _, _, lo, hi in runs) < 1:
                continue
            tu, tv = rooms[u].t, rooms[v].t
            cost = 1.0 + (0 if tu.hub else 1.0) + (8 if tu.leaf else 0) + 0.4 * max(0, tu.rank - tv.rank)
            cost += rnd.uniform(0, 0.5)
            if best is None or cost < best[0]:
                best = (cost, u, v, runs)
        if best is None:
            break
        _, u, v, runs = best
        tree.add(v); links.append((u, v, runs)); degree[u] += 1; degree[v] += 1
    linked = {frozenset((u, v)) for u, v, _ in links}
    for pair, runs in shared.items():
        a, b = tuple(pair)
        if pair in linked or a not in tree or b not in tree:
            continue
        if frozenset((rooms[a].t.key, rooms[b].t.key)) in SHORTCUTS and max(hi - lo for _, _, lo, hi in runs) >= 3:
            links.append((a, b, runs)); degree[a] += 1; degree[b] += 1
    return links, degree, len(tree) == len(rooms)


# ---------------------------------------------------------------- polygon outline
def outline(squares: set) -> list[tuple[int, int]]:
    """The outline of a joined set of squares, clockwise, corners only."""
    nxt = {}
    for (x, y) in squares:
        if (x, y - 1) not in squares:
            nxt[(x, y)] = (x + 1, y)
        if (x + 1, y) not in squares:
            nxt[(x + 1, y)] = (x + 1, y + 1)
        if (x, y + 1) not in squares:
            nxt[(x + 1, y + 1)] = (x, y + 1)
        if (x - 1, y) not in squares:
            nxt[(x, y + 1)] = (x, y)
    start = min(nxt)
    pts, p = [start], nxt[start]
    while p != start and len(pts) <= len(nxt):
        pts.append(p); p = nxt[p]
    out = []
    n = len(pts)
    for i in range(n):
        a, b, c = pts[i - 1], pts[i], pts[(i + 1) % n]
        if (b[0] - a[0], b[1] - a[1]) != (c[0] - b[0], c[1] - b[1]):
            out.append(b)
    return out


# ---------------------------------------------------------------- one whole try
@dataclass
class Try:
    rooms: list
    own: dict
    links: list
    entrance: int
    score: float
    dropped: list
    walk: int = 0          # dead-end rooms you have to walk through


def _attempt(frame: Frame, wants: list[Want], names: dict, passage: bool, rnd, wing=None) -> Try:
    placed, hall, dropped = _layout(frame, wants, passage, rnd, wing)
    rooms: list[Made] = []
    if hall:
        sq = set()
        for (x, y) in hall:
            sq |= frame.squares((x, y, x + 1, y + 1))
        rooms.append(Made(TYPES["passage"], names["passage"], None, sq))
    for w, b in placed:
        rooms.append(Made(w.t, names[w.idx], w.floor, frame.squares(b), w.area, frame.box(b), word=w.word))
    own = _owner(rooms)
    # The entrance: the hallway, or the first public room on the front wall.
    entrance = 0
    if not hall or wing:
        front_rooms = [i for i, r in enumerate(rooms) if r.box is not None and _outer_edges(r, own)[frame.front]]
        entrance = min(front_rooms, key=lambda i: (rooms[i].t.rank, -len(rooms[i].squares))) if front_rooms else 0
    links, degree, whole = _door_plan(rooms, own, entrance, rnd)
    score = 0.0 if whole else 100.0
    score += 50 * len(dropped)
    if wing and not any(rooms[v].box is None and rooms[u].t.hub for u, v, _ in links):
        score += 30                        # guests should reach their corridor from the common room
    walk = 0
    for i, r in enumerate(rooms):
        if r.box is None:
            continue
        w, h = r.box[2] - r.box[0], r.box[3] - r.box[1]
        short, long_ = min(w, h), max(w, h)
        if short < r.t.least:
            score += 6 * (r.t.least - short)
        if long_ / short > 2.0:
            score += (long_ / short - 2.0) * 2.5
        score += abs(w * h - r.target) / max(r.target, 1) * 0.8
        if r.t.most and w * h > r.t.most * 1.3:
            score += (w * h / r.t.most - 1.3) * 4
        if r.t.leaf and degree[i] > 1:
            score += 25                    # walking through a cell or a bedroom to reach another room
            walk += 1
        if r.t.windows and not any(len(v) >= 3 for v in _outer_edges(r, own).values()):
            score += 1.5 if r.t.rank >= 4 else 0.5
    if not _outer_edges(rooms[entrance], own)[frame.front]:
        score += 100
    pairs = _shared_edges(rooms, own)
    for p in pairs:
        a, b = tuple(p)
        if frozenset((rooms[a].t.key, rooms[b].t.key)) in GOOD_PAIRS:
            score -= 1.5
    keys = {r.t.key for r in rooms}
    for i, r in enumerate(rooms):
        partner = NEAR.get(r.t.key)
        if partner in keys and not any(i in p and rooms[next(iter(p - {i}))].t.key == partner for p in pairs):
            score += 4                     # a pantry well away from the kitchen
    return Try(rooms, own, links, entrance, score, dropped, walk)


# ---------------------------------------------------------------- furniture
class Furnisher:
    """Puts furniture in one room: against walls, in the middle, beside other pieces,
    always keeping doorways clear and every door reachable from the others."""

    def __init__(self, room: Made, inside: set, door_sq: set, window_edges: set, rnd):
        self.room, self.sq, self.inside = room, room.squares, inside
        self.door_sq = door_sq & room.squares
        self.windows = window_edges
        self.rnd = rnd
        self.occ: set = set()
        self.items: list = [None]  # (box, side faced away from) per placed piece; numbers start at 1
        self.props: list = []

    def _free(self, sq):
        return all(s in self.sq for s in sq) and not (sq & self.occ) and not (sq & self.door_sq)

    def _keeps_way(self, sq):
        free = self.sq - self.occ - sq
        doors = [s for s in self.door_sq]
        if not doors:
            return True
        seen, todo = {doors[0]}, [doors[0]]
        while todo:
            x, y = todo.pop()
            for dx, dy in STEP.values():
                n = (x + dx, y + dy)
                if n in free and n not in seen:
                    seen.add(n); todo.append(n)
        if not all(d in seen for d in doors):
            return False
        return len(seen) >= len(free) * 0.6

    def _add(self, want, box, rot=None, size=True, label=None, block=True, wall=None):
        x0, y0, x1, y1 = box
        sq = {(x, y) for x in range(x0, x1) for y in range(y0, y1)}
        if block:
            self.occ |= sq
        p = {"want": want, "at": [x0, y0], "size": [x1 - x0, y1 - y0]}
        if rot:
            p["rot"] = rot
        if label:
            p["label"] = label
        if not block:
            p["layer"] = 0
        self.props.append(p)
        self.items.append((box, wall))
        return len(self.items) - 1

    def _wall_spots(self, along, depth, outer=False, tall=False, sides=SIDES, margin=0):
        out = []
        for (x, y) in self.sq:
            for side in sides:
                dx, dy = STEP[side]
                if side == "north":
                    sq = {(x + i, y + j) for i in range(along) for j in range(depth)}
                    back = [(x + i, y) for i in range(along)]
                elif side == "south":
                    sq = {(x + i, y - j) for i in range(along) for j in range(depth)}
                    back = [(x + i, y) for i in range(along)]
                elif side == "west":
                    sq = {(x + j, y + i) for i in range(along) for j in range(depth)}
                    back = [(x, y + i) for i in range(along)]
                else:
                    sq = {(x - j, y + i) for i in range(along) for j in range(depth)}
                    back = [(x, y + i) for i in range(along)]
                ok = True
                for (bx, by) in back:
                    nb = (bx + dx, by + dy)
                    if nb in self.sq or (bx, by) not in self.sq:
                        ok = False; break
                    if outer and nb in self.inside:
                        ok = False; break
                    if tall and _edge_of((bx, by), side) in self.windows:
                        ok = False; break
                if not ok or not self._free(sq):
                    continue
                if margin:
                    xs = [s[0] for s in sq]; ys = [s[1] for s in sq]
                    ring = {(i, j) for i in range(min(xs) - margin, max(xs) + margin + 1)
                            for j in range(min(ys) - margin, max(ys) + margin + 1)} - sq
                    if ring & self.occ:
                        continue
                out.append((side, sq))
        return out

    def against(self, want, along=1, depth=1, outer=False, tall=False, margin=0, label=None, sides=SIDES,
                prefer=None):
        spots = self._wall_spots(along, depth, outer, tall, sides, margin)
        if not spots and outer:
            spots = self._wall_spots(along, depth, False, tall, sides, margin)
        cx = sum(s[0] for s in self.sq) / len(self.sq) + 0.5
        cy = sum(s[1] for s in self.sq) / len(self.sq) + 0.5

        def score(spot):
            side, sq = spot
            xs = [s[0] for s in sq]; ys = [s[1] for s in sq]
            mx, my = (min(xs) + max(xs) + 1) / 2, (min(ys) + max(ys) + 1) / 2
            r = self.rnd.random()
            if prefer == "centre":
                r += abs(mx - cx) if side in ("north", "south") else abs(my - cy)
            elif prefer == "corner":
                r -= sum(1 for s in sq for d in STEP.values() if (s[0] + d[0], s[1] + d[1]) not in self.sq) * 0.3
            return r
        spots.sort(key=score)
        for side, sq in spots:
            if not self._keeps_way(sq):
                continue
            xs = [s[0] for s in sq]; ys = [s[1] for s in sq]
            box = (min(xs), min(ys), max(xs) + 1, max(ys) + 1)
            return self._add(want, box, ROT[side], label=label, wall=side)
        return None

    def middle(self, want, w, h, margin=1, block=True, label=None, turn=True):
        cx = sum(s[0] for s in self.sq) / len(self.sq) + 0.5
        cy = sum(s[1] for s in self.sq) / len(self.sq) + 0.5
        shapes = [(w, h)] + ([(h, w)] if turn and w != h else [])
        cands = []
        xs = [s[0] for s in self.sq]; ys = [s[1] for s in self.sq]
        for (ww, hh) in shapes:
            for x in range(min(xs), max(xs) + 1):
                for y in range(min(ys), max(ys) + 1):
                    sq = {(i, j) for i in range(x, x + ww) for j in range(y, y + hh)}
                    if not all(s in self.sq for s in sq):
                        continue
                    if block and not self._free(sq):
                        continue
                    ring = {(i, j) for i in range(x - margin, x + ww + margin) for j in range(y - margin, y + hh + margin)} - sq
                    if margin and (not all(s in self.sq for s in ring) or ring & self.occ):
                        continue
                    d = math.hypot(x + ww / 2 - cx, y + hh / 2 - cy) + self.rnd.uniform(0, 0.8)
                    cands.append((d, (x, y, x + ww, y + hh), sq))
        cands.sort(key=lambda c: c[0])
        for _, box, sq in cands:
            if block and not self._keeps_way(sq):
                continue
            return self._add(want, box, label=label, block=block)
        return None

    def corner(self, want, label=None):
        cands = []
        for s in self.sq:
            walls = [side for side, (dx, dy) in STEP.items() if (s[0] + dx, s[1] + dy) not in self.sq]
            if len(walls) >= 2 and self._free({s}):
                cands.append((self.rnd.random(), s, walls))
        cands.sort()
        for _, s, walls in cands:
            if self._keeps_way({s}):
                return self._add(want, (s[0], s[1], s[0] + 1, s[1] + 1), label=label, wall=walls[0])
        return None

    def near(self, k, want, front=True, label=None, w=1, h=1):
        if k is None:
            return self.corner(want, label)
        (x0, y0, x1, y1), wall = self.items[k]
        fx, fy = (0, 0)
        if wall:
            dx, dy = STEP[wall]; fx, fy = -dx, -dy     # the way the piece faces
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        cands = []
        for x in range(x0 - w, x1 + 1):
            for y in range(y0 - h, y1 + 1):
                sq = {(i, j) for i in range(x, x + w) for j in range(y, y + h)}
                if any(x0 <= i < x1 and y0 <= j < y1 for i, j in sq) or not self._free(sq):
                    continue
                vx, vy = x + w / 2 - cx, y + h / 2 - cy
                facing = (vx * fx + vy * fy) / (math.hypot(vx, vy) or 1)
                cands.append(((-facing if front else abs(facing)) + self.rnd.uniform(0, 0.6), (x, y, x + w, y + h), sq))
        cands.sort(key=lambda c: c[0])
        for _, box, sq in cands:
            if self._keeps_way(sq):
                return self._add(want, box, label=label)
        return None

    def table_set(self, table="round table", margin=1):
        """A small table with a chair either side."""
        for ww, hh in ((3, 1), (1, 3)) if self.rnd.random() < 0.5 else ((1, 3), (3, 1)):
            k = self.middle("_set", ww, hh, margin=margin)
            if k is None:
                continue
            self.props.pop()
            (x0, y0, x1, y1), _ = self.items[k]
            if x1 - x0 == 3:                # the box as placed, which may have been turned
                t, c1, c2 = (x0 + 1, y0), (x0, y0), (x0 + 2, y0)
            else:
                t, c1, c2 = (x0, y0 + 1), (x0, y0), (x0, y0 + 2)
            self.props += [{"want": table, "at": list(t), "size": [1, 1]},
                           {"want": "chair", "at": list(c1), "size": [1, 1]},
                           {"want": "chair", "at": list(c2), "size": [1, 1]}]
            return k
        return None

    def long_table(self, table="table"):
        """A dining table along the room's long side, chairs down both sides."""
        xs = [s[0] for s in self.sq]; ys = [s[1] for s in self.sq]
        W, H = max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
        flat = W >= H
        for tw, th in ((3, 2), (2, 1)) if min(W, H) >= 5 and max(W, H) >= 6 else ((2, 1),):
            bw, bh = (tw, th + 2) if flat else (th + 2, tw)
            k = self.middle("_dine", bw, bh, margin=1 if min(W, H) >= 6 else 0, turn=False)
            if k is None:
                continue
            self.props.pop()
            (x0, y0, x1, y1), _ = self.items[k]
            if flat:
                self.props.append({"want": table, "at": [x0, y0 + 1], "size": [tw, th]})
                seats = [(x, y0) for x in range(x0, x1)] + [(x, y1 - 1) for x in range(x0, x1)]
            else:
                self.props.append({"want": table, "at": [x0 + 1, y0], "size": [th, tw]})
                seats = [(x0, y) for y in range(y0, y1)] + [(x1 - 1, y) for y in range(y0, y1)]
            self.props += [{"want": "chair", "at": [x, y], "size": [1, 1]} for x, y in seats]
            return k
        return None

    def bed_rows(self, want="single bed"):
        """Beds side by side down the long walls, a square apart, heads to the wall."""
        xs = [s[0] for s in self.sq]; ys = [s[1] for s in self.sq]
        x0, y0, x1, y1 = min(xs), min(ys), max(xs) + 1, max(ys) + 1
        sides = ("north", "south", "west", "east") if x1 - x0 >= y1 - y0 else ("west", "east", "north", "south")
        placed = 0
        for side in sides:
            lo, hi = (x0, x1) if side in ("north", "south") else (y0, y1)
            t = lo
            while t < hi:
                if side == "north":
                    box = (t, y0, t + 1, y0 + 2)
                elif side == "south":
                    box = (t, y1 - 2, t + 1, y1)
                elif side == "west":
                    box = (x0, t, x0 + 2, t + 1)
                else:
                    box = (x1 - 2, t, x1, t + 1)
                sq = {(x, y) for x in range(box[0], box[2]) for y in range(box[1], box[3])}
                ring = {(x + dx, y + dy) for x, y in sq for dx in (-1, 0, 1) for dy in (-1, 0, 1)} - sq
                if self._free(sq) and not (ring & self.occ) and self._keeps_way(sq):
                    self._add(want, box, ROT[side], wall=side)
                    placed += 1
                    t += 2
                else:
                    t += 1
        return placed

    def bar(self, side, length, shelves=True):
        """A counter a square out from one wall with stools in front, and shelves and
        barrels against the wall behind when the room is deep enough."""
        xs = [s[0] for s in self.sq]; ys = [s[1] for s in self.sq]
        x0, y0, x1, y1 = min(xs), min(ys), max(xs) + 1, max(ys) + 1
        ns = side in ("north", "south")
        if shelves and (y1 - y0 if ns else x1 - x0) >= 7:
            # shelves along the wall, a lane for the keeper, then the counter
            x0, y0, x1, y1 = (x0, y0 + 1, x1, y1) if side == "north" else (x0, y0, x1, y1 - 1) if side == "south" \
                else (x0 + 1, y0, x1, y1) if side == "west" else (x0, y0, x1 - 1, y1)
            back = True
        else:
            back = False
        lo, hi = (x0, x1) if ns else (y0, y1)
        spots = sorted(range(lo + 1, hi - length), key=lambda t: abs(t + length / 2 - (lo + hi) / 2))
        for t in spots:
            if ns:
                y = y0 + 1 if side == "north" else y1 - 2
                front = y + 1 if side == "north" else y - 1
                behind = y0 if side == "north" else y1 - 1
                body = {(x, y) for x in range(t, t + length)}
                stools = [(x, front) for x in range(t, t + length)]
                lane = {(x, behind) for x in range(t, t + length)} | {(x, front) for x in range(t, t + length)}
                box = (t, y, t + length, y + 1)
            else:
                x = x0 + 1 if side == "west" else x1 - 2
                front = x + 1 if side == "west" else x - 1
                behind = x0 if side == "west" else x1 - 1
                body = {(x, y) for y in range(t, t + length)}
                stools = [(front, y) for y in range(t, t + length)]
                lane = {(behind, y) for y in range(t, t + length)} | {(front, y) for y in range(t, t + length)}
                box = (x, t, x + 1, t + length)
            wall_row = set()
            if back:
                wall_row = ({(x, behind - 1 if side == "north" else behind + 1) for x in range(t, t + length)} if ns else
                            {(behind - 1 if side == "west" else behind + 1, y) for y in range(t, t + length)})
            if not self._free(body | lane | wall_row) or not self._keeps_way(body | set(stools) | wall_row):
                continue
            if back:
                wx = [q[0] for q in wall_row]; wy = [q[1] for q in wall_row]
                shelf_box = (min(wx), min(wy), max(wx) + 1, max(wy) + 1)
                self._add("shelf", shelf_box, ROT[side], wall=side)
            self._add("counter", box, label="bar", wall=side)
            self.occ |= lane
            for s in stools:
                self.props.append({"want": "stool", "at": list(s), "size": [1, 1]})
            return True
        return False


def _edge_of(sq, side):
    x, y = sq
    return {"north": ("h", x, y), "south": ("h", x, y + 1), "west": ("v", x, y), "east": ("v", x + 1, y)}[side]


def _side_toward(room: Made, other: Made, own_pairs) -> str | None:
    """Which wall of a box room faces another room."""
    if room.box is None or other.box is None:
        return None
    a, b = room.box, other.box
    if a[2] == b[0]:
        return "east"
    if a[0] == b[2]:
        return "west"
    if a[3] == b[1]:
        return "south"
    if a[1] == b[3]:
        return "north"
    return None


def _furnish(room: Made, f: Furnisher, rnd, ctx) -> dict:
    """Props, scatter rules and lights for one room, by its type."""
    k = room.t.key
    area = len(room.squares)
    scatter, lights = [], []
    if k == "passage":
        cells = sorted(room.squares)
        step = 7
        seen = []
        for (x, y) in cells:
            if all(math.hypot(x - a, y - b) >= step for a, b in seen):
                seen.append((x, y))
        lights += [{"at": [x + 0.5, y + 0.5], "radius": 4, "colour": "lantern", "intensity": 0.7} for x, y in seen]
    elif k == "hall":
        f.against("bench", 3, 1) or f.against("bench", 2, 1)
        f.corner("potted plant")
        f.middle("rug", 2, 2, margin=0, block=False)
        f.corner("lantern")
    elif k == "main room":
        fire = f.against("fireplace", 2, 1, outer=True, tall=True, prefer="centre")
        f.near(fire, "armchair")
        f.middle("rug", 2, 2, margin=0, block=False)
        f.table_set()
        f.against("shelf", 3, 1, tall=True) or f.against("shelf", 2, 1, tall=True)
        f.corner("lantern")
    elif k == "common room":
        # the bar goes on the kitchen side if its wall has room, else on another wall
        # that is not the front; with shelves behind it if anywhere will take them
        xs = [s[0] for s in room.squares]; ys = [s[1] for s in room.squares]
        front = ctx.get("front", "south")
        sides = [ctx.get("kitchen_side")] + [s for s in (OPP[front],) + SIDES if s != front]
        sides = [s for s in dict.fromkeys(sides) if s]
        done = False
        for shelves in (True, False):
            for side in sides:
                span = (max(xs) - min(xs) + 1) if side in ("north", "south") else (max(ys) - min(ys) + 1)
                if span >= 7 and f.bar(side, 4 if span >= 9 else 3, shelves):
                    done = True
                    break
            if done:
                break
        f.against("fireplace", 2, 1, outer=True, tall=True, prefer="centre")
        f.middle("red rug", 3, 2, margin=0, block=False)
        if area >= 60:
            f.long_table()
        # tables thin out as the room grows, to leave floor for a brawl
        for _ in range(max(1, min(area, 90) // 10 + max(0, area - 90) // 28)):
            if f.table_set(margin=1) is None:
                break
        f.against("bench", 3, 1, margin=1)
        for _ in range(2):
            f.corner("potted plant")
        for _ in range(2):
            f.corner("lantern")
    elif k == "kitchen":
        fire = f.against("fireplace", 2, 1, outer=True, tall=True)
        f.near(fire, "cauldron")
        f.middle("table", 2, 1, margin=1) or f.middle("table", 2, 1, margin=0)
        f.against("shelf", 3, 1, tall=True) or f.against("shelf", 2, 1, tall=True)
        f.corner("barrel")
        f.corner("sack")
    elif k == "pantry":
        f.against("shelf", 3, 1, tall=True) or f.against("shelf", 2, 1, tall=True)
        f.corner("barrel")
        f.corner("sack")
        f.corner("sack")
    elif k == "store room":
        n = max(2, min(8, area // 3))
        scatter += [{"want": "crate", "in": room.name, "count": max(1, n // 2), "cluster": max(1, n // 2), "spread": 1.6,
                     "turn": "square", "gap": 0},
                    {"want": "barrel", "in": room.name, "count": max(1, n // 3), "cluster": max(1, n // 3),
                     "spread": 1.4, "gap": 0},
                    {"want": "sack", "in": room.name, "count": max(1, n // 4), "cluster": 2, "spread": 1.2}]
        f.corner("lantern")
    elif k in ("bedroom", "master bedroom", "servants' room"):
        beds = 2 if k == "servants' room" and area >= 10 else 1
        first = None
        for _ in range(beds):
            b = f.against("bed", 1, 2, margin=1 if beds > 1 else 0, prefer="corner")
            first = b if first is None else first
        f.near(first, "candle", front=False)
        f.near(first, "chest")
        if area >= 12:
            f.against("wardrobe", 2, 1, tall=True)
        if k == "master bedroom":
            fire = f.against("fireplace", 2, 1, outer=True, tall=True, prefer="centre")
            f.near(fire, "armchair")
        if area >= 16:
            f.middle("rug", 2, 2, margin=0, block=False)
    elif k == "dining room":
        f.long_table()
        f.against("fireplace", 2, 1, outer=True, tall=True, prefer="centre")
        f.against("shelf", 3, 1, tall=True)
        f.corner("potted plant")
        f.corner("lantern")
    elif k == "parlour":
        fire = f.against("fireplace", 2, 1, outer=True, tall=True, prefer="centre")
        f.near(fire, "armchair")
        f.near(fire, "armchair")
        f.middle("rug", 2, 2, margin=0, block=False)
        f.against("bookshelf", 2, 1, tall=True)
        f.corner("potted plant")
        f.corner("candle")
    elif k == "study":
        desk = f.against("desk", 2, 1, prefer="centre")
        f.near(desk, "chair")
        f.against("bookshelf", 2, 1, tall=True)
        f.corner("chest")
        f.near(desk, "candle", front=False)
    elif k == "library":
        for _ in range(max(2, area // 6)):
            if f.against("bookshelf", 2, 1, tall=True) is None:
                break
        f.table_set("table")
        f.corner("armchair")
        f.corner("lantern")
    elif k == "workshop":
        f.middle("table", 2, 1, margin=1) or f.against("table", 2, 1)
        f.against("shelf", 3, 1, tall=True) or f.against("shelf", 2, 1, tall=True)
        f.corner("crate")
        f.corner("crate")
        f.corner("barrel")
        f.corner("lantern")
    elif k == "forge":
        fg = f.against("forge", 2, 2, outer=True, tall=True, prefer="centre")
        anv = f.near(fg, "anvil")
        f.near(fg, "barrel", front=False)
        f.against("table", 2, 1)
        f.against("weapon rack", 2, 1, tall=True)
        f.corner("crate")
        if anv is None:
            f.corner("anvil")
    elif k == "shop":
        f.middle("counter", 3, 1, margin=1, label="counter") or f.against("counter", 3, 1, label="counter")
        f.against("shelf", 3, 1, tall=True) or f.against("shelf", 2, 1, tall=True)
        f.against("shelf", 3, 1, tall=True)
        f.corner("barrel")
        f.corner("crate")
        f.corner("potted plant")
        f.corner("lantern")
    elif k == "nave":
        _pews(room, f, ctx)
    elif k == "chapel":
        alt = f.against("altar", 2, 1, prefer="centre")
        f.near(alt, "candle", front=False)
        f.near(alt, "candle", front=False)
        f.against("pew", 3, 1, margin=1) if area >= 12 else None
    elif k == "vestry":
        f.against("shelf", 3, 1, tall=True) or f.against("shelf", 2, 1, tall=True)
        f.corner("chest")
        f.corner("candle")
    elif k == "guard room":
        f.table_set()
        f.against("weapon rack", 2, 1, tall=True)
        f.corner("chest")
        f.corner("lantern")
        f.against("bench", 3, 1, margin=1)
    elif k == "barracks":
        f.bed_rows("single bed")
        f.corner("chest")
        f.corner("chest")
        f.corner("lantern")
    elif k == "armoury":
        f.against("weapon rack", 2, 1, tall=True)
        f.against("weapon rack", 2, 1, tall=True)
        f.corner("chest")
        f.corner("crate")
    elif k == "landing":
        f.against("bench", 3, 1, margin=1)
        f.corner("potted plant")
        f.corner("lantern")
    elif k == "cellar":
        f.corner("barrel"); f.corner("barrel"); f.corner("crate"); f.corner("sack")
        f.corner("lantern")
    elif k == "wine cellar":
        for _ in range(max(2, area // 3)):
            if f.against("barrel", 1, 1) is None:
                break
        f.corner("lantern")
    elif k == "cell":
        f.corner("grain sack", label="straw")
    if k in HUNG_LIGHTS and area >= 24:
        seen = []
        for (x, y) in sorted(room.squares, key=lambda q: (q[1], q[0])):
            # a light every five squares or so, kept off the walls
            if all((x + dx, y + dy) in room.squares for dx in (-1, 1) for dy in (-1, 1)) and \
                    all(math.hypot(x - a, y - b) >= 5 for a, b in seen):
                seen.append((x, y))
        lights += [{"at": [x + 0.5, y + 0.5], "radius": 5, "colour": "lantern", "intensity": 0.7} for x, y in seen]
    return {"props": f.props, "scatter": scatter, "lights": lights}


def _pews(room: Made, f: Furnisher, ctx):
    """An altar at the far end from the door and rows of pews facing it, with an aisle."""
    if room.box is None:
        return
    x0, y0, x1, y1 = room.box
    alt_side = OPP[ctx.get("door_side") or "south"]
    alt = f.against("altar", 2, 1, sides=(alt_side,), prefer="centre")
    if alt is None:                           # the far wall is all doorways: any wall will do
        alt = f.against("altar", 2, 1, prefer="centre")
        if alt is not None:
            alt_side = f.items[alt][1]
    f.near(alt, "candle", front=False)
    f.near(alt, "candle", front=False)
    ns = alt_side in ("north", "south")
    depth = (y1 - y0) if ns else (x1 - x0)
    mid = ((x0 + x1) if ns else (y0 + y1)) / 2
    lo, hi = (x0, x1) if ns else (y0, y1)
    # pews from the side walls (less a square) to a two-square aisle down the middle
    lanes = [(max(lo + 1, round(mid - 1) - 6), round(mid - 1)), (round(mid + 1), min(hi - 1, round(mid + 1) + 6))]
    lanes = [(a, b) for a, b in lanes if b - a >= 2]
    rot = {"north": 180, "south": 0, "east": 270, "west": 90}[alt_side]
    for row in range(2, depth - 2, 2):
        for a, b in lanes:
            if a < ((x0 if ns else y0) + 1) or b > ((x1 if ns else y1) - 1):
                continue
            # pew art is drawn two squares long: a long row is two pews end to end,
            # not one short picture floating in a long slot
            n = b - a
            parts = [2] * (n // 2)
            c = a if (b - a) % 2 == 0 or (a + b) / 2 > mid else a + 1   # an odd square goes by the wall
            for part in parts:
                if alt_side == "north":
                    box = (c, y0 + row, c + part, y0 + row + 1)
                elif alt_side == "south":
                    box = (c, y1 - row - 1, c + part, y1 - row)
                elif alt_side == "west":
                    box = (x0 + row, c, x0 + row + 1, c + part)
                else:
                    box = (x1 - row - 1, c, x1 - row, c + part)
                c += part
                sq = {(x, y) for x in range(box[0], box[2]) for y in range(box[1], box[3])}
                if f._free(sq) and f._keeps_way(sq):
                    f._add("pew", box, rot or None, wall=None)
    f.corner("lantern")
    f.corner("lantern")


# ---------------------------------------------------------------- the generator
def _default_front(box, map_size) -> str:
    if not map_size:
        return "south"
    W, H = map_size
    x0, y0, x1, y1 = box
    gaps = {"south": H - y1, "north": y0, "east": W - x1, "west": x0}
    return max(("south", "east", "west", "north"), key=lambda s: (gaps[s], s == "south"))


FLOOR_ALIASES = {
    "basement": "cellar", "undercroft": "cellar", "crypt": "cellar", "ground floor": "ground", "ground": "ground",
    "first floor": "upper", "upstairs": "upper", "upper floor": "upper", "second floor": "upper 2",
    "third floor": "upper 3", "loft": "attic", "garret": "attic",
}
# What goes upstairs, by kind of building, in order; the last one repeats to fill.
UPPER = {
    "house": ["bedroom", "bedroom", "store room", "bedroom"],
    "farmhouse": ["bedroom", "bedroom", "store room", "bedroom"],
    "manor": ["master bedroom", "bedroom", "bedroom", "bath", "study", "servants' room", "bedroom"],
    "tavern": ["bedroom"],
    "shop": ["bedroom", "store room", "bedroom"],
    "smithy": ["bedroom", "store room", "bedroom"],
    "temple": ["bedroom", "library", "store room", "bedroom"],
    "guardhouse": ["barracks", "armoury", "store room", "barracks"],
}
UPPER_WORD = {"tavern": {"bedroom": "guest room"}}
CELLAR = ["store room", "wine cellar", "store room"]


def _floor_order(name: str) -> tuple:
    if name == "cellar":
        return (0, 0)
    if name == "ground":
        return (1, 0)
    if name == "attic":
        return (3, 0)
    parts = name.split()
    return (2, int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 1)


def floor_title(name: str) -> str:
    return {"cellar": "Cellar", "ground": "Ground floor", "attic": "Attic", "upper": "Upper floor"}.get(
        name, name[:1].upper() + name[1:] + (" floor" if name.startswith("upper") else ""))


def _floors(spec, what) -> list[tuple[str, object]]:
    """The building's floors, bottom to top, as (name, rooms or None)."""
    fl = spec.get("floors")
    if fl is None:
        return [("ground", None)]
    if isinstance(fl, int) and not isinstance(fl, bool):
        if not 1 <= fl <= 4:
            raise BuildingError(f"{what}: floors should be 1 to 4, or a list such as [cellar, ground, upper]")
        fl = ["ground"] + ["upper" if k == 1 else f"upper {k}" for k in range(1, fl)]
    if not isinstance(fl, list) or not fl:
        raise BuildingError(f"{what}: floors should be a number or a list such as [cellar, ground, upper]")
    out, uppers = [], 0
    for i, f in enumerate(fl):
        rooms = None
        if isinstance(f, dict):
            rooms = f.get("rooms")
            f = f.get("name") or f.get("floor")
            if not f:
                raise BuildingError(f"{what}: floors[{i}] needs a name, such as upper")
        n = " ".join(str(f).strip().lower().split())
        n = FLOOR_ALIASES.get(n, n)
        if n in ("upper", "upper floor"):
            uppers += 1
            n = "upper" if uppers == 1 else f"upper {uppers}"
        if n not in ("cellar", "ground", "attic") and not (n.startswith("upper") and (n == "upper" or n[6:].isdigit())):
            raise BuildingError(f"{what}: floors[{i}] '{f}' is not a floor; use cellar, ground, upper or attic")
        if any(n == o for o, _ in out):
            raise BuildingError(f"{what}: the floor '{n}' is listed twice")
        out.append((n, rooms))
    if not any(n == "ground" for n, _ in out):
        out.append(("ground", None))
    return sorted(out, key=lambda f: _floor_order(f[0]))


def _parse_spec(spec, map_size):
    if not isinstance(spec, dict):
        raise BuildingError("Each building should be a mapping, e.g. { kind: house, box: [2, 2, 14, 10] }")
    kind = kind_of(spec.get("kind", "house"))
    bname = str(spec.get("name") or _title(kind))
    what = f"buildings ({bname})"
    b = spec.get("box")
    if not (isinstance(b, (list, tuple)) and len(b) == 4):
        raise BuildingError(f"{what}: give a box [x0, y0, x1, y1] in whole squares")
    try:
        box = tuple(int(round(float(v))) for v in b)
    except (TypeError, ValueError):
        raise BuildingError(f"{what}: box should be four numbers, got {b!r}")
    if box[2] - box[0] < 3 or box[3] - box[1] < 3:
        raise BuildingError(f"{what}: box {list(box)} is too small for a building (at least 3 x 3 squares)")
    front = str(spec.get("front", spec.get("door")) or _default_front(box, map_size)).lower()
    if front not in SIDES:
        raise BuildingError(f"{what}: front should be north, south, east or west, got '{front}'")
    return kind, bname, what, box, front


def floors_of(spec) -> list[str]:
    """Names of a building's floors, bottom to top (without laying it out)."""
    kind, bname, what, box, front = _parse_spec(spec, None)
    return [n for n, _ in _floors(spec, what)]


def generate(spec: dict, seed: int = 1, map_size=None, prefix: bool = False, taken=frozenset(),
             floor: str = "ground") -> dict:
    """Rooms, props, scatter rules, lights and paths for one ``buildings:`` entry, on one floor.

    The result also lists the building's floors under ``floors``. A floor the building
    does not have gives no rooms."""
    kind, bname, what, box, front = _parse_spec(spec, map_size)
    floors = _floors(spec, what)
    frame = Frame(box, front)
    area = frame.W * frame.D
    p = spec.get("passage", spec.get("hallway", KINDS[kind]["passage"]))
    free_hall = "passage" not in spec and "hallway" not in spec and KINDS[kind]["passage"] is not False
    if isinstance(p, str):
        p = {"auto": "auto", "yes": True, "true": True, "no": False, "none": False, "false": False}.get(p.lower(), "auto")
    ground_rooms = dict(floors)["ground"] or spec.get("rooms")
    stacked = len(floors) > 1
    above = [n for n, _ in floors if n not in ("ground", "cellar")]
    if ground_rooms:
        wants = _wants(ground_rooms, what)
        if any(w.t.key == "passage" for w in wants):
            wants = [w for w in wants if w.t.key != "passage"]
            p = True if p == "auto" else p
        if not wants:
            raise BuildingError(f"{what}: rooms needs at least one room besides the hallway")
    else:
        wants = _programme(kind, area * (0.88 if p is not False else 1.0))
        if above:
            # bedrooms and the like go upstairs; the ground floor keeps the rooms for the day
            down = [w for w in wants if w.t.rank < 4]
            if len(down) >= 2:
                wants = down
    if p == "auto":
        p = len(wants) >= 5 and frame.W >= 10 and frame.D >= 7
    for i, w in enumerate(wants):
        w.idx = i
    room_names = _name_rooms(wants)
    wings = []
    if any(w.t.key == "common room" for w in wants) and p is False and "passage" not in spec and "hallway" not in spec:
        # An inn with guest rooms gets a corridor to them, so nobody walks through a bedroom.
        beds = [w for w in wants if w.t.rank >= 4]
        if len(beds) >= 2 and len(wants) > len(beds):
            wings = _wing(frame.W, frame.D)
    if wings:
        wing = random.Random(f"wing:{spec.get('seed', seed)}").choice(wings)
        wings = [wing]
        if not ground_rooms:
            wants = _inn_rooms(wants, frame, wing)
            for i, w in enumerate(wants):
                w.idx = i
            room_names = _name_rooms(wants)
    pre = f"{bname}: " if prefix else ""
    if not prefix and any((n).lower() in taken for n in room_names + ["Hall"]):
        pre = f"{bname}: "
    names: dict = {w.idx: pre + n for w, n in zip(wants, room_names)}
    names["passage"] = pre + ("Passage" if any(w.t.key == "hall" for w in wants) else "Hall")

    seed_word = spec.get("seed", seed)
    best = None
    for t in range(32):
        rnd = random.Random(f"building:{seed_word}:{t}")
        tr = _attempt(frame, wants, names, bool(p), rnd, wings[0] if wings else None)
        if best is None or tr.score < best.score:
            best = tr
    if wings and best.score >= 50:           # the corridor did not work out here: lay it out plainly
        for t in range(32):
            tr = _attempt(frame, wants, names, bool(p), random.Random(f"building:{seed_word}:{t}"))
            if tr.score < best.score:
                best = tr
    if best.walk:
        # Still walking through a cell or bedroom to reach another: try more layouts,
        # with a hallway as well when the plan did not insist on going without one.
        for t in range(32, 96):
            rnd = random.Random(f"building:{seed_word}:{t}")
            tr = _attempt(frame, wants, names, bool(p) or (free_hall and t % 2 == 0 and frame.D >= 7), rnd)
            if tr.score < best.score:
                best = tr
            if not best.walk:
                break
    rnd = random.Random(f"furnish:{seed_word}")
    ctx = dict(spec=spec, kind=kind, bname=bname, frame=frame, map_size=map_size, pre=pre)
    inside = set(best.own)
    _openings(best, ctx, rnd, ground=True)
    tries = {"ground": best}
    stairs = None
    if stacked:
        stairs, tries = _stack(best, floors, ctx, what, rnd)
    out = {"floors": [n for n, _ in floors]}
    if floor not in tries:
        return out
    tr = tries[floor]
    res = _furnish_all(tr, ctx, rnd, inside, stairs, floor, floors)
    res["rooms"] = _rooms_data(tr, spec)
    if floor == "ground":
        path = spec.get("path")
        if path and map_size:
            fp = _front_path(tr.rooms[tr.entrance], frame.front, map_size,
                             str(path) if path is not True else "dirt path", f"{bname} path")
            if fp:
                res["paths"] = [fp]
    out.update(res)
    return out


def _pool(floor, kind, n, wanted):
    if wanted:
        return list(wanted)
    seq = CELLAR if floor == "cellar" else UPPER[kind]
    out = []
    for k in range(n):
        word = seq[min(k, len(seq) - 1)]
        if floor != "cellar":
            word = UPPER_WORD.get(kind, {}).get(word, word)
        out.append(Want(room_type(word), area=room_type(word).area, word=word if word not in TYPES else None))
    return out


def _derive(base: Try, floor: str, wanted, kind: str, pre: str, stairs, rnd) -> Try:
    """Another floor on the same walls: the room with the stairs is the landing, the
    others take this floor's rooms, biggest first. A big room round the stairs keeps a
    landing three squares deep along the stairs, and the rest becomes rooms."""
    side, stair_sq = stairs
    rooms = [Made(r.t, r.name, None, set(r.squares), r.target, r.box) for r in base.rooms]
    hub = next(i for i, r in enumerate(rooms) if stair_sq & r.squares)
    h = rooms[hub]
    if h.t.key != "passage" and h.box is not None and len(h.squares) > 24:
        x0, y0, x1, y1 = h.box
        cut = {"north": (x0, y0, x1, y0 + 3), "south": (x0, y1 - 3, x1, y1),
               "west": (x0, y0, x0 + 3, y1), "east": (x1 - 3, y0, x1, y1)}[side]
        rest = {"north": (x0, y0 + 3, x1, y1), "south": (x0, y0, x1, y1 - 3),
                "west": (x0 + 3, y0, x1, y1), "east": (x0, y0, x1 - 3, y1)}[side]
        if min(rest[2] - rest[0], rest[3] - rest[1]) >= 3:
            ns = side in ("north", "south")
            depth = (rest[3] - rest[1]) if ns else (rest[2] - rest[0])
            length = (rest[2] - rest[0]) if ns else (rest[3] - rest[1])
            zones = [(rest, side)]
            corridor = set()
            if depth > 6 and length >= 8:
                # a corridor from the landing across the rest, rooms either side of it
                cw = 1 if length < 14 else 2
                mid = (length - cw) // 2
                if ns:
                    c = rest[0] + mid
                    corr = (c, rest[1], c + cw, rest[3])
                    zones = [((rest[0], rest[1], c, rest[3]), "east"), ((c + cw, rest[1], rest[2], rest[3]), "west")]
                else:
                    c = rest[1] + mid
                    corr = (rest[0], c, rest[2], c + cw)
                    zones = [((rest[0], rest[1], rest[2], c), "south"), ((rest[0], c + cw, rest[2], rest[3]), "north")]
                corridor = {(x, y) for x in range(corr[0], corr[2]) for y in range(corr[1], corr[3])}
            placed, dropped = [], []
            per = 16 if floor != "cellar" else 30
            if wanted:
                # only as many new rooms as the list still needs
                need = max(len(zones), len(wanted) - (len(rooms) - 1))
                per = max(9, sum((zb[2] - zb[0]) * (zb[3] - zb[1]) for zb, _ in zones) / need)
            for zb, toward in zones:
                n = max(1, round((zb[2] - zb[0]) * (zb[3] - zb[1]) / per))
                _split(zb, _pool(floor, kind, n, None), toward, rnd, _depth(zb, toward) <= 8, placed, dropped)
            h.squares = {(x, y) for x in range(cut[0], cut[2]) for y in range(cut[1], cut[3])} | corridor
            h.box = None if corridor else cut
            for w, b in placed:
                rooms.append(Made(w.t, "", None, {(x, y) for x in range(b[0], b[2]) for y in range(b[1], b[3])},
                                  w.area, b))
    others = sorted((i for i in range(len(rooms)) if i != hub), key=lambda i: -len(rooms[i].squares))
    pool = sorted(_pool(floor, kind, len(others), wanted)[:len(others)], key=lambda w: -w.area)
    for i, w in zip(others, pool):
        rooms[i].t, rooms[i].floor, rooms[i].target, rooms[i].word = w.t, w.floor, w.area, w.word
    for i in others[len(pool):]:              # more rooms than asked for: spare store rooms
        rooms[i].t, rooms[i].word = TYPES["store room"], None
    for i, n in zip(others, _name_rooms([Want(rooms[i].t, word=rooms[i].word) for i in others])):
        rooms[i].name = pre + n
    for i, w in zip(others, pool):
        if w.name:
            rooms[i].name = pre + str(w.name)
    if h.t.key == "passage":
        h.name = pre + ("Landing" if floor != "cellar" else "Cellar passage")
    else:
        h.t = TYPES["cellar"] if floor == "cellar" else TYPES["landing"]
        h.name = pre + _title(h.t.key)
    own = _owner(rooms)
    links, degree, whole = _door_plan(rooms, own, hub, rnd)
    return Try(rooms, own, links, hub, 0.0 if whole else 100.0, [])


def _stack(ground: Try, floors, ctx, what, rnd):
    """Find a place for the stairs that works on every floor, and lay out each floor."""
    kind, pre = ctx["kind"], ctx["pre"]
    inside = set(ground.own)
    door_sq = _door_squares(ground)
    win = _window_edges(ground)
    order = sorted(range(len(ground.rooms)), key=lambda i: (
        0 if ground.rooms[i].t.key == "passage" else 1 if i == ground.entrance else 2 if ground.rooms[i].t.hub else 3,
        -len(ground.rooms[i].squares)))
    cands = []
    for i in order:
        f = Furnisher(ground.rooms[i], inside, door_sq, win, rnd)
        spots = f._wall_spots(3, 1, tall=True)
        rnd.shuffle(spots)
        cands += [(i, side, sq) for side, sq in spots if f._keeps_way(sq)]
    for i, side, sq in cands[:60]:
        tries = {"ground": ground}
        ok = True
        for name, rooms_spec in floors:
            if name == "ground":
                continue
            wanted = _wants(rooms_spec, f"{what} floor {name}") if rooms_spec else None
            tr = _derive(ground, name, wanted, kind, pre, (side, sq), random.Random(f"{rnd.random()}"))
            if tr.score >= 100 or not _openings(tr, ctx, rnd, ground=False, avoid=sq):
                ok = False; break
            f = Furnisher(tr.rooms[tr.entrance], set(tr.own), _door_squares(tr), _window_edges(tr), rnd)
            if sq & f.door_sq or not f._keeps_way(sq):
                ok = False; break
            tries[name] = tr
        if ok:
            return (i, side, sq), tries
    raise BuildingError(f"{what}: found no place for stairs that works on every floor; "
                        "try a bigger box or passage: yes")


def _door_squares(tr: Try) -> set:
    out = set()
    for r in tr.rooms:
        for (d, line, t), width, _, _ in r.doors:
            for u in range(t, t + width):
                out |= {(line - 1, u), (line, u)} if d == "v" else {(u, line - 1), (u, line)}
    return out


def _window_edges(tr: Try) -> set:
    return {("v", line, t) if d == "v" else ("h", t, line) for r in tr.rooms for (d, line, t) in r.windows}


def _openings(tr: Try, ctx, rnd, ground=True, avoid=frozenset()) -> bool:
    """Doors between rooms, the front and back doors (ground floor only) and windows.
    False if some room could not get the door it needs."""
    rooms, own = tr.rooms, tr.own
    frame, kind, spec = ctx["frame"], ctx["kind"], ctx["spec"]
    taken_spots = []          # (dir, line, t) of doors and windows, to keep them apart

    def edge_sq(d, line, u):
        return {(line - 1, u), (line, u)} if d == "v" else {(u, line - 1), (u, line)}

    def add_door(i, run, width=1, kind_="door", want=None, crowd=True):
        d, line, lo, hi = run
        if avoid:
            # keep doors off the stairs: split the run around them
            parts, cur = [], None
            for u in range(lo, hi):
                if edge_sq(d, line, u) & avoid:
                    cur = None
                    continue
                if cur is None:
                    cur = [u, u + 1]; parts.append(cur)
                else:
                    cur[1] = u + 1
            runs = [(d, line, a, b) for a, b in parts]
            if not runs:
                return None
            run = max(runs, key=lambda r: r[3] - r[2])
        t = _pick_on_run(run, width, rnd, taken_spots)
        if t is None:
            t = _pick_on_run(run, 1, rnd, taken_spots, keep_ends=False)
            width = 1
        if t is None and crowd:
            # a short wall already crowded with doors: share it rather than leave a room shut
            t = _pick_on_run(run, 1, rnd, (), keep_ends=False)
        if t is None:
            return None
        taken_spots.append((d, line, t))
        rooms[i].doors.append(((d, line, t), width, kind_, want))
        return t

    ok = True
    for u, v, runs in tr.links:
        run = max(runs, key=lambda r: (r[3] - r[2], rnd.random()))
        host = v if rooms[v].box is not None else u
        other = u if host == v else v
        want = rooms[host].t.door or rooms[other].t.door
        placed = add_door(host, run, want=want)
        if placed is None and len(runs) > 1:
            for r2 in runs:
                if r2 is not run and (placed := add_door(host, r2, want=want)) is not None:
                    break
        ok = ok and placed is not None
    if ground:
        ent = tr.entrance
        front_runs = _runs(_outer_edges(rooms[ent], own)[frame.front])
        front_run = max(front_runs, key=lambda r: r[3] - r[2]) if front_runs else None
        if front_run:
            n = front_run[3] - front_run[2]
            if rooms[ent].t.key == "passage":
                width = 2 if n >= 2 else 1
            else:
                width = 2 if kind in ("tavern", "temple", "manor") and n >= 5 else 1
            add_door(ent, front_run, width, "double" if width == 2 else "door")
        if KINDS[kind]["back_door"] and spec.get("back_door", True):
            done = False
            for key in ("kitchen", "forge", "workshop", "store room", "vestry", "main room"):
                for i in [i for i, r in enumerate(rooms) if r.t.key == key and i != ent]:
                    outer = _outer_edges(rooms[i], own)
                    for side in (OPP[frame.front],) + tuple(s for s in SIDES if s not in (frame.front, OPP[frame.front])):
                        runs = [r for r in _runs(outer[side]) if r[3] - r[2] >= 3]
                        if runs and add_door(i, max(runs, key=lambda r: r[3] - r[2]), crowd=False) is not None:
                            done = True; break
                    if done:
                        break
                if done:
                    break
    for r in rooms:
        if not r.t.windows:
            continue
        for side, edges in _outer_edges(r, own).items():
            for run in _runs(edges):
                d, line, lo, hi = run
                n = hi - lo
                if n < 3:
                    continue
                k = max(1, n // r.t.windows)
                spots = sorted({min(hi - 2, max(lo + 1, round(lo + n * (q + 0.5) / k - 0.5))) for q in range(k)})
                for t in spots:
                    if any(dd == d and ll == line and abs(t - u) <= 1 for dd, ll, u in taken_spots):
                        continue
                    r.windows.append((d, line, t))
                    taken_spots.append((d, line, t))
    return ok


def _furnish_all(tr: Try, ctx, rnd, inside, stairs, floor, floors) -> dict:
    spec, frame = ctx["spec"], ctx["frame"]
    rooms = tr.rooms
    furnish = spec.get("furnish", True) not in (False, "no", "none")
    props, scatter, lights, notes = [], [], [], []
    door_sq = _door_squares(tr)
    win_edges = _window_edges(tr)
    kitchens = [r for r in rooms if r.t.key == "kitchen"]
    names = [n for n, _ in floors]
    for i, r in enumerate(rooms):
        ctx_ = {"front": frame.front}
        if r.t.key == "common room" and kitchens:
            ctx_["kitchen_side"] = _side_toward(r, kitchens[0], None)
        if r.t.key == "nave":
            ctx_["door_side"] = frame.front if i == tr.entrance else next((_door_side(r, dd) for dd in r.doors), frame.front)
        fz = Furnisher(r, inside, door_sq, win_edges, random.Random(f"{rnd.random()}"))
        if stairs and stairs[2] & r.squares:
            _, side, sq = stairs
            xs = [s[0] for s in sq]; ys = [s[1] for s in sq]
            fz._add("stairs", (min(xs), min(ys), max(xs) + 1, max(ys) + 1), ROT[side], wall=side)
            fz.props[-1]["label"] = "stairs"
            k = names.index(floor)
            ways = []
            if k + 1 < len(names):
                ways.append(f"up to the {floor_title(names[k + 1]).lower()}")
            if k > 0:
                ways.append(f"down to the {floor_title(names[k - 1]).lower()}")
            notes.append({"at": [(min(xs) + max(xs) + 1) / 2, (min(ys) + max(ys) + 1) / 2],
                          "text": f"Stairs {' and '.join(ways)}."})
        if not furnish and r.t.key != "passage":
            props += fz.props
            continue
        got = _furnish(r, fz, rnd, ctx_)
        props += got["props"]; scatter += got["scatter"]; lights += got["lights"]
    return {"props": props, "scatter": scatter, "lights": lights, "notes": notes}


def _rooms_data(tr: Try, spec) -> list:
    rooms = tr.rooms
    out_rooms = []
    walls = spec.get("walls")
    order = sorted(range(len(rooms)), key=lambda i: (rooms[i].t.key != "passage", i != tr.entrance, rooms[i].t.rank,
                                                     rooms[i].box[1] if rooms[i].box else 0,
                                                     rooms[i].box[0] if rooms[i].box else 0))
    for i in order:
        r = rooms[i]
        d = {"name": r.name}
        if r.box is not None:
            d["box"] = list(r.box)
        else:
            d["shape"] = [list(p) for p in outline(r.squares)]
        d["floor"] = r.floor or spec.get("floor") or r.t.floor
        if walls:
            d["walls"] = str(walls)
        doors = []
        for (edge, width, kind_, want) in r.doors:
            o = _opening(r, edge, width)
            if kind_ == "double":
                o["width"] = 2; o["kind"] = "double"
            if want:
                o["want"] = want
            doors.append(o)
        if doors:
            d["doors"] = doors
        wins: dict[str, list] = {}
        for edge in r.windows:
            o = _opening(r, edge, 1)
            if "wall" in o:
                wins.setdefault(o["wall"], []).append(o["at"])
        if wins:
            d["windows"] = [{"wall": s, "at": ats if len(ats) > 1 else ats[0]} for s, ats in wins.items()]
        out_rooms.append(d)
    return out_rooms


def _door_side(room: Made, door) -> str:
    (d, line, t), _, _, _ = door
    x0, y0, x1, y1 = room.box
    if d == "v":
        return "west" if line == x0 else "east"
    return "north" if line == y0 else "south"


def _opening(room: Made, edge, width) -> dict:
    d, line, t = edge
    if room.box is not None:
        x0, y0, x1, y1 = room.box
        if d == "v" and line in (x0, x1):
            return {"wall": "west" if line == x0 else "east", "at": t}
        if d == "h" and line in (y0, y1):
            return {"wall": "north" if line == y0 else "south", "at": t}
    if d == "v":
        return {"from": [line, t], "to": [line, t + width]}
    return {"from": [t, line], "to": [t + width, line]}


def _front_path(room: Made, front, map_size, floor, name):
    W, H = map_size
    door = next((dd for dd in room.doors if _is_front(room, dd, front)), None)
    if door is None:
        return None
    (d, line, t), width, _, _ = door
    mid = t + width / 2
    if front == "south":
        pts = [[mid, line], [mid, H]]
    elif front == "north":
        pts = [[mid, line], [mid, 0]]
    elif front == "east":
        pts = [[line, mid], [W, mid]]
    else:
        pts = [[line, mid], [0, mid]]
    return {"name": name, "points": pts, "width": 2 if width >= 2 else 1.5, "floor": floor}


def _is_front(room: Made, door, front) -> bool:
    (d, line, t), _, _, _ = door
    xs = [s[0] for s in room.squares]; ys = [s[1] for s in room.squares]
    if front == "south":
        return d == "h" and line == max(ys) + 1
    if front == "north":
        return d == "h" and line == min(ys)
    if front == "east":
        return d == "v" and line == max(xs) + 1
    return d == "v" and line == min(xs)
