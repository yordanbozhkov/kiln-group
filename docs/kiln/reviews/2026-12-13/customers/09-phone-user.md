# Aisha, 17, phone only: customer review

> Simulated review. Written by an AI reviewer acting as Aisha, a 17-year-old who uses only her phone (390x844 touch), from a real test session against a sandbox copy of Kiln on 13 December 2026. Not a real person's opinion.

**Rating: 2 out of 5.** "It looks great on my phone and building was easy, but I had to find out on step 7 that it is a PC thing, and I got nothing I can send to my group chat."

## Who I am and what I wanted

I am 17. My phone is my computer; the family PC is mine for an hour in the evening. I saw a clip, opened Kiln on the bus and wanted a cosy beach game where I collect things, then send it to my friends.

## What happened

The home page looked good on my phone and nothing ran off the side. The big line says "Build the game you've always wanted to play." and the only warnings are a "Local pre-alpha" tag and "runs on this computer". I did not know "this computer" meant not my phone. I typed "A cosy beach game where I collect shells, driftwood and sea glass at sunset" and tapped Fire it. It took me to a New game screen with "Island exploration, first person, dusk, small" and the title "Untitled world". The shells and sea glass were not mentioned anywhere. I could see that it understood "island" and "beach" and nothing else.

I gave it a title, "Aisha Beach Treasures", and fired. Building was quick and showed each step. It ended at "Fired and ready to play", with a picture of a sunset beach with palm trees, which I liked. The first objective, though, said "Recover signal components", which is a radio-parts quest, not my shells.

I tapped "Play in Kiln" and got "Could not start. Request failed (503)". I read that as the game being broken on my phone. Looking at the Platform step in the New game flow (I only opened it afterwards), I found Windows ready, Linux preview, and macOS, Web, Android and iOS all "Coming". Tapping Android ticked it and said "Not built yet. We'll note you want it." The Download page says input is "Mouse and keyboard" and the OS is "Windows 10 or 11". I could not find any way to get the game to my group chat, so I would have asked my brother for the PC.

## What I liked

- The phone layout is genuinely good. No sideways page scroll (page width equals screen width, 390), big tap targets, readable text, cards stack in one column.
- Building is easy from a phone: one box and one button. The build screen listed each step in plain words.
- The platform page is honest: it clearly says Android and iOS are not built.
- The sunset beach capture on the game page was lovely.

## What frustrated me

- I learned the phone could not play the game only at step 7 of 8 in New game, and on the Download page. The home page never says "Windows PC only".
- My description was ignored; the game I got is a signal-parts quest, not collecting beach things.
- The "1" to "9" key hints and "Arrow keys move between cards. Space picks one" appear on a phone with no keyboard. The first-run card says "Starts at Camera. 1-9 pick a card".
- The top studio bar is cut off at the right ("Characte..."), as is the Overview / Playtest / Publish bar ("Publish" is clipped). I did not know they scroll sideways.
- Play failed with "Request failed (503)", which does not tell a phone user anything (this is partly the sandbox, which cannot launch games).
- Nothing to share by link or send to friends.

## Would I come back, and would I tell anyone?

I would come back on the PC in my one hour, maybe. I would not send it to friends yet because nothing I made can reach them. I would tell friends it looks cool but needs a Windows PC.

## What I wish it did

Say "needs a Windows PC to play" right on the home page, with a clear "what you can do on a phone" line. Use my words (shells, sea glass). Let me send a link or screenshot to my chat. Hide keyboard hints on touch screens.

## Observer notes

**Session log**

| Step | What the product did | Screenshot |
|---|---|---|
| Home on phone | Fits, no sideways scroll; no Windows or phone warning | shots/3071100-home.png, 3092643-top.png |
| Typed beach prompt, Fire it | /new review with island exploration, title "Untitled world"; description not reflected | shots/3118541-after-fire.png |
| Platform step | Windows ready; Android/iOS Coming; tap Android ticks it | shots/3492387-platform-scrolled.png, 3493731-android-tapped.png |
| Build "Aisha Beach Treasures" | All checks passed; objective "Recover signal components" | shots/3664622-done.png |
| Play in Kiln | "Could not start, Request failed (503)" | shots/3677715-play-tap.png |
| /download | Windows 10/11, mouse and keyboard, no phone mention | shots/3680146-download.png |

**Problems seen**
- Confusion: no Windows-only or phone statement on home or before step 7 (Platform). Home says only "native player on this computer".
- Confusion: keyboard hints on touch (Esc, Enter, "Arrow keys move between cards. Space picks one", "1 to 9 pick a card") on /new and step pages.
- Defect (layout): studio hotbar item 5 "Characters" and the project tab row (Publish) are clipped at the right edge with no visible cue they scroll.
- Defect (probable): after scrolling on /new/review and /new/world, screenshots show a blank dark page with the header at the bottom of the viewport (shots/3496268-review2.png, 3517569-review-fire.png). Could be a capture artefact of the helper; unconfirmed.
- Confusion: state from other testers leaked into /new (Forest survival preset already picked), so a fresh phone user would see shared picks; Android tap in Platform left it ticked with Windows, effect unclear.
- Defect or limitation: free-text description ignored beyond biome and camera (keyword provider); objective mismatched to prompt.
- Missing feature: no way to share, no phone play, no phone export, no hand-off to PC beyond opening the same project on the same install.
- Confusion: raw "Request failed (503)" error text.

**Where the real person would have stopped:** at "Could not start" on the game page, and for sure at the Download page (Windows, mouse and keyboard). Pick-up-on-PC-later: the project exists in this local install, but only in the same install, nothing in the UI says phone work can be continued on another device.

**Not tested:** sharing, Publish locally, Discover on phone, Options, Profile, the Kiln Director on phone, typing into the Director with a phone keyboard, any playing; a second build.
