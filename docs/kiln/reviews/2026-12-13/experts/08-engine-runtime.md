# Engine and runtime review: Godot player, gameplay modules, Kiln Studio, export

> Simulated review. Written by an AI reviewer acting as a senior game engine programmer (Godot 4, GDScript, runtime architecture, low-end PC performance), from a real test session against a sandbox copy of Kiln on 13 December 2026. Not a real person's opinion.

## Verdict

**6 / 10.** The core is well engineered for a pre-alpha. A data-only package is verified and fails closed, the domain session holds no scene nodes, and saves are atomic. Three things keep the score down. First, one save-path bug can lock a player out of a game permanently. Second, props are rendered with no culling or level of detail, which will hurt on the integrated GPUs this product targets. Third, the player people actually launch is the Godot editor binary running the source project, not the exported executable the evidence describes. Input is keyboard-and-mouse only, hard-coded, and there is no audio.

## What I reviewed

- Code: the runtime (`main.gd`, `core/`, `gameplay/`, `world/`, `player/`, `modes/`, `save/`, `ui/hud.gd`, part of `studio/studio.gd`), `project.godot`, `export_presets.cfg`, the engine's `semantic.py`, `worldgen.py` and `director.py`, and the API's `bridge.py` and `config.py`.
- Evidence: benchmarks, soak, export, capability verification, playthrough records, two native screenshots, and `BUILD_REPORT.md` sections 8 and 9.
- I did not start Godot, run a build or call the sandbox API. Every finding comes from code and recorded evidence.

## Findings

1. **High: losing a fight and then choosing Quit can lock the player out of the game for good.** OBSERVED in code, not reproduced. The "You were defeated" panel offers "Quit to Kiln" (`ui/hud.gd:323`). That button calls `save_game(false)` with no check for death (`modes/game.gd:64-66`). The snapshot stores the player's health pool with `dead: true` (`gameplay/attributes.gd:54`). Writing it moves the good save into `.bak` (`save/save_store.gd:139-141`). On the next launch, `restore` accepts the dead save and sets `failed` (`gameplay/session.gd:330`), so the player starts on the defeat screen, and "Retry from last save" loads the same file. If the player quits a second time, the backup is overwritten too. The panel's own text says "Your progress up to the last save is kept." **Change:** never save while `session.failed` is set; reject saves whose player pool is dead; add a unit test for this path.

2. **High: props are never culled and have no level of detail.** OBSERVED. `world_builder.gd:255-299` builds one MultiMesh per asset type covering the whole world. Each MultiMesh's bounding box covers the whole world, so frustum culling never removes props and every instance is drawn in every shadow split. There is no `visibility_range_end`. Draw calls are low (19 to 51 in `benchmarks.json`), but a Vega 8 draws 1.17 M primitives per frame for Afterlight (1,178 props) and 7.6 M for 7,865 props at balanced quality. I am not judging the frame rates, which were measured on a 97% contended GPU; the primitive counts do not depend on that contention. **Change:** split MultiMeshes per 32 m cell, the same cells the colliders already use. Give each cell a visibility range of about 120 to 150 m, hidden by the existing fog. Turn off shadow casting for bushes and small rocks, and lower the sphere and cylinder segment counts (`prefab_builder.gd:402-410`).

3. **Medium-high: the product launches the editor binary, not `Kiln.exe`.** OBSERVED. `bridge.py:144` starts `settings.godot_exe` with `--path apps/game-runtime`, and `config.py:58-63` resolves that to `Godot_v4.7.2-stable_win64.exe`. The exported `Kiln.exe` (`export.json`) was only launch-tested headless, in unit, validate and test modes. No evidence shows interactive play from the export. Testers who run Kiln are running the full editor on loose source files. **Change:** point `godot_exe` at the exported build, or add a setting for it, and run the input probe against the export.

4. **Medium: version and save compatibility are all-or-nothing.** OBSERVED. The loader requires `runtime_version` to equal `"0.1.0"` exactly (`core/package_loader.gd:71,118`). Saves are stored per manifest hash (`bridge.py:58`) and rejected on a different `release_id` (`session.gd:300`) or schema version (`session.gd:298`). No migration exists. Any runtime patch rejects every published package, and every republish starts players from zero. **Change:** accept a semver range, re-compile packages when the runtime updates, and key saves by game id with entity-id mapping.

5. **Medium: input is hard-coded physical keys, with no controller support and no rebinding.** OBSERVED in `player/player.gd:346-356` and `modes/game.gd:222-243`. The project has no InputMap actions, and the HUD key legend is fixed text. The web Options rebinding covers only web shortcuts (`components/Prefs.tsx:20`). **Change:** define InputMap actions in `project.godot` and read movement with `Input.get_vector`. Store overrides in `settings.cfg` and add joypad defaults with right-stick look.

6. **Medium: closing the window loses progress, and the inventory does not pause.** OBSERVED. The player handles no `NOTIFICATION_WM_CLOSE_REQUEST`; only the studio scripts do. Autosave happens only when an objective completes, plus F5. Opening the inventory (`game.gd:249-255`) disables input but leaves `session.tick` running, so the sentry keeps attacking while the player crafts. **Change:** save when the window closes and on a 60 s timer, and pause the session while menus are open.

7. **Medium: the hostile and the interaction checks ignore walls.** OBSERVED. The NPC steers straight at the player and checks only terrain height (`gameplay/simple_modules.gd:159-164`), so it walks through props and buildings. Its `StaticBody3D` is teleported every tick (`world_builder.gd:355-356`). It attacks without line of sight, and the player picks targets by facing angle alone, with no raycast (`game.gd:152-175`). **Change:** use an `AnimatableBody3D` or `CharacterBody3D` for the NPC, raycast for targets and attacks, and reuse the autopilot's distance field for chasing.

8. **Medium: Kiln Check proves a game can be finished, not that it is good.** OBSERVED in `modes/autopilot.gd`. It pathfinds over the compiler's own 2 m walkability grid (line 80), so it shares the compiler's blind spots, and when stuck it re-plans ignoring props and jumps sideways. Aim is instant and every target position is known in advance. It runs `--headless --fixed-fps 60` (`bridge.py:82`): the physics step matches real play, but rendering and frame hitches are never exercised. It records no minimum health or path length. Afterlight completes in 5.22 simulated seconds (`playthroughs/afterlight.json`). **Change:** record minimum health, distance walked and time per objective, and warn when a chain is shorter than a set threshold.

9. **Medium: module support is defined in several places.** OBSERVED. Dependencies are listed in `package_loader.gd:20-24`, again in `session.gd:20-31` (with hand-typed fields at lines 41-50 filled by `set(id, …)` at line 92), and in `semantic.py`. Modules are untyped `RefCounted` references, and `untyped_declaration` warnings are off. A new module means editing at least five files with no static checking. **Change:** keep one registry in the runtime and have the loader read from it. Give modules a `class_name` and typed fields.

10. **Low: two capabilities marked Ready claim more than the runtime does.** OBSERVED. The note on First person promises crouch, but crouching only lowers the camera; the 1.8 m capsule does not shrink (`player.gd:384`). Survival promises "make camp", but `BUILD_REPORT.md` section 9 says survival needs and construction are not implemented. Combat ("melee only") and Linux (preview) are described honestly.

11. **Low: silent fallbacks, a misleading save comment, no crash handler.** OBSERVED. An unknown lighting value becomes day and an unknown biome becomes forest (`world_builder.gd:81,123`). `world.json` skips `world.schema.json` (`package_loader.gd:285-288`). A `project.godot` comment says saves live in `%APPDATA%\QuantaPreAlpha`, but only `settings.cfg` is there; saves go to `<data_dir>/saves/<hash>/<owner>`. Logging is Godot's default plus 200 stdout lines (`bridge.py:20`).

12. **Low: export and platform reach.** OBSERVED. `Kiln.exe` is the 109 MB stock template, with no unused modules stripped. Collision shapes are nodes (7,126 nodes at 7,865 props). Forward+ rules out a web build, there is no macOS preset, and the 4.4 to 4.5 era APIs (Jolt, `accessibility_name`, `.uid` files) mean older Godot versions cannot open the project. Upgrading forward should be routine.

## What is done well

- **Strict package verification** (`package_loader.gd`): allowlist, sizes, SHA-256, symlinks, a schema interpreter that rejects unknown keywords, and consistency checks. Nothing from a package is executed.
- **Testable game logic.** The session holds no scene nodes, so unit tests, headless checks and the Linux server export run the same rules. No autoloads.
- **Safe saves.** Request ids stop double rewards (`session.gd:194`). Writes are verified before replacing the old file, and a save is restored into a scratch session first (`game.gd:90-107`).
- **Measured performance work.** Per-cell colliders cut a 46 s load to under a second, and the 60-minute soak's memory stayed flat. Godot is pinned with a SHA-512 (`toolchain.json`).

## Recommended next steps

1. Fix the defeated-save lock (finding 1) and save when the window closes (small).
2. Chunk MultiMeshes, add a visibility range and cut shadow casters. Then benchmark Forward+ against the Mobile renderer on an idle Vega 8 (medium).
3. Launch the exported build from the bridge and run the input probe against it (small).
4. Add InputMap actions, rebinding and gamepad support (medium).
5. Add metrics to Kiln Check (minimum health, distance walked, chain length) and fix NPC collision and line of sight (medium).
6. Add version ranges, re-compilation on runtime updates, and save migration (large).
7. Add audio: a `default_bus_layout.tres` (Master, Music, SFX, UI), sound ids in the catalogue, `AudioStreamPlayer3D` on entities, volume sliders, and sounds bundled in the runtime, since packages carry data only (medium).

## Not covered

I did not run or play the game, open any window or run Godot headless. The defeated-save lock is traced through code and has not been reproduced. I make no frame-rate claims beyond the recorded evidence, which was measured on a contended GPU. I did not review the studio's editing tools, `new_game.gd` or the HUD in depth.
