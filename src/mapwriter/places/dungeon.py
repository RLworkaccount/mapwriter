"""Dungeons: a box and a theme become rooms of any shape joined by corridors.

A scene can say::

    dungeons:
      - { name: The Sunken Crypt, theme: crypt, box: [1, 1, 39, 29], rooms: 10 }

and this file places rooms (rectangles, and L and T shapes), joins them with
one-square corridors along a tree plus a few loops, puts doors, arches and secret
doors where corridors meet rooms, adds locked doors and traps as GM notes, names
each room for what it is, and furnishes it for the theme (a crypt's burial
chambers and shrine, a prison's cells and guard room, a mine's workings).

The result is ordinary scene data: rooms with a ``box`` or an outline ``shape``,
doors, props, lights and notes, so everything after it works as for any map.
"""
from __future__ import annotations

import heapq
import math
import random

from .building import TYPES, Furnisher, Made, RoomType, outline

SIDES = ("north", "east", "south", "west")
STEP = {"north": (0, -1), "south": (0, 1), "east": (1, 0), "west": (-1, 0)}
N4 = list(STEP.values())


class DungeonError(ValueError):
    pass


# Each theme: floor words for rooms and corridors, the usual door, how often a doorway
# is an open arch, room kinds (hub rooms, ordinary rooms, dead-end rooms) and traps.
THEMES = {
    "dungeon": dict(floor="grey flagstones", corridor="grey flagstones", door="wood door", arch=0.25,
                    entrance="guard post", hubs=["guard room", "hall"],
                    rooms=["store room", "barracks", "shrine", "kennel", "armoury"],
                    leaves=["treasure room", "cell", "store room"],
                    traps=[("corridor", "pit trap under a false floor (DC 13 to spot, 2d6 falling)"),
                           ("corridor", "darts from the walls (DC 13 to spot, 1d4+2 each)"),
                           ("door", "tripwire and alarm bell across the doorway (DC 12 to spot)")]),
    "crypt": dict(floor="grey flagstones", corridor="grey flagstones", door="iron door", arch=0.35,
                  entrance="antechamber", hubs=["hall of the dead", "shrine"],
                  rooms=["burial chamber", "ossuary", "burial chamber"],
                  leaves=["tomb", "burial chamber", "ossuary"],
                  traps=[("coffin", "poison needle in this coffin's lid (DC 15 to spot, 2d10 poison)"),
                         ("corridor", "falling stone block (DC 14 to spot, 4d10 bludgeoning)"),
                         ("door", "glyph of warding on the threshold (DC 15 to spot)")]),
    "prison": dict(floor="grey flagstones", corridor="grey flagstones", door="iron door", arch=0.1,
                   entrance="gatehouse", hubs=["guard room", "cell block"],
                   rooms=["interrogation room", "store room", "barracks", "warden's office"],
                   leaves=["cell", "cell", "cell", "oubliette"],
                   traps=[("door", "alarm bell on the door (DC 12 to spot)"),
                          ("corridor", "spiked pit in the floor (DC 13 to spot, 2d10 piercing)")]),
    "mine": dict(floor="rough stone", corridor="rough stone", door="wood door", arch=0.7,
                 entrance="mine entrance", hubs=["main gallery", "camp"],
                 rooms=["workings", "ore store", "workings", "tool store"],
                 leaves=["dig site", "collapsed tunnel", "workings"],
                 traps=[("corridor", "loose ceiling (DC 13 to spot, 3d6 bludgeoning)"),
                        ("room", "pocket of bad air (DC 12 Constitution save or poisoned)")]),
}
THEME_ALIASES = {"tomb": "crypt", "catacomb": "crypt", "catacombs": "crypt", "barrow": "crypt",
                 "jail": "prison", "gaol": "prison", "dungeons": "dungeon", "lair": "dungeon",
                 "mines": "mine", "quarry": "mine"}
LOOPS = {"none": 0.0, "no": 0.0, "few": 0.12, "some": 0.25, "many": 0.45}


def kinds() -> list[str]:
    return list(THEMES)


def _rtype(key: str) -> RoomType:
    return TYPES.get(key) or RoomType(key, 20, 2, 2, "grey flagstones")


# ---------------------------------------------------------------- room shapes
def _shape(w: int, h: int, kind: str, rnd) -> set:
    """Squares of a w x h room, with a corner cut out (L) or both corners on one side (T)."""
    sq = {(x, y) for x in range(w) for y in range(h)}
    if kind == "L" and w >= 5 and h >= 5:
        cw, ch = rnd.randint(2, w - 3), rnd.randint(2, h - 3)
        cx = 0 if rnd.random() < 0.5 else w - cw
        cy = 0 if rnd.random() < 0.5 else h - ch
        sq -= {(x, y) for x in range(cx, cx + cw) for y in range(cy, cy + ch)}
    elif kind == "T" and w >= 7 and h >= 5:
        stem = rnd.randint(3, max(3, w - 4))
        if (w - stem) % 2:
            stem += 1
        side = (w - stem) // 2
        ch = rnd.randint(2, h - 3)
        top = rnd.random() < 0.5            # the bar of the T on top or underneath
        ys = range(h - ch, h) if top else range(0, ch)
        sq -= {(x, y) for x in list(range(0, side)) + list(range(w - side, w)) for y in ys}
        if rnd.random() < 0.5:               # on its side
            sq = {(y, x) for x, y in sq}
    return sq


def _grow(sq: set, r: int = 1) -> set:
    return {(x + dx, y + dy) for x, y in sq for dx in range(-r, r + 1) for dy in range(-r, r + 1)}


def _place_rooms(box, n: int, shapes: bool, rnd, entrance: str):
    x0, y0, x1, y1 = box
    W, H = x1 - x0, y1 - y0
    rooms: list[set] = []
    near: set = set()
    big = max(4, min(8, int(math.sqrt(W * H / max(n, 1)) * 0.75)))
    tries = 0
    while len(rooms) < n and tries < 600:
        tries += 1
        w, h = rnd.randint(3, big), rnd.randint(3, big)
        kind = "rect"
        if shapes:
            k = rnd.random()
            if k < 0.22:
                kind, w, h = "L", max(w, 5), max(h, 5)
            elif k < 0.36:
                kind, w, h = "T", max(w, 7), max(h, 5)
        if w > W - 2 or h > H - 2:
            continue
        local = _shape(w, h, kind, rnd)
        lw = max(x for x, _ in local) + 1; lh = max(y for _, y in local) + 1
        ox, oy = rnd.randint(x0 + 1, x1 - lw - 1), rnd.randint(y0 + 1, y1 - lh - 1)
        sq = {(ox + x, oy + y) for x, y in local}
        if sq & near:
            continue
        rooms.append(sq)
        near |= _grow(sq, 2)                # at least two squares between rooms, for a corridor
    if not rooms:
        raise DungeonError("dungeon: the box is too small for any rooms; give it at least 8 x 8 squares")
    return rooms


# ---------------------------------------------------------------- corridors
def _centre(sq):
    return (sum(x for x, _ in sq) / len(sq) + 0.5, sum(y for _, y in sq) / len(sq) + 0.5)


def _links(rooms, loops: float, rnd):
    """A tree joining every room (shortest links first), plus extra links for loops."""
    n = len(rooms)
    c = [_centre(r) for r in rooms]
    dist = lambda a, b: math.hypot(c[a][0] - c[b][0], c[a][1] - c[b][1])
    tree, links = {0}, []
    while len(tree) < n:
        a, b = min(((a, b) for a in tree for b in range(n) if b not in tree), key=lambda p: dist(*p))
        tree.add(b); links.append((a, b, False))
    have = {frozenset(l[:2]) for l in links}
    extra = []
    for a in range(n):
        for b in sorted(range(n), key=lambda b: dist(a, b))[1:4]:
            if frozenset((a, b)) not in have:
                extra.append((dist(a, b) + rnd.uniform(0, 3), a, b))
                have.add(frozenset((a, b)))
    extra.sort()
    for _, a, b in extra[:round(loops * n)]:
        links.append((a, b, True))
    return links


def _route(a_sq, b_sq, free, corridor, doors_of_a, rnd):
    """Cheapest corridor from beside room A to beside room B, through free squares.
    Returns (path squares, (A square, first path square), (last path square, B square))."""
    starts = {}
    for (x, y) in a_sq:
        for dx, dy in N4:
            s = (x + dx, y + dy)
            if s in free:
                starts.setdefault(s, (x, y))
    goals = {}
    for (x, y) in b_sq:
        for dx, dy in N4:
            s = (x + dx, y + dy)
            if s in free:
                goals.setdefault(s, (x, y))
    if not starts or not goals:
        return None
    heap, best, prev = [], {}, {}
    for s, inner in starts.items():
        cost = 0.0 + (3.0 if any(abs(s[0] - d[0]) + abs(s[1] - d[1]) <= 2 for d in doors_of_a) else 0.0)
        cost += rnd.uniform(0, 0.4)
        heapq.heappush(heap, (cost, s, None))
        best[(s, None)] = cost
    end = None
    while heap:
        cost, s, d = heapq.heappop(heap)
        if best.get((s, d), 1e18) < cost:
            continue
        if s in goals:
            end = (s, d); break
        for k, (dx, dy) in enumerate(N4):
            t = (s[0] + dx, s[1] + dy)
            if t not in free:
                continue
            step = 0.45 if t in corridor else 1.0
            if d is not None and d != k:
                step += 0.7                  # straight corridors read better than staircases
            nc = cost + step
            if nc < best.get((t, k), 1e18):
                best[(t, k)] = nc; prev[(t, k)] = (s, d)
                heapq.heappush(heap, (nc, t, k))
    if end is None:
        return None
    path, node = [], end
    while node is not None:
        path.append(node[0]); node = prev.get(node)
    path.reverse()
    return path, (starts[path[0]], path[0]), (path[-1], goals[path[-1]])


def _hole_free(sq: set) -> bool:
    """True when a set of squares has no holes and no corners touching only diagonally,
    so its outline is one simple polygon."""
    xs = [x for x, _ in sq]; ys = [y for _, y in sq]
    bx0, by0, bx1, by1 = min(xs) - 1, min(ys) - 1, max(xs) + 2, max(ys) + 2
    outside = {(bx0, by0)}; todo = [(bx0, by0)]
    while todo:
        x, y = todo.pop()
        for dx, dy in N4:
            t = (x + dx, y + dy)
            if bx0 <= t[0] < bx1 and by0 <= t[1] < by1 and t not in sq and t not in outside:
                outside.add(t); todo.append(t)
    if len(outside) + len(sq) != (bx1 - bx0) * (by1 - by0):
        return False
    for x in range(bx0, bx1 - 1):
        for y in range(by0, by1 - 1):
            a, b, c, d = (x, y) in sq, (x + 1, y) in sq, (x, y + 1) in sq, (x + 1, y + 1) in sq
            if (a and d and not b and not c) or (b and c and not a and not d):
                return False
    return True


def _pieces(corridor: set, order: list) -> list[set]:
    """Split corridor squares into pieces whose outlines are simple polygons (a loop of
    corridor would otherwise have a hole in it). Pieces meet at open archways."""
    pieces: list[set] = []
    owner = {}
    for s in order:
        if s in owner:
            continue
        joined = False
        nbrs = [owner[(s[0] + dx, s[1] + dy)] for dx, dy in N4 if (s[0] + dx, s[1] + dy) in owner]
        for i in dict.fromkeys(nbrs):
            if _hole_free(pieces[i] | {s}):
                pieces[i].add(s); owner[s] = i; joined = True
                break
        if not joined:
            pieces.append({s}); owner[s] = len(pieces) - 1
    # merge single squares and short stubs into a neighbour where that stays simple
    changed = True
    while changed:
        changed = False
        for i, p in enumerate(pieces):
            if not p or len(p) > 2:
                continue
            for j, q in enumerate(pieces):
                if i != j and q and any((x + dx, y + dy) in q for x, y in p for dx, dy in N4) and _hole_free(p | q):
                    q |= p; pieces[i] = set(); changed = True
                    break
    return [p for p in pieces if p]


def _edge(a, b):
    """The grid edge between two side-by-side squares, as an opening {from, to}."""
    (ax, ay), (bx, by) = a, b
    if ax == bx:
        y = max(ay, by)
        return [ax, y], [ax + 1, y]
    x = max(ax, bx)
    return [x, ay], [x, ay + 1]


# ---------------------------------------------------------------- furnishing
def _furnish(theme: str, kind: str, f: Furnisher, rnd, area: int):
    k = kind
    if k in ("burial chamber",):
        for _ in range(max(1, area // 14)):
            if f.against("grey sarcophagus", 2, 3, margin=1) is None:
                break
        f.corner("candle"); _bones(f)
    elif k == "tomb":
        t = f.middle("grey sarcophagus", 2, 3, margin=1) or f.against("grey sarcophagus", 2, 3)
        f.near(t, "candle"); f.near(t, "candle")
        f.corner("chest", label="grave goods"); _statue(f)
    elif k == "ossuary":
        for _ in range(max(3, area // 8)):
            if f.against("bones", 2, 2) is None and f.against("bones") is None:
                break
    elif k in ("hall of the dead", "hall", "main gallery"):
        xs = [s[0] for s in f.sq]; ys = [s[1] for s in f.sq]
        if max(xs) - min(xs) >= 5 and max(ys) - min(ys) >= 4:
            for s in sorted(f.sq):
                x, y = s
                if (x - min(xs)) % 3 == 1 and (y - min(ys)) % 3 == 1 and all((x + dx, y + dy) in f.sq for dx in (-1, 1) for dy in (-1, 1)):
                    sq = {s}
                    if f._free(sq) and f._keeps_way(sq):
                        f._add("pillar", (x, y, x + 1, y + 1))
        _statue(f) if theme == "crypt" else f.corner("barrel")
        if k == "main gallery":
            f.against("minecart", 1, 2); f.corner("crate")
    elif k == "shrine":
        alt = f.against("altar", 2, 1, prefer="centre")
        f.near(alt, "candle", front=False); f.near(alt, "candle", front=False)
        _statue(f)
    elif k in ("antechamber",):
        _statue(f); _statue(f)
    elif k in ("guard room", "guard post", "gatehouse"):
        f.table_set(margin=0)
        f.against("weapon rack", 2, 1, tall=True)
        f.corner("barrel")
    elif k == "cell block":
        f.against("bench", 3, 1)
        f.corner("bones")
    elif k in ("cell", "oubliette"):
        f.corner("grain sack", label="straw")
        if rnd.random() < 0.5:
            f.corner("bones")
        if k == "oubliette":
            f.corner("cage")
    elif k == "interrogation room":
        t = f.middle("table", 2, 1, margin=1)
        f.near(t, "chair"); f.corner("cage"); f.against("weapon rack", 2, 1)
    elif k == "warden's office":
        d = f.against("desk", 2, 1)
        f.near(d, "chair"); f.corner("chest", label="keys"); f.against("bookshelf", 2, 1, tall=True)
    elif k == "barracks":
        for _ in range(max(2, area // 7)):
            if f.against("single bed", 1, 2) is None:
                break
        f.corner("chest")
    elif k in ("store room", "ore store", "tool store"):
        for want in ("crate", "barrel", "crate", "sack", "barrel", "crate"):
            if f.corner(want) is None and f.against(want) is None:
                break
        if k == "ore store":
            f.against("minecart", 1, 2)
    elif k == "armoury":
        f.against("weapon rack", 2, 1); f.against("weapon rack", 2, 1); f.corner("chest")
    elif k == "kennel":
        f.corner("cage"); f.corner("cage"); f.corner("bones")
    elif k == "treasure room":
        c = f.middle("chest", 1, 1, margin=1, label="treasure")
        f.near(c, "chest"); _statue(f)
    elif k in ("workings", "dig site"):
        for _ in range(max(2, area // 8)):
            if f.corner("stone rubble") is None and f.against("stone rubble") is None:
                break
        f.against("minecart", 1, 2)
        f.corner("lantern")
    elif k == "collapsed tunnel":
        for _ in range(max(3, area // 4)):
            if f.middle("stone rubble", 1, 1, margin=0) is None:
                break
    elif k == "camp":
        f.middle("campfire", 1, 1, margin=1)
        f.corner("sack"); f.corner("crate"); f.corner("barrel")
    elif k == "mine entrance":
        f.corner("crate"); f.corner("lantern")
    else:
        f.corner("crate"); f.corner("barrel")


LIT = {"crypt": "sconce", "prison": "torch", "mine": "lantern", "dungeon": "torch"}
WALLS = {"crypt": "grey stone wall", "prison": "grey stone wall", "mine": "stone wall", "dungeon": "grey stone wall"}
STAIRS = {"crypt": "stone stairs", "prison": "stone stairs", "mine": "wood stairs", "dungeon": "stone stairs"}
RUBBLE = {"crypt": 30, "dungeon": 24, "mine": 12, "prison": 0}      # a heap of rubble per this many squares


def _bones(f):
    """A heap of bones or a laid-out skeleton: two squares across where there is room."""
    return f.against("bones", 2, 2) or f.corner("bones")


def _statue(f):
    """A statue on its plinth, two squares across, against a wall or in a corner."""
    return f.against("statue", 2, 2) or f.corner("statue")
CLUTTER = {"crypt": ["bones", "grey stone rubble", "bones"], "prison": ["bones", "sack", "barrel"],
           "mine": ["stone rubble", "rock", "crate", "stone rubble"], "dungeon": ["grey stone rubble", "bones", "crate", "barrel"]}


# ---------------------------------------------------------------- the generator
def _parse(spec, map_size):
    if not isinstance(spec, dict):
        raise DungeonError(f"dungeons: each entry should be a mapping, got {spec!r}")
    name = str(spec.get("name") or "Dungeon")
    what = f"dungeon '{name}'"
    theme = str(spec.get("theme", spec.get("kind", "dungeon"))).strip().lower()
    theme = THEME_ALIASES.get(theme, theme)
    if theme not in THEMES:
        raise DungeonError(f"{what}: unknown theme '{theme}'. Themes: {', '.join(THEMES)}.")
    box = spec.get("box")
    if box is None:
        if not map_size:
            raise DungeonError(f"{what} needs a box: [x0, y0, x1, y1]")
        box = [0, 0, map_size[0], map_size[1]]
    if not (isinstance(box, (list, tuple)) and len(box) == 4):
        raise DungeonError(f"{what}: box should be [x0, y0, x1, y1], got {box!r}")
    box = tuple(int(v) for v in box)
    if box[2] - box[0] < 8 or box[3] - box[1] < 8:
        raise DungeonError(f"{what}: box should be at least 8 x 8 squares")
    entrance = str(spec.get("entrance", "south")).lower()
    if entrance not in SIDES:
        raise DungeonError(f"{what}: entrance should be north, south, east or west, got '{entrance}'")
    return name, what, theme, box, entrance


def generate(spec: dict, seed: int = 1, map_size=None, prefix: bool = False, taken=frozenset()) -> dict:
    """Rooms, corridors, props, lights and GM notes for one ``dungeons:`` entry."""
    name, what, theme, box, entrance = _parse(spec, map_size)
    th = THEMES[theme]
    area = (box[2] - box[0]) * (box[3] - box[1])
    n = int(spec.get("rooms", max(3, min(18, area // 70))))
    loops = spec.get("loops", "few")
    loops = LOOPS.get(str(loops).lower(), None) if not isinstance(loops, (int, float)) or isinstance(loops, bool) else float(loops)
    if loops is None:
        raise DungeonError(f"{what}: loops should be none, few, some or many")
    n_secret = int(spec.get("secret", spec.get("secret_doors", 1)))
    n_locked = int(spec.get("locked", 1))
    n_traps = int(spec.get("traps", 2))
    shapes = spec.get("shapes", True) not in (False, "no", "none")
    rnd = random.Random(f"dungeon:{spec.get('seed', seed)}")

    best = None
    for t in range(12):
        r = random.Random(f"dungeon:{spec.get('seed', seed)}:{t}")
        rooms = _place_rooms(box, n, shapes, r, entrance)
        score = abs(len(rooms) - n) * 10 - sum(len(s) for s in rooms) / 20
        if best is None or score < best[0]:
            best = (score, rooms, r)
    _, rooms, rnd = best

    # the entrance room: nearest the entrance side
    ex = {"north": lambda c: c[1], "south": lambda c: -c[1], "west": lambda c: c[0], "east": lambda c: -c[0]}[entrance]
    order = sorted(range(len(rooms)), key=lambda i: ex(_centre(rooms[i])))
    rooms = [rooms[i] for i in order]

    inside = set().union(*rooms)
    free = {(x, y) for x in range(box[0], box[2]) for y in range(box[1], box[3])} - inside
    corridor: set = set()
    path_order: list = []
    doors = []                                  # (room index, room square, corridor square, on_loop)
    joined = {0}
    for a, b, loop in _links(rooms, loops, rnd):
        mine = [(d[1]) for d in doors if d[0] == a]
        got = _route(rooms[a], rooms[b], free, corridor, mine, rnd)
        if got is None:
            continue
        path, (ain, aout), (bout, bin_) = got
        for s in path:
            if s not in corridor:
                corridor.add(s); path_order.append(s)
        doors.append((a, ain, aout, loop)); doors.append((b, bin_, bout, loop))
        joined |= {a, b}
    # rooms the corridors never reached are left out
    keep = [i for i in range(len(rooms)) if i in joined]
    if len(keep) < len(rooms):
        remap = {old: new for new, old in enumerate(keep)}
        rooms = [rooms[i] for i in keep]
        doors = [(remap[d[0]],) + d[1:] for d in doors if d[0] in remap]
    # one door per spot: two links that leave a room from the same square share it
    seen, uniq = set(), []
    for d in doors:
        key = (d[0], d[1], d[2])
        if key not in seen:
            seen.add(key); uniq.append(d)
    doors = uniq

    # names and kinds: the entrance, hubs (most doors), dead ends, the rest
    count = [sum(1 for d in doors if d[0] == i) for i in range(len(rooms))]
    kinds_ = [None] * len(rooms)
    kinds_[0] = th["entrance"]
    rest = sorted(range(1, len(rooms)), key=lambda i: (-count[i], -len(rooms[i])))
    hubs = list(th["hubs"])
    for i in rest:
        if hubs and count[i] >= 3:
            kinds_[i] = hubs.pop(0)
    bags = {"leaves": [], "rooms": []}

    def draw(which):
        if not bags[which]:
            bags[which] = list(th[which]); rnd.shuffle(bags[which])
        return bags[which].pop()
    for i in rest:
        if not kinds_[i]:
            kinds_[i] = draw("leaves" if count[i] <= 1 else "rooms")
    pre = f"{name}: " if prefix else ""
    used: dict = {}
    names = []
    for k in kinds_:
        title = k[0].upper() + k[1:]
        used[title] = used.get(title, 0) + 1
        names.append(title)
    seen_n: dict = {}
    for i, t in enumerate(names):
        if used[t] > 1:
            seen_n[t] = seen_n.get(t, 0) + 1
            names[i] = f"{t} {seen_n[t]}"
    names = [pre + t for t in names]

    # door kinds: secret doors on loop links first (no room is reached only through one),
    # else on a dead-end room's only door (a hidden room); arches by theme; the rest doors
    kind_of = {}
    for d in doors:
        kind_of[(d[0], d[1], d[2])] = "arch" if rnd.random() < th["arch"] else "door"
    notes = []
    secret_pick = [d for d in doors if d[3]]
    rnd.shuffle(secret_pick)
    if len(secret_pick) < n_secret:
        dead = [d for d in doors if count[d[0]] == 1 and d[0] != 0]
        rnd.shuffle(dead)
        secret_pick += dead
    for d in secret_pick[:max(0, n_secret)]:
        kind_of[(d[0], d[1], d[2])] = "secret"
        notes.append({"at": _mid(d), "text": f"Secret door into {names[d[0]]} (DC 15 to find)."})
    plain = [d for d in doors if kind_of[(d[0], d[1], d[2])] == "door" and d[0] != 0]
    rnd.shuffle(plain)
    for d in plain[:max(0, n_locked)]:
        notes.append({"at": _mid(d), "text": f"Locked door into {names[d[0]]} (DC 15 to pick, DC 18 to force)."})
    trap_doors = plain[n_locked:]
    rnd.shuffle(trap_doors)
    # corridors, as simple pieces joined by archways
    pieces = _pieces(corridor, path_order)
    pname = "Tunnel" if theme == "mine" else "Corridor"
    owner = {s: i for i, p in enumerate(pieces) for s in p}
    floor = spec.get("floor") or th["floor"]
    cfloor = spec.get("corridor_floor") or th["corridor"]
    walls = spec.get("walls") or WALLS[theme]
    door_want = spec.get("door") or th["door"]
    out_rooms, props, lights = [], [], []
    for i, p in enumerate(pieces):
        d = {"name": f"{pre}{pname} {i + 1}" if len(pieces) > 1 else f"{pre}{pname}",
             "shape": [list(pt) for pt in outline(p)], "floor": cfloor, "label": False}
        if walls:
            d["walls"] = str(walls)
        arches, done = [], set()
        for s in sorted(p):
            for dx, dy in N4:
                t = (s[0] + dx, s[1] + dy)
                j = owner.get(t)
                if j is not None and j > i and (s, t) not in done:
                    a, b = _edge(s, t)
                    arches.append({"from": a, "to": b, "kind": "arch"}); done.add((s, t))
        if arches:
            d["doors"] = arches
        out_rooms.append(d)
    for i, sq in enumerate(rooms):
        d = {"name": names[i]}
        xs = [x for x, _ in sq]; ys = [y for _, y in sq]
        bx = (min(xs), min(ys), max(xs) + 1, max(ys) + 1)
        if len(sq) == (bx[2] - bx[0]) * (bx[3] - bx[1]):
            d["box"] = list(bx)
        else:
            d["shape"] = [list(pt) for pt in outline(sq)]
        d["floor"] = floor
        if walls:
            d["walls"] = str(walls)
        ops = []
        for dd in doors:
            if dd[0] != i:
                continue
            a, b = _edge(dd[1], dd[2])
            k = kind_of[(dd[0], dd[1], dd[2])]
            o = {"from": a, "to": b, "kind": k}
            if k == "door":
                o["want"] = "iron door" if kinds_[i] in ("cell", "oubliette", "treasure room") else door_want
            ops.append(o)
        if ops:
            d["doors"] = ops
        out_rooms.append(d)

    # furniture, stairs up in the entrance room, lights
    door_sq = {dd[1] for dd in doors}
    stairs_done = False
    for i, sq in enumerate(rooms):
        t = _rtype(kinds_[i])
        made = Made(t, names[i], floor, sq)
        f = Furnisher(made, inside, door_sq, set(), random.Random(f"{rnd.random()}"))
        if not stairs_done:
            # the way in: stairs up, in the entrance room if it has space, else the next room
            st = STAIRS[theme]
            for put in (lambda: f.against(st, 1, 3, sides=(entrance,), label="stairs up"),
                        lambda: f.against(st, 1, 3, label="stairs up"),
                        lambda: f.middle(st, 1, 3, margin=0, label="stairs up"),
                        lambda: f.against(st, 1, 2, label="stairs up")):
                if put() is not None:
                    stairs_done = True
                    break
        if spec.get("furnish", True) not in (False, "no", "none"):
            _furnish(theme, kinds_[i], f, rnd, len(sq))
            if RUBBLE[theme]:
                for _ in range(len(sq) // RUBBLE[theme]):
                    rub = "stone rubble" if theme == "mine" else "grey stone rubble"
                    if f.corner(rub) is None and f.against(rub) is None:
                        break
            # big rooms that came out bare get some of the theme's clutter by the walls
            want = len(sq) // 12 - len(f.props)
            for k in range(max(0, want)):
                c = CLUTTER[theme][k % len(CLUTTER[theme])]
                if f.corner(c) is None and f.against(c) is None:
                    break
            if len(sq) >= 12 and not any(p["want"] in ("candle", "lantern", "torch", "sconce") for p in f.props):
                f.corner(LIT[theme])
        props += f.props
    # a torch (or candle, or lantern) on the corridor wall every few squares
    lit = LIT[theme]
    rot = {"north": 0, "east": 90, "south": 180, "west": 270}
    for k, s in enumerate(path_order):
        if k % 7 != 3:
            continue
        side = next((sd for sd, (dx, dy) in STEP.items() if (s[0] + dx, s[1] + dy) not in corridor), None)
        if side:
            p = {"want": lit, "at": [s[0], s[1]], "size": [1, 1], "layer": 2}
            if rot[side]:
                p["rot"] = rot[side]
            props.append(p)
    # traps, each where it belongs: by a coffin, on a doorway, in a corridor or a room
    traps = list(th["traps"])
    coffins = [p for p in props if p["want"].endswith("sarcophagus")]
    rnd.shuffle(coffins)
    for k in range(max(0, n_traps)):
        where, text = traps[k % len(traps)]
        at = None
        if where == "coffin" and coffins:
            p = coffins.pop()
            at = [p["at"][0] + p["size"][0] / 2, p["at"][1] + p["size"][1] / 2]
        elif where == "door" and trap_doors:
            d = trap_doors.pop()
            at = _mid(d)
        elif where == "room" and len(rooms) > 1:
            sq = sorted(rooms[rnd.randrange(1, len(rooms))])
            x, y = sq[len(sq) // 2]
            at = [x + 0.5, y + 0.5]
        if at is None and corridor:
            x, y = rnd.choice(sorted(corridor))
            at = [x + 0.5, y + 0.5]
        if at is not None:
            notes.append({"at": at, "text": f"Trap: {text}."})
    return {"rooms": out_rooms, "props": [p for p in props if not p["want"].startswith("_")],
            "lights": lights, "notes": notes}


def _mid(d):
    (ax, ay), (bx, by) = d[1], d[2]
    return [(ax + bx) / 2 + 0.5, (ay + by) / 2 + 0.5]
