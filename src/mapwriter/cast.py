"""The casting sheet: choose once which picture answers each thing a map asks for.

The generators ask for a short list of things (an altar, a round table, an iron door), but a
big pack can hold hundreds of pictures for each word. `mapwriter cast` writes a local page with
the likeliest pictures for every request. Click the right ones and download
``mapwriter-picks.yaml``; from then on those choices win over any scoring. Like the asset
browser, the page stays on your computer and sends nothing anywhere.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from .assets import naming
from .assets.index import Index, cast_key
from .browse import _make_thumb, thumb_name

KIND_ORDER = ("wall", "door", "window", "floor", "prop")


def _generated(seeds: int = 2):
    """Scene data covering what the building and dungeon generators ask for."""
    from .places import building, dungeon
    for seed in range(seeds):
        for kind in building.kinds():
            for w, h in ((14, 12), (28, 20)):
                floors = ["cellar", "ground", "upper"] if (seed + w) % 4 == 0 else None
                b = {"name": "x", "kind": kind, "box": [2, 2, w + 2, h + 2], "path": "dirt path"}
                yield {"name": "x", "seed": seed, "grid": {"width": w + 4, "height": h + 4}, "ground": "grass",
                       "buildings": [{**b, **({"floors": floors} if floors else {})}]}
        for theme in dungeon.kinds():
            yield {"name": "x", "seed": seed, "grid": {"width": 40, "height": 30}, "ground": None,
                   "dungeons": [{"name": "x", "theme": theme, "box": [0, 0, 40, 30]}]}


def requests(scene_files=()) -> list[tuple[str, str, tuple | None]]:
    """Every (kind, words, size) that the given scenes ask for, or that the generators use when
    no scene is given. Worked out by planning against an empty index and listening."""
    from .places import BuildingError, floors
    from .plan import build
    from .scene import load_floors, parse
    scenes = []
    if scene_files:
        for f in scene_files:
            scenes += [sc for _, sc in load_floors(f)]
    else:
        for data in _generated():
            try:
                scenes += [parse(data, floor=n) for n in floors(data)]
            except (BuildingError, ValueError):
                continue                    # no place for the stairs in this one
    empty = Index([])
    empty.asked = []
    for sc in scenes:
        build(sc, empty)
    seen = {}
    for kind, want, size in empty.asked:
        if want:
            seen.setdefault((kind, cast_key(want, size)), (kind, str(want), tuple(size) if size else None))
    props = {cast_key(w) for k, w, _ in seen.values() if k == "prop"}
    out = [r for r in seen.values() if r[0] in KIND_ORDER
           and not (r[0] == "floor" and cast_key(r[1]) in props)]      # floors tried only because no prop matched
    return sorted(out, key=lambda r: (KIND_ORDER.index(r[0]), naming.want_words(r[1])[-1:], r[1], r[2] or ()))


def candidates(index: Index, kind: str, want: str, size, n: int) -> list:
    """The likeliest pictures, best first, with near-copies (Table_A1, Table_A2) shown once so
    the row holds real alternatives. Whatever MapWriter would use now always comes first."""
    now = index.pick(want, kind, size)
    rank = index.pack_rank()
    found = sorted(index._search(want, kind, size, None), key=lambda t: -t[0] + 0.5 * rank.get(t[1].pack, 99))
    out, families = [], set()
    chosen = index.cast_for(want, kind, size)
    for a in chosen + ([now] if now is not None else []) + [a for _s, a, _u in found]:
        fam = (a.pack, tuple(naming.words(os.path.splitext(a.name)[0])), tuple(a.footprint or ()))
        if a in out or (fam in families and a not in chosen):
            continue
        families.add(fam); out.append(a)
        if len(out) >= max(n, len(chosen)):
            break
    return out


def write_sheet(index: Index, asked, out_dir, per_row: int = 12, workers: int = 8) -> Path:
    """Write the page and its thumbnails. Returns the page's path."""
    from concurrent.futures import ThreadPoolExecutor
    out = Path(out_dir)
    (out / "thumbs").mkdir(parents=True, exist_ok=True)
    rows, used = [], {}
    for kind, want, size in asked:
        got = candidates(index, kind, want, size, per_row)
        used.update({a.id: a for a in got})
        now = index.pick(want, kind, size)
        rows.append({"kind": kind, "want": want, "key": cast_key(want, size), "size": list(size) if size else None,
                     "now": now.id if now else None, "art": [a.id for a in got]})
    with ThreadPoolExecutor(max(1, workers)) as ex:
        made = dict(zip(used, ex.map(lambda a: _make_thumb(a, out / "thumbs" / thumb_name(a)), used.values())))
    art = {i: {"name": a.name, "fp": a.footprint, "pack": a.pack, "thumb": f"thumbs/{thumb_name(a)}" if made[i] else None}
           for i, a in used.items()}
    picks: dict = {}
    for (kind, key), assets in index.casts.items():
        picks.setdefault(kind, {})[key] = [a.id for a in assets]
    # "<" is escaped so that no file name can close the script element
    data = "".join(f"const {n} = {json.dumps(v)};\n".replace("<", "\\u003c")
                   for n, v in (("ROWS", rows), ("ART", art), ("SAVED", picks)))
    p = out / "index.html"
    p.write_text(PAGE.replace("/*DATA*/", data), encoding="utf-8")
    return p


PAGE = r"""<!doctype html>
<html lang="en-GB">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MapWriter casting sheet</title>
<style>
:root { --bg:#f6f4ef; --panel:#fffdf8; --ink:#24211c; --muted:#6d665b; --line:#ddd6c8; --accent:#8a4b1f; --check:#e9e4da; }
@media (prefers-color-scheme: dark) { :root { --bg:#1b1a18; --panel:#252320; --ink:#ece6da; --muted:#a59d8f; --line:#3a3631; --accent:#e09a5c; --check:#3a3733; } }
* { box-sizing:border-box; }
body { margin:0; font:14px/1.45 system-ui, sans-serif; background:var(--bg); color:var(--ink); }
header { position:sticky; top:0; z-index:2; background:var(--panel); border-bottom:1px solid var(--line); padding:10px 16px; display:flex; flex-wrap:wrap; gap:8px 14px; align-items:center; }
h1 { font-size:16px; margin:0; } h2 { font-size:15px; margin:0; }
header p { margin:0; flex:1 1 300px; color:var(--muted); }
button, input { font:inherit; color:inherit; background:var(--bg); border:1px solid var(--line); border-radius:6px; padding:6px 10px; }
button { cursor:pointer; } #dl { background:var(--accent); color:var(--bg); border-color:var(--accent); }
section { padding:12px 16px; border-bottom:1px solid var(--line); }
.head { display:flex; gap:10px; align-items:baseline; margin-bottom:8px; } .head span { color:var(--muted); }
.row { display:grid; grid-template-columns:repeat(auto-fill, minmax(108px, 1fr)); gap:8px; }
.card { background:var(--panel); border:2px solid var(--line); padding:5px; text-align:left; min-width:0; }
.card[aria-pressed=true] { border-color:var(--accent); }
.pic { aspect-ratio:1; display:flex; align-items:center; justify-content:center; border-radius:4px; background:repeating-conic-gradient(var(--check) 0 25%, transparent 0 50%) 0 0/16px 16px; }
.pic img { max-width:100%; max-height:100%; }
.name { font-size:11px; color:var(--muted); overflow-wrap:anywhere; margin-top:4px; }
.now { font-size:11px; color:var(--accent); }
</style>
</head>
<body>
<header>
  <h1>Casting sheet</h1>
  <p>Click the picture to use for each thing. Click several and MapWriter varies between them. Anything you leave alone is picked as before.</p>
  <input id="q" type="search" placeholder="Filter, e.g. table" aria-label="Filter the list">
  <button id="dl">Download mapwriter-picks.yaml (<span id="n">0</span>)</button>
</header>
<main id="main"></main>
<script>
/*DATA*/
const KEY = "mapwriter-picks", BASE = JSON.stringify(SAVED);
let picks = JSON.parse(BASE);
try { const s = JSON.parse(localStorage.getItem(KEY) || "null"); if (s && s.base === BASE) picks = s.picks; } catch (e) {}
const $ = id => document.getElementById(id);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; return e; };
const chosen = r => (picks[r.kind] || {})[r.key] || [];
function count() { $("n").textContent = Object.values(picks).reduce((t, k) => t + Object.keys(k).length, 0); }
function toggle(r, id) {
  const now = chosen(r), next = now.includes(id) ? now.filter(x => x !== id) : [...now, id];
  picks[r.kind] = picks[r.kind] || {};
  if (next.length) picks[r.kind][r.key] = next; else delete picks[r.kind][r.key];
  try { localStorage.setItem(KEY, JSON.stringify({ base: BASE, picks })); } catch (e) {}
  count();
}
for (const r of ROWS) {
  const s = el("section"); s.dataset.words = (r.key + " " + r.kind).toLowerCase();
  const h = el("div", "head");
  h.append(el("h2", "", r.want), el("span", "", r.kind + (r.size ? `, ${r.size.join(" x ")} squares` : "") + (r.art.length ? "" : ": nothing in your packs matches")));
  const g = el("div", "row");
  for (const id of r.art) {
    const a = ART[id], b = el("button", "card"); b.title = id;
    const pic = el("div", "pic");
    if (a.thumb) { const im = el("img"); im.loading = "lazy"; im.alt = ""; im.src = a.thumb; pic.append(im); }
    b.append(pic, el("div", "name", a.name));
    if (id === r.now) b.append(el("div", "now", "used now"));
    b.setAttribute("aria-pressed", chosen(r).includes(id));
    b.addEventListener("click", () => { toggle(r, id); b.setAttribute("aria-pressed", chosen(r).includes(id)); });
    g.append(b);
  }
  s.append(h, g); $("main").append(s);
}
$("q").addEventListener("input", () => { const q = $("q").value.toLowerCase().trim(); for (const s of document.querySelectorAll("section")) s.hidden = !s.dataset.words.includes(q); });
$("dl").addEventListener("click", () => {
  const out = ["# Art chosen on the MapWriter casting sheet. Keep this file in the folder you run MapWriter from.", "# It names files in your own packs, so keep it private."];
  for (const [kind, m] of Object.entries(picks)) {
    if (!Object.keys(m).length) continue;
    out.push(`${kind}:`);
    for (const [k, ids] of Object.entries(m)) out.push(`  ${JSON.stringify(k)}: ${JSON.stringify(ids)}`);
  }
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([out.join("\n") + "\n"], { type: "text/yaml" }));
  a.download = "mapwriter-picks.yaml"; a.click();
});
count();
</script>
</body>
</html>
"""
