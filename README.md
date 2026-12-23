# The Frozen North website

The player guide and database for [The Frozen North](https://the-frozen-north.github.io), a Neverwinter Nights: Enhanced Edition server. It has a walkthrough, plus every item, enemy, area, quest and merchant.

The database pages come straight from [tfn-module](https://github.com/The-Frozen-North/tfn-module). Add an item or an area there, rebuild, and it shows up here.

## Build it

You need Python 3.11 or newer and git.

```
pip install -r requirements.txt
python build.py --serve
```

That downloads the parts of tfn-module it needs into `.cache/`, builds the site into `_site/`, and serves it at http://localhost:8000. Run it again later and it pulls the latest module first.

If you already have the module checked out, use that copy instead:

```
python build.py --module ../tfn-module --serve
```

`--ref some-branch` builds from another branch, tag or commit.

## Editing guides

Guide pages are markdown files in `content/guide/`. The bit at the top sets the title, section and order. Names of items, creatures, areas and quests turn into links on their own.

Portraits get added on their own too: each section ends with a row of faces for the people and creatures it links to, and a heading named after an area gets that area's load screen under it. To show creatures the text doesn't name, put `[faces: ref ref]` on a line of its own, using their blueprint resrefs.

## Credits

`content/credits.json` holds who made each area and the credit line for each guide. Guides pick theirs with `credit:` at the top. Area credits are worked out from tfn-module's history on every build, so new areas get credited by themselves. The build downloads the module's full history for this (but not old file contents, so it stays small). Building from a shallow copy of the module falls back on the area credits saved in `content/credits.json`; `python tools/area_credits.py ../tfn-module` refreshes those from a full clone. The credits page also shows the module's own in-game credits board word for word.

When a guide comes from someone else's writing, keep their words as they wrote them.

## What's where

- `build.py` fetches the module and runs the build
- `tools/tfn.py` and `tools/world.py` read the module and link everything together
- `tools/items.py` works out item properties, value, level and tier
- `tools/render.py` writes the pages, using `templates/` and `static/`
- `gamedata/` holds what we need from the game itself: portraits, icon parts, minimap tiles, load screens, 2DAs and text

Item icons are stored in parts, the same way the game does it. The browser stacks the blade, guard and pommel of a sword, and dyes armor from the game's palettes. Maps get drawn from each tileset's minimap tiles.

## Refreshing the game data

GitHub can't see a game install, so `gamedata/` is committed. You only need to redo it if Beamdog changes something or the module starts using art that isn't in there:

```
pip install numpy
python tools/extract_gamedata.py "C:/path/to/Neverwinter Nights"
```

## Publishing

`.github/workflows/site.yml` builds and publishes the site when you push to `main`, once a day, and when you run it by hand from the Actions tab.

In the repo settings, Pages has to have its source set to "GitHub Actions".

To rebuild as soon as the module changes, make a fine-grained token that can write to this repo's contents, save it in tfn-module as a secret called `SITE_TOKEN`, and add this workflow there:

```yaml
name: Rebuild website
on:
  push:
    branches: [master]
    paths: ["src/**", "override/**", "seeded_database/**"]
jobs:
  ping:
    runs-on: ubuntu-latest
    steps:
      - run: gh api repos/The-Frozen-North/The-Frozen-North.github.io/dispatches -f event_type=module-updated
        env:
          GH_TOKEN: ${{ secrets.SITE_TOKEN }}
```

## License

The site's code and its own writing are under the [GNU Affero General Public License v3.0](LICENSE.md), the same license as tfn-module. The game files in `gamedata/` come from Neverwinter Nights: Enhanced Edition and belong to Beamdog, BioWare and Wizards of the Coast. Guides credited to other people come from their writing.
