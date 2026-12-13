# Spec 03: Game-style components

**Goal:** every section of Kiln feels like a game's menus while staying fast and plain to use. These components build on the Kiln design system already in the codebase (tokens, `k-` classes, Button, Keycap, HotbarSlot, QuestCard, Toast, PromptConsole, GameCard). This spec adds the rest.

**Shared rules for every component**

- Colours, type, spacing, radii and press edges come from the tokens only. Every border is 2px.
- Every animation is skippable, never blocks input, and is removed under `prefers-reduced-motion`.
- Game wording sits on top of a plain label, never replaces it ("Inventory" is fine; "Loot vault" is not).
- Never show invented numbers. Every figure (XP, plays, levels) comes from recorded events.
- Keyboard first: visible focus ring (lantern), logical tab order, shortcuts shown as keycaps only when they work.
- Icons come from `icons/` in this pack.

---

## 1. New Game components

### OptionCard
A selectable card for one registry option.

| Prop | Type | Notes |
|---|---|---|
| `label` | string | From the registry |
| `description` | string? | From the registry |
| `image` | url? | Illustration or sample (placeholder art in `art/placeholder/options/`) |
| `status` | `ready` \| `preview` \| `coming` \| `unavailable` | Drives the badge and behaviour |
| `note` | string? | Registry note, shown in a tooltip for preview, coming and unavailable |
| `selected` | boolean | Fire border plus inset fire ring |
| `multi` | boolean | Renders as a checkbox instead of a radio |
| `index` | number? | Shows a small number for the 1–9 shortcut |

States: default, hover (border `fire-hover`), focus (lantern ring), selected, wish (selected while `coming`: dashed fire border), disabled (`unavailable`: 50% opacity, `aria-disabled`, still focusable so the tooltip can be read).
Accessibility: render inside a `role="radiogroup"` or a group of checkboxes; the badge text is part of the accessible name ("Third person, coming").

### StatusBadge
A small pill: **Preview** (lantern text on panel-raised), **Coming** (haze text, dashed line-strong border), **Not in this engine** (rose text on panel). No badge for Ready.

### PresetCard
Gallery card: cover (16:9), title (Unbounded 700), pitch (one line), chips for camera, genre and art style, a status badge (the preset's overall check), a "Has a playable showcase" marker with a **Play** button when `showcase_id` is set. Clicking the card selects the preset; **Play** opens the showcase.

### StepStrip
The step progress bar on New Game: step names as tabs; the current step in fire; completed steps with a small check icon; every step clickable. Uses `role="tablist"` semantics only if the steps behave as tabs; otherwise a `nav` with `aria-current="step"`.

### PickedSettingsBar
A horizontal, scrollable row of chips showing every current choice, as in a game character creator. Each chip opens its step. Coming choices show the dashed style. On narrow screens it collapses to "12 choices · Edit".

## 2. Projects: SaveSlotCard
Projects are save slots.

- Thumbnail (latest world capture; placeholder art if none), title, genre and biome chips, "Last played 2 days ago", and the project's setup quest progress ("3 of 5 setup quests").
- Actions: **Continue** (primary), **Play**, and a `more` menu (Rename, Duplicate, Delete).
- Empty slot: a dashed card with the kiln icon and "New game" (keycap `N`).
- Delete uses the destructive confirm pattern ("Delete Sunberry Bay and its 3 releases?").

## 3. Assets: InventoryGrid and InventorySlot
The asset library is an inventory.

- **InventoryGrid:** responsive grid of square slots (72 px on desktop, 64 px on touch), tabs along the top as inventory tabs (All, Props, Buildings, Nature, Characters, Audio), a search field and the `view-grid` / `view-list` toggle.
- **InventorySlot:** thumbnail, name below on hover or focus, a 2px frame coloured by asset type (props snow, buildings lantern, nature meadow, characters sea, audio haze). The type colour is never the only signal: the tab and the tooltip also say the type. Drag a slot onto the 3D view to place it; keyboard alternative: select, then press `E` to place at the cursor.
- **Quantity badge** only for stackable gameplay items in a game's own inventory editor, never for library assets.
- Locked slots (asset packs that aren't available) use the dashed locked style and say why.

## 4. Quests: QuestLog
Extends the existing QuestCard.

- **QuestLog:** a vertical list of QuestCards with sections Active, Next and Done (collapsed).
- Used for two things: a game's objectives in the Studio, and **setup quests** for a new builder or project ("Fire your first world", "Walk into it", "Change one thing", "Play it", "Ship a release").
- Kiln Check results appear as quest objectives: a failed check is an open objective with the error and a **Fix** action; a passed check ticks it.
- Setup quests never block anything and can be dismissed for good.

## 5. Releases: EditionCard
Each release is a boxed edition.

- Cover art in a "box" frame (radius-card, 2px line, press-panel edge), edition name ("Sunberry Bay, revision 4"), date, size, and a short changelog.
- Status: Draft, Checking (firing loader small), Ready to play (meadow), Failed check (rose, with the reason).
- Actions: **Play**, **Download**, **Share** (when publishing exists), `more` (Rename, Delete).

## 6. Profile: PlayerCard and builder levels

### PlayerCard
Avatar (image or initials on deepwater), builder name, level and a progress bar to the next level, badges row (up to 6, then "+3"), and real counts: worlds fired, releases shipped, plays received (only once play tracking exists; hide the count until then).

### Builder levels (honest progression)
XP comes only from these recorded events. Nothing can be bought, and there are no streaks or timers.

| Event | XP | Limit |
|---|---|---|
| First world fired | 100 | Once |
| World fired | 20 | Max 5 a day count |
| Kiln Check passed on a project for the first time | 50 | Once per project |
| Release created | 80 | Once per project revision |
| Game played by someone else (when tracking exists) | 5 | Max 100 a day count |
| Setup quest completed | 25 | Once each |

Level thresholds: level n needs `100 × n × (n + 1) / 2` total XP (100, 300, 600, 1000 …). Titles every 5 levels: Apprentice, Potter, Kiln keeper, Master builder, Legend.

Badges (examples): First fire, First release, Five worlds, Every biome, Check perfect (10 releases with no failed check). Badge art: see `art/` (placeholders) and the art bible.

## 7. Generating: FiringLoader
The kiln mouth fills with light in three stages that match the real job stages. Placeholder frames are in `art/placeholder/firing/`.

| Stage | Visual | When |
|---|---|---|
| Describe | Empty mouth (night-sky) | Job accepted, prompt being read |
| Firing | Embers in the mouth (fire-shade glow) | World, rules and assets generating |
| Ready | Lantern voxel in the mouth | Kiln Check passed |
| Failed | Mouth outlined in rose, no voxel | Any stage failed: show the error and **Try again** |
| Cancelled | Empty mouth, haze outline | The builder cancelled |

- Text under the art: the real current stage from the job ("Setting the harbour walls"), never an invented percentage. If the job reports progress, show a bar; otherwise an indeterminate shimmer.
- Sizes: large (loading screen, 160 px art), medium (panels, 64 px), small (inline, 20 px, uses the `kiln` icon).
- A gameplay tip line about the builder's own game can sit under the stage text.

## 8. Kiln Director: CompanionPanel
- A docked panel (right on desktop, bottom sheet on narrow screens) with the Director avatar (placeholder now), the name "Kiln Director", and the conversation.
- Proposed changes appear as **quest offers**: a card with what will change (a short list of added and changed items), **Apply** (primary) and **Decline**. After Apply, a toast: "Applied: berry bush added, quest 1 updated."
- Unsupported requests get the registry note and a suggestion of what is supported.
- The avatar shows one of four states: idle, thinking, building (during a job) and can't-yet (unsupported). Each state also has text, so the avatar is never the only signal.

## 9. Notifications: QuestToast
Extends Toast. Title line in Unbounded 14 px ("Release ready"), body in Rubik, an icon from the set, and an optional action ("Play"). Success meadow, error rose, info deepwater with a sea icon. Stack at most 3; older ones go to the notifications list (bell icon).

## 10. Settings: OptionsMenu
A full-page options menu like a game's: tabs **Video** (theme density, reduced motion), **Audio** (UI sounds on or off, volume), **Controls** (Kiln shortcuts with rebinding and a "Reset to default"), **Account**, **Storage and data**. Each change applies immediately and says "Saved".

## 11. Errors and offline: GameOverScreen
A full-panel state for page-level failures (offline, service down, project failed to load): a placeholder illustration (`art/placeholder/scenes/`), a plain title ("Can't reach the Kiln service"), one sentence on what happened, and one primary action that fixes it (**Try again**, **Start the service**, **Open another project**). No jokes, no apologies.

## 12. UI sounds (hooks now, sounds later)
Wire the hooks now and ship silent until the sound set exists. Events: `hover`, `press`, `confirm`, `error`, `level_up`, `fire_start`, `fire_ready`. Sounds are off when the OS asks for reduced motion and can be muted in Options → Audio. Volume defaults to 40%.

## 13. Build order
1. OptionCard, StatusBadge, PresetCard, StepStrip, PickedSettingsBar (needed by New Game).
2. FiringLoader (needed the moment Fire it works).
3. SaveSlotCard, CompanionPanel, QuestToast.
4. InventoryGrid and InventorySlot, QuestLog with setup quests, EditionCard.
5. PlayerCard and builder levels, OptionsMenu, GameOverScreen, sound hooks.

Each component gets a story or preview page and keyboard and reduced-motion tests.
