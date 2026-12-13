# Kiln design system: Dusk

Authoritative tokens: `design/tokens/kiln.json` and `kiln.css` (the web uses `apps/platform-web/app/globals.css`, the
native runtime mirrors them in `apps/game-runtime/ui/quanta_theme.gd`; `tests/test_brand.py` checks they agree). The
Quanta tokens (`quanta.json`) are superseded and kept for history.

## Colour

| Token | Hex | Role |
|---|---|---|
| night-sky | #13203A | Page background; text on fire, meadow, rose, lantern and snow |
| night-well | #0F1A30 | Inputs, wells, secondary press edge |
| panel / deepwater / panel-raised | #18294A / #1E3157 / #22385F | Surfaces, cards, secondary buttons |
| line / line-strong / line-control | #2B4170 / #3A5283 / #6383B8 | Dividers, card borders, control borders (3:1) |
| snow / mist / haze | #EEF2F7 / #C3CDDD / #A9B6CC | Text: primary, secondary, muted (all 4.5:1 on night-sky and panel) |
| fire / fire-hover / fire-shade | #FF8A4C / #FFA36E / #C2582A | The only action colour: one fire button per view, press edge |
| lantern / lantern-mid / lantern-shade | #FFC940 / #E39A1C / #B8720E | Focus rings, markers, the Ready stage of the firing loader |
| meadow | #8CD47E | Success, with text or icon |
| rose | #FF5C7A | Danger, always with text or icon |
| sea | #80A7FF | Information, links in long text |

No gradients, no glow, no purple. Colour is never the only signal.

## Type

Unbounded 700 to 800 for display (`display-xl` 68; the web title screen caps it at 60 so the headline fits its column in four lines, `display-l` 46, `title` 30, `title-s` 19, `label-display` 14).
Rubik 400 to 700 for the interface (`body-l` 19, `body` 16, `body-s` 14, `button` 15, `caption` 12, `keycap` 12).
Monospace: `ui-monospace, "Cascadia Mono", Consolas`. Fonts are self-hosted from `assets/fonts/` (web: `.woff2` subsets in `public/fonts/`; native: variable TTFs in
`apps/game-runtime/assets/fonts/`), both under the SIL Open Font License.

## Shape and motion

2px borders everywhere. Radii: key 6, control 10, card 16, frame 22, pill 999 (template chips only). Press edges:
fire `inset 0 -4px 0 #C2582A`, secondary `inset 0 -4px 0 #0F1A30`, keycap `inset 0 -3px 0 #A9B6CC`. Pressed buttons
move down 2px; nothing moves under reduced motion. Icons use a 2px stroke.

## Signature components

| Component | Rules |
|---|---|
| Keycap (`Key`, `kbd`) | Only for shortcuts that work. Snow face, night-sky text, key-shade edge. |
| Hotbar | Studios on keys 1 to 6; locked slots are dashed with a lock and say why when chosen. |
| Firing loader | Describe, firing (embers), ready (lantern voxel). Driven by real job or start-up stages, never a timer. |
| Quest card | Checklist of real steps (objectives in game, first-run steps on the home page). |
| Prompt console | The question is the label; Enter fires, Shift+Enter adds a line; names the interpreter used. |
| Cards | Real capture or a "Concept art" voxel scene; one explicit action. |
| QuestToast | Optional title (Unbounded 14 px), body, icon and one action. Success meadow and danger rose are solid with night-sky text; info is deepwater with a sea icon; locked is dashed. Three on screen at most; older ones are under the bell. |
| SaveSlotCard | A project as a save slot: thumbnail, chips, last played, setup quests, Continue (primary), Play when a build exists, and a more menu. The empty slot is dashed with the New game keycap. |
| InventoryGrid | 72 px slots (64 on touch), type tabs, search, grid or list. The frame colour marks the type and the type is always written too. Select, then E places. Locked slots are dashed and say why. |
| QuestLog | Active, Next and Done (collapsed). Kiln Check results appear as objectives with Fix. Never blocks; setup quests can be put away for good. |
| EditionCard | A release as a boxed edition: Draft, Checking (small firing loader), Ready to play (meadow), Built, not checked, Failed check (rose, with the reason). |
| PlayerCard | Level, title, experience bar, counted totals and badges. A figure that is not tracked is left out, not shown as zero. |
| CompanionPanel | Kiln Director docked on the right (bottom sheet under 900 px). Four avatar states, each with words. Proposals are quest offers with Apply and Decline. |
| OptionsMenu | Full page with tabs. Each control saves on change and shows "Saved" beside itself. |
| GameOverScreen | For a page that cannot load: a scene picture, a plain title, one sentence, one action. No jokes, no apologies. |

Every component above is shown in each state, on sample data, at `/docs/components` in the web app; `tests/e2e/gameui.spec.ts`
drives that page by keyboard and under reduced motion. Interface sound hooks (`lib/sound.ts`) fire for hover, press,
confirm, error, level up and the start and end of a build; they are silent until a sound set exists, and off under reduced
motion.

Native equivalents: `ui/quanta_theme.gd` (`pressable`, `keycap`, `key_hint`, `heading`, `make_primary`,
`make_danger`) and `ui/firing.gd`. Kiln Studio's move handles use fire for X and sea for Z.

## Platform art

Covers, option illustrations, scenes, firing frames, badges and the Director avatar live in `assets/art/` and are listed
in `assets/art/manifest.json`. Code names a picture by its id and never by a file path:

- Web: `art("cover.forest-camp-survival")` from `lib/art.ts`, or `<Art id="scene.empty-projects" />`.
- Kiln Studio: `Art.view("cover.forest-camp-survival", Vector2(320, 180))` from `ui/art.gd`.

Every item is a placeholder today, so every picture carries a "Concept art" tag. To replace one, put the final file under
`assets/art/final/`, change the item's `file`, set `status` to `final`, fill in `source`, and run
`python scripts/sync_assets.py`. `tests/test_assets.py` refuses a final item without a complete source, a file whose size
does not match, and any art file the manifest does not list.

## Accessibility and states

WCAG 2.2 AA: text contrast checked by `tests/test_brand.py`, axe scans in the browser tests, keyboard-only flows,
visible lantern focus rings, reduced motion, 200% zoom. Every async surface has loading, empty, error, offline and
unsupported states, and input survives errors. Desktop 1920 and 1280 wide, web down to 375 wide; the native editor is
desktop only.
