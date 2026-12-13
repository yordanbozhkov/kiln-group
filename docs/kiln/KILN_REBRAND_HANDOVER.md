# Kiln rebrand and Title Screen redesign: handover for Codex and Claude Code

**Status:** approved direction, 13 December 2026. **Applies to:** both working copies, `Documents/quanta-openai/quanta-handoff` and `Documents/quanta-anthropic/quanta-handoff`.

This file is self-contained. It has every value you need, because the reference design system and design canvas live in the owner's private Claude account and you can't open them.

---

## 1. What changed and why

Two decisions were made in a design and naming review:

1. **The product is renamed from Quanta to Kiln.** "Quanta" clashes with Quanta Computer (a very large AI server maker) and several open-source game engines called Quanta. The idea behind Kiln: a kiln turns soft clay into something permanent. You bring the clay (an idea), the AI is the fire, and out comes a world you can walk around.
2. **The visual direction is "Title Screen".** The platform should feel like the first level of a game, not a software dashboard. People arrive at a world select, move between studios with a hotbar, and every action carries a keycap prompt, the same language the games already use (E to interact, C to craft, Esc to go back). The feeling is a cosy adventure at dusk, warm firelight over deep water.

This replaces `BRAND_GUIDELINES.md`, `DESIGN_SYSTEM.md` and `design/tokens/quanta.*` (midnight + solar, Space Grotesk + Geist). Product scope, architecture, contracts and the gameplay framework **do not change**.

## 2. Ground rules for this work

- **User-facing first, internals later.** Rename everything a user sees. Leave internal identifiers alone in this pass: Python packages (`quanta_engine`, `quanta_api`), module paths, contract schema IDs, `localStorage` keys (`quanta.*`), event names (`quanta:motion`), environment variables and test names. A separate, planned rename can follow with migrations.
- **Never lose player data.** Saves, workspaces and the local database must survive the update. See §6.3: changing Godot's `config/name` can silently move the `user://` folder.
- **No regressions.** The existing test suites, e2e runs and export checks must still pass. Update test assertions that check visible strings ("Quanta") to the new names, not the behaviour.
- **The honesty rules still apply.** Never invent numbers (player counts, ratings, credits, progress, play time). Label anything that isn't a real runtime capture "Concept art". Show planned features as locked, never as fake working controls.
- **The trademark isn't cleared.** Kiln AI (a Toronto AI developer-tools company) uses the same word. No ® or ™ anywhere. Treat "Kiln" as the working name in legal and marketing copy until clearance.
- **Work in your own repo.** Each agent owns one working copy (assumed: Codex works in `quanta-openai`, Claude Code in `quanta-anthropic`). The two codebases differ (§7), so follow the shared spec and adapt it to your own file layout.
- **Log the decision.** Add an entry to `DECISIONS.md` and a short "Kiln rebrand" section to your build report or implementation ledger. Don't rewrite historical reports.

## 3. Names

| Before | After | Notes |
|---|---|---|
| Quanta | **Kiln** | Company and platform |
| Quanta Studio | **Kiln Studio** | Desktop editor and the Windows launcher (`Kiln Studio.exe`, phase 2, §6.4) |
| Quanta Play | **Kiln Play** | Launcher and library |
| Game Director | **Kiln Director** | The AI helper that proposes scoped changes |
| Game Check | **Kiln Check** | Validation before release |
| Quanta Engine, Quanta Labs | Kiln Engine, Kiln Labs | Only where shown to users |
| Discover | Discover | Unchanged |
| Game / World / Gameplay / Asset / Character / Sound Studio | Unchanged | Shown as Game, World, Gameplay, Assets, Characters, Sound in the hotbar |

The wordmark is **KILN** in capitals. In running text write "Kiln" (never "KILN" or "kiln").

## 4. Voice and copy

Direct, warm, a maker's voice. The kiln vocabulary (fire, fired, shape) belongs to the **main creation moment only**. Use at most one fire word per screen, and **never** in errors, costs, permissions or destructive actions, which stay literal.

| Moment | Copy |
|---|---|
| Browser title | `Kiln`, template `%s · Kiln` |
| Meta description | Build the game you've always wanted to play. Local pre-alpha. |
| Primary tagline | Build the game you've always wanted to play. |
| Brand line (marketing, loading screens) | Fire up a world. |
| New project / prompt label | What should we fire up? |
| Prompt submit button | Fire it (keycap: Enter) |
| Empty state | Your first world is waiting for the fire. |
| Generating | Firing your world. + the **real** current stage, e.g. "Setting the harbour walls." |
| Success (only after real validation) | Fired and ready to play. |
| Unsupported request | That mechanic isn't ready for the kiln yet. |
| Error | No metaphor. What failed and how to fix it: "Couldn't place the well. Pick flatter ground." |
| Destructive | Name the target: "Remove bakery", "Delete Sunberry Bay and its 3 releases?" |
| Director panel title | Kiln Director |

Rules: sentence case everywhere (no all-caps labels; the wordmark is the only exception). An action keeps its name through the flow (Fire it → Firing → Fired; Play → Playing). Errors don't apologise and are never vague.

## 5. Visual system

### 5.1 Colour tokens (single dark theme, "Dusk")

| Token | Value | Use |
|---|---|---|
| `night-sky` | `#13203A` | Page ground everywhere: web, Studio chrome, player menus. The colour Quanta is known by. |
| `night-well` | `#0F1A30` | Recessed areas: nav rail behind the hotbar, prompt console, app background behind panels. |
| `panel` | `#18294A` | Default card and panel surface on night-sky. |
| `deepwater` | `#1E3157` | Raised panels, hero frames, chips. One step above panel. |
| `panel-raised` | `#22385F` | Secondary button face, active nav item, selected rows. |
| `line` | `#2B4170` | Decorative 2px card and slot borders, dividers. Not for control outlines (below 3:1). |
| `line-strong` | `#3A5283` | Dashed borders on locked or planned slots; heavier dividers. Decorative only. |
| `line-control` | `#6383B8` | Outlines of interactive controls: secondary buttons, inputs, unselected hotbar slots. 3:1 or better on every surface. |
| `snow` | `#EEF2F7` | Primary text and icons on any dusk surface. Also the keycap face. |
| `mist` | `#C3CDDD` | Body copy and secondary text on dusk surfaces (7:1 or better). |
| `haze` | `#A9B6CC` | Muted labels, captions, hints, keycap shade. Passes 4.5:1 on every surface. |
| `fire` | `#FF8A4C` | The one action colour: primary buttons, the active hotbar slot, active quest borders, the prompt label, progress fills. Text on fire is night-sky (6.9:1). The colour Kiln is known by. |
| `fire-hover` | `#FFA36E` | Hover state of fire surfaces. |
| `fire-shade` | `#C2582A` | The 4–5px press edge under fire buttons; firing-stage embers. |
| `lantern` | `#FFC940` | Glow, not action: focus rings, quest markers in scenes, the voxel inside the kiln mark, the Ready stage of the firing. Never a button colour. |
| `lantern-mid` | `#E39A1C` | Left face of the voxel inside the kiln mark. Logo only. |
| `lantern-shade` | `#B8720E` | Right face of the voxel inside the kiln mark. Logo only. |
| `meadow` | `#8CD47E` | Success: Ready to play, completed objectives, saved. Always paired with text or a check icon. |
| `rose` | `#FF5C7A` | Danger and errors: remove, failed checks, hostile markers. Rose, not orange, so it never reads as an action. Always with an icon or text. As text, use it on night-sky, night-well or panel only (4.86:1 or better). |
| `sea` | `#80A7FF` | Information and links inside long text. Use sparingly. |
| `key-shade` | `#A9B6CC` | The press edge under a snow keycap. |

**Key colour rules**

- `fire` is the **only** action colour: primary buttons, the active hotbar slot, the active quest, the prompt label and progress fills. Text on fire is always `night-sky` (6.9:1). Use one fire button per view.
- `lantern` is glow, not action: focus rings, quest markers in scenes, the voxel inside the logo and the "Ready" stage of the firing loader. It is never a button colour.
- `rose` is danger. It's deliberately pink-red so errors never read as actions. Always pair it with an icon or text. As text, use it only on `night-sky`, `night-well` or `panel`.
- Interactive outlines use `line-control` (3:1 or better). `line` and `line-strong` are decorative only.
- There is no gradient, glow, neon or purple anywhere.

**Mapping the current web variables** (`apps/platform-web/app/globals.css` in quanta-anthropic, and the equivalent in quanta-openai). The quickest safe migration is to repoint the existing variables first, then adopt the new names as you touch components:

| Existing variable | New value | New token |
|---|---|---|
| `--color-background` | `#13203A` | night-sky |
| `--color-background-deep` | `#0F1A30` | night-well |
| `--color-surface` | `#18294A` | panel |
| `--color-surface-elevated` | `#1E3157` | deepwater |
| `--color-border` | `#2B4170` (decorative) / `#6383B8` (controls) | line / line-control |
| `--color-text-muted` | `#A9B6CC` | haze |
| `--color-text-secondary` | `#C3CDDD` | mist |
| `--color-text-primary` | `#EEF2F7` | snow |
| `--color-accent` | `#FF8A4C` | fire |
| `--color-accent-hover` | `#FFA36E` | fire-hover |
| `--ink-on-accent` | `#13203A` | night-sky |
| `--color-success` | `#8CD47E` | meadow |
| `--color-warning` | `#FFC940` + warning icon | lantern |
| `--color-error` | `#FF5C7A` | rose |
| `--color-information` | `#80A7FF` | sea |
| focus outline | `2px solid #FFC940`, offset 3px | lantern |
| `::selection` | `rgba(255, 138, 76, 0.3)` | fire at 30% |
| `themeColor` (viewport) | `#13203A` | night-sky |

### 5.2 Type

- **Unbounded** (display), weights 700–800: titles, game names, quest titles, the Kiln Director name. Wide and rounded, like a logo on a game box.
- **Rubik** (interface), weights 400–700: everything else.
- Both are OFL Google Fonts. On the web, replace Space Grotesk and Geist with the self-hosted Fontsource variable packages (`@fontsource-variable/unbounded`, `@fontsource-variable/rubik`). Pin exact versions at least two weeks old, matching the repo's existing pinning style. Remove the `geist` and `@fontsource-variable/space-grotesk` dependencies once nothing uses them.
- For **technical values** (seeds, IDs, coordinates), keep a monospace font. Use `ui-monospace, "Cascadia Mono", Consolas, monospace` and drop Geist Mono.
- In **Godot**, bundle the Unbounded and Rubik font files under `assets/fonts/` with their OFL licence texts. Add them to `THIRD_PARTY_NOTICES.md`.

| Style | Family | Size / line height | Weight | Use |
|---|---|---|---|---|
| `display-xl` | display | 68px / 1.04 | 800 | Homepage hero only. Scale down with clamp() on small screens. |
| `display-l` | display | 46px / 1.08 | 800 | Loading screens, social posts, big moments. |
| `title` | display | 30px / 1.2 | 700 | Section headings on web. |
| `title-s` | display | 19px / 1.3 | 700 | Game names, card titles, panel headings. |
| `label-display` | display | 14px / 1.3 | 700 | Quest titles, the Kiln Director name, small headings in Studio. Sentence case, never all caps. |
| `body-l` | ui | 19px / 1.6 | 400 | Hero and section lead paragraphs. |
| `body` | ui | 16px / 1.55 | 400 | Default text on web and in dialogs. |
| `body-s` | ui | 14px / 1.5 | 400 | Studio panels, card descriptions, hints. |
| `button` | ui | 15px / 1.2 | 700 | Buttons. Primary 700, secondary 600. |
| `caption` | ui | 12px / 1.4 | 500 | Image labels, slot numbers. Never for critical copy. |
| `keycap` | ui | 12px / 1 | 700 | Text inside a Keycap. 14px in large keycaps. |

On the web, scale `display-xl` with `clamp(40px, 5vw, 68px)`.

### 5.3 Shape, depth and motion

- **Every border is 2px**, replacing today's 1px. The look is chunky, like game UI.
- Radii by role: keycaps 6px, controls 10px, cards 16px, hero frames 22px, pills (template chips only) 999px.
- Depth comes from a **press edge**, not drop shadows. Primary buttons get `box-shadow: inset 0 -4px 0 #C2582A`, secondary buttons `inset 0 -4px 0 #0F1A30`, keycaps `inset 0 -3px 0 #A9B6CC`. On `:active`, remove the edge and move the element down 2px over 100ms. Skip the movement with `prefers-reduced-motion`.
- Spacing stays on the 4px grid: 4, 8, 12, 16, 20, 24, 32, 48, 72.
- Motion timings stay as in the old spec: hover 150ms, press 100ms, panel 200ms, modal 220ms. Allow one orchestrated moment per page at most.

### 5.4 Signature elements (build these)

1. **Keycap** (`<kbd>`): any action with a **real** shortcut shows its key, such as the hotbar numbers, `P` to play, `Enter` to submit and `Esc` to go back. Never show a keycap for a shortcut that doesn't exist.
2. **Hotbar navigation**: the studios become a row of numbered inventory slots on a `night-well` strip, with number keys 1–6 switching between them. It replaces the 224px sidebar on the public site and in project workspaces. The order is Game, World, Gameplay, Assets, then Characters and Sound shown **locked** (dashed border, disabled, titled "planned") until they exist. Exactly one slot is active, with a fire border. On mobile the hotbar scrolls horizontally. Keep breadcrumbs and global search.
3. **The firing (loader)**: every long job shows the kiln mouth filling with light in three stages, mapped to the **real** job stages: *Describe* (empty mouth), *Firing* (embers in `fire-shade`) and *Ready* (lantern voxel). Use it in `JobProgress`, the launcher boot and native loading. Never drive it from a timer, and use an indeterminate style when the duration is unknown.
4. **Quest card**: goals, objectives and project setup steps become quests with checkboxes. Done steps get a meadow box and a screen-reader "(done)". The active quest gets a fire border.
5. **Voxel scenes**: illustrations are small isometric voxel dioramas in the palette (water `#3A64A8`, sand `#F2D58A`, grass `#8CD47E`, rock `#C3CDDD`, trees `#4E9A55`). Label them "Concept art".

### 5.5 Iconography

Use simple 2px stroke icons in `snow` or `currentColor`: about 18px in buttons and 26–28px in hotbar slots. No emoji and no filled glyph sets. The existing lucide icons are fine at stroke width 2.

## 6. Logo and app identity

### 6.1 The mark

An arched kiln mouth in `fire`, with a small lantern voxel (an isometric cube) glowing inside. The mouth takes the ground colour. In the single-colour versions the mouth is cut out and the cube faces are kept as opacity.

- Keep clear space of at least a quarter of the mark's height. The minimum size is 16px for the mark and 100px wide for the lockup.
- Never stretch, recolour, add glow, gradients or shadow, or add ®.
- The wordmark is set in Unbounded 800 with +0.04em tracking. The SVG lockups use live text with a font fallback, so outline the text before any production or print use.

### 6.2 Files (replace the contents of `assets/brand/`)

Keep the existing filenames so references don't break, and add the new ones:

| File | Content |
|---|---|
| `assets/brand/app-icon.svg` | `kiln-app-icon.svg` (below) |
| `assets/brand/logo-horizontal.svg` | `kiln-lockup-snow.svg` |
| `assets/brand/symbol-solar.svg` | `kiln-mark.svg` (also add it as `symbol-color.svg`; keep the old name as a copy until references move) |
| `assets/brand/symbol-white.svg` | `kiln-mark-snow.svg` |
| `assets/brand/symbol-black.svg` | `kiln-mark-night.svg` |
| `assets/brand/logo-horizontal-dark.svg` (new) | `kiln-lockup-night.svg` |

Also update the web favicon (`public/brand/app-icon.svg`, plus any copy in `public/`). Generate a multi-size Windows `.ico` (16, 24, 32, 48, 64, 128, 256) from `app-icon.svg` for the exported executables and the launcher, and set it in `export_presets.cfg` and the launcher build. Add a 512px PNG for the Godot `config/icon`.

The SVG sources are in Appendix C.

### 6.3 Godot project name and save data (important)

- **quanta-anthropic**: `project.godot` sets `config/custom_user_dir_name="QuantaPreAlpha"`. You can change `config/name` to `"Kiln"` and `config/description` to `"Kiln runtime – loads validated data-only game packages"`. **Keep** `custom_user_dir_name` as it is, so saves stay put.
- **quanta-openai**: `project.godot` has `config/name="Quanta"` and **no** custom user dir, so `user://` is `%APPDATA%\Godot\app_userdata\Quanta`. Changing `config/name` would move it to `...\app_userdata\Kiln`. Turning on a custom user dir would also move it, to `%APPDATA%\<name>`. Either way, existing data would be orphaned.
  - **Phase 1:** leave `config/name="Quanta"` untouched. Show "Kiln" to users by setting the window title at startup (`DisplayServer.window_set_title("Kiln")`, or "Kiln Studio" in the editor) and in all visible strings.
  - **Phase 2 (with §6.4):** pick the final data folder. Add a one-time migration on first launch that copies the old `user://` contents if the new folder is empty, never deleting the old one. Only then change `config/name`.
  - Add a test that loads a save created by the previous build. Note that the Studio's `Workspace/` beside the executable and `.local/` are separate from `user://` and must keep working too.
- In both repos, check every `user://`, `OS.get_user_data_dir()` and `%APPDATA%` usage, plus any Python or PowerShell code that builds those paths, before changing names.

### 6.4 Executable and package names (phase 2)

Renaming `Quanta.exe`, `Quanta.x86_64`, `Quanta Studio.exe`, `Quanta-Studio-Windows.zip` and the `artifacts/windows/...` paths touches scripts (`quick-play.ps1`, `export.ps1`, `portable.ps1`, `distribute.py`, `play_export.py`, `_common.ps1`, `common.ps1`), tests and docs. Do it as a **separate step** after phase 1 is green:

- Rename to `Kiln.exe`, `Kiln.x86_64`, `Kiln Studio.exe` and `Kiln-Studio-Windows.zip`.
- Update every script and test reference in the same commit.
- Keep the workspace and save folder names from §6.3.
- Keep the old portable-folder layout readable by the new launcher. Workspaces under `Workspace/` must keep working.
- Re-run the clean-folder distribution and extraction check.

## 7. Where to change things

### 7.1 quanta-anthropic (Next.js web + Godot runtime + Python services)

- `design/tokens/quanta.json` and `quanta.css`: add `design/tokens/kiln.json` and `kiln.css` with Appendix A. Mark the quanta files as superseded, or turn them into aliases that point at the new values.
- `apps/platform-web/app/globals.css`: repoint the variables (§5.1), switch borders to 2px, add the press edge, keycap, hotbar, quest and firing styles. Appendix B is a working reference implementation (class prefix `k-`).
- `apps/platform-web/app/layout.tsx`: change the metadata titles and description, swap the font imports (§5.2), and set `themeColor` to `#13203A`.
- `apps/platform-web/components/Shell.tsx`: replace the sidebar with hotbar navigation and put the Kiln lockup in the header. Keep search, settings and the "Local preview" label (no fake account menus).
- `apps/platform-web/components/DirectorDrawer.tsx`: rename to "Kiln Director" in the UI. The behaviour doesn't change.
- `apps/platform-web/components/JobProgress.tsx`: add the firing loader (§5.4.3), mapped to real stages.
- `apps/platform-web/components/GameCard.tsx`: add the "Concept art" tag when there's no real capture, and the fire Play button.
- `apps/platform-web/components/ui.tsx`: Button (primary, secondary, ghost, danger), Keycap, Toast (success, error, locked), inputs with 2px `line-control` borders.
- `apps/platform-web/app/page.tsx` and route pages: copy from §4. Hero headline "Build the game you've always wanted to play.", prompt label "What should we fire up?", button "Fire it".
- `apps/game-runtime/ui/quanta_theme.gd`: update the constants to the Dusk tokens, set border widths to 2, add a bottom border of 4px in a darker shade for the press edge (fire buttons `#C2582A`), set focus to lantern, and load Unbounded and Rubik. You can keep the filename for now.
- `apps/game-runtime/ui/hud.gd` and `studio/studio.gd`: visible strings, the Kiln Director name, keycap prompts and the firing loader on the loading screen.
- `apps/game-runtime/project.godot` and `export_presets.cfg`: §6.3 and §6.4.
- `services/platform-api/...`: user-facing strings only (API error messages, provider labels).
- Docs: `README.md`, `BRAND_GUIDELINES.md`, `DESIGN_SYSTEM.md`, `UX_SPECIFICATION.md`, `PRODUCT_SPECIFICATION.md` and `HANDOFF.md`. Update product names, tokens, fonts and the copy table, and add the signature elements. Replace or archive the `design/references/*.png` concept renders: they show the old brand. Keep them under `design/references/archive/` with a note.

### 7.2 quanta-openai (Godot desktop Studio + launcher + static Next site + Python services)

- `design/tokens/*` and `assets/brand/*`: as in §7.1.
- The web companion (`apps/platform-web`, built with `pnpm build`): the same changes as §7.1, applied to wherever its global CSS, layout and components live. Swap the `@fontsource-variable/geist`, `geist-mono` and `space-grotesk` dependencies in the root `package.json` for Unbounded and Rubik. Rebuild the static output.
- `apps/game-runtime/studio.gd`, `editor.gd`, `library.gd`, `main.gd`, `modal.gd`, `session.gd`, `loader.gd`: visible strings, theme colours, 2px borders, the press edge, keycap prompts, the hotbar for studio switching (if the Studio has tab or side navigation), quest cards in the mission editor, the firing loader in `loader.gd`, and the Kiln Director name.
- `services/platform-api/director.py`, `server.py`, `desktop.py`: user-facing strings and labels only.
- Launcher and distribution (`scripts/distribute.py`, `portable.ps1`, `desktop_notices.py`, `.tools/desktop-build.json`): product name, icon and notices in phase 1. File names follow phase 2 (§6.4).
- `project.godot` and `export_presets.cfg`: **§6.3 first.**
- Docs: `README.md`, `STUDIO_GUIDE.md` (product names, "Kiln Studio.exe" only after phase 2), `BRAND_GUIDELINES.md`, `DESIGN_SYSTEM.md`, `UX_SPECIFICATION.md`. Add the decision to `DECISIONS.md`.

## 8. Suggested order

1. **Tokens and fonts**: add the `kiln` token files, repoint the web variables, update the Godot theme constants, swap the fonts. Run the tests.
2. **Logo and names**: replace the brand assets, the favicon and the Godot icon, and update all user-facing text (§3, §4), including test assertions on visible strings. Apply the save-safety step for the Godot name (§6.3) here.
3. **Components**: buttons with the press edge, keycaps, toasts, 2px inputs, game cards with the concept-art tag.
4. **Signature UI**: hotbar navigation, quest cards, the firing loader, keycap prompts on real shortcuts.
5. **Docs**: rewrite the brand and design docs, archive the old reference renders, add the decision log entry.
6. **Phase 2**: executable and package renames (§6.4), only after 1–5 pass.

Commit each step separately with a clear message, so any step can be reverted on its own.

## 9. Acceptance checklist

- [ ] No user-visible "Quanta", "Game Director" or "Game Check" remains in the web UI, native UI, launcher, notices or docs. Search case-insensitively, excluding internal identifiers listed in §2 and historical reports.
- [ ] Browser titles read "Kiln" / "<page> · Kiln", and the favicon and app icons show the kiln mark.
- [ ] All colours come from the Dusk tokens. There are no leftover `#10121A`, `#F4D451`, `#FFE477`, `#EF626B` or `#57C78B` values, and no gradients or glows.
- [ ] Fire is used only for actions; there is one primary button per view; lantern is used only for focus, markers and the Ready stage.
- [ ] Text contrast is 4.5:1 or better (3:1 for 24px+ text, control borders and focus rings) everywhere, checked with an automated contrast test on key screens.
- [ ] The Unbounded and Rubik fonts load on the web and in Godot, the licence files are bundled, and `THIRD_PARTY_NOTICES.md` is updated.
- [ ] Borders are 2px, buttons have the press edge, and the press motion is disabled under reduced motion.
- [ ] Keycaps appear only for shortcuts that actually work, and the number keys 1–6 switch hotbar slots. Text inputs don't trigger shortcuts while focused.
- [ ] The firing loader reflects real job stages, and failure and cancel states still work.
- [ ] Existing saves, workspaces, releases and the local database load after the update in both repos. There's a test for a save from the previous build.
- [ ] The full test suites, e2e runs and Windows export checks pass, and the build report is updated with the evidence.
- [ ] Screenshots at 1920×1080, 1280×720 and mobile web are captured and checked: homepage, create, project workspace, Discover, native Studio, player loading and HUD.
- [ ] No ® or ™ appears, and "Kiln" is described as a working name wherever legal or marketing copy needs it.

---

## Appendix A: tokens as CSS custom properties

```css
:root {
  --night-sky: #13203A;
  --night-well: #0F1A30;
  --panel: #18294A;
  --deepwater: #1E3157;
  --panel-raised: #22385F;
  --line: #2B4170;
  --line-strong: #3A5283;
  --line-control: #6383B8;
  --snow: #EEF2F7;
  --mist: #C3CDDD;
  --haze: #A9B6CC;
  --fire: #FF8A4C;
  --fire-hover: #FFA36E;
  --fire-shade: #C2582A;
  --lantern: #FFC940;
  --lantern-mid: #E39A1C;
  --lantern-shade: #B8720E;
  --meadow: #8CD47E;
  --rose: #FF5C7A;
  --sea: #80A7FF;
  --key-shade: #A9B6CC;
  --space-1: 4px;
  --space-2: 8px;
  --space-3: 12px;
  --space-4: 16px;
  --space-5: 20px;
  --space-6: 24px;
  --space-8: 32px;
  --space-12: 48px;
  --space-18: 72px;
  --radius-key: 6px;
  --radius-control: 10px;
  --radius-card: 16px;
  --radius-frame: 22px;
  --radius-pill: 999px;
  --press-fire: inset 0 -4px 0 #C2582A;
  --press-panel: inset 0 -4px 0 #0F1A30;
  --press-key: inset 0 -3px 0 #A9B6CC;
  --border-width: 2px;
  --font-display: Unbounded, "Arial Black", system-ui, sans-serif;
  --font-ui: Rubik, system-ui, -apple-system, "Segoe UI", sans-serif;
}
```

## Appendix B: reference component styles

A working implementation of the button, keycap, hotbar slot, quest card, toast, prompt console and game card, written against the Appendix A variables. Port it into the existing component structure; the class names (`k-` prefix) are only a suggestion.

```css
@import url("https://fonts.googleapis.com/css2?family=Unbounded:wght@500;700;800&family=Rubik:wght@400;500;600;700&display=swap");

body { background: var(--night-sky); color: var(--snow); font-family: var(--font-ui); margin: 0; }
.k-sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
:where(.k-btn, .k-slot, .k-console__input):focus-visible { outline: 2px solid var(--lantern); outline-offset: 3px; }

/* Keycap */
.k-key { display: inline-flex; align-items: center; justify-content: center; min-width: 26px; height: 26px; padding: 0 7px; box-sizing: border-box; border-radius: var(--radius-key); background: var(--snow); color: var(--night-sky); box-shadow: var(--press-key); font: 700 12px/1 var(--font-ui); }
.k-key--l { min-width: 34px; height: 34px; font-size: 14px; border-radius: 8px; box-shadow: inset 0 -4px 0 var(--key-shade); }
.k-key--fire { background: var(--fire); box-shadow: var(--press-fire); }
.k-key--night { background: var(--night-sky); color: var(--fire); box-shadow: none; }
.k-key--locked { background: var(--line); color: var(--haze); box-shadow: none; }

/* Button */
.k-btn { display: inline-flex; align-items: center; justify-content: center; gap: var(--space-2); height: 48px; padding: 0 18px; border-radius: var(--radius-control); font: 700 15px/1.2 var(--font-ui); text-decoration: none; cursor: pointer; border: 0; transition: transform 100ms, box-shadow 100ms, background 150ms; }
.k-btn--s { height: 40px; padding: 0 14px; font-size: 14px; }
.k-btn--primary { background: var(--fire); color: var(--night-sky); box-shadow: var(--press-fire); }
.k-btn--primary:hover { background: var(--fire-hover); }
.k-btn--secondary { background: var(--panel-raised); color: var(--snow); border: 2px solid var(--line-control); box-shadow: var(--press-panel); font-weight: 600; }
.k-btn--ghost { background: transparent; color: var(--snow); font-weight: 600; }
.k-btn--ghost:hover { background: var(--panel-raised); }
.k-btn--danger { background: transparent; color: var(--rose); border: 2px solid var(--rose); font-weight: 600; }
.k-btn:active:not(:disabled) { transform: translateY(2px); box-shadow: none; }
.k-btn:disabled { opacity: .5; cursor: not-allowed; }
.k-btn.is-loading { cursor: progress; opacity: 1; }
.k-btn__icon { display: inline-flex; }

/* Hotbar slot */
.k-slot { position: relative; width: 72px; height: 72px; box-sizing: border-box; display: flex; flex-direction: column; align-items: center; justify-content: flex-end; gap: 4px; padding: 0 4px 7px; border-radius: var(--radius-control); background: var(--panel); border: 2px solid var(--line-control); color: var(--snow); font: 500 11px/1.2 var(--font-ui); cursor: pointer; }
.k-slot:hover:not(:disabled) { border-color: var(--fire-hover); }
.k-slot.is-active { border-color: var(--fire); box-shadow: inset 0 0 0 2px var(--fire); }
.k-slot.is-active .k-slot__num { color: var(--fire); }
.k-slot.is-locked { border-style: dashed; border-color: var(--line-strong); color: var(--haze); cursor: not-allowed; }
.k-slot__num { position: absolute; top: 4px; left: 7px; font-weight: 700; color: var(--haze); }
.k-slot__icon { display: inline-flex; margin-bottom: 2px; }

/* Quest card */
.k-quest { background: var(--panel); border: 2px solid var(--line); border-radius: var(--radius-card); padding: var(--space-4); display: flex; flex-direction: column; gap: 10px; }
.k-quest.is-active { border-color: var(--fire); }
.k-quest__title { margin: 0; font: 700 14px/1.3 var(--font-display); color: var(--snow); }
.k-quest__desc { margin: 0; font-size: 14px; line-height: 1.5; color: var(--mist); }
.k-quest__steps { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
.k-quest__step { display: flex; gap: 10px; align-items: center; font-size: 14px; color: var(--snow); }
.k-quest__box { width: 16px; height: 16px; box-sizing: border-box; border-radius: 4px; border: 2px solid var(--haze); flex: none; }
.k-quest__step.is-done .k-quest__box { background: var(--meadow); border-color: var(--meadow); }

/* Toast */
.k-toast { display: flex; align-items: center; gap: 10px; padding: 12px 14px; border-radius: var(--radius-control); font: 600 15px/1.4 var(--font-ui); }
.k-toast--success { background: var(--meadow); color: var(--night-sky); }
.k-toast--error { background: var(--rose); color: var(--night-sky); }
.k-toast--locked { background: var(--panel-raised); color: var(--mist); border: 2px dashed var(--line-strong); font-weight: 500; }
.k-toast__icon { display: inline-flex; flex: none; }
.k-toast__action { margin-left: auto; }

/* Prompt console */
.k-console { background: var(--night-well); border: 2px solid var(--line); border-radius: 18px; padding: 10px; display: flex; flex-direction: column; gap: 8px; }
.k-console__label { padding: 8px 10px 0; font: 700 15px/1.3 var(--font-display); color: var(--fire); }
.k-console__row { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
.k-console__input { flex: 1 1 240px; min-width: 0; background: transparent; border: 0; color: var(--snow); font: 400 17px/1.4 var(--font-ui); padding: 12px 10px; border-radius: 8px; }
.k-console__input::placeholder { color: var(--haze); }
.k-console__note { margin: 0; padding: 0 10px 6px; font-size: 13px; color: var(--haze); }

/* Game card */
.k-game { background: var(--panel); border-radius: 18px; overflow: hidden; display: flex; flex-direction: column; }
.k-game__media { position: relative; aspect-ratio: 16 / 9; background: var(--deepwater); }
.k-game__media img { width: 100%; height: 100%; object-fit: cover; display: block; }
.k-game__placeholder { position: absolute; inset: 0; background: var(--deepwater); }
.k-game__tag { position: absolute; top: 10px; right: 12px; font: 500 11px/1.3 var(--font-ui); color: var(--snow); background: var(--night-sky); padding: 3px 8px; border-radius: var(--radius-key); }
.k-game__body { padding: 18px 20px 20px; display: flex; flex-direction: column; gap: 8px; }
.k-game__title { margin: 0; font: 700 19px/1.3 var(--font-display); color: var(--snow); }
.k-game__desc { margin: 0; font-size: 15px; line-height: 1.5; color: var(--mist); }
.k-game__actions { display: flex; gap: 10px; margin-top: 8px; }

@media (prefers-reduced-motion: reduce) { .k-btn { transition: none; } .k-btn:active:not(:disabled) { transform: none; } }
```

Markup notes: render keycaps as `<kbd>`, hotbar slots as `<button aria-pressed aria-keyshortcuts="1">`, locked slots as `disabled` with a title explaining they're planned, error toasts with `role="alert"` and other toasts with `role="status"`. The prompt console uses a visible `<label>` holding the question itself.

## Appendix C: logo SVG sources

**kiln-mark.svg**

```svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path d="M16 90 V50 A34 34 0 0 1 84 50 V90 Z" fill="#FF8A4C"/><path d="M34 90 V64 A16 16 0 0 1 66 64 V90 Z" fill="#13203A"/><polygon points="50,65 57.79,69.5 50,74 42.21,69.5" fill="#FFC940"/><polygon points="42.21,69.5 50,74 50,83 42.21,78.5" fill="#E39A1C"/><polygon points="50,74 57.79,69.5 57.79,78.5 50,83" fill="#B8720E"/></svg>
```

**kiln-mark-snow.svg**

```svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path fill-rule="evenodd" d="M16 90 V50 A34 34 0 0 1 84 50 V90 Z M34 90 V64 A16 16 0 0 1 66 64 V90 Z" fill="#EEF2F7"/><g fill="#EEF2F7"><polygon points="50,65 57.79,69.5 50,74 42.21,69.5"/><polygon points="42.21,69.5 50,74 50,83 42.21,78.5" opacity=".72"/><polygon points="50,74 57.79,69.5 57.79,78.5 50,83" opacity=".5"/></g></svg>
```

**kiln-mark-night.svg**

```svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path fill-rule="evenodd" d="M16 90 V50 A34 34 0 0 1 84 50 V90 Z M34 90 V64 A16 16 0 0 1 66 64 V90 Z" fill="#13203A"/><g fill="#13203A"><polygon points="50,65 57.79,69.5 50,74 42.21,69.5"/><polygon points="42.21,69.5 50,74 50,83 42.21,78.5" opacity=".72"/><polygon points="50,74 57.79,69.5 57.79,78.5 50,83" opacity=".5"/></g></svg>
```

**kiln-lockup-snow.svg**

```svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 330 100"><path d="M16 90 V50 A34 34 0 0 1 84 50 V90 Z" fill="#FF8A4C"/><path d="M34 90 V64 A16 16 0 0 1 66 64 V90 Z" fill="#13203A"/><polygon points="50,65 57.79,69.5 50,74 42.21,69.5" fill="#FFC940"/><polygon points="42.21,69.5 50,74 50,83 42.21,78.5" fill="#E39A1C"/><polygon points="50,74 57.79,69.5 57.79,78.5 50,83" fill="#B8720E"/><text x="112" y="70" font-family="Unbounded, 'Arial Black', sans-serif" font-weight="800" font-size="56" letter-spacing="2.2" fill="#EEF2F7">KILN</text></svg>
```

**kiln-lockup-night.svg**

```svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 330 100"><path fill-rule="evenodd" d="M16 90 V50 A34 34 0 0 1 84 50 V90 Z M34 90 V64 A16 16 0 0 1 66 64 V90 Z" fill="#13203A"/><g fill="#13203A"><polygon points="50,65 57.79,69.5 50,74 42.21,69.5"/><polygon points="42.21,69.5 50,74 50,83 42.21,78.5" opacity=".72"/><polygon points="50,74 57.79,69.5 57.79,78.5 50,83" opacity=".5"/></g><text x="112" y="70" font-family="Unbounded, 'Arial Black', sans-serif" font-weight="800" font-size="56" letter-spacing="2.2" fill="#13203A">KILN</text></svg>
```

**kiln-app-icon.svg**

```svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024"><rect width="1024" height="1024" rx="232" fill="#1E3157"/><g transform="translate(192 176) scale(6.4)"><path d="M16 90 V50 A34 34 0 0 1 84 50 V90 Z" fill="#FF8A4C"/><path d="M34 90 V64 A16 16 0 0 1 66 64 V90 Z" fill="#1E3157"/><polygon points="50,65 57.79,69.5 50,74 42.21,69.5" fill="#FFC940"/><polygon points="42.21,69.5 50,74 50,83 42.21,78.5" fill="#E39A1C"/><polygon points="50,74 57.79,69.5 57.79,78.5 50,83" fill="#B8720E"/></g></svg>
```
