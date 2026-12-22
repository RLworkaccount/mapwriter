# Roadmap

The aim: a map studio you talk to. Describe a place, pick from a few layouts, edit it in words, and get maps that are ready to play in Foundry, drawn from whatever asset packs you own.

| Version | Theme | What it adds |
|---|---|---|
| **v0.1** | Foundations (done) | Asset index with FA and generic naming, scene files, checks, sketch, painter with day and night lighting, GM key, check image, `.dd2vtt` export, starter art, tests |
| **v0.2** | Outdoors (in progress) | Areas with soft edges, paths along a line, water with banks, scatter rules (trees, rocks, flowers, clutter by density), 2-Minute Tabletop adapter, market and garden scenes |
| **v0.3** | Talk to it (in progress) | Templates (tavern, shop, house, market square, clearing) with three layouts to choose from, `describe` and `edit` briefs for the AI assistant you already use (no API key), `apply` to check and sketch the replies |
| **v0.4** | Any pack (done) | Picture-based tagging for packs with vague names, style matching so mixed packs look consistent, an asset browser page |
| **v0.5** | Whole places (in progress) | Generators for buildings with sensible room layouts, multi-storey houses with aligned stairs, dungeons, caves, villages |
| v0.6 | Ready to play | Full Foundry scenes: levels, map notes linked to journal entries, ambient sounds, starting tokens; story-aware GM keys made from an adventure document |
| v0.7 | Everywhere | Local web editor with drag and drop, MCP server so any assistant can drive MapWriter, Dungeondraft export, Owlbear Rodeo and print-ready PDF |
| Stretch | Animated maps | Flickering lights, moving water and drifting particles as short loops |

## v0.2 plan: Outdoors

The long view for outdoor maps: organic ground with rough soft edges, roads and tracks along a line, rivers and ponds with banks, woods and markets filled by scatter rules, then hills and cliffs, bridges and fords, trees that block sight in Foundry, season and weather versions of one map (summer, autumn, snow), and buildings dropped into an outdoor scene.

v0.2 cuts that to the parts every outdoor map needs, in this order. Each lands at the Plan level first, so the sketch, painting and exports agree.

1. **Areas with soft, rough edges** (done): any-angle outlines, circles, `rough` and `smooth` edges.
2. **Paths along a line** (done): `paths:` with points, width, curves and wandering edges.
3. **Water with banks** (done): ponds and rivers as areas or paths, a bank strip round them, deeper colour in the middle and a light shoreline.
4. **Scatter rules with clustering** (first slice done): `scatter:` fills an area, a room or the whole map with trees, rocks, flowers or clutter by density or count, in clumps, keeping off paths, water and furniture. The same code gives "a pile of crates" in a room.
5. **2-Minute Tabletop adapter** (done, tried on four free 2MT packs on 26 Nov 2026: DPI folders, sized textures and `Category - Item` names): `mapwriter pack-check` guesses any pack's pixels per square, flags vague names and writes its `mapwriter-pack.yaml`; a pack's `credit:` line is written next to every map that uses its art.
6. **Outdoor starter art and test scenes** (done): rocks, bushes, flowers, water, a well and a cart, plus a market and a garden-party scene that render with the starter pack alone.
7. **Tried on the full Forgotten Adventures Core pack** (done, 26 Nov 2026): outdoor words now find plain outdoor art (dirt for paths, green trees and bushes, whole crates), scatter keeps one family of art, canopies stay off buildings and furniture, and a fill-in pack supplies what the main pack lacks.

Later: hills and cliffs, bridges and fords, sight-blocking trees, seasons.

## v0.3 plan: Talk to it

The long view: a map studio you talk to. Say "a smugglers' cove with a sea cave", see three layouts, say "move the jetty north and add fog", and watch the sketch change, with the assistant reading MapWriter's warnings and fixing its own mistakes. It works with whatever assistant you already use, needs no API key and sends nothing anywhere by itself. Later it learns your table's taste (how cluttered, how big rooms run), keeps a history of versions to step back through, and talks to the web editor and the MCP server in v0.7.

v0.3 cuts that to:

1. **Templates** (done): `mapwriter new tavern|shop|house|market|clearing` lays out a scene from a size and a seed, three layout families each, with chairs set at tables, bars with stools, clutter piled in store rooms. Every option renders with the starter pack alone and no warnings.
2. **Briefs** (done): `mapwriter describe "..."` and `mapwriter edit scene.yaml "..."` write a brief for the user's own assistant: the request, layout rules, the words the user's packs use, a starting template and the scene format.
3. **Replies** (done): `mapwriter apply reply.md` saves every scene in the reply, checks each against the packs, draws them side by side and writes a fix-up brief for any problems. `--edit` saves a change and keeps the previous version with a before-and-after sketch.
4. **Leftover v0.1 gaps** (done): layered base and top pieces, fainter light rings in the sketch, and Foundry importer fixes (double doors, light colour strength, secret doors).

Also in v0.3 (26 Nov 2026): per-room and per-wall art (`walls:` on a room, `style:` on a free wall), glass, fence and railing walls that block movement but not sight or light, hedge walls drawn a square thick that block sight in Foundry, and free walls given as a run of `points`.

Later in v0.3 or after: more templates (temple, guard post, cave mouth, ship deck), a template-aware `describe` that fills a template's options from the description, and an MCP server so assistants call MapWriter directly (v0.7).

## v0.4 plan: Any pack

The long view: point MapWriter at any folder of battlemap art, however it is named, and it understands it. It knows what each picture is, how big it really is, which artist's style it is in, and which pieces from different packs sit well together, so a map mixing three packs looks like one artist drew it. You browse and fix your whole library on one page, and MapWriter learns from your fixes. All of it runs on your own computer from the pixels, with no AI service and no key. An optional small offline model could come later for packs that defeat plain measurements, but only if the measurements fall short.

v0.4 cuts that to three pull requests:

1. **Picture facts and picking by them** (done, PR #12): `mapwriter look` measures every picture (fill, solidity, colours, black ink, brightness, colour strength, soft shadow, seamless tiling, a fingerprint). Picking drops art that looks unlike the files named for the thing (no handcart for `apple`), reads colours from the picture, gives vague file names a guessed word from their look-alikes, and treats seamless pictures as floors. `pack-check` reports all of this for a new pack.
2. **Style matching** (done): a style profile for each pack (ink, colour strength, brightness, shadow, resolution). When several packs could supply a piece, the one closest to the map's main style wins, and an optional `match_style: true` gently grades mixed-in art (colour strength, brightness, shadow) towards the main pack at paint time.
3. **Asset browser page** (done): `mapwriter browse` writes a local HTML page of thumbnails (kept on your computer, never uploaded) to search by words, kind, pack and colour, see each pack's style and the art that looks most alike, check guessed words, and mark corrections that download as a `tags.yaml`.

Tried on the full Forgotten Adventures Core pack (27 Nov 2026, about 149,000 pictures: looks take under 3 minutes, thumbnails under 4). Fixes from that run: one pack per sub-folder (`--packs`, nested pack files, `skip:`), finished maps and demo sheets left out, signs and trophies ranked below the thing, smaller trees when big ones don't fit, stronger grading with outlines, a smaller index file.

Later: showing in the browser what a scene's words would pick, real visible size from the drawn part (a 1x1 file with a tiny cup in it), near-copy grouping so scatter varies more, learning from your corrections, and the optional offline model.

## v0.5 plan: Whole places

The long view: ask for "a two-storey manor with a cellar", "a goblin warren on three levels", "a sea cave with a smugglers' jetty" or "a hamlet of six houses round a green", and get the whole place. Every room is a sensible size and in a sensible spot, every floor lines up with the one below, each level is its own map and Foundry scene, and it is all drawn from your own packs. Generators write ordinary scene data, so anything they make can be re-rolled with a seed, edited by hand, or changed by asking your assistant. Later, places link up: a dungeon under the manor's cellar, a village whose houses open into their own interior maps, castles and towers built from the same pieces.

v0.5 cuts that to five pull requests, in this order:

1. **Buildings** (done, PR #16): `buildings:` in a scene, with a footprint and a kind (house, farmhouse, manor, tavern, shop, smithy, temple, guardhouse) or a list of rooms. MapWriter cuts the footprint into rooms of sensible sizes, public rooms by the front door and private ones at the back, adds a hallway in big buildings, places doors along a tree from the entrance so nobody walks through a bedroom, puts windows on outer walls and furnishes each room for its use. Many layouts are tried and the most sensible kept. `mapwriter new manor` (and farmhouse, smithy, temple, guardhouse) and `mapwriter expand` to write a building out as plain rooms. New starter art: anvil, forge, desk, wardrobe, weapon rack.
2. **Storeys** (done, PR #18): `floors:` on a building (cellar, ground, upper floors, attic) on the same walls, with stairs in the same squares on each floor, bedrooms upstairs, store rooms and a wine cellar below, and one map and Foundry file per floor from `render`. Room names go in the right place on L and T shapes. L- and T-shaped footprints move to the dungeon step, which needs rooms of any shape anyway.
   Between steps 2 and 3, a round of fixes from trying buildings with a full Forgotten Adventures pack: cells and bedrooms that open off the guard room or a passage rather than off each other, rows of single beds in barracks, a bar with shelves and a keeper's lane, pews by the altar, a pantry by the kitchen, lanterns hung in big rooms, scattered props and tree canopies kept clear of walls; art picks that skip wrecked, grim and look-alike art and prefer lit fireplaces; finished maps no longer indexed as floors; and pack settings (`style`, `rank`, `fill_in`) for whole folders, so a map sticks to one artist's style.
3. **Dungeons** (done, PR #23): `dungeons:` in a scene, with a box and a theme (crypt, prison, mine, dungeon). Rooms of several sizes, some L- and T-shaped, joined by one-square corridors along a tree plus a few loops; doors, arches and secret doors; stairs up in the entrance room; locked doors, secret doors and traps as numbered GM notes; rooms named and furnished for the theme. New starter art: sarcophagus, statue, pillar, bones, rubble, minecart, wall torch, rough stone floor. L- and T-shaped building footprints come with villages, which need them for farmsteads and inns round a yard.
   Between steps 3 and 4, a fix round from a fresh review (December 2026): `mapwriter cast`, a page to choose the art for each request once per pack; warnings for misspelt keys, overlapping rooms and furniture in walls or doorways; scene mistakes that always say where they are; inns with a guest corridor, so nobody walks through a bedroom; the whole scene guide in the AI brief of an installed copy; and an unlit version for Foundry's own lights.
4. **Caves**: rough rock walls from noise and smoothing, winding passages, chambers and pools, exported as wall lines Foundry can use.
5. **Villages**: plots along roads and round a green, filled with buildings from step 1 plus yards, fences, wells and gardens; one overview map, and each building as its own interior map.

Later: castles and keeps, towers, ships, linked places (stairs from a cellar into a dungeon), and a building's roof as an overlay for the outside view.

## Known gaps in v0.1

- Indoor scenes only: no scatter, no curved or diagonal walls.
- Wall corners are plain overlaps; FA corner pieces aren't used yet.
- Lights are clipped to their room's outline, not traced against walls, so a light only spills through a door in Foundry, not in the baked image.
- Props are placed on whole squares when auto-placed; no clustering ("a pile of crates") yet.
- Layered assets: base and top pieces are now paired by name (v0.3). FA's own fireplace and other layered names still need a check against the full pack.
- `.dd2vtt` export is checked against the format and against the Universal Battlemap Importer's code (6.1, Foundry v14), but each importer version should be spot-checked. The importer has no secret doors, and brings windows in as walls that only let sight through from within 10 ft.
