# MapWriter: notes for Claude

MapWriter turns a YAML scene file plus the user's own asset folders into painted battlemaps and Foundry `.dd2vtt` files. Python 3.10+, Pillow and PyYAML only. MIT licence. Owner: RLworkaccount (Robbie).

## Rules

- British spelling in prose, docs and user-facing messages. Code identifiers may stay as they are (`colour` is used in the scene format; `color` is accepted too).
- Never commit, bundle or upload third-party asset packs (Forgotten Adventures, 2-Minute Tabletop, etc.). The tool reads them in place. Test with the code-drawn starter pack (`mapwriter starter-pack`) or with lists of file names only (`tests/fa_names_sample.txt`).
- No Forgotten Adventures images in the repo or anywhere public, not even screenshots of maps made with FA art (Robbie, 23 Nov 2026). FA is for personal use only. Public pictures use the starter art, or 2-Minute Tabletop art (CC BY-NC 4.0) with a credit line.
- No AI-generated images anywhere in the project. Starter art is drawn in code (`src/mapwriter/testart.py`).
- No AI API calls or API keys in MapWriter (owner's rule, 26 Nov 2026). "Talk to it" features write briefs for the user's own assistant and read its reply back.
- No personal data in anything published: no local paths, machine names, addresses or campaign details in code, tests, docs or PR text.
- Plain, concrete writing in docs and messages.
- Think big when proposing features (Robbie's standing rule), then cut a sensible next milestone. See ROADMAP.md.

## Layout

```
src/mapwriter/
  assets/naming.py   file path -> words, footprint (WxH), kind
  assets/vocab.py    synonyms, light-source and rug words
  assets/index.py    Asset, Index (scan, save/load, search, pick, tags.yaml)
  assets/look.py     picture facts from pixels (fill, colours, ink, seamless tiles, likeness); no model, no network
  assets/packcheck.py  pack-check: guess px per square, flag vague names, write mapwriter-pack.yaml
  places/dungeon.py  v0.5 dungeon generator: box + theme -> rooms (some L/T), corridors (label: false pieces joined by arches), doors/secret doors, stairs, GM notes for locks and traps
  places/building.py v0.5 building generator: footprint + kind -> rooms, hallway, doors, windows, furniture, floors with lined-up stairs (expanded before parsing; scene.load_floors gives one Scene per floor)
  scene.py           YAML -> Scene dataclasses, with friendly SceneError messages
  scene-format.md    copy of docs/scene-format.md for installed copies (a test keeps them the same)
  keys.py            the keys each part of a scene takes; warns about misspelt ones
  geometry.py        merge walls, cut openings, reachability flood fill, outdoor Regions (rough outlines, path strips)
  plan.py            Scene + Index -> Plan (chosen art, placed props, walls, lights, warnings)
  render/canvas.py   Pillow canvas in grid squares, tiling, shadows, radial lights
  render/painter.py  Plan -> day/night images
  render/sketch.py   block plan PNG
  export/uvtt.py     .dd2vtt (Universal Battlemap Importer)
  export/keymap.py   GM key and wall/door/light check images
  cast.py            `mapwriter cast`: page to choose the art for each request -> mapwriter-picks.yaml, which beats scoring
  browse.py          `mapwriter browse`: local asset browser page (thumbnails, look-alikes, corrections -> tags.yaml)
  build.py           high-level steps used by the CLI
  cli.py             `mapwriter` command
  templates.py       tavern, shop, house, market, clearing layouts, plus generated manor, farmhouse, smithy, temple, guardhouse and crypt, prison, mine, dungeon (`mapwriter new`)
  talk.py            briefs for the user's own AI assistant and reading replies (describe, edit, apply); never calls an AI service
  yamlout.py         scene data -> readable YAML
  testart.py         starter pack drawn in code
examples/            tavern.yaml, chapel.yaml, market.yaml, garden-party.yaml, manor.yaml, inn.yaml, crypt.yaml (must render with the starter pack alone)
docs/                scene format, asset packs, describing maps to an AI
tests/               pytest; fast (about 1 s)
```

Everything after `plan.build` reads only the Plan, so the sketch, painting and exports always agree. Add new features at the Plan level first.

## Working on it

```bash
pip install -e ".[dev]"
pytest -q
mapwriter starter-pack /tmp/starter && mapwriter index /tmp/starter -o /tmp/i.json
mapwriter render examples/tavern.yaml -i /tmp/i.json -o /tmp/out
```

Look at the rendered images (scale them down first) before saying a visual change works. Rendering a 24 x 18 map at 140 px per square takes a few seconds; avoid Pillow MinFilter/MaxFilter with large kernels on full-size canvases (that made renders 10 times slower once).

## Format facts worth keeping

- Coordinates are grid squares, x right, y down. Openings sit on grid lines. Prop `at` is the top-left square; `rot` is clockwise, 0 = back to the north.
- FA: 200 px per square, wall strips are `*_Straight_Path.webp`, doors and windows are 1x1 images with the door drawn as a band across the middle.
- `.dd2vtt`: format 0.3, units in squares, walls as `line_of_sight` polylines with points at least 0.4 squares apart (the importer thins closer points), doors are `closed: true` portals, windows `closed: false`, arches are plain gaps. The importer sets light colour strength to 0.05 x intensity, so intensity is written x10; double doors are two portals; secret doors stay plain wall.
- `Image.radial_gradient` is about 181 (not 255) at the edge midpoints; the light sprite divides by the measured value.
