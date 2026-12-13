# UX and interaction design review

> Simulated review. Written by an AI reviewer acting as a principal product designer (UX and interaction design, creative tools and game interfaces), from a real test session against a sandbox copy of Kiln on 13 December 2026. Not a real person's opinion.

## Verdict

**6 out of 10.** Kiln is unusually honest: every option, Director reply and Review warning says what it can't do, and destructive actions confirm and report back. The basic loop (preset, Review, build, publish) works in a handful of clicks. What holds it back is chrome and vocabulary. Up to five rows of navigation sit above the content, the main action on the most important screen is below the fold, and the fire metaphor runs through nearly every label even though the spec allows one fire word per screen. The worst moment of the session was Review saying "Everything here is ready to build." directly above three warnings that most of the idea will be dropped.

## What I tested

The Sandbox A web app (3115) in headless Chrome at 1366x768, plus one flow at 390x844 with `--mobile`. I did one build (project `p-4f93e13cc4e7`). I could not play the game: the sandbox blocks launches, so "Play in Kiln" showed the app's error. Screenshots are in `scratchpad/reviews/expert-05-ux/shots/` and are named below by their suffix.

## Task walkthroughs

1. **Home page, typing an idea: completed in 3 steps.** The prompt box is cut off by the fold (`01-home`), and the empty-state button looks disabled without saying why. "A multiplayer city shooter…" opened Review with a Forest survival preset titled "Untitled world" (`02-shooter-after-enter`). A newcomer stalls here: the green status says all is ready, and the warnings about what was dropped are below the fold. The island idea matched "Island rescue"; "before night" was flagged as night lighting and "foggy" was silently ignored.
2. **Gallery, two changes, build, play: completed in about 9 steps.** The gallery starts below the fold (`04-new-start`). A preset jumps straight to Review, and changes go back through the step tabs. Firing showed real build stages (`08-after-fire`). When it finished, "Play in Kiln" was at y=1024 on a 768-pixel screen, and the level-up toast covered the side column (`09-built`).
3. **Change the game: completed.** World Studio's "Apply to project" made revision 2 (`13-world-applied`). The Director turned "add more trees and rocks" into an Apply/Decline proposal. To "let my friends join online and add guns" it said "Can't do that yet" about multiplayer only (`16-director-cannot`). Afterwards Game Studio showed "Not fired yet" and opened at Define, as if the playable revision 1 had gone.
4. **Projects, rename, duplicate, delete: completed in 9 steps,** after one failure (finding 3). Duplicate and delete showed clear toasts (`21-duplicated`, `22-delete-confirm`).
5. **Publish, Discover, profile, Options: completed in 5 steps.** Publish confirms and toasts "Release ready". Discover lists "UX Foundry" while the hotbar on the same screen says "Continue in UX Foundry Renamed" (`25-discover`). Profile and Options are clear (`26-profile`, `27-options`).

## Findings

1. **High. The Review status contradicts the warnings.** The `/new/review` heading reads "Ready to fire? ✓ Everything here is ready to build." while the warnings below it say "“multiplayer” isn't ready for the kiln yet", and the same for "shooter" and "city" (`02-shooter-after-enter`). The person thinks their game is being built when a different game is. Fix: base the status line on the dropped terms too ("3 parts of your description will be left out"), and put the warnings above the prompt.
2. **High. The main action is below the fold.** "Play in Kiln" sits at top=1024 when the build finishes (`09-built`). On Review, the Fire it button sits at top=1493 on mobile. Fix: put Play next to the "Fired and ready to play." heading, keep the capture smaller, and make the Review action sticky.
3. **High. Single-key shortcuts fire inside a modal.** In the Rename dialog, focus starts on Close with `outline: none` (`20-rename`). Typing "UX Foundry Renamed" from there opened `/new`, because the "n" triggered New game, and the rename was lost. Fix: put focus in the text field, show a focus ring on Close, and turn off global shortcuts while a dialog is open.
4. **High. Too much navigation stacked above the content.** Inside a project there are five rows: global nav, studio hotbar, breadcrumb, Overview/Playtest/Publish, then Imagine…Play. Content starts at y≈425 of 768 (`08-after-fire`). On Projects, no project card is visible at all: the builder-profile panel fills the first screen (`17-projects`). Fix: show the hotbar only inside a project, merge the two project tab rows, and shrink the profile panel to one line.
5. **Medium. Number keys mean three different things.** The hotbar says "Press 1 to 6 to switch", the New game steps are numbered 1–8, and the cards say "1–9 pick a card". The Look step has three groups that are each numbered 1–6 (`04-new-start`, `05-look-step`). Fix: number one set per screen and drop the hotbar numbers on `/new`.
6. **Medium. Fire words far beyond the brand rule** (spec 02 §6: one per screen). Home: "fire up", "Fire it", "Fire it and pass Kiln Check", "fire it and play". Review: "Ready to fire?", "fire up", "Fire it", "ready for the kiln" ×3. Game Studio: "Fired", "Fire", "Waiting for the kiln". Fix: plain verbs (Build, Built, Not built yet); keep only the "Fire it" button.
7. **Medium. One game has two names.** The rename dialog says "The in-game title is edited in Game Studio". After a rename, the Publish editions and Discover still say "UX Foundry" (`25-discover`). Fix: one name by default, with a separate in-game title as an advanced option.
8. **Medium. The description goes stale and is published as-is.** After the lighting change, the Define description still read "Industrial scavenging, first person, overcast, medium" (`16-director-cannot`). That same machine-written line became the public blurb in Discover. Fix: regenerate auto-written descriptions until the user edits one, and prompt for a description before publishing.
9. **Medium. Internal terms are shown to users:** "The world contract has no weather field yet.", "Not a good fit for Godot; Unreal in v2." (`05-look-step`), "Deterministic development provider", "Scoped edit", "Vegetation density: 0.35 -> 0.55", job id "j-51fb09c0…", "World hash". Fix: plain wording, ids behind a details disclosure.
10. **Medium. The same values have different names.** "Medium" and "Time of day" in New game are "512 m × 512 m" and "Lighting" in World Studio. Release, edition, build and revision are used interchangeably. Fix: one glossary.
11. **Medium. The New game draft is lost on reload.** Reopening `/new/look` reset my Foundry escape choices to Forest survival. Fix: keep the draft in local storage.
12. **Low. Two search boxes on Projects.** "Search projects and games" (header) and "Search projects" (page) sit on one screen; my input went into the header box (`18-projects-search`). Fix: drop one of them on this page.
13. **Low. More than one fire-coloured button per view.** Projects shows an orange "Continue" on every card plus "New game" (`18-projects-search`), against DESIGN_SYSTEM "one fire button per view". Fix: make Continue secondary.
14. **Low. Keycaps on touch.** At 390 pixels the hotbar's 1–6 and the "Enter" keycap still show, and the hotbar is cut off (`28-m-home`). Fix: hide keycaps on touch.
15. **Low. A raw launch error:** "Request failed (503)" (`10-play-blocked`). The sandbox caused it, but the fallback copy is a raw status code. Fix: say what happened and what to try.

## What is done well

- Limits are stated honestly: Coming badges, "Not AI" labels, "0 (local, nothing is billed)", and a Director that declines instead of faking it.
- The build progress shows real stages ("Nothing is estimated").
- Delete names the project and what will be lost, and every action ends with a specific toast.
- The game layer mostly stays out of the way: the profile's XP table shows where each point came from, and untracked figures are left out.

## Recommended next steps

1. Make the Review status honest and put the warnings first (small).
2. Turn off global shortcuts in dialogs and fix the rename focus (small).
3. Move Play above the fold and make the Review action sticky (small).
4. Copy pass: one fire word per screen, a glossary, no internal ids (medium).
5. Collapse the navigation to two rows inside a project, with the hotbar only there (medium).
6. One project name, live descriptions and a persisted draft (medium).
7. Rethink the mobile layout, or say plainly that the web app is desktop-first (large).

## Not covered

Playing a game (launches are blocked in the sandbox). Kiln Studio native. Gameplay and Asset Studio editing. Keyboard-only and screen-reader passes beyond spot checks. Forced colours and other locales.
