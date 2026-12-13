# Ordered execution plan

Each phase must leave runnable/testable code, evidence and ledger entry. P0 gates before breadth; P1 stretch only after P0 end-to-end. Use thin vertical slice early rather than build all modules before UI integration.

| Phase | Deliverable | Gate |
|---|---|---|
| E01 | Environment, repo, pinned dependencies, scripts | versions and health checks recorded |
| E02 | Schemas, fixtures, semantic validation, SQLite revision store | positive/negative contract tests, revision conflict |
| E03 | Godot engine lab, basic terrain/controller | native scene launches, move/interact; benchmark baseline |
| E04 | Compiler/package loader, safe local storage | real manifest/hash, malformed package rejected |
| E05 | Minimal runtime objective loop + inventory/gather | complete objective from data, save/load |
| E06 | Thin web shell/API/project/blueprint/generate/launch | end-to-end local journey works |
| E07 | Core crafting/loot/combat/attributes/rules | module and combination tests |
| E08 | Three original showcase releases | same runtime, three distinct objective chains |
| E09 | Brand/design system (Quanta at the time; now Kiln, see DECISIONS D-029), homepage, dashboard | token consistency, screenshot and browser checks |
| E10 | Complete Game Studio job UX | durable stages, cancellation, conflict, errors |
| E11 | Game Director (now Kiln Director) command tools | deterministic label, authorization, undo, unsupported intents |
| E12 | Native editor | select/place/transform/save/undo/playtest |
| E13 | World Studio | seeded settings, validation, revision rebuild |
| E14 | Gameplay Studio | module config, typed objectives/rules |
| E15 | Asset Studio | catalogue/search/provenance; import only if safe |
| E16 | Discover/Play/library/local release management | actual launch, library persistence, version checks |
| E17 | P0 hardening and UX/accessibility | negative tests, browser/native evidence, no fake controls |
| E18 | P1 survival/construction/NPC, character/audio, regions | only completed capabilities exposed |
| E19 | P1 private multiplayer experiment | 2 then 4 clients, authority and replay tests |
| E20 | Benchmark/optimization, exports, final packaging | actual metrics or not-run, reproducible launch |

If blocked on Godot installation/export, continue schemas/API/UI with explicit runtime unavailable state, not simulated gameplay success. If no GPU, use headless tests and record GPU gates not run. If no live AI key, deterministic provider remains functional and labelled. Preserve verified P0 before stretch. Do not spend final execution capacity on P2. Final report includes all gates and commands.
