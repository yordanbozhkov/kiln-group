# Spec 02: The New Game screen

**Goal:** starting a project feels like starting a new game. The builder picks a preset or builds one from menus, sees honestly what Kiln can make, then writes the first prompt with those choices already fixed.

**Depends on:** Spec 01 (presets and capability registry), Spec 03 (components), the Kiln design system tokens.

---

## 1. Entry points

| Where | Control | Result |
|---|---|---|
| Homepage prompt console | "Fire it" with text typed | Opens New Game at the Review step with the gallery preset that best matches the text pre-selected (or blank), and the text kept as the first prompt |
| Homepage, Projects, empty states | "New game" button (keycap `N`) | Opens New Game at the Start step |
| Discover game card | "Remix" | Opens New Game at Review with that game's preset |
| Projects list | Empty save slot | Same as "New game" |

Route: `/new` (web) and a full-screen view in the native Studio. Steps are addressable (`/new/camera`, `/new/review`), so Back and Forward in the browser work.

## 2. The steps

Each step is a full screen with the same frame: a top bar with step names as a progress strip ("Start · Camera · Genre · Look · World · Players · Platform · Review"), the step's choices in the middle, the **Picked settings** chips along the bottom, and **Back** / **Next** buttons (keycaps `Esc` / `Enter`).

| # | Step | Choices (registry dimension) | Layout | Default when skipped |
|---|---|---|---|---|
| 1 | Start | Gallery preset, saved preset, or "Blank game" | Card grid: "Yours" first, then the gallery; Ready presets before Preview, Coming presets last | Blank |
| 2 | Camera | `camera` | 5 large cards, each with a small illustration | First person |
| 3 | Genre and loops | `genre` (one), `loop` (up to 6) | Genre cards on top, loop toggles as hotbar-style slots below | Survival; gathering, crafting, quests |
| 4 | Look | `art_style`, `time_of_day`, `weather` | Art style cards with sample images; mood as segmented controls | Low-poly, dusk, clear |
| 5 | World | `biome`, `world_size`, `structure` | Biome cards; size and structure as segmented controls | Forest, small, open world |
| 6 | Players | `player_mode`, `max_players` | Cards; `max_players` stepper only for co-op | Single player |
| 7 | Platform | `platform` (many) | Toggle chips | Windows |
| 8 | Review | Summary and capability check, first prompt, Fire it | See §4 | |

Choosing a gallery preset on Start jumps to Review, with every choice filled in. Any step can be reopened from the progress strip or by clicking a Picked settings chip.

## 3. Option cards

Every option is a card (Spec 03, `OptionCard`):

- Label from the registry (`label`), an illustration, and a one-line description where the registry has one.
- A status badge for anything that isn't Ready: **Preview**, **Coming** or **Not in this engine**. Ready options have no badge, so the badges stand out.
- **Coming** cards can be selected as a wish: the card shows a dashed border and "Not built yet. We'll note you want it."
- **Not in this engine** cards are disabled. Hovering or focusing shows the registry note.
- Selection uses the fire border (`--fire`) and the press-edge motion. Multi-select steps show a count ("3 of 6 loops").
- Keyboard: arrow keys move between cards, `Space` toggles, `Enter` goes to the next step, number keys `1`–`9` pick the n-th card.

## 4. The Review step

Two columns (stacked on narrow screens):

**Left: the game card.** Cover art (the preset cover or a generated placeholder), title (editable, defaults to the preset title or "Untitled world"), and every choice as a chip grouped by step. Each chip opens its step.

**Right: the capability check and the first prompt.**

- **Status line:** "Everything here is ready to build." / "Ready, with 1 preview feature." / "2 choices aren't built yet." The wording comes from the check result in Spec 01.
- **Limits list:** one line per Preview, Coming or unavailable choice, with the registry note.
- **First prompt:** a `PromptConsole` labelled "What should we fire up?", with a placeholder built from the choices ("A dusk forest where you craft a camp kit before night"). Optional: the builder can fire the preset with no prompt.
- **Primary button:** "Fire it" (keycap `Enter`). Disabled with a reason when `can_generate` is false: "Remove or change the choices marked Coming to build this game."
- **Secondary:** "Save these choices as a preset", "Randomise" (picks only Ready options) and "Start over".

Pressing **Fire it** calls `POST /api/projects` and moves straight to the project workspace, showing the firing loader with real job stages (Spec 03, `FiringLoader`).

## 5. States

| State | What the builder sees |
|---|---|
| Loading registry or presets | Skeleton cards in the same layout; no spinners over the whole screen |
| Registry failed to load | "Couldn't load the game options. Check that the local service is running, then try again." with **Try again**. Nothing is selectable until it loads |
| Offline (web) | Gallery and options from the last cached registry, with "Offline: options may be out of date" |
| Check blocked | Primary button disabled with the reason; blocking chips outlined in rose |
| Generation request failed | Toast (error) with the API message and **Try again**; choices are kept |
| Unsaved choices and the builder leaves | Confirm dialog: "Leave without starting this game? Your choices will be lost." **Leave** / **Keep choosing** |

Choices are kept in session storage, so a refresh doesn't lose them.

## 6. Copy

| Place | Text |
|---|---|
| Page title | New game |
| Start step heading | Start from a preset, or build your own |
| Blank card | Blank game · Choose everything yourself |
| Camera heading | How will players see the world? |
| Genre heading | What kind of game is it? |
| Loops heading | What do players spend their time doing? |
| Look heading | How should it look and feel? |
| World heading | Where does it take place? |
| Players heading | Who plays it? |
| Platform heading | Where will people play it? |
| Review heading | Ready to fire? |
| Coming badge tooltip | Not built yet. Pick it and we'll note you want it. |
| Not in this engine tooltip | (registry note) |

Sentence case throughout; one fire word per screen at most (only on Review).

## 7. Analytics (privacy-respecting, local first)

Record locally and, if the builder has opted in, send: preset chosen, steps changed, Coming options picked as wishes, check outcome, time to Fire it. Wishes feed the roadmap; never use them for marketing claims.

## 8. Acceptance criteria

- [ ] A builder can go from "New game" to a generating project in under a minute using a gallery preset.
- [ ] Every option's status comes from the registry; changing the registry file changes the UI with no code change.
- [ ] Coming options can be picked as wishes and never get generated; unavailable options can't be picked.
- [ ] Fire it is disabled with a clear reason whenever the check blocks.
- [ ] Every step works with keyboard only, and with a screen reader (cards are radio groups or checkbox groups with labels).
- [ ] Reduced motion removes card and step transitions.
- [ ] Remix from Discover opens Review with the source game's preset.
- [ ] The native Studio and the web version use the same registry and presets.
