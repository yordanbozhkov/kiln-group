# Game design review: what a newcomer can make today

> Simulated review. Written by an AI reviewer acting as a senior game designer who has shipped creation tools and judged game jams, from a real test session against a sandbox copy of Kiln on 13 December 2026. Not a real person's opinion.

## Verdict

**4 / 10** for the quality of what a newcomer can make today.

The pipeline is reliable: all five builds I started passed Kiln Check in about 10 to 22 seconds of stage time, and every preset produces a game that can be finished. But the seven buildable presets come from three hard-coded quest chains in `engine/quanta_engine/director.py` (lines 304 to 412). Each chain is 5 to 7 sequential fetch steps, and the only threat is one melee sentry that dies in three hits. There is no audio, no timer, no hazard, and nothing changes on a second session. The biggest gap between promise and product: the home page says "Build the game you've always wanted to play." (`apps/platform-web/app/page.tsx:99`), and what a newcomer gets is one of three errand lists with the parts moved around.

## What I tested

- I created a project from each of the 7 buildable presets with `POST /projects` and compared the specifications from `GET /projects/{id}`.
- I created Coastal beacon and Scrapyard run a second time and compared the two copies field by field.
- I built Deep woods, Salvage island, Coastal beacon (twice) and Foundry escape, 5 builds one at a time, and read the job stages and the `game_check` in `GET /releases/{id}`.
- I published one release, read `GET /profile` and `/quests`, and captured `/profile` and `/new` in the browser helper.
- I read `apps/game-runtime/gameplay/*.gd`, `modes/game.gd`, `ui/hud.gd`, `progress.py`, D-063 to D-067, the showcases, the playthrough records and the runtime screenshots.

**I did not play any game.** Everything I say about feel comes from specifications, code, Kiln Check timings and still captures.

## Variety

| Preset | Chain | Objectives (collect/craft/defeat/reach) | Recipes | Sentry | World (m, light) | Farthest entity | Check time (s) |
|---|---|---|---|---|---|---|---|
| Coastal beacon | Signal | 5 (2/1/0/2) | signal array | no | 256, day | 76 m | 79.6; 77 on the second copy |
| Island rescue | Signal | 5, same as above | same | no | 512, overcast | 137 m | not built |
| Forest camp | Camp | 6 (3/2/0/1) | axe, camp kit | no | 256, dusk | 62 m | not built |
| Deep woods | Camp | 7 (3/2/1/1) | same | yes | 512, day | 99 m | 39.6 |
| Foundry escape | Salvage | 5 (3/0/1/1) | none | yes | 256, dusk | 82 m | 62.8 |
| Salvage island | Salvage | 5 (3/1/0/1) | pry bar | no | 512, dusk | 149 m | 74.2 |
| Scrapyard run | Salvage | 6 (3/1/1/1) | pry bar | yes | 256, overcast | 84 m | not built |

**My count: three distinct play experiences, four at most if you count the sentry as one.** Coastal beacon and Island rescue have the same objectives, items, recipes and rules; only map size and lighting differ. Forest camp and Deep woods differ only by the sentry and a bigger map. The three scavenging presets add or drop one recipe and one sentry.

**Same preset, two seeds (OBSERVED):** only the seed, the terrain and entity positions changed. Objectives, quantities, rules and labels were byte-identical, and the sentry always stands about 5 m from the locker or campsite (`director.py:399-406`). A player would notice different hills, not a different game.

## Game-feel risks

1. **Crafted tools do nothing. OBSERVED.** The axe and the pry bar are never an input or a requirement. Gathering always yields 1 (`simple_modules.gd`, `YIELD_PER_HARVEST`), and anyone in range can open a locker (`session.gd:210-225`). Players learn quickly that crafting is busywork.
2. **No fail state in four of the seven presets. OBSERVED.** Only the sentry ever calls `damage_player` (`simple_modules.gd:167`). Forest camp and Salvage island still show a health bar that nothing can lower (you can see it on the Afterlight HUD in `runtime-02_hud.png`).
3. **Combat is a speed bump. OBSERVED numbers, INFERRED feel.** The sentry has 30 health against the player's 12 damage every 0.6 s, so it dies in 3 hits. It deals 8 damage every 1.2 s against 100 health. There is no patrol, no telegraph, no healing and no second enemy (`content/catalogue.json:174`). Kiln Check disabled it in 2.23 s in Foundry escape.
4. **Short runs on maps that are mostly empty. OBSERVED timings, INFERRED human length.** The sprinting scripted player finishes in 40 to 80 s of game time; a first-time human probably needs 3 to 8 minutes. Survival resources sit 9 to 60 m from spawn whatever the map size (`director.py:315-320`), so the 512 m Deep woods map is mostly unused ground.
5. **Feedback is text only. OBSERVED.** There is no audio player or sound file anywhere in `apps/game-runtime`, and D-067 confirms "The runtime has no audio". Pickups, finished steps and hits reach the player as toasts and checkboxes. For first-person play this is the biggest gap in feel.
6. **Little reason for a second session. OBSERVED code, INFERRED effect.** Saving works (F5, and an autosave on completion, `game.gd:110-117`). But each release has one fixed seed, there are no optional goals and no score or time, and the end panel only says the objectives are done (`hud.gd:341`).
7. **Zero-slack resources. OBSERVED.** The scavenging maps hold exactly 6 scrap, and the objective plus the pry bar need exactly 6.
8. **Wayfinding is good.** This is the real positive. OBSERVED: every marker has a 60 m light beam (`world_builder.gd:321-335`), and the quest list shows counts such as "Gather wood 0/7".

## Builder progression

- **It rewards copying presets, not designing.** Five builds and one publish of unedited presets reached Level 3 in about 4 minutes. Sandbox A shares one profile with other reviewers, so the totals include a little of their work. "Five worlds" and "Every biome" were earned 2 minutes after my first build (`/profile`): the 3 ready biomes are each covered by a preset.
- **What can be farmed (OBSERVED in `progress.py`).** The check bonus is "50, once per project" with no daily cap, and making a project from a preset takes about 1 s, so every copy plus a build earns 70 XP. The release award is "80, once per project revision", so a trivial edit, a rebuild and a publish earn 100. "Check perfect" asks for 10 clean revisions, not 10 good games.
- **Hollow rewards (INFERRED).** All five badges count pipeline actions. None recognises a design choice, variety, or a person finishing your game.
- **After the quests.** There are five setup quests in the code, not four, and all of them can be done in one session; nothing opens up afterwards. Levels have no cap, but the thresholds grow quadratically (Level 20 needs 21,000 XP) and titles stop changing at "Legend". In fairness: there are no streaks, timers or purchases, and the page explains every number. Keep that.

## Honesty check

- `content/showcases/afterlight.json`: "the forest is getting cold… carry it to the clearing before dark." There is no clock, no temperature and no change of light; the lighting is fixed at `dusk`.
- `content/presets/deep-woods-hunt.json`: "Gather and craft in a larger forest". The map is larger, but the resources sit in the same ring as in Forest camp.
- `content/presets/salvage-island.json`: "Scavenge supplies along an island coast". Placement ignores the coastline, and my build's capture shows inland grass.
- `director.py:394`, the quest label "Craft a pry bar for the locker": the locker is not locked.
- `apps/platform-web/app/page.tsx:99`, "Build the game you've always wanted to play.": far beyond three quest chains.
- Covers are honestly labelled "Concept art". But the runtime captures I fetched for Deep woods and Coastal beacon show only scenery: no HUD, no beacon, no sentry.
- `artifacts/evidence/playthroughs/afterlight.json`, `last_coast.json` and `sector_17.json` record 2 or 3 objective fixtures, not the shipped showcases (the `showcase_*.json` files do). Anyone citing them would understate how long the games are.

## Recommended next steps

1. Make tools gate content: the pry bar opens the locker, the axe is needed for trees. *Medium; small runtime change (an item requirement on interact) plus tuning.*
2. Add sound: pickup, craft, step done, hit, damage and an ambient track for each biome. *Medium; new runtime module and new content.*
3. Add pressure to the non-combat games: a dusk countdown (the framework already names `timer.completed`) or cold for Survival. *Medium; new runtime module.*
4. Deepen the sentry: 2 or 3 per map, a patrol, a wind-up telegraph, a hit flash, an enemy health bar and a health pickup. *Medium; tuning plus runtime feedback.*
5. Fix the copy listed in the Honesty check. *Small; copy only.*
6. Merge the near-duplicate presets or make them truly different (Island rescue and Coastal beacon; Salvage island and Scrapyard run). *Small; content.*
7. Scale placement with map size and add 2 or 3 optional caches off the main path. *Small; engine tuning.*
8. Add an end screen with time taken and items found, plus a "new layout" replay. *Small to medium; runtime UI.*
9. Rework progression: XP for design acts (new objective types, edited rules, a person finishing the game), no check bonus for unedited copies, badges for variety. *Medium; API and copy.*
10. Take the runtime capture from a framed gameplay moment with the HUD and a beacon in view. *Small; runtime capture setting.*

## Not covered

- I played no game; feel, controls, frame rate and difficulty are inferred.
- I did not build Forest camp, Island rescue or Scrapyard run.
- I did not test editing, the "describe your game" path, Kiln Studio or saved presets.
- Sandbox A's profile is shared with other reviewers, so the XP totals are not mine alone.
