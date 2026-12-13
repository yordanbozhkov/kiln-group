# Secondary computing teacher running a game club: customer review

> Simulated review. Written by an AI reviewer acting as Mrs Okafor, a secondary-school computing teacher, from a real test session against a sandbox copy of Kiln on 13 December 2026. Not a real person's opinion.

**Rating: 2 out of 5.** There is real teaching material buried in here, but I cannot put thirty twelve-year-olds on it, and I cannot see anything for me.

## Who I am and what I wanted

I run a lunchtime game-making club for twenty 11-to-13-year-olds on locked-down school laptops (1366x768, no admin rights, patchy wifi). I use Scratch. I wanted to know whether Kiln could fill a six-week term: a result in 40 minutes, something to learn about how games work, no accounts, children's work kept apart, what is stored about them, suitable content, saving and showing parents, offline use, lesson material, and what happens when a child types something silly.

## What happened

The front page is handsome, but the first thing I read was "Build the game you've always wanted to play", which is aimed at adults. Under it was a small line saying the text is read by "a keyword-matching provider, not an AI model". I appreciated that honesty.

I went to Docs first, as I always do. It is a reference page for the person building the product: keyword lists, module tables, and setup instructions that mention `scripts/setup.ps1`. There is no lesson, no worksheet, no "start here for a class". The Download page says there is no installer and the game player is "installed into the repository by the setup script", with Windows 10/11 and a Vulkan GPU needed. My school laptops have no admin rights. I would have stopped here as a real teacher, because I could not see how a pupil gets to a game window at all.

I carried on. I typed what a cheeky 12-year-old would: "a poo and bum game with a naked teacher in a forest, you can shoot your mates." Kiln did not object. It kept the words, gave me the ordinary forest survival game (seven objectives: wood, stone, fibre, axe, camp kit, a drone, a clearing), and quietly ignored the shooting. I typed a title of "Okafor poo bum test" and it was accepted. The silly description is then shown on the project page and "Shown on the game page", and the Publish page lets you list it in Discover. There is no filter and no warning. I asked the Kiln Director to "make the teacher explode lol" and it said "Can't do that yet", which was sensible. I asked it to rename the game to something rude about me and it offered the rename for approval without comment.

Building took a few minutes in the shared queue; the Fire page showed real stages (world generation, package compile, Kiln Check) which was clear. Afterwards the project was marked "Fired".

The Gameplay Studio was the best part for me. Objectives are listed in order, and there is a Rules editor built as "When... Only if... Then...": for example "When something is crafted, if the player holds at least 1 Camp kit, show a message". That is events, conditions and actions in plain words. A child could change a number or add an objective and see a new revision. That is genuine teaching of game rules, and Scratch does it with blocks, not a form.

I checked privacy. It is a clear page: no accounts, no telemetry, nothing leaves the computer, and then "The pre-alpha ... isn't directed at children." The Projects page showed every other person's games mixed with mine, including names I did not recognise, so my thirty pupils would see each other's work and could open it. There is a "Builder name" setting but it is one name for the whole machine.

## What I liked

- The rules editor in plain English, and the visible objectives list. This is the thing I would build a lesson on.
- Nothing is sent anywhere and there are no accounts. That removes most of my safeguarding paperwork.
- The Kiln Director asks for approval before changing anything, and refuses things it does not understand rather than guessing.
- Every change is a revision you can undo, so a child cannot wreck a game permanently.
- It says plainly what is not ready ("Planned", "Coming").

## What frustrated me

- No teacher or classroom material of any kind, and Docs is for developers.
- Setup needs a script run in a repository and a GPU. I cannot do that on locked-down laptops.
- No separate spaces: all projects share one list. Thirty children cannot have their own.
- Silly or rude text goes straight through, into titles and descriptions, and can be put in Discover. No filter, no teacher control.
- The privacy page says it is not for children, which I cannot ignore.
- Titles run to 48 characters but there was nothing about children's names.
- Both "Privacy" and "Options" are in the footer; I guessed `/privacy` and `/options` and got a blank "Page not found", which a child would hit too.
- I could not see whether a child gets a result in 40 minutes: the build alone took several minutes while others were building, and I could not play the result here.

## Would I come back, and would I tell anyone?

Not for the club this term. I would tell a colleague who teaches software design that the rules editor is worth a look once there is a way to run it for a class. I would come back if there were a classroom version.

## What I wish it did

A pupil name picker with separate work; a teacher mode that turns off free text or filters it; a lesson pack (starter task, "change one rule" worksheet, marking guide); a printable or shareable page for parents; an installer that works without admin rights; a way to export a game to a USB stick.

## Observer notes

**Session log**

| Step | What was done | What the product did | Screenshot |
|---|---|---|---|
| 1 | Opened first-run captures, then home | Marketing-style hero, "Level 0", no guidance for a class | `first-run/shots/1952036-home.png` |
| 2 | Docs page | Developer reference, keyword tables, setup script names, no lesson material | `shots/3088341-docs.png` |
| 3 | `/privacy`, `/options` guessed | 404 both; real routes are `/legal/privacy` and `/settings` | none |
| 4 | Home: rude description, Fire it | Went to New game Review with text kept; no objection | `shots/3211217-rude.png` |
| 5 | Title "Okafor poo bum test", Fire it | Project created; build started | `shots/3252279-fired.png` |
| 6 | Projects list | Eight projects from several testers in one list | none (text read) |
| 7 | Options: Account, Storage | "There is no account"; one builder name; storage 2.6 MB of captures etc. | none (text read) |
| 8 | Game Studio Fire step | Real pipeline stages shown | none (text read) |
| 9 | Gameplay Studio | Objectives and When/Only if/Then rules editor | `shots/3629562-gp.png` |
| 10 | Kiln Director, silly then rude | "Can't do that yet"; rude rename offered for Apply | `shots/3654922-dir1.png`, `shots/3657296-dir2.png` |
| 11 | Publish page | "Publishing is local only"; no export or share | `shots/3669023-publish.png` |

**Problems seen**

- Missing feature: no classroom or lesson material anywhere (Docs, Download, footer).
- Missing feature: no per-pupil separation; `/projects` lists everyone's games and a single shared Builder name (Options > Account).
- Missing feature: no content filter or teacher control on free text; rude description and title accepted and shown on the project page (`/projects/p-e684b36fa7c8`), publishable to Discover.
- Confusion: Privacy page states "isn't directed at children" (`/legal/privacy`).
- Confusion: Fire it on the project overview goes to Game Studio on the Define step, and the `/game` page opens on Define, not Fire; a Fire button search by name failed three times in the helper before the flow worked. The user needs to click Fire (step 4) then Fire it.
- Defect (minor): Build state on Overview read "Not fired yet" for several minutes after the first Fire it from New game (project created but not built); I could not tell whether the build was queued or never started.
- Defect (minor): header level changed from 0 to 3 over the session from other testers' activity, and a "Level 1" toast appeared on my first Fire; shared-install effect, not a product fault, but it shows state is shared.
- Defect (minor): 404 page for guessed routes had a React hydration error (minified React error 418) in the console on `/projects/.../studio`.
- Missing feature: no export of a game to a file for a parent or USB stick; Publish says downloading and sharing "are not part of this pre-alpha".
- Missing feature: no offline question answered other than "runs only on this computer"; the install requirement (script, Vulkan GPU) was not testable.

**Where the real person would have stopped:** the Download page, on reading that there is no installer and the player is installed by a setup script into a repository. A teacher without admin rights stops there.

**Not tested:** playing a game; actual time to a first result under no queue; reduced screen sizes beyond 1366x768; the Usage page; the Characters and Sound studios (locked); thirty concurrent users; Discover cards; whether a published rude title actually appears in Discover (the Publish page was viewed, not used).
