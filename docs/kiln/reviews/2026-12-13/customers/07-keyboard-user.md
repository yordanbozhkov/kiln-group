# Sam, keyboard-only gamer: customer review

> Simulated review. Written by an AI reviewer acting as Sam, 31, a gamer and hobby writer with a repetitive strain injury who uses only the keyboard, from a real test session against a sandbox copy of Kiln on 13 December 2026. Not a real person's opinion.

**Rating: 3 out of 5.** I could make and publish a whole island game without a mouse and the focus ring never vanished, but it cost me about 45 key presses to start a build, and the shortcuts that should have saved me presses mostly did not.

## Who I am and what I wanted

I game and write as a hobby, and a repetitive strain injury means the mouse and trackpad are out. I keep reduced motion on and zoom pages. I wanted a quiet island exploration game, published locally. I judged whether I can always see focus, how many presses each task takes, whether shortcuts help or get in my way, and whether I can change them.

## What happened

I opened the home page. The first Tab shows a "Skip to content" link with a clear yellow ring. Enter on it, then Tab, lands in the "What should we fire up?" box: 3 presses. That was a good start. Without the skip link it is about 13 Tabs through the header first.

I pressed `?` and got a shortcuts list. Tab moved to "Change shortcuts", and Esc closed the list and put me back on the link I came from. In Options > Controls I changed "New game" from N to G with Enter, G. It said it was listening ("Press a key for New game. Esc cancels"), Esc cancelled cleanly, and G worked after a reload. Trying to bind P gave "P is already used for 'Play'", which is the right reaction. This is the best thing in the product for me. By a later run my G had been reset to N. I did not do that; the settings are shared with other testers, so I cannot say who did.

On the New game page I wanted the Coastal beacon island preset. The page says "1-9 pick a card", but pressing 1 or 2 on the first step did nothing. By Tab it took 29 presses to reach the card, because every header link, studio button and step link comes first, then Enter. On Review I pressed Tab to reach Title (1 press), typed "Sam quiet island", then 14 more Tabs to reach the description box, typed a line and pressed Enter, which fired the build. Total about 46 presses plus typing. The build passed.

To get back to my project from Projects took 25 Tabs and Enter. Publishing took about 33 presses from the project page: 25 Tabs to the Publish tab, Enter, 3 Tabs to "Publish locally", Enter, 2 Tabs and Enter in the confirmation. The confirmation dialog started focus on Close, Esc closed it and put me back on the button, and after publishing focus stayed on the button, now "Remove from Discover". I was never lost there.

I typed `gpdb?1/ sam` into the project search and the Kiln Director box: no shortcut fired, text went in. I pressed D to open Kiln Director: focus went into its text box, and Esc returned me to the Director button. B opened notifications and Esc closed them. At the 200% zoom size (683x384) the nav collapsed into a menu button, the shortcuts list scrolled, and its focused button stayed visible.

## What I liked

- Focus is always drawn, a bold yellow ring on almost everything, including at 200% zoom.
- The skip link works and saves 10 or so presses.
- Shortcuts are listed, rebindable, warn about clashes, and stay quiet while I type.
- Esc closes pop-ups and returns focus to where I was.
- Errors stay on screen: the Play failure banner was still there six seconds later and does not vanish before I can reach it.

## What frustrated me

- Start-to-build costs about 46 presses. The long run of Tabs to reach a preset card is the worst part; the promised 1-9 card shortcut did nothing on the first step.
- After Enter on a card, or on Continue, focus fell back to the page body instead of the new page's heading, so I had to Tab from the top again each time.
- Dialogs let Tab step out to the page body for one stop, then come back. Not a trap, but confusing.
- Enter in the description box fires the build. I cannot add a line break, and a slip of the finger starts a 1 to 2 minute build.
- The Kiln Director text box has no accessible name (blank).
- Some focus rings are thin pale grey on dark rather than yellow (header Docs, Overview/Publish tabs).

## Would I come back, and would I tell anyone?

I would come back for the rebinding alone, and tell other RSI players the keyboard support is better than most. I would add: expect a lot of Tabbing until the shortcuts reach the cards and the project buttons.

## What I wish it did

- Make 1-9 pick cards on the Start step, and give Review's Title and description a shortcut or put focus on Title on arrival.
- Move focus to the page heading after each navigation.
- Let me rebind or add shortcuts for "Continue", "Publish" and "Fire it".
- Ctrl+Enter to fire, so Enter can add a line.

## Observer notes

**Session log**

| Step | What the product did | Screenshot |
|---|---|---|
| Tab x5 on home | Skip link, logo, nav, all ringed | 3119886-home-tab5 |
| `?` | Shortcut list, focus on Close | 3305179-help-q |
| Options > Controls, rebind N to G | Saved, persisted | 3455588-after-g |
| `/new`, 29 Tab, Enter | Reached Review | 3627961-review-step |
| Title, 14 Tab, type, Enter | Build started | 3676422-after-enter |
| Publish dialog | Confirm worked, focus kept | 3813716-published |
| Play pressed (sandbox 503) | Persistent error banner | 3862889-toast-6s |
| 683x384 run | Menu collapse, scrolling dialog | 3880544-z-help-2 |

**Problems seen**
- Defect: on `/new` step 1, pressing 1 or 2 does nothing, though the page and shortcut list say 1-9 pick a card.
- Defect: Kiln Director textarea has an empty accessible name.
- Confusion: focus drops to body after in-app navigation (`/new` to review, Projects to project).
- Confusion: Tab leaves open dialogs (shortcuts, notifications, publish confirmation) for one stop on the body, then returns.
- Confusion: Enter in the description fires the build.
- Missing feature: no way to rebind Continue, Fire it, Publish; no card or project shortcuts for the Tab-heavy lists.
- Confusion: a few focus rings are thin and pale (3px, about rgb(195,205,221)).
- Confusion: the G binding was gone by a later run; likely another tester reset it (shared settings), not confirmed.

**Where the real person would have stopped:** probably at the 29 Tabs on `/new` with a sore hand; a patient one would carry on, as I did.

**Not tested:** typing a description on the home page and firing it from there; toast timing for the "Level" toast; whether Esc closes the 683px nav menu (focus stayed on Create, unclear); Alt-modified or browser shortcuts; playing the game.
