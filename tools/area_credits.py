"""Works out who made each area from tfn-module's git history.

The build does this by itself whenever the module checkout has its full history, which build.py's
own download does. Running it by hand writes the result to content/credits.json, which is what the
build falls back on when it only has a shallow copy of the module:

    python tools/area_credits.py ../tfn-module

"Made by" is whoever added the area's .are file. "With work by" is anyone else with at least two
commits that changed that area and no more than two others, so module-wide clean-ups don't count.
Credits that git can't show, like prefab areas from other modules, are in OVERRIDES with where
they come from.
"""
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

# git author name -> the name people know them by (the in-game credits list uses these)
NAMES = {
    "Brian To": "b5635", "b5635": "b5635", "dyenchay": "dyenchay",
    "Logg-y": "Loggy",
    "Sean O'Brien": "Qlippoth", "SeanMJOBrien": "Qlippoth", "seano": "Qlippoth",
    "Ed Burke (tinygiant)": "tinygiant98", "Ed Burke": "tinygiant98",
    "Pomprant1": "Pomprant", "lootabox": "LootaBox",
}

OVERRIDES = {
    # in-game credits: "SnowHunter - Area", neverwintervault.org grizzly-bear-cave prefab (tfn-module f0eb2d8)
    "grizzlycave": {"by": ["SnowHunter"]},
    # tfn-module 5c6c33d "Added Qlippoth's Androd's estate PR"
    "dock_androd": {"by": ["Qlippoth"]},
    # the area's own comment: "Area created by Paul Kettlebones"
    "blak_argali": {"by": ["Paul Kettlebones"]},
}

AREA_FILE = re.compile(r"src/(are|git)/(.+)\.(are|git)\.json$")


def history(module):
    out = subprocess.run(["git", "-C", str(module), "log", "--reverse", "-M", "--format=@@%an", "--name-status", "--",
                          "src/are/", "src/git/"], check=True, stdout=subprocess.PIPE, text=True).stdout
    commits = []
    for line in out.splitlines():
        if line.startswith("@@"):
            commits.append((NAMES.get(line[2:], line[2:]), []))
        elif line.strip():
            status, *paths = line.split("\t")
            commits[-1][1].append((status, paths))
    return commits


def has_history(module):
    try:
        out = subprocess.run(["git", "-C", str(module), "rev-parse", "--is-shallow-repository"], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, text=True)
    except FileNotFoundError:
        return False
    return out.returncode == 0 and out.stdout.strip() == "false"


def compute(module, w):
    """{area id: {"by": [...], "with": [...]}} for the areas in world w, or None without the module's history."""
    if not has_history(module):
        return None
    first, work = {}, defaultdict(Counter)
    for who, files in history(module):
        touched = set()
        for status, paths in files:
            m = AREA_FILE.match(paths[-1])
            if not m:
                continue
            area = m.group(2)
            if status.startswith("R"):
                old = AREA_FILE.match(paths[0])
                if old and old.group(2) in first:
                    first.setdefault(area, first[old.group(2)])
            if status.startswith("A") and m.group(1) == "are":
                first.setdefault(area, who)
            touched.add(area)
        if len(touched) <= 3:
            for area in touched:
                work[area][who] += 1

    areas = {}
    for a in sorted(w.areas.values(), key=lambda a: a["id"]):
        made = OVERRIDES.get(a["id"], {}).get("by") or ([first[a["id"]]] if a["id"] in first else [])
        extra = sorted(k for k, n in work[a["id"]].items() if n >= 2 and k not in made)
        if made:
            areas[a["id"]] = {"by": made, "with": extra}
    return areas


def main():
    module = Path(sys.argv[1]).resolve()
    from tfn import Data
    from world import World
    areas = compute(module, World(Data(module)))
    if areas is None:
        sys.exit(f"{module} has no git history (it's a shallow or missing clone), so who made each area can't be worked out")
    path = ROOT / "content" / "credits.json"
    data = json.loads(path.read_text("utf8")) if path.exists() else {}
    data["areas"] = areas
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", "utf8")
    print(f"{len(areas)} areas credited: {dict(Counter(n for v in areas.values() for n in v['by']))}")


if __name__ == "__main__":
    main()
