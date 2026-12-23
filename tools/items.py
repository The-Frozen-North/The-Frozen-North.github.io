"""Turns item blueprints into something readable: properties, value, level requirement, loot tier, icon parts."""
import re

import zstandard

from nwnres import load_gff
from tfn import variables

CREATURE_WEAPONS = {69, 70, 71, 72, 73}
ARMOR_NAMES = {0: "Clothing", 1: "Padded", 2: "Leather", 3: "Studded leather / hide", 4: "Chain shirt / scale",
               5: "Chainmail / breastplate", 6: "Splint / banded", 7: "Half plate", 8: "Full plate"}
GROUPS = {
    "Melee": {0, 1, 2, 3, 4, 5, 9, 10, 12, 13, 18, 22, 28, 32, 33, 35, 37, 38, 40, 41, 42, 45, 47, 50, 51, 53, 55, 58, 60,
              95, 108, 111},
    "Ranged": {6, 7, 8, 11, 61}, "Thrown": {31, 59, 63}, "Ammunition": {20, 25, 27},
    "Armor": {16}, "Shield": {14, 56, 57}, "Helmet": {17}, "Cloak": {80}, "Boots": {26}, "Belt": {21},
    "Gloves": {36, 78}, "Ring": {52}, "Amulet": {19},
    "Potion": {49, 104}, "Scroll": {75, 105}, "Wand & rod": {44, 46, 106}, "Trap kit": {64}, "Gem": {77}, "Book": {74},
    "Key": {65}, "Kit & tools": {39, 62},
}
GROUP_OF = {b: g for g, s in GROUPS.items() for b in s}
# where each kind of loot chest says which tier, rarity and kind it holds
CHEST = re.compile(r"_(Melee|Range|Armor|Apparel|Potions|Scrolls|MiscCons|Misc|Jewels)(Common|Uncommon|Rare)?T(\d)(NonUnique)?$")
NAMED_COLORS = ("Leather1Color", "Leather2Color", "Cloth1Color", "Cloth2Color", "Metal1Color", "Metal2Color")


def num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


class Items:
    def __init__(self, data, icons, dyeable):
        self.d, self.icons, self.dyeable = data, icons, dyeable

    # ---- names and text -------------------------------------------------
    def name(self, g):
        name = g.get("DisplayName") or self.d.text(g.get("LocalizedName"))
        return re.sub(r"<c[^>]{0,3}>|</c>", "", name).strip()

    def description(self, g):
        text = (g.get("DescIdentifiedOv") or self.d.text(g.get("DescIdentified"))
                or g.get("DescriptionOverr") or self.d.text(g.get("Description")))
        if not text:
            text = self.d.tlk(self.d.row("baseitems", g["BaseItem"]).get("description"))
        return re.sub(r"<c[^>]{0,3}>|</c>", "", text).strip()

    def base_name(self, base):
        r = self.d.row("baseitems", base)
        return self.d.tlk(r.get("name")) or (r.get("label") or "Item").title()

    def group(self, g):
        return GROUP_OF.get(g["BaseItem"], "Miscellaneous")

    # ---- properties -----------------------------------------------------
    def _label(self, table, i):
        r = self.d.row(table, i)
        return self.d.tlk(r.get("name")) or r.get("namestring") or (r.get("label") or "").replace("_", " ")

    def property_text(self, p):
        d = self.d
        r = d.row("itempropdef", p["PropertyName"])
        if not r:
            return None
        label = (d.tlk(r.get("gamestrref")) or d.tlk(r.get("name")) or r.get("label") or "").strip()
        parts = []
        if r.get("subtyperesref") and p["Subtype"] != 65535:
            parts.append(self._label(r["subtyperesref"], p["Subtype"]))
        ct = d.row("iprp_costtable", p["CostTable"]).get("name")
        if ct and p["CostTable"] not in (0, 255):
            row = d.row(ct, p["CostValue"])
            cost = self._label(ct, p["CostValue"])
            if row.get("numdice") and num(row.get("numdice")) > 0:
                cost = f"{row['numdice']}d{row['die']}"
            if cost.isdigit() and p["PropertyName"] in (0, 1, 2, 3, 4, 5, 6, 7, 8, 16, 17, 18, 19, 27, 40, 41, 45, 51, 52,
                                                       56, 57, 58, 59, 67, 74):
                cost = "+" + cost
            parts.append(cost)
        if p.get("Param1", 255) not in (255, None):
            t = d.row("iprp_paramtable", p["Param1"]).get("tableresref")
            if t:
                parts.append(self._label(t, p["Param1Value"]))
        text = " ".join([label] + [x for x in parts if x]).strip()
        return re.sub(r"\s+", " ", text)

    def properties(self, g):
        out = []
        for p in g.get("PropertiesList") or []:
            if p["PropertyName"] == 90:  # hidden marker the module uses for armor type
                continue
            t = self.property_text(p)
            if t and t not in out:
                out.append(t)
        return out

    def property_kinds(self, g):
        """Short names used by the filter on the items page."""
        kinds = []
        for p in g.get("PropertiesList") or []:
            r = self.d.row("itempropdef", p["PropertyName"])
            k = (self.d.tlk(r.get("name")) or "").strip()
            if k and p["PropertyName"] not in (90, 11) and k not in kinds:
                kinds.append(k)
        return kinds

    # ---- value ----------------------------------------------------------
    def armor_ac(self, g):
        """Base AC of body armor comes from its chest piece."""
        part = g.get("xArmorPart_Torso") or g.get("ArmorPart_Torso") or 0
        row = self.d.row("parts_chest", part)
        return int(num(row.get("acbonus")))

    def value(self, g):
        d = self.d
        base = d.row("baseitems", g["BaseItem"])
        cost = num(base.get("basecost"))
        if g["BaseItem"] == 16:
            cost = num(d.row("armor", self.armor_ac(g)).get("cost"))
        pos = neg = 0.0
        spells = []
        for p in g.get("PropertiesList") or []:
            r = d.row("itempropdef", p["PropertyName"])
            # An explicit 0 really is free, while a missing cost has no effect on the price.
            # The subtype only sets the price when the property itself does not.
            cost_of = lambda table, i, missing=1: num(d.row(table, i).get("cost"), missing) if table else missing
            cv = cost_of(d.row("iprp_costtable", p["CostTable"]).get("name"), p["CostValue"])
            prop = num(r.get("cost"))
            if p["PropertyName"] == 15:
                spells.append((prop + cv) * cost_of(r.get("subtyperesref"), p["Subtype"]))
                continue
            total = (prop or cost_of(r.get("subtyperesref"), p["Subtype"], 0)) * cv
            if total > 0:
                pos += total
            else:
                neg += total
        spells.sort(reverse=True)
        spell = sum(c * (1 if i == 0 else .75 if i == 1 else .5) for i, c in enumerate(spells))
        mult = num(base.get("itemmultiplier"), 1)
        total = (cost + 1000 * (pos ** 2 - neg ** 2) + spell) * mult + num(g.get("AddCost"))
        return max(0, int(total))

    def level(self, value):
        for i, r in enumerate(self.d.table("itemvalue")):
            if value <= num(r.get("maxsingleitemvalue")):
                return i + 1
        return None

    def tier(self, g, value):
        """Same rules as GetItemTier in inc_treasure.nss, for items added after the loot tables were last seeded."""
        base, name = g["BaseItem"], self.name(g)
        ench = next((p["CostValue"] for p in g.get("PropertiesList") or [] if p["PropertyName"] in (1, 6, 56)), 0)
        t2 = 175
        if base == 75:
            value, t2 = value * 6, 500
        elif base in (44, 46):
            value *= 2
        if value > 22000:
            return None
        tier = 5 if value >= 16000 else 4 if value >= 7000 else 3 if value >= 2000 else 2 if value >= t2 else 1
        if tier == 1 and base != 75 and not g.get("Identified"):
            tier = 2
        if ench == 0 and name.startswith(("High Quality", "Composite")):
            tier = 2
        if ench == 3 and base in (36, 78):
            tier = 5
        generic = variables(g).get("non_unique") == 1 or g.get("Tag") == "non_unique"
        if generic and name[-2:] in ("+1", "+2", "+3") and tier == int(name[-1]) + 1:
            tier += 1
        return {"Tower Shield +1": 4, "Tower Shield +2": 5, "Half Plate +1": 4, "Full Plate +1": 4,
                "Full Plate +2": 5}.get(name, tier)

    # ---- icons ----------------------------------------------------------
    def icon(self, g):
        """What the browser needs to draw this item's inventory icon, bottom layer first.

        Weapons and the like are stacks of ready coloured parts. Armor, helmets and cloaks are dyeable
        parts, so those also carry six palette rows (metal, cloth and leather, two each).
        """
        base = self.d.row("baseitems", g["BaseItem"])
        size = [int(num(base.get("invslotwidth"), 1)), int(num(base.get("invslotheight"), 1))]
        cls, kind = (base.get("itemclass") or "").lower(), base.get("modeltype")
        part = lambda n: g.get(f"xModelPart{n}") or g.get(f"ModelPart{n}") or 0
        dyes = [g.get(c, 0) for c in ("Metal1Color", "Metal2Color", "Cloth1Color", "Cloth2Color",
                                      "Leather1Color", "Leather2Color")]
        if kind == "2":
            names = [f"i{cls}_{s}_{part(n):03d}" for s, n in (("b", 1), ("m", 2), ("t", 3))]
            layers = [n for n in names if n in self.icons]
            if layers:
                return {"size": size, "parts": layers}
        elif kind == "1":
            names = [f"icloak_m_{part(1):03d}"] if cls == "cloak" else [f"ihelm_{part(1):03d}"]
            layers = [n for n in names if n in self.dyeable]
            if layers:
                return {"size": size, "dyed": layers, "dyes": dyes}
        elif kind == "3":
            layers = []
            for slot, field in (("pelvis", "Pelvis"), ("chest", "Torso"), ("belt", "Belt"), ("shol", "LShoul"),
                                ("shor", "RShoul"), ("robe", "Robe")):
                v = g.get(f"xArmorPart_{field}") or g.get(f"ArmorPart_{field}") or 0
                if f"ipm_{slot}{v:03d}" in self.dyeable and v:
                    layers.append(f"ipm_{slot}{v:03d}")
            if layers:
                return {"size": size, "dyed": layers, "dyes": dyes}
        else:
            for n in (f"i{cls}_{part(1):03d}", (base.get("defaulticon") or "").lower()):
                if n in self.icons:
                    return {"size": size, "parts": [n]}
        n = (base.get("defaulticon") or "").lower()
        return {"size": size, "parts": [n] if n in self.icons and not n.startswith("iinvalid") else []}

    # ---- the server's own loot tables -----------------------------------
    def seeded_loot(self):
        """Yields (chest, kind, rarity, tier, unique, item) from seeded_database/treasures.txt.

        That file is what the live server rolls loot from, so names, tiers and rarities are exact.
        """
        path = self.d.module / "seeded_database" / "treasures.txt"
        for line in open(path, encoding="utf8"):
            m = re.match(r"INSERT INTO db VALUES\('([^']*)','[^']*',\d+,X'([0-9a-fA-F]*)'", line)
            c = m and CHEST.match(m[1])
            if not c:
                continue
            blob = bytes.fromhex(m[2])
            raw = zstandard.ZstdDecompressor().decompress(blob[blob.index(b"\x28\xb5\x2f\xfd"):], max_output_size=1 << 27)
            for item in load_gff(raw).get("ItemList", []):
                yield m[1], c[1], c[2], int(c[3]), not c[4], item
