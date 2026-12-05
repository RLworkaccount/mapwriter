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
    T("chapel", 16, 3, 2, "warm stone tiles", 4, most=30),
    T("kitchen", 20, 4, 2, "warm stone tiles", 5, most=36),
    T("study", 12, 3, 2, "walnut wood planks", 4, leaf=True, most=20),
    T("library", 20, 4, 2, "walnut wood planks", 5, leaf=True, most=36),
    T("armoury", 10, 3, 3, "grey flagstones", 0, leaf=True, most=16),
    T("pantry", 6, 2, 3, "grey flagstones", 0, leaf=True, most=9),
    T("store room", 12, 3, 3, "grey flagstones", 0, leaf=True, most=24),
    T("vestry", 8, 2, 3, "warm stone tiles", 4, leaf=True, most=14),
    T("barracks", 30, 4, 3, "ashen wood planks", 5, leaf=True),
    T("servants' room", 10, 3, 3, "light wood planks", 4, leaf=True, most=15),
    T("bedroom", 14, 3, 4, "light wood planks", 4, leaf=True, most=24),
    T("master bedroom", 22, 4, 4, "walnut wood planks", 4, leaf=True, most=32),
    T("cell", 4, 2, 4, "grey flagstones", 0, leaf=True, most=6, door="iron door"),
    T("privy", 3, 1, 4, "grey flagstones", 0, leaf=True, most=4),
    T("bath", 8, 2, 4, "warm stone tiles", 0, leaf=True, most=12),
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


@dataclass
class Made:
    t: RoomType
    name: str
    floor: str | None
    squares: set
    target: float = 0.0
    box: tuple | None = None          # (x0, y0, x1, y1) for a rectangular room
    doors: list = field(default_factory=list)     # (edge, width, kind, want)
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
        out += [Want(t, None, None, t.area) for _ in range(max(1, count))]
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


def _title(key: str) -> str:
    return key[:1].upper() + key[1:]


def _name_rooms(wants: list[Want]) -> list[str]:
    counts: dict[str, int] = {}
    for w in wants:
        if not w.name:
            counts[w.t.key] = counts.get(w.t.key, 0) + 1
    seen: dict[str, int] = {}
    names = []
    for w in wants:
        if w.name:
            names.append(str(w.name)); continue
        seen[w.t.key] = seen.get(w.t.key, 0) + 1
        names.append(_title(w.t.key) + (f" {seen[w.t.key]}" if counts[w.t.key] > 1 else ""))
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

    def least(g):
        return g[0].t.least if len(g) == 1 else 2

    ns = toward in ("north", "south")
    if strip:
        orders = ["x", "y"] if ns else ["y", "x"]
    else:
        first = "x" if (w > h or (w == h and rnd.random() < 0.5)) else "y"
        orders = [first, "y" if first == "x" else "x"]
    for o in orders:
        L = w if o == "x" else h
        m1, m2 = least(g1), least(g2)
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


def _layout(frame: Frame, wants: list[Want], passage: bool, rnd):
    """One try: canonical boxes for each room and the hallway squares."""
    W, D = frame.W, frame.D
    zones = []
    hall = set()
    pw = 0
    if passage and W >= 8 and D >= 5:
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
    if len(zones) == 3:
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
    return [Want(w.t, w.name, w.floor, a, w.idx) for w, a in zip(group, areas)]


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


def _attempt(frame: Frame, wants: list[Want], names: dict, passage: bool, rnd) -> Try:
    placed, hall, dropped = _layout(frame, wants, passage, rnd)
    rooms: list[Made] = []
    if hall:
        sq = set()
        for (x, y) in hall:
            sq |= frame.squares((x, y, x + 1, y + 1))
        rooms.append(Made(TYPES["passage"], names["passage"], None, sq))
    for w, b in placed:
        rooms.append(Made(w.t, names[w.idx], w.floor, frame.squares(b), w.area, frame.box(b)))
    own = _owner(rooms)
    # The entrance: the hallway, or the first public room on the front wall.
    entrance = 0
    if not hall:
        front_rooms = [i for i, r in enumerate(rooms) if _outer_edges(r, own)[frame.front]]
        entrance = min(front_rooms, key=lambda i: (rooms[i].t.rank, -len(rooms[i].squares))) if front_rooms else 0
    links, degree, whole = _door_plan(rooms, own, entrance, rnd)
    score = 0.0 if whole else 100.0
    score += 50 * len(dropped)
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
            score += 5
        if r.t.windows and not any(len(v) >= 3 for v in _outer_edges(r, own).values()):
            score += 1.5 if r.t.rank >= 4 else 0.5
    if not _outer_edges(rooms[entrance], own)[frame.front]:
        score += 100
    pairs = _shared_edges(rooms, own)
    for p in pairs:
        a, b = tuple(p)
        if frozenset((rooms[a].t.key, rooms[b].t.key)) in GOOD_PAIRS:
            score -= 1.5
    return Try(rooms, own, links, entrance, score, dropped)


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
            if ww == 3:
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

    def bar(self, side, length):
        """A counter a square out from one wall, with stools in front."""
        xs = [s[0] for s in self.sq]; ys = [s[1] for s in self.sq]
        x0, y0, x1, y1 = min(xs), min(ys), max(xs) + 1, max(ys) + 1
        ns = side in ("north", "south")
        lo, hi = (x0, x1) if ns else (y0, y1)
        spots = sorted(range(lo + 1, hi - length), key=lambda t: abs(t + length / 2 - (lo + hi) / 2))
        for t in spots:
            if ns:
                y = y0 + 1 if side == "north" else y1 - 2
                front = y + 1 if side == "north" else y - 1
                behind = y0 if side == "north" else y1 - 1
                body = {(x, y) for x in range(t, t + length)}
                stools = [(x, front) for x in range(t, t + length, 2)]
                lane = {(x, behind) for x in range(t, t + length)} | {(x, front) for x in range(t, t + length)}
                box = (t, y, t + length, y + 1)
            else:
                x = x0 + 1 if side == "west" else x1 - 2
                front = x + 1 if side == "west" else x - 1
                behind = x0 if side == "west" else x1 - 1
                body = {(x, y) for y in range(t, t + length)}
                stools = [(front, y) for y in range(t, t + length, 2)]
                lane = {(behind, y) for y in range(t, t + length)} | {(front, y) for y in range(t, t + length)}
                box = (x, t, x + 1, t + length)
            if not self._free(body | lane) or not self._keeps_way(body | set(stools)):
                continue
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
        f.corner("plant")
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
        side = ctx.get("kitchen_side")
        xs = [s[0] for s in room.squares]; ys = [s[1] for s in room.squares]
        span = (max(xs) - min(xs) + 1) if side in ("north", "south") else (max(ys) - min(ys) + 1)
        if side and span >= 7:
            f.bar(side, 4 if span >= 9 else 3)
        f.against("fireplace", 2, 1, outer=True, tall=True, prefer="centre")
        f.middle("red rug", 3, 2, margin=0, block=False)
        for _ in range(max(1, area // 14)):
            if f.table_set(margin=2) is None and f.table_set(margin=1) is None:
                break
        f.against("bench", 3, 1, margin=1)
        for _ in range(2):
            f.corner("plant")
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
        f.corner("plant")
        f.corner("lantern")
    elif k == "parlour":
        fire = f.against("fireplace", 2, 1, outer=True, tall=True, prefer="centre")
        f.near(fire, "armchair")
        f.near(fire, "armchair")
        f.middle("rug", 2, 2, margin=0, block=False)
        f.against("bookshelf", 2, 1, tall=True)
        f.corner("plant")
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
        f.corner("plant")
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
        for _ in range(max(2, area // 7)):
            if f.against("bed", 1, 2, margin=1) is None:
                break
        f.corner("chest")
        f.corner("chest")
        f.corner("lantern")
    elif k == "armoury":
        f.against("weapon rack", 2, 1, tall=True)
        f.against("weapon rack", 2, 1, tall=True)
        f.corner("chest")
        f.corner("crate")
    elif k == "cell":
        f.corner("sack", label="straw")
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
    width = (x1 - x0) if ns else (y1 - y0)
    depth = (y1 - y0) if ns else (x1 - x0)
    mid = ((x0 + x1) if ns else (y0 + y1)) / 2
    pew = 3 if width >= 9 else 2
    lanes = [(round(mid - 1 - pew), round(mid - 1)), (round(mid + 1), round(mid + 1 + pew))]
    rot = {"north": 180, "south": 0, "east": 270, "west": 90}[alt_side]
    for row in range(3, depth - 2, 2):
        for a, b in lanes:
            if a < ((x0 if ns else y0) + 1) or b > ((x1 if ns else y1) - 1):
                continue
            if alt_side == "north":
                box = (a, y0 + row, b, y0 + row + 1)
            elif alt_side == "south":
                box = (a, y1 - row - 1, b, y1 - row)
            elif alt_side == "west":
                box = (x0 + row, a, x0 + row + 1, b)
            else:
                box = (x1 - row - 1, a, x1 - row, b)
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


def generate(spec: dict, seed: int = 1, map_size=None, prefix: bool = False, taken=frozenset()) -> dict:
    """Rooms, props, scatter rules, lights and paths for one ``buildings:`` entry."""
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
    frame = Frame(box, front)
    area = frame.W * frame.D
    p = spec.get("passage", spec.get("hallway", KINDS[kind]["passage"]))
    if isinstance(p, str):
        p = {"auto": "auto", "yes": True, "true": True, "no": False, "none": False, "false": False}.get(p.lower(), "auto")
    if spec.get("rooms"):
        wants = _wants(spec["rooms"], what)
        if any(w.t.key == "passage" for w in wants):
            wants = [w for w in wants if w.t.key != "passage"]
            p = True if p == "auto" else p
        if not wants:
            raise BuildingError(f"{what}: rooms needs at least one room besides the hallway")
    else:
        wants = _programme(kind, area * (0.88 if p is not False else 1.0))
    if p == "auto":
        p = len(wants) >= 5 and frame.W >= 10 and frame.D >= 7
    for i, w in enumerate(wants):
        w.idx = i
    names: dict = {}
    room_names = _name_rooms(wants)
    pre = f"{bname}: " if prefix else ""
    clash = any((pre + n).lower() in taken for n in room_names + ["Hall"])
    if clash and not prefix:
        pre = f"{bname}: "
    for w, n in zip(wants, room_names):
        names[w.idx] = pre + n
    names["passage"] = pre + ("Passage" if any(w.t.key == "hall" for w in wants) else "Hall")

    seed_word = spec.get("seed", seed)
    best = None
    for t in range(32):
        rnd = random.Random(f"building:{seed_word}:{t}")
        tr = _attempt(frame, wants, names, bool(p), rnd)
        if best is None or tr.score < best.score:
            best = tr
    return _finish(best, spec, kind, bname, frame, box, map_size, random.Random(f"furnish:{seed_word}"))


def _finish(tr: Try, spec, kind, bname, frame: Frame, box, map_size, rnd) -> dict:
    rooms, own = tr.rooms, tr.own
    inside = set(own)
    taken_spots = []          # (dir, line, t) of doors, to keep windows and other doors apart
    door_edges = []           # (edge squares on both sides)

    def add_door(i, run, width=1, kind_="door", want=None, j=None):
        t = _pick_on_run(run, width, rnd, taken_spots)
        if t is None:
            t = _pick_on_run(run, 1, rnd, taken_spots, keep_ends=False)
            width = 1
        if t is None and kind_ == "door" and j is None:
            # a short wall already crowded with doors: share it rather than leave a room shut
            t = _pick_on_run(run, 1, rnd, (), keep_ends=False)
        if t is None:
            return None
        d, line, _, _ = run
        taken_spots.append((d, line, t))
        rooms[i].doors.append(((d, line, t), width, kind_, want))
        for u in range(t, t + width):
            if d == "v":
                door_edges.extend([(line - 1, u), (line, u)])
            else:
                door_edges.extend([(u, line - 1), (u, line)])
        return t

    # doors between rooms, listed on the box room of each pair
    for u, v, runs in tr.links:
        run = max(runs, key=lambda r: (r[3] - r[2], rnd.random()))
        host = v if rooms[v].box is not None else u
        other = u if host == v else v
        want = rooms[host].t.door or rooms[other].t.door
        add_door(host, run, want=want)
    # the front door, and a back door for the kitchen or workroom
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
        for key in ("kitchen", "forge", "workshop", "store room", "vestry", "main room"):
            cand = [i for i, r in enumerate(rooms) if r.t.key == key and i != ent]
            done = False
            for i in cand:
                outer = _outer_edges(rooms[i], own)
                for side in (OPP[frame.front],) + tuple(s for s in SIDES if s not in (frame.front, OPP[frame.front])):
                    runs = [r for r in _runs(outer[side]) if r[3] - r[2] >= 3]
                    if runs and add_door(i, max(runs, key=lambda r: r[3] - r[2])) is not None:
                        done = True; break
                if done:
                    break
            if done:
                break
    # windows on the outer walls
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
    # furniture
    furnish = spec.get("furnish", True) not in (False, "no", "none")
    props, scatter, lights = [], [], []
    door_sq = set(door_edges)
    win_edges = set()
    for r in rooms:
        for (d, line, t) in r.windows:
            win_edges.add(("v", line, t) if d == "v" else ("h", t, line))
    kitchens = [r for r in rooms if r.t.key == "kitchen"]
    for i, r in enumerate(rooms):
        ctx = {}
        if r.t.key == "common room" and kitchens:
            ctx["kitchen_side"] = _side_toward(r, kitchens[0], None)
        if r.t.key == "nave":
            ctx["door_side"] = frame.front if i == ent else next((_door_side(r, dd) for dd in r.doors), frame.front)
        if not furnish and r.t.key != "passage":
            continue
        fz = Furnisher(r, inside, door_sq, win_edges, random.Random(f"{rnd.random()}"))
        got = _furnish(r, fz, rnd, ctx)
        props += got["props"]; scatter += got["scatter"]; lights += got["lights"]
    # scene data
    out_rooms = []
    walls = spec.get("walls")
    order = sorted(range(len(rooms)), key=lambda i: (rooms[i].t.key != "passage", rooms[i].t.rank,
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
    res = {"rooms": out_rooms, "props": props, "scatter": scatter, "lights": lights}
    path = spec.get("path")
    if path and map_size:
        fp = _front_path(rooms[ent], frame.front, map_size, str(path) if path is not True else "dirt path", f"{bname} path")
        if fp:
            res["paths"] = [fp]
    return res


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
