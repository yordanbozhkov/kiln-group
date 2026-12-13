# Accessibility review: Kiln web app against WCAG 2.2 AA

> Simulated review. Written by an AI reviewer acting as a senior accessibility specialist (WCAG 2.2 AA, keyboard and screen-reader use), from a real test session against a sandbox copy of Kiln on 13 December 2026. Not a real person's opinion.

## Verdict

**6 / 10 for AA readiness.** The groundwork is better than most pre-alpha products: native dialogs, a strong focus ring, labelled controls, words next to every colour status, and real reduced-motion support. The gaps are in interaction patterns axe does not see. Single-key shortcuts fire everywhere and cannot be turned off. Kiln Director covers focused controls on desktop and phone. Toasts vanish before a keyboard user can reach them, and forced-colours users lose every selected state. None is a large rewrite, but items 1 to 5 each stop a group of people.

## What I tested

Browser helper on Sandbox A: Tab and arrow walks with `focus`, `a11y` trees, and `eval` for computed styles, covering checks (`elementFromPoint`) and contrast computed from the design tokens. Viewports 1366x768, 683x384 (200% zoom equivalent) and 320x640, plus `--reduced-motion` and `--forced-colors`. Pages: `/projects`, `/projects/sector_17` (overview, assets, game), `/new/players`, `/settings#controls`. I read the components and pages named in my brief, plus `kiln.tsx` and `app/projects/[id]/layout.tsx`. I rebound New game to K, then set it back to N.

## Findings

1. **Single-key shortcuts cannot be turned off and fire while controls have focus.** 2.1.4 Character Key Shortcuts. Serious, for speech-input users and people with tremor. OBSERVED: with focus on the "Kiln home" link, pressing `n` went to `/new`. With focus on the "Create" link, pressing `5` raised a "Character Studio is planned" toast. Number keys 1 to 6 (`Shell.tsx:166-174`), 1 to 9 on New game, and `E` in Asset Studio cannot be changed at all. The six rebindable keys only accept another single character (`settings/page.tsx:85` refuses Ctrl and Alt; `app.py:62-70` allows one character). 2.1.4's remap option requires a modifier key. Fix: add an Options toggle "Single-key shortcuts: on/off" that `useAction`, `Hotbar`, the New game handler and `InventoryGrid` all respect, and allow modifier combinations when rebinding.

2. **Kiln Director covers focused content.** 2.4.11 Focus Not Obscured (Minimum). Serious, for sighted keyboard users. OBSERVED at 1366: with the panel open, an `elementFromPoint` check showed the Level chip, New game, Notifications, Options and Shortcuts buttons "COVERED by companion". They stay in the tab order: `.companion` is `position: fixed; top: 0` (`globals.css:637`) and only `.content` is padded (`:653`). OBSERVED at 320x640: the sheet takes 499 of 640 px, and Shift+Tab put focus on the "Publish" tab at y=346, fully behind it (`shots/2480176-director-320.png` in my scratch folder). Fix: start the panel below the header on wide screens; below 900 px make it a modal `<dialog>` or set `inert` on the page.

3. **Focus is lost when Director is closed with its shortcut.** 2.4.3 Focus Order. Moderate. OBSERVED: focus on Director's "Decline" button, press `d`, and focus lands on `body`. The key handler calls `setDirectorOpen((v) => !v)` (`layout.tsx:36`) rather than `closeDirector`, which is the only path that restores focus. Escape and the close button do restore it (observed: focus returned to "Kiln Director D"). Fix: send the toggle through `closeDirector` when closing. Also add `aria-controls` to the toggle; it is `null` today (observed).

4. **Toasts time out before keyboard users can reach them.** 2.2.1 Timing Adjustable. Serious, for keyboard and screen-reader users. OBSERVED on `/projects`: the toast's first control was tab stop 65 when focus was at stop 2, and the toast had gone 4.5 s later. Timers are fixed at 4.5 s, or 9 s with an action (`ui.tsx:369`), with no pause on hover or focus. The notifications list keeps only `href` actions (`ui.tsx:416`), so a toast whose action uses `onClick` loses that action for good. At 320 px the level-up toast also covered "Propose change" (same screenshot). Fix: pause on `:hover`/`:focus-within`, add a jump-to-toast key, keep `onClick` actions in the list.

5. **Selected states disappear in forced colours.** 1.4.11 Non-text Contrast and 1.3.1. Serious, for Windows Contrast-theme users. OBSERVED with `--forced-colors`: selected and unselected inventory slots both computed `shadow=none` with near-identical borders. The selection is drawn only as an inset box-shadow (`globals.css:627`). The current item in the site nav differs only by background (`:220`, `:460`). The selected inventory tab looked the same as the others (`shots/2681903-forced-assets.png`), and the "KILN" wordmark nearly vanished. `globals.css` has no `@media (forced-colors: active)` block. Fix: add one that draws selection with a 3 px `Highlight` border or outline (slots, option cards, tabs, `aria-current`), and set `forced-color-adjust: none` on the logo.

6. **Nested and oversized live regions.** 4.1.3 Status Messages. Moderate. LIKELY. The toast container is `aria-live="polite"` and each toast is also `role=status` or `role=alert` (`ui.tsx:378-380`). The Validation aside on the game page is `aria-live` and wraps Notices that have their own roles (`game/page.tsx:218`). The large FiringLoader is `role=status` plus `aria-live` around its title, detail, tip and children (`kiln.tsx`, FiringLoader). Expect double or long repeated announcements during builds. To confirm, run NVDA during a build and a toast. Fix: use one live container with plain children, and announce a short stage string ("Building, step 3 of 5").

7. **Card groups: arrow keys move focus but do not select.** Best practice (ARIA APG radio group), 4.1.2. Moderate. OBSERVED on `/new/players`: ArrowRight moved focus to "Local co-op, coming", but `aria-checked` stayed on Single player. A screen reader announces "not checked" on every arrow press while the visible choice is somewhere else. Fix: in single-choice groups, make selection follow focus and skip `aria-disabled` items, or use buttons with `aria-pressed`. Multi-choice checkbox groups should not use roving tabindex.

8. **Page titles are not unique.** 2.4.2 Page Titled. Moderate. OBSERVED: `/projects/sector_17`, `/assets` and `/game` are all titled "Projects · Kiln", and every New game step is "New game · Kiln". Game pages use the fixed title "Game · Kiln" (`app/games/layout.tsx`). Fix: set titles on the client, for example "Asset Studio · Sector 17 · Kiln" or "Players, step 6 of 8 · New game · Kiln".

9. **Escape on New game navigates.** 3.2.2-adjacent, best practice. Moderate. OBSERVED: Escape on `/new/players` went to `/new/world` (`[step]/page.tsx:44`). People press Escape to dismiss things, such as a toast or search results, and lose their place. Fix: do not bind Escape to navigation, or only when no layer is open and focus is on the page body.

10. **Rebinding swallows Tab.** 2.1.1. Minor. OBSERVED: after "Change", Tab left focus on "Press a key…" because `preventDefault()` runs before the Tab check (`settings/page.tsx:80-82`). Escape still works and is explained on screen. Fix: let Tab through and cancel listening on blur.

11. **Reflow at 320 px.** 1.4.10 Reflow. Minor. OBSERVED: document width 328 at a 320 viewport. The hotbar and the menu button overflow. Fix: let the hotbar scroll inside its own box or wrap to two rows.

12. **Inventory semantics and touch hints.** 4.1.2. Minor. Slots use `aria-pressed` for a single selection (`game-ui.tsx:460`). Phones still get "Arrow keys move between slots" and keycaps (E, 1 to 9, N). Fix: `role=listbox`/`option` with `aria-selected`, and a touch hint.

13. **Focus after deleting a project.** 2.4.3. Moderate. LIKELY: the dialog returns focus to the removed card's "More actions" button, so focus falls to `body`. To confirm, delete a throwaway project and read `document.activeElement`. Fix: focus the next card or the heading.

14. **Headings and loading.** 1.3.1. Minor. Dialog titles are `h3` under the `h1` (`ui.tsx:303`). `Loading` is `role=status` with only an `aria-label` (`ui.tsx:198`), which is often not announced. Fix: `h2` in dialogs, and hidden text inside the status.

## What is done well

- Native `<dialog>` traps and returns focus. OBSERVED: Escape from the delete dialog and from Notifications returned focus to "More actions".
- Focus ring: 2 px `#FFC940`, 10.56:1 on night sky, 9.40:1 on panels, offset clear of orange buttons.
- Text contrast is strong: muted text 7.91:1 (5.70:1 on raised panels), dark on orange primary 6.94:1, disabled primary 4.90:1.
- Status is never colour alone: "coming" and "not in this engine" in option names, worded edition badges, hidden "(done)" on quests, Director state as text.
- The Options "Saved" tick is a per-row `role=status` and announced after rebinding (observed). Options tabs follow the tabs pattern.
- Reduced motion follows the OS with an in-app override. No targets under 24 px on Options; no overflow at 200% zoom.

## Recommended next steps

1. Single-key shortcut toggle and modifier rebinding (small).
2. Director below the header on desktop, modal on narrow screens, focus-return fix (small to medium).
3. Toasts: pause on hover/focus, jump-to-toast key, keep actions in the list (small).
4. Forced-colours rules for selected and current states (small).
5. Live-region clean-up and concise build-stage announcements (medium).
6. Unique titles, selection following focus, Escape semantics (small).
7. NVDA and JAWS pass over New game, a build and Director (medium).

## Not covered

No real screen reader was used: announcement findings are inferred from roles and code. I did not watch a live build. Zoom was approximated by viewport size. Forced colours was Chromium emulation, not a Windows Contrast theme. Text spacing and the native Godot Studio were not tested.
