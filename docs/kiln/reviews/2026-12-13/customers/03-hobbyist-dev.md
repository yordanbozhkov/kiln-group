# Weekend jam developer: customer review

> Simulated review. Written by an AI reviewer acting as Tomasz, 27, a web developer who makes small Godot games at weekends and enters game jams, from a real test session against a sandbox copy of Kiln on 13 December 2026. Not a real person's opinion.

**Rating: 2.5 out of 5.** Fast and tidy, and the edit tools are honest about what they are, but there is no way to get the project out, so I can't use it as the first hour of a jam.

## Who I am and what I wanted

I do two or three jams a year in Godot. I wanted to know if Kiln could give me a playable prototype in the first hour that I then carry on in my own project. So my questions were: how fast, how much can I change, can I get the files out, and what is under the hood.

## What happened

The home page has one text box and a button. I typed "a small industrial yard at dusk, scavenge supplies, a drone guards the exit, small and dense" and pressed Enter. It did not build. It took me to a review screen with a gallery preset (Foundry escape) filled in, a title field and a Fire it button. I renamed it "Tomasz Yard Dash" and fired. Idea to a passed Kiln Check was a few minutes, mostly queueing. That is fast.

Before that I read Docs. I liked that it is blunt: the "AI" is a keyword matcher and the page lists every keyword it recognises, plus what it will refuse (multiplayer, ranged weapons, night, third person). It also lists the exact Director phrases. No guessing.

The studios are what I came for. World Studio gave me biome, size, lighting, seed, elevation and a vegetation slider, plus a map preview with an object count and a world hash. Gameplay Studio showed five objectives, one typed rule, and per-module numbers (walk speed, sprint, jump, capacity, damage) with their allowed ranges. The rule builder is one event, one condition, one action, from short fixed lists. Asset Studio listed 11 placed objects with coordinates and what each gives, and 19 catalogue assets.

I tried the Director with a three-part instruction: "set walk speed to 7, set jump height to 2.5 and add a crate at 10, 10". It proposed only the walk speed change and said nothing about the other two. I applied that, then asked for jump height 9 and got a clear refusal with the range (0.1 to 4). "Add a crate at 10, 10" worked as a proposal and created crate_01 at [10,10]; applying made revision 3. "Make the drone twice as fast" got "Can't do that yet". I fired revision 3 and the second build finished quickly, 5 of 5 objectives in 56 s of game time.

Then I went looking for the way out. The Publish page says "Downloading and sharing editions are not part of this pre-alpha, so there are no buttons for them." The Download page says there is no installer. The asset page says imports are disabled. I did not find a Godot export or a project folder link anywhere in the web app.

## What I liked

- The numbers are real and editable, with ranges shown, and every Director edit is a proposal I approve, with a revision and undo. That is how I want a tool to treat me.
- Docs lists the keyword vocabulary and the unsupported list, so I knew the limits before I wasted time.
- Kiln Check is a record I can read: five objectives, each completed, time in game seconds.
- Keys work: 1 to 6 switch studios, D opens the Director, ? shows the shortcut list, and it says they don't fire while typing.
- Dense in my description became vegetation 0.85 in World Studio, so the description did feed through.

## What frustrated me

- No export, no files. I can't open it in Godot and can't "own the files". For a jam this is the deciding point.
- It is a template with the serial numbers filed off. My yard came back as the Foundry escape preset: the same five objectives as the gallery blurb (supplies, scrap, access card, disable sentry, reach exit gate). Only the title and a few world numbers were mine.
- The Director silently dropped two of my three edits. No "I only did one of these".
- Editing is narrow: one rule shape, three objective types, no way to give the drone a speed, one hostile type.
- Quirks: after Apply the Director panel stays open but my next shortcut press went to the page; the page I landed on after typing "set jump height..." with the panel closed was New game, because letters became shortcuts.
- The New game shortcut is shown as N on the home page and as G in the Shortcuts list I opened later. Someone else probably changed it in this shared install, but the first list does not mention N at all.

## Would I come back, and would I tell anyone?

Not for a jam, not yet. If an export of the package or a Godot project existed I would try it as a blockout generator. I would tell a friend it is a neat, honest pre-alpha for non-programmers who want a small first-person survival game, not for people who already use an engine.

## What I wish it did

- Export the data package and a Godot project, or at least a folder path, with a licence note.
- Tell me when a compound instruction was only partly understood.
- Let me write my own objectives and rules beyond the fixed lists, and place any catalogue asset by coordinates from the Director.
- Make a description change the objectives, not only the world numbers.

## Observer notes

**Session log** (Sandbox B, 1366x768, project p-14506d211761)

| Step | What the product did | Screenshot |
|---|---|---|
| Home, typed description, Enter | Went to /new/review with preset Foundry escape; "dense" not shown in choices | 3170397-after-fire.png, 3201078-review-scrolled.png |
| Renamed, Fire it | Queued, then passed Kiln Check | 3304091-game-state.png |
| Key 2 | World Studio, vegetation 0.85, elevation 2, 973 props, 8 structures | 3348802-world.png |
| /gameplay | 5 objectives, 1 rule, module settings | 3408481-gameplay.png |
| /assets | 19 assets, 11 placed, import disabled | 3473780-assets.png |
| D, three-part instruction | Only walk speed proposed; applied as revision 2 | 3507950-director-open.png, 3512219-director-reply.png |
| "set jump height to 9" | "Can't do that yet. Jump height (m) must be between 0.1 and 4." | none (text only) |
| "add a crate at 10, 10" | Applied as revision 3 (crate_01) | 3578427-drone-fast.png |
| "make the drone twice as fast" | "Can't do that yet" | 3578427-drone-fast.png |
| Publish, Download pages | No download or export | 3597804-download.png |
| Second Fire it | Revision 3 fired; Kiln Check 5 of 5, 56 s | text only |
| ? | Shortcuts list, New game shown as G | 3635609-shortcuts.png |

**Problems seen**
- Missing feature: no export, no download of a package or Godot project (Publish, Download pages).
- Defect: Director silently ignores the second and third parts of a compound instruction, with no message.
- Confusion: description text "a drone guards the exit... dense" produced the gallery preset objectives; the helper line says choices decide the game, but nothing says the description will not change objectives.
- Confusion: after Apply the Director shows an "Applied" card but a later shortcut press while the panel looked open sent keys to the page (my own typing triggered New game). Likely a focus issue; I did not isolate it.
- Confusion: New game key shown as N (home, header badge, earlier run) and as G (later Shortcuts list). Probably a shared Options change by another tester; not confirmed.
- Missing feature: no Director command for enemy or objective changes; one rule shape only.

**Where the real person would have stopped:** at the Publish and Download pages, once it was clear there is no export. Everything before that was good enough to continue.

**Not tested:** playing (disabled), the native editor, the rules builder's Add rule, Add objective, Undo and Redo buttons, the Options page and shortcut remapping, Discover and remix, the mobile layout, and whether a second compound instruction behaves the same way.
