"""Turns the world model, the markdown in content/ and the art in gamedata/ into a static site."""
import hashlib
import html
import io
import json
import math
import re
import shutil
import zipfile
from urllib.parse import urlencode
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import jinja2
import markdown
from markupsafe import Markup
from PIL import Image

import area_credits
from items import GROUPS
from tfn import GAMEDATA, Data
from world import World

ROOT = Path(__file__).resolve().parent.parent
SITE_URL = "https://the-frozen-north.github.io"
NAV = [("/guide/", "Guide"), ("/items/", "Items"), ("/enemies/", "Enemies"), ("/areas/", "Areas"), ("/quests/", "Quests"),
       ("/merchants/", "Merchants"), ("/people/", "People")]
WALK_ART = {"walkthrough-neverwinter": "begg", "walkthrough-north": "nwood_heart", "walkthrough-south": "highcliff",
            "walkthrough-cure": "mere_lizard1", "walkthrough-underdark": "ud_obelisk"}
POOL_NAMES = {"melee": "Melee weapons", "range": "Ranged weapons", "armor": "Armor", "apparel": "Apparel", "jewels": "Jewelry",
              "potions": "Potions", "scrolls": "Scrolls", "misccons": "Consumables", "misc": "Miscellaneous", "any": "Any of them"}
PALETTES = ["pal_skin01", "pal_hair01", "pal_armor01", "pal_armor02", "pal_cloth01", "pal_leath01", "pal_tattoo01"]
# words that are also names in the game, but almost never mean the page they'd link to
NO_LINK = {"Neverwinter", "Merchant", "Guard", "Child", "Student", "Patron", "Cook", "Noble", "Shadow", "Horse", "Ranger", "Docks",
           "Prison", "Hunter", "Mercenary", "Sailor", "Farmer", "Drake", "Underdark", "Main Level", "Interior", "Upper", "Lower",
           "Surface", "North", "South", "East", "West", "Northeast", "Northwest", "Southeast", "Southwest", "Central", "Head", "Road",
           "Temple", "Captain", "Healer", "Lobby", "Upstairs", "Downstairs", "Crypt", "Ruins", "Cave", "Caves"}


def cr(v):
    return {0.5: "1/2", 0.25: "1/4", 0.125: "1/8"}.get(v) or (f"{v:.0f}" if v == int(v) else f"{v:.1f}")


def paras(text):
    parts = [html.escape(p.strip()).replace("\n", "<br>") for p in re.split(r"\n\s*\n", text.replace("\r", "")) if p.strip()]
    return Markup("".join(f"<p>{p}</p>" for p in parts))


class Site:
    def __init__(self, module, out, commit=""):
        self.out, self.commit = Path(out), commit
        self.w = World(Data(module))
        self.env = jinja2.Environment(loader=jinja2.FileSystemLoader(ROOT / "templates"), autoescape=True,
                                      trim_blocks=True, lstrip_blocks=True)
        self.env.filters.update(cr=cr, paras=paras)
        self.paths, self.search = [], []
        self.zips = {}
        self.extra_portraits = set()
        self.credits = json.loads((ROOT / "content" / "credits.json").read_text("utf8"))
        fresh = area_credits.compute(Path(module), self.w)
        if fresh is None:
            print("No tfn-module history here, so area credits come from content/credits.json")
        else:
            self.credits["areas"] = fresh

    # ---- output helpers -------------------------------------------------
    def write(self, path, data):
        f = self.out / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data if isinstance(data, bytes) else data.encode("utf8"))

    def dump(self, name, data):
        self.write(f"data/{name}.json", json.dumps(data, ensure_ascii=False, separators=(",", ":")))

    def page(self, path, template, title, **ctx):
        self.paths.append(path)
        self.write(path.strip("/") + "/index.html" if path != "/" else "index.html",
                   self.env.get_template(template).render(path=path, title=title, **ctx))

    def art(self, archive, name):
        if archive not in self.zips:
            self.zips[archive] = zipfile.ZipFile(GAMEDATA / f"{archive}.zip")
        return self.zips[archive].read(name)

    # ---- build ----------------------------------------------------------
    def build(self):
        marker = self.out / ".nojekyll"
        if self.out.exists():
            # only ever clear a folder this script made
            if any(self.out.iterdir()) and not marker.exists():
                raise SystemExit(f"{self.out} has files in it that aren't a build. Pick another --out folder.")
            shutil.rmtree(self.out)
        shutil.copytree(ROOT / "static", self.out)
        marker.write_text("")
        shutil.copy(ROOT / "static" / "img" / "favicon.ico", self.out / "favicon.ico")
        stamp = b"".join(f.read_bytes() for f in sorted((ROOT / "static").rglob("*.*s"))) + self.commit.encode()
        self.env.globals.update(site_url=SITE_URL, nav=NAV, commit=self.commit, built=datetime.now(timezone.utc).strftime("%d %B %Y").lstrip("0"),
                                v=hashlib.sha1(stamp + str(datetime.now().timestamp()).encode()).hexdigest()[:8])
        w = self.w
        self.enemies = sorted((c for c in w.creatures.values() if c["kind"] == "enemy"), key=lambda c: c["name"])
        self.people = sorted((c for c in w.creatures.values() if c["kind"] != "enemy"), key=lambda c: c["name"])
        self.sheets = self.tile_sheets()
        self.guides()
        self.items()
        self.creatures()
        self.areas()
        self.quests()
        self.merchants()
        self.home()
        self.images()
        self.dump("search", self.search)
        self.write("404.html", self.env.get_template("404.html").render(path="/404.html", title="Page not found"))
        self.write("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n")
        self.write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                   + "".join(f"<url><loc>{SITE_URL}{p}</loc></url>" for p in self.paths) + "</urlset>\n")
        print(f"{len(w.items)} items, {len(self.enemies)} enemies, {len(self.people)} people, {len(w.areas)} areas, "
              f"{len(w.quests)} quests, {len(w.merchants)} merchants, {len(self.paths)} pages")

    # ---- guides ---------------------------------------------------------
    def link_table(self):
        """Names worth linking in guide text. If two pages share a name, neither gets linked."""
        found = defaultdict(set)
        w = self.w
        for i in w.items.values():
            if " " in i["name"] and i["unique"] and len(i["name"]) > 7:
                found[i["name"]].add(f"/items/{i['slug']}/")
        for c in w.creatures.values():
            found[c["name"]].add(f"/creatures/{c['slug']}/")
            # people are usually called by first name alone
            first = c["name"].split()[0]
            if c["kind"] != "enemy" and " " in c["name"] and (c["quests"] or c["sells"]) and first not in ("The", "High", "Elder", "Archdruid"):
                found[first].add(f"/creatures/{c['slug']}/")
        for a in w.areas.values():
            for n in {a["name"], a["short"], a["name"].split(" - ")[-1]}:
                found[n].add(f"/areas/{a['slug']}/")
        for q in w.quests.values():
            found[q["name"]].add(f"/quests/{q['slug']}/")
        good = {n: next(iter(u)) for n, u in found.items() if len(u) == 1 and len(n) > 3 and n not in NO_LINK}
        self.links = good
        self.link_re = re.compile(r"(?<![\w'])(" + "|".join(re.escape(html.escape(n, quote=False)) for n in sorted(good, key=len, reverse=True)) + r")(?!\w)")

    def autolink(self, body):
        """Link the first mention of a thing in each section."""
        out, used, skip = [], set(), 0
        for part in re.split(r"(<[^>]+>)", body):
            if part.startswith("<"):
                m = re.match(r"<(/?)(a|h\d|code|pre)\b", part)
                if m:
                    skip += -1 if m[1] else 1
                    if m[2][0] == "h" and not m[1]:
                        used = set()
            elif not skip:
                def sub(m):
                    url = self.links[html.unescape(m[1])]
                    if url in used:
                        return m[1]
                    used.add(url)
                    item = f' data-item="{url.split("/")[2]}"' if url.startswith("/items/") else ""
                    return f'<a href="{url}"{item}>{m[1]}</a>'
                part = self.link_re.sub(sub, part)
            out.append(part)
        return "".join(out)

    def face_html(self, c, note=""):
        """A portrait card, the same as the ones on area pages. Creatures without a page get no link."""
        img = f'<img src="/p/{c["portrait"]}.webp" alt="" loading="lazy" width="256" height="400">'
        tag, href = ("a", f' href="/creatures/{c["slug"]}/"') if c.get("slug") else ("span", "")
        small = f"<small>{html.escape(note)}</small>" if note else ""
        return f'<{tag} class="face"{href}>{img}<b>{html.escape(c["name"])}</b>{small}</{tag}>'

    def faces_for(self, refs):
        """[faces: ref ref] in a guide: creatures by blueprint, whether or not they have a page of their own."""
        by_ref = {}
        for c in self.w.creatures.values():
            by_ref.setdefault(c["ref"], c)
        out = []
        for ref in refs:
            c = by_ref.get(ref)
            if not c:
                g = self.w.d.res["utc"].get(ref)
                if not g:
                    continue
                name = re.sub(r"<[^>]*>", "", " ".join(filter(None, (self.w.d.text(g.get("FirstName")), self.w.d.text(g.get("LastName")))))).strip()
                c = {"name": name, "portrait": self.w.portrait(g)}
            if c.get("portrait") and c.get("name"):
                self.extra_portraits.add(c["portrait"])
                out.append(self.face_html(c))
        return out

    def decorate(self, body):
        """Puts faces and art beside the words without touching them: [faces: ...] lines, a row of portraits
        for the people and creatures each section links to, and an area's load screen under a heading named after it."""
        slugs = {c["slug"]: c for c in self.w.creatures.values()}
        screens = {}
        for a in self.w.areas.values():
            if a["screen"]:
                for n in {a["name"], a["short"]}:
                    screens.setdefault(n.lower(), set()).add(a["screen"])
        body = re.sub(r"<p>\[faces: ([a-z0-9_ ,]+)\]</p>",
                      lambda m: '<div class="faces small guide-faces">' + "".join(self.faces_for(re.split(r"[ ,]+", m[1].strip()))) + "</div>", body)
        parts = re.split(r"(<h[23] id=\"[^\"]+\">.*?</h[23]>)", body)
        out, shown, seen = [], set(), set()
        for part in parts:
            m = re.match(r"<h([23]) id=\"[^\"]+\">(.*?)</h[23]>", part)
            if m:
                out.append(part)
                # walkthrough headings end in a level range, like "Charwood (6)"
                name = re.sub(r"\s*\([\d\s-]+\)$", "", html.unescape(re.sub(r"<[^>]+>", "", m[2]))).strip().lower()
                art = screens.get(name, set())
                if len(art) == 1 and not art & shown:
                    shown |= art
                    out.append(f'<img class="area-art" src="/l/{next(iter(art))}.webp" alt="" loading="lazy">')
                continue
            if "guide-faces" in part:
                out.append(part)
                continue
            row = []
            for slug in re.findall(r'href="/creatures/([^/"]+)/"', part):
                c = slugs.get(slug)
                # each face once per page, where it first comes up
                if c and c.get("portrait") and slug not in seen:
                    seen.add(slug)
                    row.append(self.face_html(c, c["boss"] or ""))
            out.append(part + (f'<div class="faces small guide-faces">{"".join(row[:8])}</div>' if row else ""))
        return "".join(out)

    def guides(self):
        self.link_table()
        screens = {a["id"]: a["screen"] for a in self.w.areas.values()}
        pages = []
        for f in sorted((ROOT / "content" / "guide").glob("*.md")):
            _, head, body = f.read_text("utf8").split("---", 2)
            p = dict(line.split(": ", 1) for line in head.strip().splitlines())
            p.update(key=f.stem, order=int(p["order"]), body=body, path=f"/{p.get('url') or 'guide/' + f.stem}/", art=None)
            if f.stem in WALK_ART:
                p["art"] = screens.get(WALK_ART[f.stem])
                p["summary"] = f"Walkthrough for {p['title']}, levels {p['levels']}."
            pages.append(p)
        pages.sort(key=lambda p: p["order"])
        sections = defaultdict(list)
        for p in pages:
            sections[p["section"]].append(p)
        self.pages, sections = pages, list(sections.items())
        for i, p in enumerate(pages):
            if "{credits}" in p["body"]:
                p["body"] = p["body"].replace("{credits}", self.credits_body(pages))
            md = markdown.Markdown(extensions=["tables", "toc", "sane_lists"], extension_configs={"toc": {"toc_depth": "2-4"}})
            body = md.convert(p["body"])
            toc = []

            def walk(tokens):
                for t in tokens:
                    toc.append({"level": t["level"], "id": t["id"], "name": html.unescape(t["name"])})
                    walk(t["children"])
            walk(md.toc_tokens)
            body = re.sub(r'src="images/([^"]+)"', r'src="/guide/images/\1" loading="lazy"', body)
            plain = lambda h: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()
            chunks = re.split(r'<h[2-4] id="([^"]+)">(.*?)</h[2-4]>', body)
            self.search.append(["Guide", p["title"], p["path"], p.get("summary", ""), 0, plain(chunks[0])])
            for k in range(1, len(chunks), 3):
                self.search.append(["Guide", plain(chunks[k + 1]), f"{p['path']}#{chunks[k]}", p["title"], 0, plain(chunks[k + 2])])
            credit = Markup(self.credits["guides"][p["credit"]]) if p.get("credit") else None
            self.page(p["path"], "guide.html", p["title"], page=p, summary=p.get("summary"), html=Markup(self.decorate(self.autolink(body))), toc=toc, credit=credit,
                      sections=sections, prev=pages[i - 1] if i else None, next=pages[i + 1] if i + 1 < len(pages) else None)
        self.page("/guide/", "guides.html", "Guide", sections=sections)
        shutil.copytree(ROOT / "content" / "images", self.out / "guide" / "images")
        for old, new in (("gameplay-mechanics", "/guide/"), ("gameplay-mechanics/summon-changes", "/guide/before-you-play/")):
            self.write(f"{old}/index.html", f'<!doctype html><title>Moved</title><meta http-equiv="refresh" content="0;url={new}"><a href="{new}">Moved here</a>')

    # ---- entities -------------------------------------------------------
    def credits_body(self, pages):
        """The credits page: the module's own in-game credits, word for word, then who made each guide and area."""
        d = self.w.d
        out = []
        board = d.res["utp"].get("credits")
        if board:
            lines = []
            for line in d.text(board.get("Description")).replace("\r", "").split("\n"):
                line = html.escape(line.strip())
                lines.append(re.sub(r"(https?://\S+)", r'<a href="\1">\1</a>', line))
            out.append('<div class="ingame">\n' + "<br>\n".join(lines) + "\n</div>\n")
        out.append("## Guides\n")
        for p in pages:
            if p.get("credit"):
                text = re.sub(r"<[^>]+>", "", self.credits["guides"][p["credit"]])
                out.append(f"- [{p['title']}]({p['path']}): {text}")
        out.append("\n## Areas\n")
        by_id = {a["id"]: a for a in self.w.areas.values()}
        people = defaultdict(list)
        for aid, c in self.credits.get("areas", {}).items():
            if aid in by_id:
                for name in c["by"]:
                    people[name].append(by_id[aid])
        for name, areas in sorted(people.items(), key=lambda x: (-len(x[1]), x[0].lower())):
            links = ", ".join(f"[{a['name']}](/areas/{a['slug']}/)" for a in sorted(areas, key=lambda a: a["name"]))
            out.append(f"### {name}\n\n{links}\n")
        return "\n".join(out)

    def icon_row(self, i):
        ic = i["icon"]
        return [*ic["size"], ic["dyed"], ic["dyes"]] if ic.get("dyed") else [*ic["size"], ic["parts"]]

    def items(self):
        rows = []
        items = sorted(self.w.items.values(), key=lambda i: (i["name"].lower(), i["slug"]))
        by_type = defaultdict(list)
        for i in items:
            by_type[i["type"]].append(i)
        for i in items:
            src = "".join(k for k, v in (("d", i["loot"]), ("s", i["sold"]), ("w", i["worn"]), ("q", i["quests"])) if v)
            rows.append([i["slug"], i["name"], i["type"], i["group"], i["tiers"], self.icon_row(i), i["level"] if i["value"] else 0,
                         i["value"], i["props"], i["kinds"], src, sorted(i.get("pools", ()))])
            sub = i["type"] + (f", tier {i['tiers'][-1]}" if i["tiers"] else "")
            self.search.append(["Item", i["name"], f"/items/{i['slug']}/", sub, self.icon_row(i), " ".join(i["props"])])
            near = sorted((o for o in by_type[i["type"]] if o is not i and o["unique"] and o["loot"]), key=lambda o: abs(o["value"] - i["value"]))[:8]
            self.page(f"/items/{i['slug']}/", "item.html", i["name"], i=i, summary=f"{sub}. " + "; ".join(i["props"]),
                      related=sorted(near, key=lambda o: o["value"]))
        self.dump("items", rows)
        used = {i["group"] for i in items}
        kinds = sorted({k for i in items for k in i["kinds"]})
        self.page("/items/", "list.html", "Items", list="items", hint="Name or property, like fire 1d6",
                  summary="Every item on The Frozen North, with stats, tiers and where to get it.", filters=[
                      {"name": "group", "label": "Kind", "options": [g for g in GROUPS if g in used] + ["Miscellaneous"]},
                      {"name": "tier", "label": "Tier", "options": list("12345")},
                      {"name": "kind", "label": "Property", "options": kinds},
                      {"name": "source", "label": "Source", "options": [("d", "Random loot"), ("s", "Merchants"), ("w", "Worn by creatures"), ("q", "Quests")]},
                      {"name": "pool", "label": "Loot table", "options": list(POOL_NAMES.items())},
                      {"name": "level", "label": "Level", "max": 12},
                      {"name": "sort", "label": "Sort", "options": [("name", "Name"), ("level", "Level"), ("value", "Value, high to low")]}])

    def creatures(self):
        def row(c):
            place = c["areas"][0][0]["name"] if c["areas"] else ""
            role = c["kind"] if c["kind"] != "npc" else "".join(
                k for k, v in (("shop", c["sells"]), ("quest", c["quests"])) if v) or "npc"
            hp = f"{c['hp'][0]}-{c['hp'][1]}" if c["hp"][0] != c["hp"][1] else str(c["hp"][0])
            return [c["slug"], c["name"], c["portrait"], c["boss"], round(c["cr"], 2), hp, c["ac"], c["race"],
                    " ".join(a["name"] for a, _ in c["areas"]), role, place]
        for c in self.enemies + self.people:
            place = c["areas"][0][0]["name"] if c["areas"] else ""
            label = "Enemy" if c["kind"] == "enemy" else "Person"
            sub = (f"{c['boss']}, " if c["boss"] else "") + f"CR {cr(c['cr'])}, {place}" if c["kind"] == "enemy" else place
            self.search.append([label, c["name"], f"/creatures/{c['slug']}/", sub, c["portrait"] or 0, " ".join([c["race"], *c["classes"]])])
            self.page(f"/creatures/{c['slug']}/", "creature.html", c["name"], c=c, summary=f"{c['name']}: {c['race']}, {', '.join(c['classes'])}. {sub}.",
                      og_image=f"/p/{c['portrait']}.webp" if c["portrait"] else None)
        self.dump("enemies", [row(c) for c in self.enemies])
        self.dump("people", [row(c) for c in self.people])
        races = lambda cs: sorted({c["race"] for c in cs if c["race"]})
        self.page("/enemies/", "list.html", "Enemies", list="enemies", hint="Name, race or area", summary="Every enemy, with stats, gear and where it lives.",
                  filters=[{"name": "race", "label": "Race", "options": races(self.enemies)},
                           {"name": "boss", "label": "Rank", "options": [("any", "Any boss or rare"), "Boss", "Semi-boss", "Rare"]},
                           {"name": "cr", "label": "CR", "max": math.ceil(max(c["cr"] for c in self.enemies))},
                           {"name": "sort", "label": "Sort", "options": [("name", "Name"), ("cr", "Weakest first"), ("strong", "Strongest first")]}])
        self.page("/people/", "list.html", "People", list="people", hint="Name, race or area", summary="Henchmen, merchants, quest givers and townsfolk.",
                  filters=[{"name": "role", "label": "Role", "options": [("quest", "Has a quest"), ("shop", "Merchant"), ("companion", "Can join you")]},
                           {"name": "race", "label": "Race", "options": races(self.people)}])

    def tile_sheets(self):
        """One picture per tileset with just the tiles the site's maps use."""
        w, sheets, used = self.w, {}, defaultdict(set)
        for a in w.areas.values():
            used[a["tileset"]] |= {t for t, _ in a["tiles"]}
        for ts, ids in used.items():
            names = w.d.tilesets.get(ts, {}).get("tiles", {})
            pics = sorted({names[str(t)] for t in ids if names.get(str(t)) in w.minimaps})
            imgs = [Image.open(io.BytesIO(self.art("minimap", f"{p}.webp"))).convert("RGB") for p in pics]
            size = min(64, max([i.width for i in imgs] or [16]))
            cols = max(1, math.ceil(math.sqrt(len(imgs))))
            sheet = Image.new("RGB", (cols * size, max(1, math.ceil(len(imgs) / cols)) * size))
            for n, im in enumerate(imgs):
                sheet.paste(im if im.width == size else im.resize((size, size)), (n % cols * size, n // cols * size))
            buf = io.BytesIO()
            sheet.save(buf, "WEBP", quality=88, method=4)
            self.write(f"maps/{ts}.webp", buf.getvalue())
            at = {p: n for n, p in enumerate(pics)}
            sheets[ts] = {"size": size, "cols": cols, "index": {t: at.get(names.get(str(t)), -1) for t in ids}}
        return sheets

    def areas(self):
        w = self.w
        found = defaultdict(list)
        for i in w.items.values():
            for a in i["held"]:
                found[a["slug"]].append(i)
        regions = defaultdict(list)
        for a in w.areas.values():
            s = self.sheets[a["tileset"]]
            pins, seen = [], set()
            for p in a["marks"]:
                u = f"/{p['u'][0]}/{p['u'][1]}/" if p["u"] and (p["u"][0] != "creatures" or p["u"][1] in w.creatures) else 0
                key = (p["k"], p["t"], round(p["x"] / 3), round(p["y"] / 3))
                if key not in seen:
                    seen.add(key)
                    pins.append([p["k"], p["x"], p["y"], p["t"], u] + ([p["p"]] if p.get("p") else []))
                    if p.get("p"):
                        self.extra_portraits.add(p["p"])
            data = {"w": a["w"], "h": a["h"], "size": s["size"], "cols": s["cols"], "sheet": f"/maps/{a['tileset']}.webp?v={self.env.globals['v']}",
                    "tiles": [x for t, r in a["tiles"] for x in (s["index"][t], r)], "pins": pins}
            level = f"Level {a['cr']}" if a["cr"] else "Safe area"
            self.search.append(["Area", a["name"], f"/areas/{a['slug']}/", level, 0])
            rank = {"high": 0, "medium": 1, "low": 2}
            chests = [{"name": n, "size": size, "portrait": pic, "count": k}
                      for (n, size, pic), k in sorted(a["containers"].items(), key=lambda x: (rank[x[0][1]], -x[1], x[0][0]))]
            self.extra_portraits |= {c["portrait"] for c in chests if c["portrait"]}
            self.page(f"/areas/{a['slug']}/", "area.html", a["name"], a=a, chests=chests, credit=self.credits.get("areas", {}).get(a["id"]), mapdata=json.dumps(data, separators=(",", ":")), found=found[a["slug"]],
                      summary=f"Map of {a['name']}, with exits, enemies, quests and treasure.", og_image=f"/l/{a['screen']}.webp" if a["screen"] else None)
            region = a["region"]
            regions["Boats and ships" if region.startswith("On a ") else region].append(a)
        # regions with a single area would each get a heading of their own, so gather those up
        groups = {r: v for r, v in regions.items() if len(v) > 1}
        single = [a for v in regions.values() if len(v) == 1 for a in v]
        order = sorted(groups.items(), key=lambda x: (x[0] == "Boats and ships", min((a["cr"] or 99) for a in x[1]), -len(x[1]), x[0]))
        if single:
            order.append(("Elsewhere", single))
        self.page("/areas/", "areas.html", "Areas", summary="Every area with a map, enemies, exits and treasure.",
                  regions=[(r, sorted(v, key=lambda a: a["name"])) for r, v in order])

    def quests(self):
        qs = sorted(self.w.quests.values(), key=lambda q: (q["level"] or 99, q["name"]))
        for q in qs:
            first = next((s["from"][0] for s in q["stages"] if s["from"]), None)
            q["giver"] = (first["source"].get("name") or first["source"].get("object")) if first else ""
            # alternative outcomes repeat a stage's reward, so count each stage once
            by_stage = [s["from"] for s in q["stages"] if s["from"]]
            q["gold"] = sum(max((e["gold"] or 0) for e in f) for f in by_stage)
            q["xp"] = sum(max((e["xp"] or 0) for e in f) for f in by_stage)
            q["loot"] = list({id(e["item"]): e["item"] for f in by_stage for e in f if e["item"]}.values())
            self.search.append(["Bounty" if q["kind"] == "Bounty" else "Quest", q["name"], f"/quests/{q['slug']}/",
                                f"From {q['giver']}" if q["giver"] else "", 0, " ".join(s["text"] for s in q["stages"])])
            self.page(f"/quests/{q['slug']}/", "quest.html", q["name"], q=q, summary=q["stages"][0]["text"] if q["stages"] else None)
        self.page("/quests/", "quests.html", "Quests", summary="Every quest and bounty, with rewards and steps.",
                  groups=[(n, [q for q in qs if q["kind"] == k]) for n, k in (("Quests", "Quest"), ("Bounties", "Bounty"))])

    def merchants(self):
        shops = sorted(self.w.merchants.values(), key=lambda s: s["owners"][0]["name"])
        order = {g: n for n, g in enumerate(GROUPS)}
        loot = [i for i in self.w.items.values() if i.get("pools")]
        for s in shops:
            # random stock: a card per loot table, linking to the items it can roll
            s["mystery"] = []
            for label, tiers, pools in s["random"]:
                n = sum(1 for i in loot if i["pools"] & set(pools) and (not tiers or set(i["tiers"]) & set(tiers)))
                pool = "any" if set(pools) >= set(POOL_NAMES) - {"any"} else ",".join(pools)
                q = urlencode({k: v for k, v in (("pool", pool), ("tier", ",".join(map(str, tiers)))) if v}, safe=",")
                if not tiers:
                    when = "Any tier"
                elif len(tiers) > 2 and tiers == list(range(tiers[0], tiers[-1] + 1)):
                    when = f"Tiers {tiers[0]} to {tiers[-1]}"
                else:
                    when = ("Tier " if len(tiers) == 1 else "Tiers ") + " or ".join(map(str, tiers))
                s["mystery"].append({"label": label, "tiers": tiers, "when": when, "count": n, "url": f"/items/?{q}"})
            groups = defaultdict(list)
            for i in sorted(s["stock"], key=lambda i: (i["type"], i["value"])):
                groups[i["group"]].append(i)
            name = s["owners"][0]["name"]
            place = s["areas"][0]["name"] if s["areas"] else ""
            self.search.append(["Merchant", f"{name}'s shop", f"/merchants/{s['slug']}/", place, s["owners"][0]["portrait"] or 0])
            self.page(f"/merchants/{s['slug']}/", "merchant.html", f"{name}'s shop", s=s, summary=f"What {name} sells. {place}.",
                      groups=sorted(groups.items(), key=lambda g: order.get(g[0], 99)))
        self.page("/merchants/", "merchants.html", "Merchants", shops=shops, summary="Who sells what, and where.")

    def home(self):
        w = self.w
        bosses, faces = [], set()
        for c in sorted((c for c in self.enemies if c["boss"] == "Boss" and c["hostile"] and c["portrait"]), key=lambda c: -c["cr"]):
            if c["portrait"] not in faces and len(bosses) < 8:
                faces.add(c["portrait"])
                bosses.append(c)
        # a spread of tier 5 uniques that changes with the module rather than being hand picked
        best = sorted((i for i in w.items.values() if i["tiers"] == [5] and i["unique"] and len(i["props"]) > 2 and len(i["desc"]) > 150),
                      key=lambda i: hashlib.md5(i["ref"].encode()).hexdigest())
        loot, kinds = [], defaultdict(int)
        for i in best:
            if kinds[i["group"]] < 2 and len(loot) < 9:
                kinds[i["group"]] += 1
                loot.append(i)
        self.page("/", "home.html", "The Frozen North", bosses=bosses, loot=loot, walk=[p for p in self.pages if p["section"] == "Walkthrough"],
                  guides=[p for p in self.pages if p["section"] != "Walkthrough"],
                  n={"items": len(w.items), "enemies": len(self.enemies), "areas": len(w.areas)})

    # ---- images ---------------------------------------------------------
    def images(self):
        """Publish only the art that something on the site uses. Items stay in parts and the browser puts them together."""
        w = self.w
        plain, dyed = {}, {}
        for i in w.items.values():
            size = i["icon"]["size"]
            for p in i["icon"].get("parts", []):
                plain[p] = size
            for p in i["icon"].get("dyed", []):
                dyed[p] = size
        jobs = [("icons", f"{p}.webp", f"i/{p}.webp", s) for p, s in plain.items()]
        jobs += [("dyeable", f"{p}.png", f"i/{p}.png", s) for p, s in dyed.items()]
        jobs += [("dyeable", f"{p}.png", f"i/{p}.png", None) for p in PALETTES]
        jobs += [("portraits", f"{p}.webp", f"p/{p}.webp", None) for p in ({c["portrait"] for c in w.creatures.values()} | self.extra_portraits) - {None}]
        jobs += [("loadscreens", f"{s}.webp", f"l/{s}.webp", None) for s in {a["screen"] for a in w.areas.values()} - {None}]
        blobs = [(self.art(z, n), out, size) for z, n, out, size in jobs]

        def one(job):
            data, out, size = job
            if size:
                # the game pads icons to a power of two, so trim them to their inventory slot
                im = Image.open(io.BytesIO(data))
                want = (size[0] * 32, size[1] * 32)
                if im.size != want:
                    buf = io.BytesIO()
                    im = im.crop((0, 0, *want))
                    im.save(buf, "PNG", optimize=True) if out.endswith("png") else im.save(buf, "WEBP", lossless=True, method=4)
                    data = buf.getvalue()
            self.write(out, data)
        with ThreadPoolExecutor() as pool:
            list(pool.map(one, blobs))
