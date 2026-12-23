"""Builds the linked model behind the site: items, creatures, areas, quests and merchants."""
import re
import zipfile
from collections import Counter, defaultdict

from items import CREATURE_WEAPONS, Items, num
from tfn import GAMEDATA, variables

ABILITIES = ("Str", "Dex", "Con", "Int", "Wis", "Cha")
HENCHMAN = "hen_"
QUEST_XP = {1: 0, 2: 0, 3: 0, 4: 0}
RARITY_ORDER = {"Common": 0, "Uncommon": 1, "Rare": 2}
EVENTS = {
    "eve_militia": "Militia patrol", "eve_ghoul": "Ghoul pack", "eve_paladin": "Paladin", "eve_paladinvet": "Veteran paladin",
    "eve_adventure": "Lone adventurer", "eve_adventurevet": "Veteran adventurer", "eve_advparty": "Adventuring party",
    "eve_bears": "Bears", "eve_brawlers": "Brawlers", "eve_neverwinter": "Neverwinter patrol", "eve_ranger": "Ranger",
    "eve_travelmer": "Travelling merchant", "eve_travelmer_nw": "Travelling merchant", "eve_wilderness": "Wild animals",
    "eve_wolves": "Wolves",
}
# equipment slots up to the neck and belt (bit flags below the ammo slots) are the ones a creature can drop from
DROP_SLOTS = 0x800
# the loot tables (seeded treasure chests) each LOOT_TYPE_ constant in inc_lootselect rolls from
LOOT_POOLS = {"MISCCONS": {"misccons"}, "MISC": {"misc"}, "SCROLL": {"scrolls"}, "POTION": {"potions"}, "WEAPON_MELEE": {"melee"},
              "WEAPON_RANGE": {"range"}, "ARMOR": {"armor"}, "APPAREL": {"apparel"}, "JEWEL": {"jewels"}}
LOOT_POOLS.update(EQUIPPABLE={"melee", "range", "armor", "apparel"}, CONSUMABLE={"scrolls", "potions", "misccons"},
                  ANY=set().union(*LOOT_POOLS.values()))
LOOT_WORDS = {"MISCCONS": "consumables", "MISC": "miscellaneous", "SCROLL": "scrolls", "POTION": "potions",
              "WEAPON_MELEE": "melee weapons", "WEAPON_RANGE": "ranged weapons", "ARMOR": "armor", "APPAREL": "apparel",
              "JEWEL": "jewelry", "ANY": "anything", "EQUIPPABLE": "equipment", "CONSUMABLE": "consumables"}


def slugify(s):
    s = s.lower().replace("'", "").replace("’", "").replace("+", "plus-")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "unnamed"


def mod(score):
    return (score - 10) // 2


def average(values):
    return sum(values) / len(values) if values else 0


class World:
    def __init__(self, data):
        self.d = data
        zipnames = lambda z: {n.rsplit(".", 1)[0] for n in zipfile.ZipFile(GAMEDATA / z).namelist()}
        self.icons, self.dyeable = zipnames("icons.zip"), zipnames("dyeable.zip")
        self.portraits, self.loadscreens = zipnames("portraits.zip"), zipnames("loadscreens.zip")
        self.minimaps = zipnames("minimap.zip")
        self.I = Items(data, self.icons, self.dyeable)
        self.slugs = defaultdict(set)
        self.items, self.creatures, self.areas, self.quests, self.merchants = {}, {}, {}, {}, {}
        self.item_by_name, self.item_by_ref = {}, {}
        self.chests = defaultdict(list)
        self.read_constants()
        self.pick_areas()
        self.load_loot()
        self.load_journal()
        self.load_areas()
        self.load_module_items()
        self.load_merchants()
        self.link_quests()
        self.finish()

    def slug(self, kind, name, ref):
        s = slugify(name)
        if s in self.slugs[kind]:
            s = f"{s}-{slugify(ref)}"
        base, n = s, 2
        while s in self.slugs[kind]:
            s, n = f"{base}-{n}", n + 1
        self.slugs[kind].add(s)
        return s

    def read_constants(self):
        xp = self.d.script("inc_xp")
        const = lambda n, dflt: float((re.search(rf"const \w+ {n}\s*=\s*([\d.]+)", xp) or [0, dflt])[1])
        self.quest_xp = {t: const(f"QUEST_XP_T{t}", 0) for t in (1, 2, 3, 4)}
        self.xp_per_level = const("XP_BONUS_PER_LEVEL", 0)
        self.base_items = {}
        nws = self.d.module / "nwn-base-scripts" / "nwscript.nss"
        if nws.exists():
            for n, v in re.findall(r"int\s+(BASE_ITEM_\w+)\s*=\s*(\d+)", nws.read_text("latin1")):
                self.base_items[n] = int(v)

    # ------------------------------------------------------------------ areas worth showing
    def pick_areas(self):
        """The module still holds a couple of hundred unused prefab maps. Keep only what players can reach."""
        d, git = self.d, self.d.res["git"]
        self.tags = defaultdict(list)
        ok = {}
        for a, g in git.items():
            if a not in d.res["are"]:
                continue
            name = d.text(d.res["are"][a].get("Name"))
            if not name or name.startswith("_PREFAB") or name.startswith("z_") or a.startswith("_"):
                continue
            ok[a] = g
            for key in ("Door List", "WaypointList", "TriggerList", "Creature List", "Placeable List"):
                for o in g.get(key) or []:
                    if o.get("Tag"):
                        self.tags[o["Tag"].lower()].append((a, key, o))
        self.links = defaultdict(list)
        for a, g in ok.items():
            for key in ("Door List", "TriggerList"):
                for o in g.get(key) or []:
                    to = (o.get("LinkedTo") or "").lower()
                    if to and o.get("LinkedToFlags"):
                        want = "Door List" if o["LinkedToFlags"] == 1 else "WaypointList"
                        hits = [t for t in self.tags.get(to, []) if t[1] == want]
                        if hits:
                            self.links[a].append((hits[0][0], o, key))
            for key in ("Creature List", "Placeable List", "Door List"):
                for o in g.get(key) or []:
                    tp = variables(o).get("warden_tele_wp")
                    for hit in self.tags.get((tp or "").lower(), [])[:1]:
                        self.links[a].append((hit[0], o, key))
        seen, todo = {"acad_lobby"} & set(ok), ["acad_lobby"]
        while todo:
            for b, _, _ in self.links[todo.pop()]:
                if b not in seen:
                    seen.add(b)
                    todo.append(b)
        # places you can only get to through a conversation still have a challenge rating or a known distance
        dist = set()
        f = d.module / "seeded_database" / "areadistances.txt"
        if f.exists():
            dist = set(re.findall(r"VALUES\('([a-z0-9_]+)','", f.read_text("utf8")))
        self.area_ids = [a for a in ok if a in seen or a in dist or variables(ok[a]).get("cr")]

    # ------------------------------------------------------------------ items
    def add_item(self, g, ref, **extra):
        name = self.I.name(g)
        value = self.I.value(g)
        it = {
            "name": name, "ref": ref, "base": g["BaseItem"], "type": self.I.base_name(g["BaseItem"]),
            "group": self.I.group(g), "desc": self.I.description(g), "props": self.I.properties(g),
            "kinds": self.I.property_kinds(g), "value": value, "icon": self.I.icon(g), "tiers": [], "rarity": None,
            "unique": True, "loot": False, "vars": variables(g), "plot": bool(g.get("Plot")),
            "sold": [], "worn": [], "quests": [], "held": [], "g": g, "slug": self.slug("items", name, ref),
        }
        it.update(extra)
        it["level"] = self.I.level(value)
        base = self.d.row("baseitems", g["BaseItem"])
        if num(base.get("numdice")):
            crit = int(num(base.get("critthreat"), 1))
            it["damage"] = f"{base['numdice']}d{base['dietoroll']}"
            it["crit"] = (f"{21 - crit}-20" if crit > 1 else "20") + f" / x{base.get('crithitmult', 2)}"
        weight = num(base.get("tenthlbs")) / 10
        if g["BaseItem"] == 16:
            ac = self.I.armor_ac(g)
            row = self.d.row("armor", ac)
            it["armor"] = {"ac": ac, "dex": row.get("dexbonus"), "check": row.get("accheck"), "fail": row.get("arcanefailure%")}
            weight = num(row.get("weight")) / 10
        elif g["BaseItem"] in (14, 56, 57):
            it["armor"] = {"ac": base.get("baseac"), "check": base.get("armorcheckpen"), "fail": base.get("arcanespellfailure")}
        it["weight"] = weight
        self.items[it["slug"]] = it
        self.item_by_name.setdefault((name.lower(), g["BaseItem"]), it)
        if it["unique"] or ref not in self.item_by_ref:
            self.item_by_ref[ref] = it
        return it

    def load_loot(self):
        for chest, kind, rarity, tier, unique, g in self.I.seeded_loot():
            ref, name = g["TemplateResRef"].lower(), self.I.name(g)
            if not name:
                continue
            it = self.item_by_name.get((name.lower(), g["BaseItem"]))
            # a few different items share a name, tell those apart by blueprint
            if it and it["ref"] != ref:
                it = next((i for i in self.items.values() if i["ref"] == ref and i["name"] == name), None)
            if not it:
                it = self.add_item(g, ref, unique=unique, loot=True)
            if tier not in it["tiers"]:
                it["tiers"].append(tier)
            it.setdefault("pools", set()).add(kind.lower())
            it["rarity"] = it["rarity"] or rarity
            self.chests[chest].append(it)

    def item(self, ref):
        """Find an item by blueprint name, adding it to the site the first time something uses it."""
        ref = (ref or "").lower()
        if not ref:
            return None
        if ref in self.item_by_ref:
            return self.item_by_ref[ref]
        g = self.d.res["uti"].get(ref)
        if not g:
            return None
        name = self.I.name(g)
        same = self.item_by_name.get(((variables(g).get("tfn_item_name") or name).lower(), g["BaseItem"]))
        if same:
            self.item_by_ref[ref] = same
            return same
        if not name or g["BaseItem"] in CREATURE_WEAPONS:
            return None
        return self.add_item(g, ref)

    def load_module_items(self):
        """Items that were added to the module after its loot tables were last seeded."""
        for ref, g in self.d.res["uti"].items():
            if ref in self.d.stock["uti"] or not re.match(r"(weapon|armor|apparel)\d+$", ref) or ref in self.item_by_ref:
                continue
            if not self.I.name(g) or g["BaseItem"] in CREATURE_WEAPONS:
                continue
            it = self.item(ref)
            if it and it["ref"] == ref:
                tier = self.I.tier(g, it["value"])
                if tier:
                    it["tiers"], it["loot"], it["estimated"] = [tier], True, True

    # ------------------------------------------------------------------ creatures
    def portrait(self, g):
        p = (g.get("Portrait") or "").lower()
        if p in self.portraits:
            return p
        row = self.d.row("portraits", g.get("PortraitId", 0))
        for base in (row.get("baseresref"),):
            if base:
                for cand in (f"po_{base.lower()}", base.lower()):
                    if cand in self.portraits and "nopic" not in cand:
                        return cand
        app = (self.d.row("appearance", g.get("Appearance_Type")).get("portrait") or "").lower()
        for cand in (app, app + "_"):
            if cand in self.portraits:
                return cand
        return None

    def bab(self, classes):
        total = 0
        for cid, lvl in classes:
            t = self.d.row("classes", cid).get("attackbonustable")
            total += int(num(self.d.row(t, lvl - 1).get("bab"))) if t and lvl else 0
        return total

    def saves(self, classes):
        out = [0, 0, 0]
        for cid, lvl in classes:
            r = self.d.row(self.d.row("classes", cid).get("savingthrowtable") or "", lvl - 1) if lvl else {}
            for i, k in enumerate(("fortsave", "refsave", "willsave")):
                out[i] += int(num(r.get(k)))
        return out

    def gear(self, g, slots=False):
        out = []
        for e in g.get("Equip_ItemList") or []:
            ref = (e.get("EquippedRes") or e.get("TemplateResRef") or "").lower()
            raw = e if "PropertiesList" in e else self.d.res["uti"].get(ref)
            if raw:
                out.append((ref, raw, e.get("__struct_id", 0)) if slots else (ref, raw))
        return out

    def stats(self, g):
        d = self.d
        classes = [(c["Class"], c["ClassLevel"]) for c in g.get("ClassList") or []]
        hd = sum(l for _, l in classes)
        # Str/Dex/... in a blueprint are before racial adjustments
        race = d.row("racialtypes", g.get("Race", 0))
        ab = {a: g.get(a, 10) + int(num(race.get(a.lower() + "adjust"))) for a in ABILITIES}
        gear = self.gear(g)
        ac, best, attack, shield, dex_cap = Counter(), {}, 0, 0, 99
        attacks, immunities, defences = [], [], []
        for ref, it in gear:
            base = it["BaseItem"]
            bucket = {16: "armor", 14: "shield", 56: "shield", 57: "shield", 19: "natural", 26: "dodge"}.get(base, "deflection")
            if base == 16:
                a = self.I.armor_ac(it)
                ac["base"] = max(ac["base"], a)
                dex_cap = min(dex_cap, int(num(d.row("armor", a).get("dexbonus"), 99)))
            if base in (14, 56, 57):
                shield = max(shield, int(num(d.row("baseitems", base).get("baseac"))))
            weapon_bonus = 0
            for p in it.get("PropertiesList") or []:
                if p["PropertyName"] == 0:
                    best[("ab", p["Subtype"])] = best.get(("ab", p["Subtype"]), 0) + p["CostValue"]
                elif p["PropertyName"] == 1:
                    ac[bucket] = ac[bucket] + p["CostValue"] if bucket == "dodge" else max(ac[bucket], p["CostValue"])
                elif p["PropertyName"] in (6, 56):
                    weapon_bonus = max(weapon_bonus, p["CostValue"])
                elif p["PropertyName"] in (20, 22, 23, 24, 37, 39, 51, 53):
                    t = self.I.property_text(p)
                    if t and t not in defences:
                        defences.append(t)
            if base in CREATURE_WEAPONS and base != 73 or num(d.row("baseitems", base).get("weapontype")):
                attack = max(attack, weapon_bonus)
                if base in CREATURE_WEAPONS:
                    attacks += [t for t in self.I.properties(it) if t not in attacks]
        for (_, i), v in best.items():
            if i < 6:
                ab[ABILITIES[i]] += v
        size_row = d.row("creaturesize", int(num(d.row("appearance", g.get("Appearance_Type")).get("sizecategory"), 3)))
        size = int(num(size_row.get("acattackmod")))
        dex = min(mod(ab["Dex"]), dex_cap)
        armor = 10 + size + dex + g.get("NaturalAC", 0) + ac["base"] + ac["armor"] + shield + ac["shield"] \
            + ac["natural"] + ac["deflection"] + ac["dodge"]
        feats = {f["Feat"] for f in g.get("FeatList") or []}
        ranged = any(it["BaseItem"] in (6, 7, 8, 11, 31, 59, 61, 63) for _, it in gear)
        hit = mod(ab["Str"])
        if ranged or 42 in feats and mod(ab["Dex"]) > hit:  # 42 = Weapon Finesse
            hit = mod(ab["Dex"])
        fort, ref_, will = self.saves(classes)
        var = variables(g)
        dice = [(int(num(d.row("classes", c).get("hitdie"), 8)), l) for c, l in classes]
        top = sum(h * l for h, l in dice) + mod(ab["Con"]) * hd
        # inc_general.nss: bosses get full hit points, everyone else rolls and never gets less than half a die
        maxed = var.get("boss") or var.get("semiboss") or var.get("rare") or g.get("IsImmortal")
        low = top if maxed else sum(h // 2 * l for h, l in dice) + mod(ab["Con"]) * hd
        return {
            "classes": [f"{d.tlk(d.row('classes', c).get('name')) or 'Creature'} {l}" for c, l in classes], "hd": hd,
            "abilities": ab, "ac": armor, "ab": self.bab(classes) + hit + size + attack,
            "hp": (max(1, low), max(1, top)),
            "saves": (fort + mod(ab["Con"]) + g.get("fortbonus", 0), ref_ + mod(ab["Dex"]) + g.get("refbonus", 0),
                      will + mod(ab["Wis"]) + g.get("willbonus", 0)),
            "race": d.tlk(race.get("name")), "attacks": attacks, "defences": defences,
        }

    def creature(self, g, ref):
        """One entry per blueprint, or per name where an area renames a stock creature."""
        ref = ref.lower()
        name, last = self.d.text(g.get("FirstName")), self.d.text(g.get("LastName"))
        if last and not name.endswith(last):
            name = f"{name} {last}".strip()
        name = re.sub(r"<[^>]*>", "", name).strip()
        if not name:
            return None
        key = (ref, name)
        if key in self.creatures:
            c = self.creatures[key]
            for k, v in variables(g).items():
                c["vars"].setdefault(k, v)
            return c
        d, var = self.d, variables(g)
        hostile = self.hostile(g.get("FactionID", 0))
        boss = "Boss" if var.get("boss") else "Semi-boss" if var.get("semiboss") else "Rare" if var.get("rare") else None
        kind = "companion" if ref.startswith(HENCHMAN) or var.get("follower") else "enemy" if hostile or boss else "npc"
        skills = []
        for i, s in enumerate(g.get("SkillList") or []):
            if s.get("Rank"):
                skills.append((d.tlk(d.row("skills", i).get("name")), s["Rank"]))
        spells = defaultdict(Counter)
        for c in g.get("ClassList") or []:
            for lv in range(10):
                known = c.get(f"MemorizedList{lv}") or c.get(f"KnownList{lv}") or []
                for s in known:
                    spells[lv][d.tlk(d.row("spells", s["Spell"]).get("name"))] += 1
        special = Counter(d.tlk(d.row("spells", s["Spell"]).get("name")) for s in g.get("SpecAbilityList") or [])
        feats = sorted({d.tlk(d.row("feat", f["Feat"]).get("feat")) for f in g.get("FeatList") or []} - {""})
        cr = g.get("ChallengeRating", 0)
        out = {
            "name": name, "ref": ref, "kind": kind, "boss": boss, "vars": dict(var), "cr": cr, "portrait": self.portrait(g),
            "desc": self.d.text(g.get("Description")), "hostile": hostile, "faction": self.factions.get(g.get("FactionID"), ""),
            "skills": skills, "spells": {k: sorted(v.items()) for k, v in sorted(spells.items())},
            "special": sorted(special.items()), "feats": feats, "gear": [], "where": {}, "quests": [], "sells": None,
            "random_gear": bool(re.match(r"rand_", str(var.get("spawn_script", "")))),
            "slug": self.slug("creatures", name, ref), **self.stats(g),
        }
        out["drops"] = {}
        for r, raw, slot in self.gear(g, slots=True):
            if raw["BaseItem"] in CREATURE_WEAPONS:
                continue
            it = self.item(r)
            if it and it not in out["gear"]:
                out["gear"].append(it)
                if out not in it["worn"]:
                    it["worn"].append(out)
            # inc_lootselect: when a creature rolls equipment of a tier, there's a 70% chance it drops something it has
            # equipped of that tier instead. Only the eleven worn slots count (not ammo), and only items in the loot pool.
            if it and slot and slot < DROP_SLOTS:
                out["drops"][it["slug"]] = it
        self.creatures[key] = out
        return out

    def creature_ref(self, ref):
        g = self.d.res["utc"].get((ref or "").lower())
        return self.creature(g, ref) if g else None

    def hostile(self, faction):
        return self.reputation.get(faction, 50) <= 10

    # ------------------------------------------------------------------ quests
    def load_journal(self):
        fac = next(iter(self.d.res["fac"].values()))
        self.factions = {i: f["FactionName"] for i, f in enumerate(fac["FactionList"])}
        self.reputation = {r["FactionID2"]: r["FactionRep"] for r in fac["RepList"] if r["FactionID1"] == 0}
        for c in next(iter(self.d.res["jrl"].values()))["Categories"]:
            tag, name = c["Tag"].lower(), self.d.text(c["Name"])
            stages = [{"id": e["ID"], "text": self.d.text(e["Text"]), "end": bool(e["End"]), "from": [], "needs": []}
                      for e in sorted(c["EntryList"], key=lambda e: e["ID"])]
            self.quests[tag] = {
                "tag": tag, "name": name, "slug": self.slug("quests", name, tag), "stages": stages,
                "kind": "Bounty" if tag.startswith("b_") else "Quest", "level": None, "areas": [], "rewards": [],
                "main": c.get("Priority") in (0, 1) and not tag.startswith("b_"),
            }
        self.steps = []

    def quest_vars(self, var, source, area, note=""):
        """Quest progress lives in variables called quest1, quest1_prereq1, quest1_reward_gold and so on."""
        for k, v in var.items():
            m = re.fullmatch(r"quest(\d+)", k)
            s = re.fullmatch(r"(\d\d)_([qb]_\w+)", str(v).strip()) if m else None
            if not s or s[2].lower() not in self.quests:
                continue
            q, n = self.quests[s[2].lower()], int(s[1])
            stage = next((x for x in q["stages"] if x["id"] == n), None)
            if not stage:
                continue
            get = lambda x: var.get(f"quest{m[1]}_{x}")
            entry = {"source": source, "area": area, "note": note, "gold": get("reward_gold"),
                     "item": self.item(get("reward_item")) if get("reward_item") else None,
                     "kill": bool(var.get("quest_kill")), "drops": self.item(var.get("quest_item")), "xp": None}
            tier, level = get("reward_xp_tier"), get("reward_xp_level")
            if tier and level:
                base = self.quest_xp.get(tier, 0)
                entry["xp"], entry["level"] = round(base + base * level * self.xp_per_level), level
                q["level"] = max(q["level"] or 0, level)
            for i in range(1, 10):
                p = re.fullmatch(r"(\d\d)_(\w+)", str(get(f"prereq{i}") or "").strip())
                if p and p[2].lower() in self.quests and p[2].lower() != q["tag"]:
                    need = (self.quests[p[2].lower()], int(p[1]))
                    if need not in stage["needs"]:
                        stage["needs"].append(need)
            quiet = get("nohighlight") and not (entry["gold"] or entry["item"] or entry["xp"])
            old = next((e for e in stage["from"] if e["area"] is area and (
                e["source"] is source or source.get("object") and e["source"].get("object") == source["object"])), None)
            if old:
                for k2 in ("gold", "item", "xp"):
                    old[k2] = old[k2] or entry[k2]
            elif not quiet:
                stage["from"].append(entry)
            if isinstance(source, dict) and "quests" in source and q not in source["quests"]:
                source["quests"].append(q)
            if entry["item"] and q not in entry["item"]["quests"]:
                entry["item"]["quests"].append(q)
            if entry["drops"] and q not in entry["drops"]["quests"]:
                entry["drops"]["quests"].append(q)

    # ------------------------------------------------------------------ areas
    def encounter(self, ref):
        g = self.d.res["ute"].get((ref or "").lower())
        if not g:
            return None
        out = {"creatures": [], "rare": None}
        for c in g.get("CreatureList") or []:
            cr = self.creature_ref(c["ResRef"])
            if cr and cr not in [x for x, _ in out["creatures"]]:
                out["creatures"].append((cr, bool(c.get("SingleSpawn"))))
        rare = variables(g).get("rare")
        out["rare"] = self.creature_ref(rare) if rare else None
        return out

    def load_areas(self):
        d = self.d
        for a in self.area_ids:
            are = d.res["are"][a]
            name = re.sub(r"\s+", " ", d.text(are["Name"]))
            region, _, rest = name.partition(" - ")
            ts = d.tilesets.get(are["Tileset"].lower(), {})
            self.areas[a] = {
                "id": a, "name": name, "region": region, "short": rest or name, "slug": self.slug("areas", name, a),
                "w": are["Width"], "h": are["Height"], "tileset": are["Tileset"].lower(), "setting": ts.get("name"),
                "tiles": [(t["Tile_ID"], t["Tile_Orientation"]) for t in are["Tile_List"]],
                "norest": bool(are.get("NoRest")), "interior": bool(ts.get("interior")), "creatures": {}, "npcs": {},
                "random": [], "links": [], "marks": [], "treasure": Counter(), "containers": Counter(), "locks": [], "events": [], "quests": [],
                "screen": None, "merchants": [], "hidemap": False,
            }
            scr = (d.row("loadscreens", are.get("LoadScreenID", 0)).get("bmpresref") or "").lower()
            if scr in self.loadscreens:
                self.areas[a]["screen"] = scr
        for a in self.area_ids:
            self.load_area(self.areas[a], d.res["git"][a])

    def load_area(self, area, g):
        d, var = self.d, variables(g)
        area["cr"] = var.get("cr")
        area["ambush"] = bool(var.get("ambush"))
        area["trapped"] = bool(var.get("trapped"))
        scripts = sorted({v for k, v in var.items() if re.fullmatch(r"event\d", k) and v})
        area["events"] = sorted({EVENTS.get(v) or v.removeprefix("eve_").replace("_", " ").capitalize() for v in scripts})
        for v in scripts:
            code = d.script(v)
            shop = re.search(r'CreateEventStore\("(\w+)"', code)
            for ref in dict.fromkeys(re.findall(r'CreateEventCreature\("(\w+)"', code)):
                c = self.creature_ref(ref)
                if c:
                    c["where"].setdefault(area["id"], "event")
                    if shop and "travel" in ref:
                        c["shop"] = shop[1].lower()
        mark = lambda kind, o, label, url=None, pic=None: area["marks"].append({
            "k": kind, "x": round(o.get("XPosition", o.get("X", 0)), 1), "y": round(o.get("YPosition", o.get("Y", 0)), 1),
            "t": label, "u": url, "p": pic})
        # random spawns
        for i in range(1, 10):
            enc = self.encounter(var.get(f"random{i}"))
            if enc and enc["creatures"]:
                area["random"].append({"count": var.get(f"random{i}_spawns"), **enc})
                for c, _ in enc["creatures"] + ([(enc["rare"], True)] if enc["rare"] else []):
                    c["where"].setdefault(area["id"], "random")
        # everything placed by hand
        for o in g.get("Creature List") or []:
            ref = (o.get("TemplateResRef") or "").lower()
            if re.fullmatch(r"random\d", ref):
                mark("spawn", o, "Random spawn")
                continue
            if ref.startswith("_"):
                continue
            c = self.creature(o, ref)
            if not c:
                continue
            c["where"][area["id"]] = "placed"
            bucket = area["creatures"] if c["kind"] == "enemy" else area["npcs"]
            bucket[c["slug"]] = (c, bucket.get(c["slug"], (c, 0))[1] + 1)
            self.quest_vars({**variables(d.res["utc"].get(ref, {})), **variables(o)}, c, area)
            shop = variables(o).get("merchant") or c["vars"].get("merchant")
            if shop:
                c["shop"] = shop.lower()
            special = c["boss"] or shop or c["quests"] or c["kind"] == "companion"
            if c["kind"] == "enemy":
                mark("boss" if c["boss"] else "enemy", o, c["name"], ("creatures", c["slug"]), c["portrait"])
            elif special or o.get("Conversation") and len(self.d.text(o.get("FirstName"))) > 2 and not c["name"].endswith("er"):
                mark("shop" if shop else "quest" if c["quests"] else "npc", o, c["name"], ("creatures", c["slug"]), c["portrait"])
        for b, o, key in self.links[area["id"]]:
            if b == area["id"] or b not in self.areas:
                continue
            to = self.areas[b]
            if to not in area["links"]:
                area["links"].append(to)
            mark("exit", self.center(o), to["name"], ("areas", to["slug"]))
            if o.get("Locked"):
                area["locks"].append(self.lock(o, "Way to " + to["name"]))
        for o in g.get("WaypointList") or []:
            if o.get("HasMapNote") and o.get("MapNoteEnabled", 1):
                t = d.text(o.get("MapNote"))
                if t:
                    mark("note", o, t)
        for o in g.get("Placeable List") or []:
            tpl = d.res["utp"].get((o.get("TemplateResRef") or "").lower(), {})
            v = {**variables(tpl), **variables(o)}
            name = d.text(o.get("LocName")) or "Object"
            size = v.get("treasure")
            pic = self.portrait(o) or self.portrait(tpl)
            if any(re.fullmatch(r"quest\d+", k) for k in v):
                src = {"object": name}
                self.quest_vars(v, src, area)
                mark("quest", o, name, None, pic)
            elif size in ("low", "medium", "high"):
                area["treasure"][size] += 1
                area["containers"][(name, size, pic)] += 1
                if size == "high" or v.get("boss"):
                    mark("chest", o, name, None, pic)
            if size and o.get("Locked"):
                area["locks"].append(self.lock(o, name))
            for e in o.get("ItemList") or []:
                ref = (e.get("TemplateResRef") or e.get("InventoryRes") or "").lower()
                it = self.item(ref)
                if it and area not in it["held"]:
                    it["held"].append(area)
        for key in ("Door List", "TriggerList"):
            for o in g.get(key) or []:
                name = d.text(o.get("LocName") or o.get("LocalizedName")) or "Trigger"
                self.quest_vars(variables(o), {"object": name, "trigger": key == "TriggerList"}, area)

    def center(self, o):
        """Triggers are placed by corner, so mark the middle of their outline."""
        pts = o.get("Geometry")
        if not pts:
            return o
        return {"XPosition": o["XPosition"] + average([p.get("PointX", 0) for p in pts]),
                "YPosition": o["YPosition"] + average([p.get("PointY", 0) for p in pts])}

    def lock(self, o, name):
        return {"name": name, "dc": o.get("OpenLockDC"), "key": bool(o.get("KeyRequired"))}

    # ------------------------------------------------------------------ merchants
    def load_merchants(self):
        d = self.d
        stores = {}
        for ref, g in d.res["utm"].items():
            if ref not in d.stock["utm"]:
                stores[(g.get("Tag") or ref).lower()] = g
        for c in list(self.creatures.values()):
            tag = c.get("shop")
            g = stores.get(tag)
            if not g or tag in self.merchants:
                if tag in self.merchants:
                    self.merchants[tag]["owners"].append(c)
                    c["sells"] = self.merchants[tag]
                continue
            stock = []

            def add(it):
                if it and it not in stock:
                    stock.append(it)
            for page in g.get("StoreList") or []:
                for e in page.get("ItemList") or []:
                    add(self.item(e.get("InventoryRes") or e.get("TemplateResRef")))
            script = re.sub(r"//.*|/\*.*?\*/", "", d.script(tag))
            for chest, base, word in re.findall(
                    r'^\s*CopyChest\(\s*\w+\s*,\s*"(\w+)"\s*(?:,\s*(\w+))?\s*(?:,\s*"([^"]*)")?', script, re.M):
                want = self.base_items.get(base, int(base) if base.isdigit() else 256) if base else 256
                for it in self.chests.get(chest, []):
                    if want in (256, it["base"]) and (not word or word in it["desc"]):
                        add(it)
            random = []
            for tier, kind in re.findall(r"SelectLootItemFixedTier\w*\(\s*\w+\s*,\s*(\w+)\s*,\s*LOOT_TYPE_(\w+)", script):
                label = LOOT_WORDS.get(kind, kind.lower())
                if (tier, label, kind) not in random:
                    random.append((tier, label, kind))
            tiers, pools = defaultdict(set), defaultdict(set)
            for tier, label, kind in random:
                tiers[label].add(int(tier) if tier.isdigit() else 0)
                pools[label] |= LOOT_POOLS.get(kind, set())
            shop = {"tag": tag, "name": d.text(g.get("LocName")), "owners": [c], "stock": stock,
                    "random": [(label, sorted(t - {0}), sorted(pools[label])) for label, t in tiers.items()],
                    "markup": g.get("MarkUp"), "markdown": g.get("MarkDown"), "gold": g.get("StoreGold", -1),
                    "maxbuy": g.get("MaxBuyPrice", -1), "identify": g.get("IdentifyPrice", -1),
                    "slug": self.slug("merchants", c["name"], tag)}
            c["sells"] = shop
            self.merchants[tag] = shop
            for it in stock:
                it["sold"].append(shop)

    # ------------------------------------------------------------------ last links
    def link_quests(self):
        # wandering quest targets never get placed by hand, so pick them up from their blueprints
        for c in list(self.creatures.values()):
            tpl = variables(self.d.res["utc"].get(c["ref"], {}))
            if tpl.get("quest1") and c["where"] and not c["quests"]:
                self.quest_vars(tpl, c, self.areas[next(iter(c["where"]))])
        for ref, g in self.d.res["uti"].items():
            v = variables(g)
            for k, s in v.items():
                m = re.fullmatch(r"\d\d_([qb]_\w+)", str(s)) if re.fullmatch(r"quest\d+", k) else None
                q = m and self.quests.get(m[1].lower())
                it = q and self.item(ref)
                if it and q not in it["quests"]:
                    it["quests"].append(q)
        for q in self.quests.values():
            for st in q["stages"]:
                # invisible triggers only help when nobody else moves the quest along
                st["from"] = [e for e in st["from"] if not e["source"].get("trigger")] or st["from"]
                for e in st["from"]:
                    if e["area"] and e["area"] not in q["areas"]:
                        q["areas"].append(e["area"])
                    if e["area"] and q not in e["area"]["quests"]:
                        e["area"]["quests"].append(q)
                    if e["gold"] or e["item"] or e["xp"]:
                        q["rewards"].append(e)

    def finish(self):
        for it in self.items.values():
            it["tiers"].sort()
        # Common folk with nothing to say or sell are noise on their own page, but stay listed on the area
        for c in self.creatures.values():
            c["drops"] = {slug for slug, it in c.get("drops", {}).items() if it["tiers"]}
            c["areas"] = [(self.areas[a], how) for a, how in c["where"].items()]
            c["areas"].sort(key=lambda x: (x[0]["cr"] or 0, x[0]["name"]))
        for m in self.merchants.values():
            m["areas"] = [a for o in m["owners"] for a, _ in o["areas"]]
            for a in m["areas"]:
                if m not in a["merchants"]:
                    a["merchants"].append(m)
        self.creatures = {c["slug"]: c for c in self.creatures.values() if c["where"]}
        for it in self.items.values():
            it["worn"] = [c for c in it["worn"] if c["slug"] in self.creatures]
        # drop anything that turned out to have no source at all
        self.items = {s: i for s, i in self.items.items()
                      if i["loot"] or i["sold"] or i["worn"] or i["quests"] or i["held"]}
        self.areas = {a["slug"]: a for a in self.areas.values()}
        # journal entries nothing in the world ever hands out are leftovers or not finished yet
        self.quests = {q["slug"]: q for q in self.quests.values() if any(s["from"] for s in q["stages"])}
