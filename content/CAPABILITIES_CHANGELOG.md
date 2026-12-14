# Capability registry changelog

`content/capabilities.json` is the single source of truth for what each engine can generate. Every change ships with a
version bump and a line here. A status may only be `ready` when Kiln Check passes on a real run
(`scripts/verify_capabilities.py`, evidence in `artifacts/evidence/capability-verification.md`).

## 0.3.0 (2026-12-14)

Runtime 0.1.1 (a patch: games built for 0.1.0 still load and play as before). Changes to what the options mean:

- `genre.survival`: described as what is built: gather, craft an axe and a camp kit, light a campfire. It says plainly
  that there are no hunger, thirst or building systems.
- `genre.exploration`: with the gathering loop and neither crafting nor combat it is a gentle collecting walk (sea
  shells on an island, wildflowers in a forest, metal offcuts in a yard) that ends by lighting a beacon.
- `loop.crafting`: a crafted tool now opens content (trees need the stone axe, the card locker needs the pry bar).
- `loop.combat` note: one sentry on a 256 m map and two on a 512 m map, with first aid kits nearby.
- `time_of_day.dusk` note: a dusk game runs against a visible time limit; the gentle walk never has one.

Gallery presets, `preset_version` 1.2.0 for the seven launch presets:

- Pitches rewritten to match the new quest chains ("before dark" only where the game has the time limit; "along an
  island shore" only where found things are really placed on the shore).
- `coastal-beacon` loops are gathering and quests (the gentle walk); `foundry-escape` loops are combat and quests.
  No two launch presets now produce the same objectives, items and rules (`tests/test_presets.py`).

- `genre.settlement` note and the `frontier-shooter` pitch (`preset_version` 1.0.1) now say "Not built yet." instead
  of naming another runtime or engine.

Verification for 0.3.0 is recorded in the hand-back for this change; `scripts/verify_capabilities.py` has to be run
again by the owner to refresh `artifacts/evidence/capability-verification.md`.

## 0.2.0 (2026-12-13)

First version used by this repository. Changes from the starter pack seed (0.1.0):

- **Verified against the runtime.** Every option marked ready or preview on Godot was generated and played to the end by
  the scripted player. See the evidence file for the runs.
- `genre.settlement`: preview to **coming**. The game contract in this repository has no settlement genre, so it cannot
  be generated here. It runs in the other Kiln runtime only.
- `camera.first_person`: maps to the `movement` module only. The module has no `camera` setting in this repository.
- `genre.survival` requires the `gathering`, `crafting` and `attributes` modules; `genre.scavenging` requires
  `attributes`. The blueprint builder always enabled them; the registry now says so.
- `loop.combat` requires `attributes` and `npc`, and its note says what you get: melee only, one hostile type (the
  sentry drone).
- `loop.quests`: described as what it is here: with it, a step-by-step quest list; without it, one goal.
- `art_style.low_poly`: maps to `world.catalogue_version` 0.1.0 (the built-in catalogue). The seed's `catalogue_pack`
  has no counterpart. **Open question for the owner:** is "low-poly" the right name for props made from simple
  flat-shaded shapes?
- `player_mode.single` also maps `game.session.max_players` to 1.
- `platform.linux` note: a Linux server build is exported but has never been run or verified.
- A one-line `description` for every option, for the New game cards.

Gallery presets (`content/presets/`), changes from the pack:

- Pitches of the seven launch presets rewritten to say what this repository really generates (no sea glass, no dawn).
  Their `preset_version` is 1.1.0.
- `showcase_id` removed from `coastal-beacon` and `harbour-settlement` (those showcases do not exist here) and from
  `island-rescue` and `scrapyard-scavenge` (The Last Coast and Sector 17 were not built from those choices).
  `forest-camp-survival` keeps `afterlight`, which matches it choice for choice.
- `harbour-settlement` is tagged `coming`, following its genre.

Verification: `scripts/verify_capabilities.py` generated a project through the API and ran Kiln Check in the runtime for
each launch preset and for 31 more combinations covering every `ready` and `preview` option. 38 of 38 passed. The report
is `artifacts/evidence/capability-verification.md`. No option was downgraded.
