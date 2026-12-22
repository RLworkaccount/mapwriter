"""mapwriter command line.

    mapwriter starter-pack OUT_DIR          draw the free starter pack
    mapwriter pack-check FOLDER --write     look over a new pack, write mapwriter-pack.yaml
    mapwriter index FOLDER... -o index.json scan asset folders
    mapwriter look -i index.json            measure each picture, so picking goes by the art too
    mapwriter browse -o asset-browser       a local page to look through your packs and fix tags
    mapwriter cast                          choose once which art your maps use, on a local page
    mapwriter search "round table"          find assets by words
    mapwriter check scene.yaml              list problems with a scene
    mapwriter sketch scene.yaml             quick block plan (PNG)
    mapwriter render scene.yaml             painted maps, key, check, .dd2vtt
    mapwriter new tavern --options 3        layouts from a template, with a sheet to choose from
    mapwriter describe "a riverside mill"   write a brief for your AI assistant (no API key needed)
    mapwriter edit scene.yaml "wider hall"  write a brief for a change
    mapwriter apply reply.md                read the assistant's reply, check it, draw the options
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import __version__

DEFAULT_INDEX = "mapwriter-index.json"
DEFAULT_PICKS = "mapwriter-picks.yaml"


def _index_args(p):
    p.add_argument("-i", "--index", action="append", help=f"asset index file (default: {DEFAULT_INDEX}); repeat for several")
    p.add_argument("-t", "--tags", action="append", help="tags.yaml with your own tag corrections")
    p.add_argument("--picks", action="append", metavar="FILE",
                   help=f"art chosen on the casting sheet (default: {DEFAULT_PICKS} if it is here)")


def _load(args):
    from .build import load_index
    paths = args.index or [DEFAULT_INDEX]
    for p in paths:
        if not os.path.exists(p):
            sys.exit(f"No asset index at {p}. Make one first: mapwriter index <asset folder> -o {p}")
    tags = list(args.tags or [])
    if not tags and os.path.exists("tags.yaml"):
        tags = ["tags.yaml"]
    picks = list(getattr(args, "picks", None) or [])
    for p in picks:
        if not os.path.exists(p):
            sys.exit(f"No picks file at {p}. Make one with: mapwriter cast")
    if not picks and os.path.exists(DEFAULT_PICKS):
        picks = [DEFAULT_PICKS]
    return load_index(paths, tags, picks)


def cmd_starter(args):
    from .testart import build_pack
    n = build_pack(args.out)
    print(f"Drew {n} starter assets in {args.out}")


def cmd_index(args):
    from .assets.index import Index
    idx = Index.build(args.folders, read_sizes=not args.fast, split=args.packs)
    if os.path.exists(args.output):
        # Keep pictures already measured, so re-indexing only looks at new or changed files.
        try:
            old = {a.id: a for a in Index.load(args.output).assets}
        except Exception:
            old = {}
        for a in idx.assets:
            o = old.get(a.id)
            if o is not None and o.look:
                a.look = o.look
    if args.look:
        _say_looks(idx.add_looks(workers=args.workers, progress=_progress), None)
        _say_styles(idx)
    idx.save(args.output)
    kinds = ", ".join(f"{v} {k}" for k, v in idx.kinds().items())
    print(f"Indexed {len(idx.assets)} assets ({kinds}) -> {args.output}")
    for note in getattr(idx, "notes", []):
        print(f"Warning: {note}")
    if len(idx.pack_order) > 1:
        print("Packs, in the order they supply art (the first sets the style; change it with rank, style or "
              "fill_in in a mapwriter-pack.yaml):")
        for p in idx.pack_order:
            mine = [a for a in idx.assets if a.pack == p]
            tags = [f"style {mine[0].style}"] if mine and mine[0].style else []
            if mine and min(a.rank for a in mine) >= 90:
                tags.append("fill-in")
            print(f"  {p}: {len(mine)} pictures" + (f" ({', '.join(tags)})" if tags else ""))
    if not args.look:
        print(f"Tip: mapwriter look -i {args.output} measures each picture, so picking can go by what the art looks like.")


def _progress(done, total):
    print(f"  looked at {done} of {total}...", file=sys.stderr)


def _say_looks(r: dict, suggest_path):
    print(f"Looked at {r['measured']} picture(s); {r['looked']} in the index have been measured.")
    if r["floors"]:
        print(f"{len(r['floors'])} seamless picture(s) filed as props are now floor textures, for example:")
        for a in r["floors"][:5]:
            print(f"  - {a.id}")
    if r["guessed"]:
        print(f"Guessed a word for {len(r['guessed'])} file(s) with vague names, from the files they look like:")
        for a, word, d in r["guessed"][:12]:
            print(f"  - {a.id}: {word}")
        if len(r["guessed"]) > 12:
            print(f"  ... and {len(r['guessed']) - 12} more")
        if suggest_path:
            lines = ["# Words MapWriter guessed from the pictures. Check them, fix any that are wrong,",
                     "# then use this as your tags.yaml (or copy lines into it).", ""]
            for a, word, d in r["guessed"]:
                lines.append(f"{yaml_key(a.rel)}: [{word}]        # looks like the {word} files")
            Path(suggest_path).write_text("\n".join(lines) + "\n", encoding="utf-8")
            print(f"Wrote the guesses to {suggest_path} to check.")


def _say_styles(idx):
    from .assets.style import describe, mixed_packs
    for pack, a, sa, b, sb in mixed_packs(idx):
        print(f"Pack '{pack}' may be several packs: its folder '{a}' ({describe(sa)}) and folder '{b}' "
              f"({describe(sb)}) differ. Index it with --packs, or put a mapwriter-pack.yaml in each, "
              "so style matching can tell them apart.")
    styled = [(p, idx.styles.get(p)) for p in idx.pack_order if idx.styles.get(p)]
    if not styled:
        return
    print("Pack styles (props on average):")
    for p, st in styled:
        g = idx.style_gap(p)
        near = "" if p == idx.main or g is None else f"  [{'close to' if g < 18 else 'differs from'} {idx.main}]"
        print(f"  - {p}: {describe(st)}{near}")


def yaml_key(text: str) -> str:
    import json
    return json.dumps(text)


def cmd_browse(args):
    from .browse import write_browser
    idx = _load(args)
    mine = [a for a in idx.assets if not args.pack or a.pack in args.pack]
    if args.pack and not mine:
        sys.exit(f"No pack called {', '.join(args.pack)}. Packs are: {', '.join(idx.pack_order)}.")
    p = write_browser(idx, args.out, thumbs=not args.no_thumbs, workers=args.workers, packs=args.pack, progress=_progress)
    print(f"Asset browser: {p} ({len(mine)} pictures). Open it in your browser; it stays on this computer.")
    if sum(1 for a in mine if a.look) < len(mine):
        print("Tip: run mapwriter look first to add colours, look-alikes and guessed words to the page.")


def cmd_cast(args):
    from .cast import requests, write_sheet
    from .scene import SceneError
    idx = _load(args)
    try:
        asked = requests(args.scenes)
    except SceneError as e:
        sys.exit(f"Scene problem: {e}")
    p = write_sheet(idx, asked, args.out, per_row=args.options, workers=args.workers)
    print(f"Casting sheet: {p} ({len(asked)} things to choose art for). Open it in your browser; it stays on this computer.")
    print(f"Click the art you want, download {DEFAULT_PICKS}, and put it in the folder you run MapWriter from.")


def cmd_look(args):
    from .assets.index import Index
    paths = args.index or [DEFAULT_INDEX]
    for p in paths:
        if not os.path.exists(p):
            sys.exit(f"No asset index at {p}. Make one first: mapwriter index <asset folder> -o {p}")
    for p in paths:
        idx = Index.load(p)
        r = idx.add_looks(workers=args.workers, force=args.force, progress=_progress)
        idx.save(p)
        print(f"{p}:")
        _say_looks(r, args.suggest)
        _say_styles(idx)


def cmd_pack_check(args):
    from .assets.packcheck import check_pack
    r = check_pack(args.folder, write=args.write, credit=args.credit, look=not args.no_look)
    print(f"{r['pack']}: {r['files']} images ({', '.join(f'{v} {k}' for k, v in sorted(r['kinds'].items()))})")
    print(f"Pixels per square: {r['ppsq'] or 'unknown'} ({r['why']})")
    if r["style"]:
        st = r["style"]
        print(f"Style: black ink {st['ink']:.0%}, colour strength {st['sat']:.0%}, brightness {st['bright']:.0%}, "
              f"soft shadow {st['soft']:.0%} (props on average)")
    if r["floors"]:
        print(f"{len(r['floors'])} seamless picture(s) outside a textures folder will be used as floors, for example:")
        for v in r["floors"][:5]:
            print(f"  - {v}")
    if r["vague"]:
        print(f"{len(r['vague'])} file(s) with names that say too little; give them words in tags.yaml:")
        guesses = dict(r["guessed"])
        for v in r["vague"]:
            print(f"  - {v}" + (f"  (looks like: {guesses[v]})" if v in guesses else ""))
    if r["manifest"]:
        print(f"Wrote {r['manifest']}. Check it, then run: mapwriter index \"{args.folder}\"")
    elif args.write:
        print("The pack already has a mapwriter-pack.yaml; left it alone.")


def cmd_search(args):
    idx = _load(args)
    kind = None if args.kind == "any" else args.kind
    size = tuple(map(float, args.size.lower().split("x"))) if args.size else None
    if args.like:
        base = idx.get(args.words)
        if base is None:
            sys.exit(f"No asset file called '{args.words}'.")
        if not base.look:
            sys.exit(f"{base.name} has not been measured yet. Run: mapwriter look")
        res = idx.look_alikes(base, limit=args.limit, kind=None if args.kind in ("prop", "any") else kind)
    else:
        res = idx.search(args.words, kind, size, limit=args.limit)
    if not res:
        print(f"Nothing matches '{args.words}' (kind: {args.kind}).")
        return
    for s, a in res:
        fp = "x".join(map(str, a.footprint)) if a.footprint else "?"
        seen = ",".join(a.look.get("colours", [])) if a.look else ""
        guess = f"  (looks like: {', '.join(a.guessed)})" if a.guessed else ""
        print(f"{s:5.1f}  {fp:>5}  {a.kind:7} {seen:12} {a.id}{guess}")


def _plans(args):
    """(floor, plan) for each floor of the scene; most scenes have only the ground floor."""
    from .build import plans_for
    from .scene import SceneError
    try:
        return plans_for(args.scene, _load(args))
    except SceneError as e:
        sys.exit(f"Scene problem: {e}")


def _floor_head(floor, plans):
    if len(plans) > 1:
        from .places import floor_title
        print(f"== {floor_title(floor)}")


def _report(plan):
    if plan.warnings:
        print(f"{len(plan.warnings)} thing(s) to look at:")
        for w in plan.warnings:
            print(f"  - {w}")
    else:
        print("No problems found.")
    if plan.notes:
        print("Art that isn't quite what was asked for (choose your own with: mapwriter cast <scene>):")
        for n in plan.notes[:8]:
            print(f"  - {n}")
        if len(plan.notes) > 8:
            print(f"  ... and {len(plan.notes) - 8} more")


def cmd_check(args):
    plans = _plans(args)
    for floor, plan in plans:
        _floor_head(floor, plans)
        sc = plan.scene
        found = sum(1 for p in plan.props if p.asset is not None)
        print(f"{sc.name}: {sc.width} x {sc.height} squares, {len(sc.rooms)} rooms, {len(plan.openings)} openings, "
              f"{len(plan.props)} props ({found} with art), {len(plan.lights)} lights")
        if args.verbose:
            from .plan import picks
            for kind, want, a in picks(plan):
                if kind != "prop":
                    print(f"  {kind:7} {want:24} {a.id if a else '(no art)'}")
            for p in plan.props:
                print(f"  {p.want:24} {str(p.box):28} {p.asset.id if p.asset else '(no art)'}")
        _report(plan)


def cmd_sketch(args):
    from .build import write_sketch
    plans = _plans(args)
    for floor, plan in plans:
        _floor_head(floor, plans)
        p = write_sketch(plan, args.out, args.px, rings=not args.no_light_rings)
        print(f"Sketch: {p}")
        _report(plan)


def cmd_render(args):
    from .build import render_all, write_sketch
    plans = _plans(args)
    for floor, plan in plans:
        if args.unlit and "unlit" not in plan.scene.versions:
            plan.scene.versions.append("unlit")
            plan.scene.ambient["unlit"] = (255, 255, 255)
        _floor_head(floor, plans)
        out = render_all(plan, args.out, args.format, args.quality, not args.no_foundry)
        write_sketch(plan, args.out)
        for k, v in out.items():
            if k != "counts":
                print(f"{k:16} {v}")
        if "counts" in out:
            c = out["counts"]
            print(f"Foundry export: {c['walls']} walls, {c['portals']} doors/windows, {c['lights']} lights")
        _report(plan)


def _maybe_index(args):
    paths = args.index or [DEFAULT_INDEX]
    if all(os.path.exists(p) for p in paths):
        return _load(args)
    print(f"(No asset index at {paths[0]}: carrying on without one. Make one with: mapwriter index <asset folder>)", file=sys.stderr)
    return None


def _say_problems(problems: dict):
    for f, ps in problems.items():
        print(f"{f}: {'no problems' if not ps else f'{len(ps)} thing(s) to look at'}")
        for w in ps:
            print(f"  - {w}")


def cmd_new(args):
    from . import templates
    from .build import slug
    from .talk import write_options
    w = h = None
    if args.size:
        try:
            w, h = (int(v) for v in args.size.lower().split("x"))
        except ValueError:
            sys.exit("--size should look like 24x18")
    try:
        datas = [templates.make(args.template, i, args.seed, w, h, args.name) for i in range(args.options)]
    except ValueError as e:
        sys.exit(str(e))
    stem = args.stem or slug(args.template)
    header = (f"Made by: mapwriter new {args.template} (layout {{}} of {args.options}, seed {args.seed}).\n"
              "Edit freely: change sizes, move props, add notes. Check with: mapwriter check <this file>")
    scenes = [("", d) for d in datas]
    idx = _maybe_index(args)
    res = write_options(scenes, idx, args.out, stem, None)
    for i, (p, d) in enumerate(zip(res["files"], datas)):
        from .yamlout import dump
        p.write_text(dump(d, header.replace("{}", "ABCDEFGH"[i] if args.options > 1 else "1")), encoding="utf-8")
        print(f"Layout {'ABCDEFGH'[i]}: {p}")
    if res["sheet"]:
        print(f"Side by side: {res['sheet']}")
    _say_problems(res["problems"])


def cmd_expand(args):
    import yaml
    from .places import BuildingError, expand, floor_title, floors
    from .yamlout import dump
    src = Path(args.scene)
    try:
        data = yaml.safe_load(src.read_text(encoding="utf-8"))
        names = floors(data)
        outs = [(n, expand(data, n)) for n in names]
    except (yaml.YAMLError, BuildingError) as e:
        sys.exit(f"{src.name}: {e}")
    if outs[0][1] is data:
        print(f"{src.name} has no buildings: or dungeons: to expand; nothing to do.")
        return
    for n, out in outs:
        if args.output and len(outs) == 1:
            dest = Path(args.output)
        else:
            base = Path(args.output).with_suffix("") if args.output else src.with_name(src.stem)
            dest = base.with_name(base.name + ("" if n == "ground" else "-" + n.replace(" ", "-")) +
                                  ("-expanded.yaml" if not args.output else ".yaml"))
        note = "" if len(outs) == 1 else f" This is the {floor_title(n).lower()}."
        dest.write_text(dump(out, f"Expanded from {src.name} by mapwriter expand: the buildings and dungeons are written out as\n"
                                  f"plain rooms, props and lights, to edit by hand.{note}"), encoding="utf-8")
        print(f"Wrote {dest} ({len(out.get('rooms', []))} rooms, {len(out.get('props', []))} props)")


def _write_brief(text, args, default_name):
    if args.print:
        print(text)
        return
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    p = out / default_name
    p.write_text(text, encoding="utf-8")
    print(f"Brief: {p}")
    print("Give it to your AI assistant (paste it into a chat, or attach the file).")
    print(f"Save its whole reply as a text file, then run: mapwriter apply <reply file> -o {args.out}"
          + (f" --edit {args.scene}" if getattr(args, "scene", None) else ""))


def cmd_describe(args):
    from .talk import describe_brief
    text = describe_brief(args.request, _maybe_index(args), args.options, args.template)
    _write_brief(text, args, "brief.md")


def cmd_edit(args):
    from .talk import edit_brief
    if not os.path.exists(args.scene):
        sys.exit(f"No scene file at {args.scene}")
    text = edit_brief(args.scene, args.request, _maybe_index(args))
    _write_brief(text, args, "edit-brief.md")


def cmd_apply(args):
    from .build import slug
    from .scene import SceneError
    from .talk import scenes_in_reply, write_options, fix_brief, apply_edit
    reply = Path(args.reply).read_text(encoding="utf-8")
    idx = _load(args)
    if args.edit:
        try:
            r = apply_edit(reply, args.edit, idx, args.out)
        except SceneError as e:
            sys.exit(str(e))
        print(f"Saved the new version to {r['scene']} (the old one is {r['previous']}).")
        print(f"{len(r['changed_lines'])} line(s) changed.")
        if r["sheet"]:
            print(f"Before and after: {r['sheet']}")
        _say_problems({str(r["scene"]): r["problems"]})
        return
    found = scenes_in_reply(reply)
    for text, data, err in found:
        if err:
            print(f"Skipped a block that is {err}")
    scenes = [(t, d) for t, d, e in found if d is not None]
    if not scenes:
        sys.exit("No scene files found in the reply. They should be in ```yaml blocks.")
    stem = args.stem or slug(str(scenes[0][1].get("name", "map")))
    res = write_options(scenes, idx, args.out, stem, keep_text=True)
    for p in res["files"]:
        print(f"Scene: {p}")
    if res["sheet"]:
        print(f"Side by side: {res['sheet']}")
    _say_problems(res["problems"])
    fb = fix_brief(res["problems"])
    if fb:
        q = Path(args.out) / "fix-brief.md"
        q.write_text(fb, encoding="utf-8")
        print(f"To have the assistant fix them, give it {q}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="mapwriter", description="Battlemaps from your own asset packs and a plain scene file.")
    ap.add_argument("--version", action="version", version=f"mapwriter {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("starter-pack", help="draw the free starter asset pack"); p.add_argument("out"); p.set_defaults(fn=cmd_starter)

    p = sub.add_parser("index", help="scan asset folders into an index file")
    p.add_argument("folders", nargs="+"); p.add_argument("-o", "--output", default=DEFAULT_INDEX)
    p.add_argument("--fast", action="store_true", help="skip reading image sizes")
    p.add_argument("--packs", action="store_true", help="each top-level sub-folder is a pack of its own "
                   "(for a folder that holds several packs side by side)")
    p.add_argument("--look", action="store_true", help="also measure each picture (same as running mapwriter look after)")
    p.add_argument("--workers", type=int, default=8, help="pictures to read at once")
    p.set_defaults(fn=cmd_index)

    p = sub.add_parser("browse", help="write a local page for looking through your packs and correcting tags")
    _index_args(p); p.add_argument("-o", "--out", default="asset-browser", help="folder for the page and thumbnails")
    p.add_argument("--no-thumbs", action="store_true", help="show the original files instead of small copies (slower page)")
    p.add_argument("--pack", action="append", help="only this pack; repeat for several")
    p.add_argument("--workers", type=int, default=8, help="thumbnails to make at once")
    p.set_defaults(fn=cmd_browse)

    p = sub.add_parser("cast", help="write a local page for choosing the art behind each thing a map asks for")
    p.add_argument("scenes", nargs="*", help="scene files to cast (default: everything the building and dungeon generators use)")
    _index_args(p); p.add_argument("-o", "--out", default="casting", help="folder for the page and thumbnails")
    p.add_argument("-n", "--options", type=int, default=12, help="how many pictures to offer for each thing (default 12)")
    p.add_argument("--workers", type=int, default=8, help="thumbnails to make at once")
    p.set_defaults(fn=cmd_cast)

    p = sub.add_parser("look", help="measure each picture in an index: shape, colours, style, seamless tiles")
    p.add_argument("-i", "--index", action="append", help=f"asset index file to update (default: {DEFAULT_INDEX})")
    p.add_argument("--workers", type=int, default=8, help="pictures to read at once")
    p.add_argument("--force", action="store_true", help="measure every picture again, not only new or changed ones")
    p.add_argument("--suggest", metavar="FILE", help="write the words guessed for vague file names to a tags.yaml to check")
    p.set_defaults(fn=cmd_look)

    p = sub.add_parser("pack-check", help="look over a new asset pack and guess its settings")
    p.add_argument("folder"); p.add_argument("-w", "--write", action="store_true", help="write a starter mapwriter-pack.yaml")
    p.add_argument("--credit", help="credit line to put in the pack's yaml, e.g. \"2-Minute Tabletop, CC BY-NC 4.0\"")
    p.add_argument("--no-look", action="store_true", help="skip measuring the pictures (faster on a huge pack)")
    p.set_defaults(fn=cmd_pack_check)

    p = sub.add_parser("search", help="find assets by words"); p.add_argument("words")
    p.add_argument("-k", "--kind", default="prop", choices=["prop", "floor", "wall", "door", "window", "overlay", "roof", "effect", "any"])
    p.add_argument("-s", "--size", help="wanted footprint, e.g. 2x1"); p.add_argument("-n", "--limit", type=int, default=12)
    p.add_argument("--like", action="store_true", help="treat WORDS as a file name and list art that looks like it")
    _index_args(p); p.set_defaults(fn=cmd_search)

    p = sub.add_parser("check", help="check a scene file for problems"); p.add_argument("scene")
    p.add_argument("-v", "--verbose", action="store_true"); _index_args(p); p.set_defaults(fn=cmd_check)

    p = sub.add_parser("sketch", help="draw a quick block plan"); p.add_argument("scene")
    p.add_argument("-o", "--out", default="out"); p.add_argument("--px", type=int, default=48)
    p.add_argument("--no-light-rings", action="store_true", help="leave out the circles showing how far lights reach")
    _index_args(p); p.set_defaults(fn=cmd_sketch)

    p = sub.add_parser("render", help="paint the map and write all exports"); p.add_argument("scene")
    p.add_argument("-o", "--out", default="out"); p.add_argument("-f", "--format", default="webp", choices=["webp", "png", "jpg"])
    p.add_argument("-q", "--quality", type=int, default=88); p.add_argument("--no-foundry", action="store_true")
    p.add_argument("--unlit", action="store_true", help="also write a version with no light painted in, for Foundry to light")
    _index_args(p); p.set_defaults(fn=cmd_render)

    p = sub.add_parser("new", help="make layouts from a template (tavern, shop, house, market, clearing, "
                                   "manor, farmhouse, smithy, temple, guardhouse, crypt, prison, mine, dungeon)")
    p.add_argument("template"); p.add_argument("-o", "--out", default="scenes")
    p.add_argument("-n", "--options", type=int, default=3, choices=range(1, 9), metavar="N", help="how many layouts (default 3)")
    p.add_argument("--seed", type=int, default=1, help="change for different details")
    p.add_argument("--size", help="map size in squares, e.g. 24x18"); p.add_argument("--name", help="map name")
    p.add_argument("--stem", help="file name start (default: the template name)")
    _index_args(p); p.set_defaults(fn=cmd_new)

    p = sub.add_parser("expand", help="write a scene's generated buildings and dungeons out as plain rooms and props to edit")
    p.add_argument("scene"); p.add_argument("-o", "--output", help="file to write (default: <scene>-expanded.yaml)")
    p.set_defaults(fn=cmd_expand)

    p = sub.add_parser("describe", help="write a brief for your AI assistant to turn a description into scene files")
    p.add_argument("request", help="the map in your own words")
    p.add_argument("-o", "--out", default="scenes"); p.add_argument("-n", "--options", type=int, default=3)
    p.add_argument("--template", help="start from this template (default: guessed from the words)")
    p.add_argument("--print", action="store_true", help="print the brief instead of writing brief.md")
    _index_args(p); p.set_defaults(fn=cmd_describe)

    p = sub.add_parser("edit", help="write a brief for your AI assistant to change a scene file")
    p.add_argument("scene"); p.add_argument("request", help="the change in your own words")
    p.add_argument("-o", "--out", default="scenes"); p.add_argument("--print", action="store_true")
    _index_args(p); p.set_defaults(fn=cmd_edit)

    p = sub.add_parser("apply", help="read an assistant's reply: save, check and sketch the scenes in it")
    p.add_argument("reply"); p.add_argument("-o", "--out", default="scenes")
    p.add_argument("--edit", metavar="SCENE", help="the reply is a change to this scene file: save it as the new version")
    p.add_argument("--stem", help="file name start (default: from the map name)")
    _index_args(p); p.set_defaults(fn=cmd_apply)

    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
