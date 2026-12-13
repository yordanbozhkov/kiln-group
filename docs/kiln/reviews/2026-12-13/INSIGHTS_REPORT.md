# Kiln review panel: insights report

13 December 2026 · branch `build/kiln` at `325f138` · twenty simulated reviews, consolidated and checked

> Every review behind this report was written by an AI reviewer playing a role, from a real test session against a
> sandbox copy of Kiln. None of it is a real person's opinion, and the ratings are not statistics. Treat the report as a
> structured pre-test: it tells you where to look and what to fix before real people arrive, not how real people will react.

## Summary

Kiln is well built around a narrow generator, and it promises more than that generator makes. The ten specialists
scored it 5.9 out of 10 on average; the ten customer personas scored it just over 2 out of 5, and every one of them reached a
point in the first session where the real person would have stopped. The engineering drew few serious complaints. The customers stopped for three
reasons, in this order: what they typed did not change the game, the games on offer are three or four variations, and
nothing they made could leave the computer. Honesty was the quality praised most often, by most of the customers and several
specialists, but today it arrives after the user has typed an idea and been let down, not at the
moment the promise is made. The fastest improvement is to make the first screen promise what Kiln can do, and make
Review tell the truth about what it did with the user's words. The largest is more game content.

## How the review was run, and its limits

- **Ten specialists** (security, QA, accessibility, game design, UX, frontend, backend, engine, release engineering,
  generation systems) reviewed the code and tested two sandbox copies through the web app and its API.
- **Ten customer personas** each ran a first session in a real browser against a freshly installed sandbox, using only
  what a customer can see, and wrote a first-person review plus neutral observer notes.
- **I re-checked the most serious findings myself** and list the results under "What I checked".
- **Nobody played a game.** Opening the game window was switched off so nothing appeared on your screen. Every
  statement about how the games feel comes from specifications, runtime code, Kiln Check records and still captures.
- The ten customers shared one install, so a few of their observations (shortcut keys changing, other people's
  choices appearing in New game) came from the test setup. I have left those out.
- Your own running Kiln on port 3011 was not touched. No product code was changed.

## Scores

| Specialist | Score | One-line verdict |
|---|---|---|
| [Security](experts/01-security.md) | 7.5 / 10 | Sound for a local build; the web relay trusts any program on the computer |
| [QA](experts/02-qa.md) | 6.5 / 10 | Strict validation; defects where two parts track the same thing separately |
| [Accessibility](experts/03-accessibility.md) | 6 / 10 | Good focus and contrast; shortcuts, toasts and the Director panel fail AA |
| [Game design](experts/04-game-design.md) | 4 / 10 | Seven presets are three or four games; tools do nothing; no sound |
| [UX design](experts/05-ux-design.md) | 6 / 10 | Honest and tidy; main actions below the fold; five rows of navigation |
| [Frontend](experts/06-frontend-engineering.md) | 7 / 10 | Small, strict and secure; client-rendered throughout; images never cached |
| [Backend](experts/07-backend-architecture.md) | 7 / 10 local, 2 / 10 hosted | Solid locally; one local owner is assumed everywhere |
| [Engine and runtime](experts/08-engine-runtime.md) | 6 / 10 | Clean package loading; a save bug, no culling, no controller support |
| [Release engineering](experts/09-release-engineering.md) | 5 / 10 | There is no installable product yet, only a source tree and scripts |
| [Generation systems](experts/10-generation-systems.md) | 4 / 10 now, 7 / 10 foundations | 4 of 17 descriptions understood; good base for a real model |

| Customer persona | Rating | Where the real person would have stopped |
|---|---|---|
| [Teen beginner, 14](customers/01-teen-beginner.md) | 2 / 5 | Genre step: platformer is "Coming" |
| [Parent of a 9-year-old](customers/02-parent.md) | 2 / 5 | Privacy page: "isn't directed at children" |
| [Hobbyist jam developer](customers/03-hobbyist-dev.md) | 2.5 / 5 | Publish and Download: no export |
| [Indie studio lead](customers/04-indie-studio.md) | 2 / 5 | Publish: nothing to send to her team |
| [Teacher, school club](customers/05-teacher.md) | 2 / 5 | Download: no installer for school laptops |
| [Streamer](customers/06-streamer.md) | 2 / 5 | Review: "toaster in a bathtub" became a forest |
| [Keyboard-only user](customers/07-keyboard-user.md) | 3 / 5 | New game: 29 Tab presses to reach a preset |
| [Non-native English speaker](customers/08-non-native-speaker.md) | 2 / 5 | Gameplay Studio: no wolves, no fire |
| [Phone user, 17](customers/09-phone-user.md) | 2 / 5 | Game page and Download: Windows only |
| [Established UGC creator](customers/10-ugc-creator.md) | 2 / 5 | Gameplay Studio: objectives did not match |

## What the reviewers agreed is strong

1. **Honesty.** Status labels, "Concept art" tags, the "not an AI model" notice and "Coming" cards were praised by
   most of the customers, including the most sceptical ones, and by several specialists. Keep this; it is the brand.
2. **The build pipeline.** No reviewer reported a build that failed on its own. Builds took one to two minutes and
   showed real stages.
3. **Local-first privacy.** The parent, the teacher and the studio lead each named the privacy page as a reason to trust it.
4. **Revisions.** Immutable revisions, approve-first Director edits and the conflict dialog held up under concurrent
   edits: 15 simultaneous stale updates gave one success and 14 clean refusals.
5. **Validation and package safety.** Hostile input was refused with clear errors; user text only ever becomes
   validated data; script-like titles rendered as plain text in web and native.
6. **Visible focus and contrast.** The focus ring measured 10.6:1 and never disappeared; body text is 5.7:1 or better.
7. **Gameplay Studio's rule editor.** The teacher and both developers singled out "When / Only if / Then" as the part
   that teaches and gives real control.

## Findings by theme

### 1. "Describe a game" does not do what the home page says

The dominant finding: seven of ten customers and three specialists.

- Text that matches no keyword falls back to the default forest survival game with no notice. Review then shows every
  step ticked, "Your own selection", and "Everything here is ready to build."
- Unsupported words are flagged only if they are on a list. "Dinosaurs", "dating sim", "wolves", "flowers", "lava" and
  all Bulgarian and Spanish text were dropped silently.
- "No enemies" is read as a request for enemies. Defaults are treated as things the user asked for, which picks the
  wrong preset: a peaceful request got combat, a scavenging description got forest-camp objectives on an industrial map,
  and "collect flowers" and "collect shells" both became "Recover signal components".
- Words never change content: items, objectives and rules come from the genre template whatever is typed.
- Kiln Director applies the first part of a compound request and says nothing about the rest. Its refusals never
  suggest the nearest thing it can do.
- The project's own evaluation (110 of 110) uses the provider's own vocabulary, so it cannot see any of this. On
  newcomer-style text the hit rate was 4 of 17.

### 2. Too little game, and what is there is thin

- Seven buildable presets come from three hard-coded quest chains. Two presets are identical in objectives, items,
  recipes and rules.
- Crafted tools are never needed: the locker opens without the pry bar the quest tells you to craft for it.
- Four of seven presets cannot be lost. The only hostile dies in three hits.
- There is no sound anywhere.
- Pitches promise mechanics that do not exist ("before dark" with no clock; "make camp" with no camp).
- The scripted player finishes in 40 to 80 seconds of game time. Captures show scenery with no interface, so cards
  undersell what play looks like.

### 3. Nothing can leave the computer

Seven customers named this as a top problem, and three would have stopped at the Publish or Download page.

- No export of a game, a package or a Godot project; no share link; no way to show a parent, a team or a viewer.
- There is no installer. Kiln runs as a 1.2 GB source tree started by scripts. Games run in the Godot editor binary
  against the project source; the exported `Kiln.exe` is built and tested but is not what a user launches.
- Player data lives inside the repository folder, so replacing the folder with a new version deletes the user's work.
  There is no update path.
- A setup that fails partway leaves the one-click launcher stuck: it skips setup because the Godot folder already exists.

### 4. It is not clear who Kiln is for, or what it needs

- The look and the promise attract young users; the privacy page says the build is not directed at children; there is
  no page for parents or teachers and no way to keep a child's games gentle.
- Nothing moderates text. A rude description and title were accepted and can be listed in Discover. Acceptable on one
  computer; a blocker before any sharing.
- "Windows PC only" first appears at step 7 of New game or on the Download page.
- The interface is English only, and the vocabulary is internal: "Fire it" was read as "start the game", and users
  met "blueprint", "provider", "Package compile", job ids, release ids and world hashes. Fire words run three to seven
  per screen against the brand rule of one.
- The legal pages are honest drafts. A studio cannot act on them until they are reviewed and a company exists.

### 5. Defects found

| # | Defect | Severity | Status |
|---|---|---|---|
| 1 | Quitting after a defeat saves the dead state; a second quit overwrites the backup, locking the game on the defeat screen | High | Confirmed in code, not run |
| 2 | A project has two titles: renaming in Projects and editing the title in Game Studio change different fields; Discover uses one, the header the other | Major | Reproduced |
| 3 | Experience counts every build job, not every build: two quick builds of one revision earn twice; duplicate, build, publish, delete can be repeated for 130 XP a time | Major | Counting confirmed in code |
| 4 | One idempotency key can create many projects when requests arrive together | Major | Reproduced: 10 requests, 10 projects |
| 5 | Undo or redo to a revision that was already built shows "Not fired yet" | Major | Reviewer observed |
| 6 | The Rename dialog opens with focus on Close, so typing a name triggers shortcuts; "n" opened New game and lost the rename | High | Reviewer observed |
| 7 | "Fire it" on the project overview lands on the Define step, not on Fire | Medium | Reviewer observed |
| 8 | Kiln Director's text box has no accessible name; after Apply, typing seemed to go to the page and trigger shortcuts | Medium | First part observed; second not isolated |
| 9 | A very large revision number returns a 500; a non-numeric one returns a differently shaped error | Minor | Reproduced |
| 10 | `/privacy`, `/terms`, `/licences`, `/options` give a 404 page that carries a "Concept art" chip | Minor | Reproduced |
| 11 | Project names accept control and direction-override characters that the builder name refuses | Minor | Reviewer observed |
| 12 | The profile shows two different "Worlds fired" numbers; cancel during the last stage reports success then builds anyway | Minor | Reviewer observed |
| 13 | On the first New game step the hint "1–9 pick a card" does nothing | Minor | Reproduced |

### 6. Interaction and accessibility

- Single-key shortcuts cannot be switched off, only moved to another key, and they fire while a link or button has
  focus. This fails WCAG 2.1.4.
- Inside a project, five rows of navigation sit above the content. After a build, "Play in Kiln" is below the fold at
  1366×768; on a phone, "Fire it" on Review is nearly two screens down. On Projects the profile panel fills the first screen.
- Toasts vanish after 4.5 or 9 seconds without pausing, and the notifications list drops their action buttons.
- The Director panel covers controls that stay in the tab order.
- After moving between pages, keyboard focus drops to the top of the document. A keyboard user needed 29 Tab presses
  to reach a preset and about 46 presses to go from start to build.
- In forced-colours mode, selected tabs and inventory slots look the same as unselected ones.
- Phone layout is clean, but it shows keyboard hints to touch users and clips the hotbar and tab row with no scroll cue.

### 7. Foundations for what comes later

None of these blocks a local alpha. All of them get more expensive with time.

- The web relay answers reads with no headers at all, and writes from any program that sends two fixed headers. The
  token protects the API but not the relay in front of it.
- Request handlers do slow work on the single event loop: one one-second world preview held every other request for a second.
- A single local owner is assumed in the configuration, the schema and the in-memory queue. Nothing cleans up
  idempotency rows, drafts or deleted projects.
- Packages must match the runtime version exactly and saves are tied to one release, so any runtime update rejects
  every published game and every republish resets players.
- Props are never culled and have no level of detail: 1.17 million primitives a frame at about 1,200 props on
  integrated graphics, from the project's own benchmark file.
- Game captures are sent uncached at full size; they were 1 MB of the home page's 1.4 MB. Two pages shift layout on load.
- ESLint is referenced but not installed, there is no CI, the version number is typed by hand in five places, and the
  Licences page does not match what is installed.

## What I checked

| Finding | Result |
|---|---|
| Relay answers `GET /api/q/settings` and `/projects` with no headers | Confirmed (200). Writes without the right Origin are refused (403); with the two headers they succeed |
| Duplicate projects from one idempotency key | Confirmed: 10 simultaneous preset creates made 10 projects, twice. A short prompt create did not reproduce; a long one made 3 and 6 |
| Two titles after a rename | Confirmed: project name changed, specification title did not |
| 500 on a huge revision number | Confirmed |
| Captures served with `no-store` | Confirmed (a 274 KB PNG in my check) |
| "No enemies" adds a hostile; misspelt or non-English text matches nothing and says nothing | Confirmed through the interpret endpoint |
| Save on quit has no check for a defeated player | Confirmed in `game.gd` and `session.gd`; not run in a game |
| Locker needs no tool; quest says "Craft a pry bar for the locker" | Confirmed in `session.gd` and `director.py` |
| Launcher skips setup when `.tools\godot` exists | Confirmed in `Start Kiln.cmd` |
| Games run from the Godot binary against the source project | Confirmed in `bridge.py` |
| Toast timing, worlds counted per job | Confirmed in code |
| Short legal addresses give a 404 with a "Concept art" chip | Confirmed |
| Review says everything is ready above warnings that words were left out | Confirmed in my own earlier session |

**Not upheld or not reproduced:**

- *"The clean-checkout record never exercised a download."* Not upheld. A fresh clone has no download cache, so the
  downloads did happen; the record lacks those lines because my recording script filtered them out. That filter should
  go, so the record shows them next time.
- *"The New game draft is lost on reload."* I could not reproduce it: a preset's choices were still there after a
  reload, which matches what the frontend reviewer saw.
- *"A blank page after scrolling on a phone."* Not reproduced; the page drew correctly in my capture. Most likely a
  screenshot artefact.
- The "Could not start (503)" message on Play came from the test setup. The complaint that the wording is raw still stands.

## Next steps

### Now: make the product tell the truth at the right moment (days, all small)

1. **Review.** Replace "Everything here is ready to build" with a state that reflects the description: understood,
   partly understood (list what was left out), or not understood ("We couldn't read this description, so these are the
   defaults"). Stop calling defaults "Your own selection" and stop ticking steps nobody visited.
2. **Home page.** Change the headline and add one line under the prompt: Windows PC, single-player, three kinds of
   world, built from presets. Lead with the gallery; make the prompt the second option until it works better.
3. **Interpreter.** Handle negation, plurals and close misspellings; never treat a default as a request; flag any
   noun it did not recognise instead of only the listed ones; say when text is not English.
4. **Director.** Apply every part of a compound request or say which part was skipped; make refusals suggest the
   nearest supported edit.
5. **One title.** Make rename and the Game Studio title write the same field.
6. **Dialogs and shortcuts.** Focus the text field when Rename opens; suppress single-key shortcuts while any dialog
   or panel field is open; add an "Off" switch for single-key shortcuts in Options.
7. **Progress.** Count one world per built revision, refuse a second build of an unchanged revision, and stop awarding
   experience for unchanged duplicates.
8. **Save bug.** Do not save a defeated state on quit, and keep the last good save.
9. **Idempotency.** Claim the key before doing the work.
10. **Layout.** Put "Play in Kiln" and "Fire it" above the fold; merge the breadcrumb and step rows; move ids and
    hashes behind a "Details" control.
11. **Small fixes.** Redirect the short legal addresses; remove the chip from the 404 page; keep toasts until
    dismissed when they carry an action; fix the launcher's setup check; correct the 500.

### Next: make the first fifteen minutes worth having (two to four weeks)

12. **Content.** Make crafted tools required for what they are named for. Add a fail condition wherever a pitch
    implies one. Add a gentle "collect" template: the parent and the phone user both asked for one and got a signal-recovery game. Aim for six genuinely
    different quest chains before widening anything else.
13. **Sound.** A minimal set: footsteps, pick-up, craft, objective, win, lose, one ambience per biome.
14. **Captures.** Take them mid-play with the interface visible.
15. **A real evaluation set.** Start from the 17 specialist prompts and the descriptions the customers typed, with
    the expected result for each, and report the hit rate on every change.
16. **Export.** "Export game" that writes the release and the player to a folder someone else on Windows can run.
    This one feature answers the stop reason of three personas.
17. **Installer.** A packaged build that runs from an installed location, keeps data outside the program folder
    without losing existing saves, and can be updated in place.
18. **Keyboard efficiency.** Move focus to the page heading after navigation; add shortcuts for Continue, Fire it and Publish.

### Before outside testers

19. **Real playtests.** Five to eight people across three groups, playing the games. Nothing in this report can
    replace that, and the game-feel findings are the least certain part of it.
20. **Decide the audience**, then write the page that audience needs (parents, teachers or developers) and align the
    privacy wording with it.
21. **Legal review, licence inventory, CI and lint.**
22. **Accessibility round two:** forced colours, the Director panel covering controls, nested live regions, unique page titles.
23. **Performance:** visibility ranges on props, cached and resized captures, reserved space to stop layout shift.

### Before hosting or sharing

24. Authenticate the browser session at the relay instead of trusting headers.
25. Moderation before any text can reach another person.
26. Move slow work off the event loop; real tenancy, queue and clean-up.
27. Runtime version compatibility and save migration.
28. A model-backed provider behind the existing interface, with the evaluation set, a cost budget and a fallback.

## Decisions for you

1. **Who is Kiln for first?** The look says teenagers, the privacy page says adults, and the strongest feature (the
   rule editor) suits learners and hobbyist developers. The reviews suggest hobbyists and classrooms get the most from
   what exists; young beginners get the least.
2. **Prompt-first or preset-first?** Leading with the prompt is the promise the product currently breaks. Leading with
   presets and editing is the promise it keeps.
3. **Is export in scope for the alpha?** Sharing and Kiln Cloud were set aside in the handover. A local "export to a
   folder" is much smaller than either and removes the most common reason to leave.
4. **Content or understanding first?** With three quest chains, better understanding of text only reveals sooner how
   little there is to map it to. I would add content first.
