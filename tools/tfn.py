"""Loads the tfn-module repo (nasher style JSON) plus the stock game data in gamedata/."""
import gzip
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import orjson

from nwnres import load_gff, parse_2da

GAMEDATA = Path(__file__).resolve().parent.parent / "gamedata"
DROP = re.compile(r"x?BodyPart_|Script|SoundList$|Sounds$|Tile_(Anim|Main|Src)|(Sun|Moon)[A-Z]|On[A-Z]")


def simplify(x):
    """Strip the type wrappers off a nasher JSON tree, leaving plain values."""
    if "type" in x and "value" in x and isinstance(x["type"], str):
        t, v = x["type"], x["value"]
        if t == "list":
            return [simplify(i) for i in v]
        if t == "struct":
            return simplify(v)
        if t == "cexolocstring":
            # "id" is the strref; numeric keys are languages (0 = English)
            text = v.get("0") or next((s for k, s in v.items() if k.isdigit()), None)
            ref = v.get("id", x.get("id", -1))
            return {"strref": ref, "text": text}
        return v.lower() if t == "resref" else v
    # __struct_id is plain: it says which slot an equipped item is in
    return {k: v if k == "__struct_id" else simplify(v) for k, v in x.items()
            if (isinstance(v, dict) and not DROP.match(k)) or k == "__struct_id"}


def load_json(path):
    return Path(path).name.split(".")[0].lower(), simplify(orjson.loads(Path(path).read_bytes()))


def read_gz(name):
    return orjson.loads(gzip.decompress((GAMEDATA / name).read_bytes()))


class Data:
    def __init__(self, module):
        self.module = Path(module)
        src = self.module / "src"
        jobs = [(ext, f) for ext in ("uti", "utc", "utp", "utd", "utm", "ute", "are", "git", "jrl", "fac")
                for f in sorted((src / ext).glob("*.json"))]
        self.res = {}
        with ProcessPoolExecutor() as pool:
            for (ext, _), (name, data) in zip(jobs, pool.map(load_json, [f for _, f in jobs], chunksize=32)):
                self.res.setdefault(ext, {})[name] = data
        stock = read_gz("blueprints.json.gz")
        self.stock = {ext: set(found) - set(self.res.get(ext, {})) for ext, found in stock.items()}
        for ext, found in stock.items():
            for name, data in found.items():
                self.res.setdefault(ext, {}).setdefault(name, data)
        # loose overrides that ship with the server
        for f in (self.module / "override").glob("*.uti"):
            self.res["uti"][f.stem.lower()] = load_gff(f.read_bytes())
        self.strings = read_gz("strings.json.gz")
        self.tilesets = read_gz("tilesets.json.gz")
        self._2da = {}

    def table(self, name):
        name = name.lower()
        if name not in self._2da:
            rows = []
            for folder in (self.module / "override", GAMEDATA / "2da"):
                f = folder / f"{name}.2da"
                if f.exists():
                    rows = parse_2da(f.read_bytes())
                    break
            self._2da[name] = rows
        return self._2da[name]

    def row(self, name, i):
        rows = self.table(name)
        return rows[i] if i is not None and 0 <= i < len(rows) else {}

    def tlk(self, ref):
        try:
            return self.strings.get(str(int(ref)), "")
        except (TypeError, ValueError):
            return ""

    def text(self, loc):
        if not loc:
            return ""
        if isinstance(loc, str):
            return loc
        return (loc.get("text") or self.tlk(loc.get("strref", -1)) or "").strip()

    def script(self, name):
        f = self.module / "src" / "nss" / f"{name}.nss"
        return f.read_text("latin1") if name and f.exists() else ""


def variables(obj):
    return {v["Name"].strip(): v.get("Value") for v in obj.get("VarTable") or [] if "Name" in v}
