# Small variety streamer: customer review

> Simulated review. Written by an AI reviewer acting as Jay, 23, a small variety streamer looking for a "chat describes a game, I build it live" segment, from a real test session against a sandbox copy of Kiln on 13 December 2026. Not a real person's opinion.

**Rating: 2 out of 5.** Looks great on screen, but chat's toaster and dinosaurs both turned into the same forest, so I can't build a segment on it.

## Who I am and what I wanted

I stream to a few hundred people and I need segments. My idea: chat sends a ridiculous game idea, I type it in, build it live, and we play it. The things I care about are whether it looks good in the first ten seconds, whether the build is exciting or a dead wait, how weird the results get, how fast I can go again, and whether viewers can get the game afterwards.

## What happened

I opened the home page on my 1920 screen. It looks good: big heading, a dark navy and orange look, and a screenshot of a forest on the right. There is a box that says "What should we fire up?" with a Fire it button, which is a cute name for the button. I typed chat's first idea, "a game where you are a toaster escaping a bathtub", and hit Fire it.

It did not build anything. It took me to a review page with a pile of choices already filled in: forest, survival, first person, dusk. Title "Untitled world". Nothing about a toaster or a bathtub anywhere. The picture was a generic green island labelled "Concept art". A small line said the text is read by a "keyword-matching provider, not an AI model". So that is why. I named it "Jay Toaster vs Bathtub" and fired it anyway.

The build screen: an orange logo, a progress bar and a list of steps ticking off, with timings like "12 ms" and "hash c8c1c8444059" and a job code "j-3a231189c673423d". It was not a dead wait, because the steps move, but it is not something I would put on stream: it looks like a log. When it finished (I came back to it after a while, so I can't give a build time), I got "Fired and ready to play", a "Kiln Check passed" badge and a big picture of a low-poly pine forest at sunset. It looked nice. It was not a toaster. I also got a "Level 1 apprentice" pop-up, which is a good little reward moment.

Second try, chat's "dinosaurs in space but make it a dating sim". The review page said: "space isn't ready for the kiln yet. That biome isn't supported yet. Choose forest, island or industrial. It will be left out." That was honest, and I liked being told. But it only caught "space"; dinosaurs and dating sim were silently ignored. I hit Randomise to see if I could get something different, and got "scavenging, combat, overcast", still forest, still the same concept art picture. The finished game was another pine forest, greyer this time. Level 2 pop-up.

So two absurd prompts, two forests. On stream chat would notice in about ten seconds.

Then I looked at the profile page: XP, level, five badges (one earned, "First fire") and a note that nothing leaves the computer, so there is no number of plays to show. I checked Download: no installer, "Nothing is distributed publicly". So viewers cannot get the game.

## What I liked

- The home page and the finished-game picture look good on a 1080p stream with no work from me.
- The "Fire it" naming, the Level up pop-ups and the badges give me something to react to on camera.
- Honest messages. "Space isn't ready yet" is better than a fake result.
- The build screen showed real steps moving, and there were no error messages or console errors anywhere.

## What frustrated me

- My text does almost nothing. The choices decide the game; the text is "optional". For a segment where chat's words are the whole point, that is the whole problem.
- Every result looks the same: forest, pine trees, sunset or overcast. Only three world types exist (forest, island, industrial).
- The build screen shows "hash", "ms", "j-..." job ids and "Stage 5 of 6" jargon, and the finished page shows a release id "r-3bda20053447835e25ec6e45". Fine for a developer, embarrassing on stream.
- Default title is "Untitled world", and the "Concept art" picture on the review page never changes with what I type.
- No way for viewers to get the game, and no play counts or share link to show.
- I could not press Play (switched off in this sandbox), so I cannot say what the game feels like. From the picture and the objectives I expect a quiet gather-and-craft walk, not something funny.

## Would I come back, and would I tell anyone?

Not for this segment as it stands. I would come back if typed ideas visibly changed the game (a toaster, any toaster), and I would tell other streamers once there was a way to share what I made. Right now I'd mention it as "pretty UI, doesn't do the thing".

## What I wish it did

- Use the words I type: names, items and enemies from chat showing up in the game and in the picture.
- A build screen made for an audience: big friendly steps, no hashes.
- A shareable link or file so viewers can play afterwards.
- More worlds and looks that are clearly different, so results do not all feel the same.
- A "go again" button that keeps my text.

## Observer notes

**Session log**

| Step | What the product did | Screenshot |
|---|---|---|
| Home at 1920x1080 | Hero, prompt box, runtime capture, no errors | shots/3081810-home.png |
| Typed toaster prompt, Fire it | Went to /new/review with forest survival defaults, "Untitled world", prompt ignored | shots/3103453-after-fire.png |
| Titled and fired "Jay Toaster vs Bathtub" | Build screen with stage list, hashes, job id | shots/3150526-building.png |
| Reopened project | "Fired and ready to play", Kiln Check passed, forest capture, Level 1 toast | shots/3215592-done.png |
| Dino prompt, Randomise | Warning that "space" is unsupported; Randomise gave scavenging/combat/overcast forest; same concept art | shots/3263195-rand.png |
| Dino build done | Greyer forest capture, Level 2 toast | shots/3278046-dino-done.png |
| Profile, Download | 1 of 5 badges, no play counts; no installer, no public distribution | shots/3280356-profile.png |

**Problems seen**

- Missing feature: free text does not change the game. Toaster/bathtub prompt produced forest, survival, first person, dusk (/new/review). The page does say the text "can't override" choices, but only in small print below the box.
- Confusion: home page promises "Describe a small 3D world" and the box is called "What should we fire up?"; nothing there says only three biomes exist.
- Defect (cosmetic): the "Concept art" illustration on /new/review is identical for forest, scavenging and survival variants; it does not reflect the prompt or choices.
- Confusion: the unsupported warning only picked out "space"; "dinosaurs" and "dating sim" were dropped with no message.
- Confusion/jargon: build page shows "hash c8c1c8444059", "manifest 08bbbee79737", job id "j-3a231189c673423d"; finished page shows "Release r-3bda20053447835e25ec6e45".
- Confusion: default title "Untitled world" is not carried from the prompt.
- Missing feature: no way to share or give a game to viewers (/download says nothing is distributed publicly); the profile says there is no play count.
- Result variety: both builds were forest worlds with the same style of low-poly pines.

**Where the real person would have stopped:** on the review page after the first Fire it, when the toaster prompt produced a default forest game. Jay would most likely have closed the tab there. I continued as a more patient version to see the build and result.

**Not tested:** playing any game (window disabled), island or industrial worlds, Publish and Discover listing, the Kiln Director, phone layout, build time (I returned to the page after the build had finished), whether a longer or more keyword-heavy prompt (for example "island", "drone") changes the result.
