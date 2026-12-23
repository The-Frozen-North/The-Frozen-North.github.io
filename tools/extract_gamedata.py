"""Pull everything the site needs out of a Neverwinter Nights: EE install and into gamedata/.

Only needed when the game itself updates (or gamedata/ goes missing). The GitHub Action never runs
this, because it has no copy of the game. Everyday builds only use what is already in gamedata/.

    python tools/extract_gamedata.py "E:/SteamLibrary/steamapps/common/Neverwinter Nights"
"""
import gzip
import io
import json
import re
import sys
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

from nwnres import ResMan, load_gff, load_plt, load_tlk, parse_2da

OUT = Path(__file__).resolve().parent.parent / "gamedata"

TABLES = """appearance armor baseitems classes creaturesize disease doortypes feat gender genericdoors
itempropdef itemprops itemvalue loadscreens parts_chest placeables poison portraits racialtypes ranges
skills spells spellschools traps""".split()

PALETTES = ["pal_armor01", "pal_armor02", "pal_cloth01", "pal_leath01", "pal_skin01", "pal_hair01", "pal_tattoo01"]


def write_json(name, data):
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    (OUT / name).write_bytes(gzip.compress(raw, 9, mtime=0))
    print(f"{name}: {len(data)} entries")


def unfold_loadscreen(im):
    """Loading screens are one wide picture cut into two overlapping halves to fit a square texture.

    The left half is at the bottom and the right half at the top. Join them, then trim the gold frame.
    """
    im = im.convert("RGB")
    if im.width != im.height:
        return im
    if im.width != 512:
        im = im.resize((512, 512), Image.LANCZOS)
    wide = Image.new("RGB", (800, 256))
    wide.paste(im.crop((0, 0, 512, 256)), (288, 0))
    wide.paste(im.crop((0, 256, 512, 512)), (0, 0))
    return wide.crop((36, 5, 766, 250))


def pack(name, files):
    n = 0
    with zipfile.ZipFile(OUT / name, "w", zipfile.ZIP_STORED) as z:
        for fn, data in files:
            z.writestr(zipfile.ZipInfo(fn), data)
            n += 1
    print(f"{name}: {n} files, {(OUT / name).stat().st_size / 1e6:.1f} MB")


def encode(img, fmt, **kw):
    b = io.BytesIO()
    img.save(b, fmt, **kw)
    return b.getvalue()


def main(root):
    rm = ResMan(root)
    OUT.mkdir(exist_ok=True)
    (OUT / "2da").mkdir(exist_ok=True)

    tables = set(TABLES) | {n for n in rm.names("2da") if n.startswith("iprp_")}
    # class tables (attack bonus, saves) are named by classes.2da
    for row in parse_2da(rm.get("classes", "2da")):
        for col in ("attackbonustable", "savingthrowtable"):
            if row.get(col):
                tables.add(row[col].lower())
    for t in sorted(tables):
        d = rm.get(t, "2da")
        if d:
            (OUT / "2da" / f"{t}.2da").write_bytes(d)

    tlk = load_tlk((Path(root) / "lang/en/data/dialog.tlk").read_bytes())
    write_json("strings.json.gz", tlk)

    # Stock blueprints. The module refers to plenty of these by name without shipping its own copy.
    blueprints = {}
    for ext in ("uti", "utc", "utp", "utd", "utm"):
        found = {}
        for n in rm.names(ext):
            try:
                g = load_gff(rm.get(n, ext))
            except Exception as e:  # a few shipped files are malformed
                print("skip", n, ext, e)
                continue
            for k in [k for k in g if re.match(r"Script|On[A-Z]|BodyPart|Comment|PaletteID", k)]:
                del g[k]
            found[n] = g
        blueprints[ext] = found
    write_json("blueprints.json.gz", blueprints)

    # Tilesets: only what is needed to draw a minimap
    tilesets, minimaps = {}, set()
    for n in rm.names("set"):
        text = rm.get(n, "set").decode("latin1")
        tiles = {}
        for m in re.finditer(r"\[TILE(\d+)\](.*?)(?=\n\[|\Z)", text, re.S):
            im = re.search(r"^ImageMap2D=(\S+)", m[2], re.M | re.I)
            if im:
                tiles[int(m[1])] = im[1].lower()
                minimaps.add(im[1].lower())
        name = re.search(r"^DisplayName=(-?\d+)", text, re.M)
        interior = re.search(r"^Interior=(\d)", text, re.M)
        tilesets[n] = {"name": tlk.get(int(name[1])) if name else None,
                       "interior": bool(interior and interior[1] == "1"), "tiles": tiles}
    write_json("tilesets.json.gz", tilesets)

    def minimap_files():
        for n in sorted(minimaps):
            im = rm.image(n)
            if im:
                yield f"{n}.webp", encode(im.convert("RGB"), "WEBP", quality=88, method=6)

    def portrait_files():
        seen = {n[:-1]: rm.get(n, "tga") for n in rm.names("tga") if re.match(r"po_.*h$", n)}
        for f in (Path(root) / "data" / "prt").glob("*_h.tga"):
            seen.setdefault(f.stem.lower()[:-1], f.read_bytes())
        # some portraits only ship in the smaller size
        for n in rm.names("tga"):
            if re.match(r"po_.*l$", n):
                seen.setdefault(n[:-1], rm.get(n, "tga"))
        # Placeables (chests, barrels, coffins) have portraits too, mostly with no large version. Their
        # names don't share one prefix, so ask portraits.2da which rows are objects and not people.
        for row in parse_2da(rm.get("portraits", "2da")):
            base = f"po_{(row.get('baseresref') or '').lower()}"
            if row.get("inanimatetype") and base not in seen:
                data = next((d for d in (rm.get(base + size, "tga") for size in "ms") if d), None)
                if data:
                    seen[base] = data
        for n, d in sorted(seen.items()):
            im = Image.open(io.BytesIO(d)).convert("RGB")
            # portrait art fills the top 200/256 of the texture, the rest is padding
            im = im.crop((0, 0, im.width, round(im.height * 200 / 256)))
            yield f"{n}.webp", encode(im, "WEBP", quality=84, method=6)

    def icon_files():
        for n in rm.names("tga"):
            if re.match(r"i[a-z]", n):
                im = Image.open(io.BytesIO(rm.get(n, "tga"))).convert("RGBA")
                if im.width <= 512:
                    yield f"{n}.webp", encode(im, "WEBP", lossless=True, method=6)

    def dyeable_files():
        # Dyeable icons store a shade and a dye layer per pixel instead of a colour. Keep both raw
        # (red = shade, green = layer) and let the browser look the colours up in the palettes.
        for n in rm.names("plt"):
            if re.match(r"ip[mf]_|ihelm|icloak", n):
                plt = load_plt(rm.get(n, "plt"))
                rgb = np.zeros((*plt.shape[:2], 3), np.uint8)
                rgb[..., :2] = plt
                yield f"{n}.png", encode(Image.fromarray(rgb), "PNG", optimize=True)
        for n in PALETTES:
            yield f"{n}.png", encode(rm.image(n).convert("RGB"), "PNG", optimize=True)

    pack("minimap.zip", minimap_files())
    pack("portraits.zip", portrait_files())
    pack("icons.zip", icon_files())
    pack("dyeable.zip", dyeable_files())

    def loadscreens():
        for row in parse_2da(rm.get("loadscreens", "2da")):
            n = (row.get("bmpresref") or "").lower()
            if n and n not in done:
                done.add(n)
                im = rm.image(n)
                if im:
                    yield f"{n}.webp", encode(unfold_loadscreen(im), "WEBP", quality=82, method=6)
    done = set()
    pack("loadscreens.zip", loadscreens())


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
