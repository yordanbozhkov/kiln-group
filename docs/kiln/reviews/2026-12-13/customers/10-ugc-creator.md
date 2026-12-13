# Established UGC creator: customer review

> Simulated review. Written by an AI reviewer acting as Leo, 25, an established creator on a large user-generated-games platform, from a real test session against a sandbox copy of Kiln on 13 December 2026. Not a real person's opinion.

**Rating: 2 out of 5.** The versioning and honesty are better than I expected for a pre-alpha, but as a creator I have nothing to ship to, nobody to ship it to, and the game it built was not the game I described.

## Who I am and what I wanted
I have three published experiences on a big platform, one with a steady audience and a small monthly income. I script and build, and I care about retention and discovery. I came to see whether Kiln is worth getting into early: the whole loop of make, test, publish, get players, update, and how much control I get.

## What happened
The home page and the New game wizard are clear. Every option says Ready, Preview or Coming, and the Coming presets (co-op island, RPG, platformer) are plainly labelled, not faked. I typed a description: "Leo Foundry Run: scavenge an industrial yard at dusk, craft a pry bar and sneak past a sentry drone to the exit". Kiln chose survival with no combat and told me why: my picks win over my words. I renamed the title from "Untitled world", fired it, and watched a six-stage build pass Kiln Check in about a minute.

Then I opened the project and found the objectives were "Gather wood 7, gather stone 5, gather plant fibre 4, craft a stone axe, craft a camp kit, carry the kit to the clearing". That is the forest camp template with an industrial map. No pry bar, no sentry, no yard objectives. The description became only the blurb on the game page, including my "Leo Foundry Run:" prefix.

Publishing was a two-step confirm and it landed in Discover. The game page has quest list, controls, release id, runtime version and the scripted-player result. No plays, ratings, comments or follower numbers, and it says so. I then changed an objective label in Gameplay Studio. That made revision 2 with "Updated objectives" in the history and a Restore button, while the live release stayed on revision 1 and the Publish page showed revision 2 as a draft needing a rebuild. That is the safe update flow I wanted. I did not do a second build, so I never saw a replace-the-live-version happen.

Profile: Level 3 by the end, badges like "First fire" and "Five worlds". The page says nothing can be bought and plays by others are not counted. Community says planned, and "none are simulated".

## What I liked
- Versioning: immutable revisions, restore creates a new revision, and a live release stays put until I rebuild and republish. This is better than what I deal with now.
- Honest status labels everywhere, including "Planned" studios and modules. I could trust what was marked Supported.
- Gameplay Studio exposes real data: typed objectives, event-condition-action rules, module toggles with numeric settings (walk speed, capacity). I can see what I control.
- Game page shows the build facts (release id, runtime, world hash, check result).

## What frustrated me
- My description barely affected the game. I got a template reskinned onto a different map. For a creator, that is the core promise failing.
- Control is shallow: items and recipes "come from the template" and are not editable; Survival and Construction modules are Planned; Characters and Sound are locked.
- Levels and badges are measured honestly but they count my own button presses (worlds fired, releases shipped). They reward nothing a player would see.
- No audience at all: no plays, ratings, reviews, analytics, no way to share a link.
- No earning story anywhere I could find. Community is one paragraph.
- Discover assigned my game "Survival" while my text said scavenging; I would have to find out why by reading warning banners.

## Would I come back, and would I tell anyone?
Not as a creator yet. I would watch it for two things: sharing to real players, and deeper control (custom items, scripting). I would mention the revision model to friends as a good idea.

## What I wish it did
- Let the description actually shape objectives, items and recipes, or say clearly that only the preset decides.
- Editable items, recipes and a way to add logic beyond the allowlisted rules.
- Per-release stats, even if only local, and a diff between revisions ("Updated objectives" says nothing about what changed).
- A visible path and timeline for public publishing, sharing and creator earnings.

## Observer notes
**Session log** (screenshots were taken in a temporary folder on the review machine and not kept)

| Step | Result | Screenshot |
|---|---|---|
| Discover, 3 built-in games, no stats | As described | `3081962-discover.png` |
| Game page for Sector 17 | Quest, controls, version panel, no ratings | `3137090-gamepage.png` |
| Profile at Level 0 | 5 badges, XP table, concept-art labels | `3138364-profile.png` |
| New game gallery | Coming items labelled | `3187114-new.png` |
| Home prompt then review | Survival chosen, two warnings | `3343301-after-fire.png` |
| Build | Passed in under a minute | `3404091-built.png` |
| Publish, confirm | Listed in Discover; button became Remove from Discover | `3545645-published2.png`, `3546825-discover2.png` |
| Gameplay Studio | Template objectives (wood, stone, fibre) | `3591552-gameplay.png` |
| Edit label, save | Revision 2, rev 1 still live | overview text |
| Community, Download, Usage | Planned, no installer, local job history | text only |

**Problems seen**
- Defect or confusion: description "scavenge ... pry bar ... sentry drone" produced forest-camp objectives (Gameplay Studio) while the world was industrial. Kiln's warning banners explain the genre choice but not that the objectives come from a template.
- Confusion: the game page description is the raw prompt including my "Leo Foundry Run:" prefix.
- Confusion: the home textarea placeholder rotates, so a scripted fill by placeholder timed out (tester issue; a person would not notice).
- Missing: per-revision change detail, any stats, sharing, community, earnings, editable items and recipes.
- Confusion: the Publish page keeps revision 1 in Discover while revision 2 is current; correct, but the page does not say that the live game is now behind.
- Confusion: profile level jumped to 3 during the session from other testers' activity; the first-run screenshot shows Level 0.

**Where the real person would have stopped:** at the Gameplay Studio objectives list, when the game did not match the description. Leo would likely not have invested in a second build.

**Not tested:** playing the game, a second build and republish that replaces the live edition, Restore, Remix, Options, the Kiln Director, the native editor, phone view.
