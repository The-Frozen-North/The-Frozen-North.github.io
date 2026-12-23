---
title: Treasure maps
section: Reference
order: 31
summary: How to read a treasure map and find the red X.
credit: treasure
---

I'm expecting most people to come to this document either because they can't figure out what to do with the map, or can't work out where it is to go and complete it.

(If you want help, feel free to post a screenshot in #media on discord)

## Basics

Treasure maps occasionally turn up in loot. In certain areas (eg where Smugglers are found) they are more likely to show up.

They have two internal parameters:

1. Challenge rating. This simply copies the challenge rating of the area (this is roughly what level the designer thinks you should be to handle an area) where it was made. A map cannot take you to areas with higher challenge rating than its own value. Additionally, this governs the quality of the loot: loot quality is as if you killed a boss or regular enemies in the area where you got the map. For example, if you get a map from Meldanen's Estate, this will only ever direct you to locations that are level 3 or below - which happens to be only the locations inside Neverwinter itself.  
2. Difficulty. This is simply the "zoom" on the map. There are four difficulties, with the fourth intentionally being very difficult simply due to not showing much of the surrounding area at all. Higher difficulty maps are more likely to have more higher quality items in, but nothing is ever guaranteed.

Maps obtained in the world are likely to lead to a location relatively close to where they were obtained, typically within 3-4 areas distance, though sometimes a little further. Sometimes, their location is drawn completely at random among all possible locations that are at or below the map's challenge rating.

The solution location of a map is fixed, unless something happens to the server (eg an update changes an area which makes the old location invalid) in which case they will select a new solution, most likely in another area. If the area surrounding the solution point changes but the solution itself remains valid, the map should update to match its new surroundings.

As is tradition, the maps themselves are always oriented with North at the top.

Solution locations are mostly "natural" areas. Some artificial areas are included, such as Neverwinter districts and other settlements. Interior artificial areas are mostly excluded, with exceptions being places that are historic locations such as Castle Never, the Temple of Tyr, the Academy Lobby, and the Cloaktower.

Once near the marked location, use the button on the map's UI.

The Search skill increases the maximum allowed distance (base 5m) from the "true" location by 5% per rank.

### Andriel

Andriel in Highcliff sells maps, at the rate of 1 per 23h real time per character. Persuade can be used to lower the cost slightly, but less so than other things. Given the expense, this is not necessarily always going to be a good deal or reward more than the cost, but it is a reliable way to get maps for those that find them enjoyable.

The cost of Andriel's maps scales with the level of the character buying them, and the challenge rating of his maps is picked randomly within the purchaser's HD ± 1. The difficulty of his maps is however heavily slanted towards the higher end of the spectrum.

Unlike other maps, his maps will always pick somewhere completely random in the world within the map's challenge rating.

### Map "Chains"

The rewards chest from a treasure map can itself contain one (or more rarely, several) maps of its own. These maps will be of higher challenge rating *and* difficulty than the maps that spawned the chest, and are much more likely to pick a completely random solution location rather than a nearby one.

## Solving

### What does a map actually display?

In NWN, every point inside an area, including places where creatures cannot walk, has a "surface material". Some of these are walkable and reflect what sounds and effects to make when creatures move on them (eg grass, stone, dirt, metal). Others are not walkable, though the **vast majority of tiles simply use the one "wall" material for this** despite there being designations for types of these (such as "bottomless pit", "deep water", "lava" etc).

The map's background colour represents the most common surface material in the pictured region around the treasure location. It then draws lines to show where surface materials *change*, but it will never draw lines for the background material.

These are the internal surface material names, and the colours they draw on treasure maps. Note that "NotDefined" is actually the generic "wall" that is used for **virtually all unwalkable surfaces**. Many of these realistically will never show up, and the most important ones are: NotDefined/"Wall", Dirt, Grass, Stone, Wood, Carpet, Sand, Snow, and Water.

### Suggested order of observations

#### Compass text

Maps of the nine core Underdark areas will have black letters indicating the compass direction of the map where they are found. This will usually be in the bottom left of the map, or extremely rarely in the bottom right of the map. The presence of a compass direction (or "C" for central) is a giveaway that the map is in the corresponding Underdark area.

This map for instance is located somewhere in the eastern Underdark section.

Note that this applies *only* to the nine central areas of the Underdark that prevent the minimap being opened, maps of other Underdark areas (such as Lith My'athar) have no such marking.

This is a rare example of a map with the text on the right (which avoids collision with the X).

#### Surface materials

Most maps have relatively few surface materials, which immediately gives away the kind of area it is. If the map background is "wall" coloured, the most common edges reveal the primary walkable terrain type (which for the above image is a dirt walkable area on the "wall" background). This should give some indication of what sort of area types and tilesets might be shown.

This can however have its pitfalls. Stone walkable areas can be caves, but they can also be Neverwinter districts!

#### Red X location

The red X of a map will always be in the centre of the map, except if the location is close to the edge of its area. If that is the case, the map avoids displaying a lot of blank space over the area boundary, and instead shifts to display more of the real area and offsets the red X accordingly.

For example, this difficult map has its red X shifted upwards slightly, which means that the top of the map is lying against the edge of the area. In this case, the stone strip on the right hand edge is the road along the northern exit of Highcliff.

This also means that a large amount of "blank" unwalkable terrain is always actually inside the area boundary, which can itself be a clue.

This (also very difficult) map has little land on it, but the fact the expanse to the south and west is within the area bounds greatly reduces the places it can be: this is actually the abandoned house overlooking the sea (hence the empty tiles in the area) a little south of Port Llast.

### Tileset clues

This map has the "busy" look that is typical of many Forest tileset areas. Its large number of ruins and other obstacles however points towards the Goblin Village. The map struggles to draw the ruined buildings correctly, but seeing it beneath the ruined building at the northeast corner and roughly inline with the gate makes finding the marked area possible without too much difficulty.

![](images/treasure-map-01.webp)

This is a very high level map, the "busy" and leaf "bubbles" make it yet another example of a Neverwinter Wood map. This one happens to be a point in the North area.

![](images/treasure-map-02.webp)

This is another high level map, this time in the Aqueduct Kobold Caves. Notably, the background is Stone coloured revealing a cave, and the X being at the top edge greatly reduces the amount of area to check in each cave.

(This is, unless you remember that the Kobold cave is shaped like this, but as an area unrelated to quests that seems a bit unlikely).

![](images/treasure-map-03.webp)

The "disjointed" rocks and water, and long narrow paths are typical of Mount Hotenow. Deepfolk Pass can look similar, though.

![](images/treasure-map-04.webp)

This is a fairly uncommon example of an Underdark tileset map that *isn't* a core area, hence the absence of the compass mark. This one happens to be the Formian Hive.

![](images/treasure-map-05.webp)

This area might at first glance like a cave (stone background) that contains grass, but the grey is actually slightly lighter. This is a snowy area!
