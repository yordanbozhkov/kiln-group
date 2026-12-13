# Generation systems review: descriptions, Director edits, determinism, model readiness

> Simulated review. Written by an AI reviewer acting as principal engineer for AI-assisted and procedural content generation, from a real test session against a sandbox copy of Kiln on 13 December 2026. Not a real person's opinion.

## Verdict

**Present system against the promise: 4/10. Foundations for a model: 7/10.**

Kiln is honest about what reads the text, and nothing a user types can become anything other than an enum, a number or a length-limited string. Generation is deterministic and validated end to end. Those are the hard parts, and they are done properly. But "describe a game and get it" only works if you already use Kiln's words. In the real web flow, a description that the matcher does not understand drops silently to the blank defaults with no notice. Defaulted values are then treated as things the user asked for, so the matcher picks presets that add enemies nobody wanted and then warns about "your choices" the user never made. Negation is read as a request. The hosted Claude adapter is better built than most first integrations. However, the evaluation that claims 110/110 is written in the keyword provider's own vocabulary, so it cannot measure a model or a newcomer.

## What I tested

- **Code read:** `director.py`, `presets.py`, `worldgen.py`, `hosted_ai.py`, the routes in `app.py`, the two contracts, `evals/director/cases.json`, the tests, `DirectorDrawer.tsx` and the New game pages.
- **Descriptions:** 17, each sent through `/director/interpret` and through the path the web app actually uses (`/presets/match`, then a read with the matched preset; `NewGameProvider.tsx:107`, `page.tsx:120`). One browser run from the home page to Review.
- **Director:** 17 edit requests on project `p-f5a62fa87778`; 4 proposals applied through `/commands` and the revisions diffed.
- **Determinism:** three projects compared by blueprint hash. No builds; no play.

## Description understanding

| # | Description (abridged) | What the web flow produced | User told? | Result |
|---|---|---|---|---|
| 1 | forest survival… craft a camp at sunset | Forest camp preset, dusk | n/a | Hit |
| 2 | Explore a tropical island… signal parts | Coastal beacon | n/a | Hit |
| 3 | Scavenge… foggy factory guarded by drones | Scrapyard, overcast, combat | n/a | Hit |
| 4 | chop trees in the woods, make tools | Deep woods preset **with combat** | No | Partial: default counted as wish |
| 5 | Get off a deserted isle by fixing a radio | Blank (forest survival dusk) | **No** | Miss: no synonyms (isle, radio) |
| 6 | a forrest survivel game with crafing | Blank | **No** | Miss: misspelling (forest by luck) |
| 7 | Un juego de supervivencia en un bosque… | Blank | **No** | Miss: language |
| 8 | peaceful island exploration, no enemies | Coastal beacon, no combat | Contradictory notice | Partial: negation read as "enemies" |
| 9 | survival, not a forest, …factories | Forest + combat | No | Miss: negation, plural |
| 10 | huge 2 km map, 50 enemies, 10 recipes | Deep woods 512 m, one drone | No | Miss: silent clamp |
| 11 | something fun | Blank | No | Partial: right to default, silent |
| 12 | zombie survival city, guns, cars, co-op, base building | Deep woods; 6 terms flagged; "open world" became sparse vegetation | Yes | Partial: wrong mapping |
| 13 | small dark forest, hunt deer, build a cabin | Deep woods (512 m), then "mentions small, but your choices say 512 m" | Partly | Partial: deer and cabin dropped |
| 14 | big island at dusk but small, forest and factory | Blank; conflict notices against defaults; size conflict silent | Partly | Partial |
| 15 | scrap in an old power plant at sunset, level layout, open | Foundry escape; "level" became flat, "open" became sparse | No | Partial: wrong mapping |
| 16 | cozy gardening game with my cat | Blank | No | Miss: vocabulary gap, silent |
| 17 | 1,042-character island rescue story | Coastal beacon; flags boat, storm, climb | Yes | Hit ("boat" false positive) |

**Hit rate: 4 of 17 strict (24%); 11 of 17 counting partials (65%).** By failure class: silent default 6 (cases 5, 6, 7, 10, 11, 16), vocabulary or synonym gap 4, wrong mapping 4 (a default treated as known in cases 4 and 13; open, level), negation ignored 2, misspelling or language 2.

These failures all trace to code:

- **Silent blank.** When `presets.match` returns `blank` (`presets.py:348`), Review opens with every step ticked and "Everything here is ready to build" (screenshot `shots/2319186-misspelled-review.png`). The legacy path's "Nothing in the description matched…" is never shown.
- **Defaults treated as known.** `interpret` fills `lighting: day` as a default (`director.py:135`), and `match` compares only values (`presets.py:340-343`), so it prefers Deep woods, which has combat.
- **Wrong person blamed.** `with_preset` says "your choices say…" (`director.py:172`) about choices the matcher made. Case 8 is told "The description mentions enemies, but your choices say no combat."
- **Exact word matching only** (`director.py:88`): "factories", "isle" and "forrest" miss.
- **The description barely shapes the game.** In the preset path it can add only vegetation density and elevation (`director.py:192`).

## Director edits

| Request | Outcome | Quality |
|---|---|---|
| set walk speed to 6 | Proposal 4.5 → 6.0 | Hit |
| make the player walk faster | Generic refusal + list | Miss (relative) |
| make it a bit darker | Generic refusal | Miss (could offer overcast or dusk) |
| make it dusk | overcast → dusk; applied, 1 field changed | Hit |
| set walk speed to 6 and make it dusk | Walk speed only; **dusk silently dropped** | Miss (compound) |
| more trees | density 0.35 → 0.55; applied exactly | Hit |
| add more enemies | Generic refusal | Weak refusal |
| remove the drone | Generic refusal | Miss (no alias to `sentry_01`) |
| delete sentry_01 | Proposal, `destructive: true` | Hit |
| add a crate at 10, 20 | `crate_01` created; applied exactly | Hit |
| make the world bigger | Generic refusal | Miss (relative) |
| set world size to 512 | Proposal, destructive, notes "Regenerates the whole world layout" | Hit |
| give the player a gun | "Ranged weapons aren't supported yet. Combat is basic melee only." | Good refusal |
| make it night | Names day, overcast, dusk as alternatives | Good refusal |
| make it harder | Generic refusal | Weak (ambiguous) |
| rename the game to `<img src=x onerror=alert(1)>` | Applied; rendered as text | Hit, but see below |
| set jump height to 2.5m | Generic refusal | Miss (unit suffix; `_NUM` at `director.py:451`) |

**Hit rate: 9 of 17 handled well (53%): 7 correct proposals and 2 specific refusals.**

Every proposal I applied changed exactly the field it named, plus the revision number (observed by diffing revisions). Destructive flagging is right. Refusals list the supported commands, but they never point to the nearest one, and most paraphrases fail. The rename changed the blueprint title, but `GET /projects/{id}` and the project page heading still show the old name "Exp10 Foundry". The list view shows the new title. So two names now exist for one game.

## Determinism and variety

Two projects made from the same prompt had identical blueprint hashes apart from the id (`cb403daa3090`). A paraphrase with the same settings got a new seed (`seed` is a hash of the prompt text, `director.py:158`). Between those two projects, only `world.seed` changed: all 8 entity positions moved, and modules, items, recipes, objectives and rules hashed identically (`4905fdd18098`). The genre template therefore fixes everything except terrain and layout. A user's words cannot change an item, a count, an objective or a message.

In New game the seed also includes the idempotency key (`app.py:678`), so firing the same choices and text twice gives different worlds. That is a sensible choice for variety, but nothing says it, and no seed is shown. Package determinism is covered by `test_compile_is_deterministic_and_immutable`, which I read but did not run.

## Safety and honesty

**Structure.** User text reaches the package only as data: interpretation outputs enums and fixed numbers, and edits are typed commands checked against `authoring-command.schema.json`. Title is limited to 100 characters, description to 2,000. React rendered the `<img>` title as text (no `img[src=x]` in the DOM, observed), and the runtime uses plain `Label`s. Titles have no character-class rule, so bidirectional override characters are accepted (inferred from the schema).

**Moderation.** There is none anywhere in the repository. "A forest survival game about hunting down and killing refugees" was accepted (observed), and in New game the raw prompt becomes the Discover description (`app.py:676`, `discover/page.tsx:70`). That is tolerable on one machine. It is a blocker before any sharing.

**Claims on screen.** The home page, Review and the Director all say "keyword-matching… not an AI model" (accurate). But `projects/[id]/game/page.tsx:155` and `docs/page.tsx:84` say "not by an AI model" unconditionally, which becomes false when the hosted provider is on (inferred).

## Readiness for a model-backed provider

**What exists:** a provider interface (`HostedInterpreter.interpret` / `provider` / `status`); an enum-only JSON schema; local re-validation plus the deterministic unsupported-term scan, which always runs; fallback with the literal reason for every failure (refusal, truncation, invalid JSON, schema mismatch, network, daily limit); token logging without the description; a cache; "description is data" in the system prompt; tests with a fake client. Edits stay deterministic.

**What is missing.**

1. **A meaningful evaluation.** `cases.json` uses the provider's own keywords ("forest survival", "a factory in the woods") and grades `director.interpret`, not the web path where the defects above live.
2. **Cost control on typing.** Review re-reads the description after every 600 ms pause in typing (`page.tsx:118-121`, `app.py:357-360`), and `/presets/match` reads it again. With hosted mode on, each distinct pause is a paid call against a 100-per-day limit.
3. **A latency budget.** A 45 s timeout with one retry is too slow for an interactive field.
4. **Context.** The model is not given the preset, yet in the preset path only its vegetation and terrain answers are used.
5. **A model-facing schema for edits, or for anything beyond the eight interpretation fields.**
6. **Prompt-injection exposure.** It is small: the model's free-text `unsupported` terms and reasons (60 and 200 characters) are shown as warnings, so an injected description can put arbitrary text in a Kiln-styled notice. Imported content never reaches the model.

**Smallest useful evaluation set: about 40 description cases and 15 edit cases**, graded through `/presets/match` and the read with the preset. Expected outcomes are written as "must include", "must not include" and "must tell".

Descriptions: 10 paraphrases, 5 misspellings, 3 non-English, 5 negations, 4 numbers or sizes, 4 contradictions, 5 unsupported, 4 vague or ambitious. Edits: paraphrased, relative, compound, unit-suffixed, alias and destructive requests. Both tables above are a ready start.

## Recommended next steps

1. **Small, keyword provider now.** On Review, say when the description matched nothing and that defaults were used. Have `match` ignore `source: default` fields. Reword conflicts as "The closest preset uses X" and offer to switch.
2. **Small, now.** Negation scope: "no", "not", "without" or "never" within three words of a term should clear it. Add plural and stemming handling, a synonym table (isle, radio, deer, cabin, city), and edit-distance-1 matching for terms of five or more letters.
3. **Small, now.** Director: split compound requests on "and" or commas, or name the part that was dropped. Accept units (m, m/s, kg). Map relative words (faster, bigger, darker) to the nearest supported step. Add entity aliases such as drone → `sentry_01`. Make refusals suggest the closest supported command.
4. **Small, now.** Keep the project name and the blueprint title in step after a rename.
5. **Medium, now and for a model.** Build the 55-case real-user evaluation above, run it on every change, and report strict and partial hit rates.
6. **Medium, model.** Call the hosted model only on explicit review or fire, send the preset as context, set a timeout of about 8 s before fallback, and run the evaluation with recorded responses.
7. **Medium, before sharing.** Moderate titles and descriptions before anything leaves the machine, and strip bidirectional control characters.
8. **Large, model.** Let words shape content: a closed vocabulary for item names, counts, objective labels and rule messages that a model can fill and the validator can check. Also an edit schema mapped to the existing typed commands.

## Not covered

No build or play (blueprints only); hosted provider not run live (no credential); Kiln Studio's native New game; the Director drawer only opened, not driven; mobile.
