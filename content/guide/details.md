---
title: How things work
section: Reference
order: 30
summary: Area refreshes, henchman gear, loot drops, restocks and party XP.
credit: walkthrough
---

This is a collection of subjects where detailed explanation seems useful, but the topic doesn't really have a place in the content walkthroughs at all, or in the full depth of the subject.

The order of this section is simply alphabetical rather than an attempt to reflect perceived importance or priority.

## Area refreshing

Upon entering an area, its contents load. A timer then starts - for most areas, this is 1 hour, though some areas refresh faster than this - this includes most of Neverwinter, and certain quest related areas where killing questgivers is possible such as Ferdinand's cave and the basilisk/gorgon caves. The timer slowly ticks upwards, until it reaches 50 minutes (or 5/6 progress).

Once past that point, the timer will count backwards if any players are in the area. This means that an area will not refresh immediately after a player has spent time clearing it, and that "peeking" in on it briefly to see if it has refreshed will not meaningfully change its refreshing progress.

## Bounty List

Every bounty is on the [quests page](/quests/) with its rewards. The [TFN Bounty/Quest Tables](https://docs.google.com/spreadsheets/d/1_VjjsLwrWXCI8niT3aO_sxZpReWappkqCtVVRt1I2Ac/edit?usp=sharing) sheet lists the base experience for each one at every level.

## Henchman equipment

These benefits are cumulative, but are nonstacking following the same rules as player items. For example, at level 4, a henchman will still have the +1 natural AC it gained at level 3, but at level 6 the +2 natural AC will override the prior +1. Ability bonuses and saves always stack additively.

The shield AC mentioned here requires that the henchman equips a shield in their offhand (eg Bim).

| Level | Benefits |
| :---- | :---- |
| 3 | +1 Natural AC |
| 4 | +1 Deflection AC, +1 All Saves |
| 5 | +1 Armor AC, +1 to key ability |
| 6 | +2 Natural AC, +1 weapon enhancement bonus, +1 Shield AC, +1 cold damage (Grimgnaw only) |
| 7 | +2 Deflection AC, +1 All Saves |
| 8 | +1 Regeneration, +1 to key ability |
| 9 | +2 Armor AC, +2 weapon enhancement bonus, +2 Shield AC, +2 cold damage (Grimgnaw only) |
| 10 | +3 Natural AC, +1 All Saves |
| 11 | +3 Deflection AC, +1 to key ability |
| 12 | +3 Armor AC, +3 weapon enhancement bonus, +3 Shield AC, +3 cold damage (Grimgnaw only) |

## Loot drops

If in a party with multiple players, each player sees loot bags individually - if you can see an item in a container, it is assigned to you and only you may pick it up.

An overview of drop rates and loot quality:

* Loot is divided into 5 quality tiers. In general, T1 items are mundane equipment, T2 items are high quality weapons, T3 items are +1 weapons, T4 items are +2 weapons, and T5 items are +3 weapons.  
* Areas have an "area challenge rating" (ACR) assigned to them. This governs the quality of loot. Low level areas simply cannot give high tier items, and higher level areas are more likely to give higher tier items. The vast majority of enemies use the ACR of the area they spawned in, with a few specific exceptions.  
* T4 items cannot drop in areas with ACR below 6, and T5 items cannot drop in areas with ACR below 9.  
* The chance of a creature dropping loot depends on the difference between challenge rating and the area challenge rating. Many weak goblins with low CR will therefore have a lot loot drop rate, but an area where you fight one powerful enemy at a time will have a higher drop rate.  
* Containers (chests, barrels…) also have quality assigned to them - as a general rule, the bigger chests or more impressive looking containers are more likely to contain higher quality items, while mundane barrels and boxes are much less likely to contain higher quality items.  
* Destroying a locked container should remove about 40% of its contents.  
* Creatures are weighted towards dropping items that they have equipped - if a creature is trying to drop a nonconsumable item of a given tier, there is a 70% chance that they drop a random equipped item of that tier if they have one. This means the same item that they have equipped, rather than being weighted towards the *type* of item they have equipped.  
* The first time a character kills a boss or semiboss, they are guaranteed an additional "good" loot item based on the ACR (that cannot be assigned to anyone else).  
* Bosses are guaranteed to attempt to drop three items. Much like high end chests, their loot is more likely to be of higher quality.  
* Consumable items also have tiers, but their drop rates are skewed towards higher quality items (in the same way that bosses and high end chests work for other items)  
* Some item types are divided into "generic" and "unique" forms - generics are unnamed items such as a Longsword +1, whereas uniques are named items with backstory. In loot, the odds of getting an item of each type is currently equal (assuming that both types exist at the tier being asked for). Weaponsmiths never stock uniques as part of their random stock, whereas pawnshops can.	

Specific questions are probably best asked on Discord.

## Merchant restocking

When you ask to see a merchant's wares, they restock if it has been 23 real life hours since the last time they restocked.

Every time the server is restarted, they also renew their stock.

## Party size/level experience progression

The base experience is determined by the level of the **highest level character** in the party, whether that is a PC or follower.

Party size affects experience gain as follows:

* No henchmen/followers: 100% experience  
* One henchman or follower: 83% experience  
* Two henchmen/followers: 71% experience  
* Three henchmen/followers: 62% experience  
* This progression continues with the general formula: 5/(4+party size)
