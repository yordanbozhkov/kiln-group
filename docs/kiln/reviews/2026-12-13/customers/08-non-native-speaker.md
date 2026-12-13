# Student with school English: customer review

> Simulated review. Written by an AI reviewer acting as Georgi, 19, a student in Bulgaria with school-level English, from a real test session against a sandbox copy of Kiln on 13 December 2026. Not a real person's opinion.

**Rating: 2 out of 5.** It made me a forest game and my Bulgarian title looks right, but it did not understand my Bulgarian, never told me so, and I never found my wolves.

## Who I am and what I wanted

I am 19 and I study. My laptop is old and small. My English is OK for school, not for game words. I saw Kiln in a forum post. I want a small survival game: a man in a forest, wolves, and he must make a fire.

## What happened

First I wrote my idea in Bulgarian in the big box on the first page: "Искам игра, в която човек е в гората и трябва да оцелее от вълци и да си накладе огън". I pressed "Fire it". I thought "fire it" means it starts the game now, but it only took me to a "Review" page. The page showed my Bulgarian text back to me, correctly, with all the letters right. It also said "Your own selection: Forest survival, first person, dusk, small." So I thought: it understood me. Later I read in Docs that it only knows English words (forest, survive, craft...). So it did not read my Bulgarian at all. It gave me forest and survival by chance, or by a default. Nothing told me this.

Then I wrote in my bad English: "i want game where man is in forest and must survive from wolfs and make fire". This time the page said "Gallery preset: Deep woods", with Combat added and Day light. So now it was a different game from the first one, and I did not know why.

I went back to the Bulgarian one and typed a title with Cyrillic: "Georgi Вълци в гората". I pressed "Fire it" again. The build screen showed steps with names like "World generation" and "Package compile" and "Runtime load and Kiln Check". I do not know these words, but there was a progress list, so I understood that something is happening. It finished in about a minute. The title was correct everywhere: top of page, project list, publish page. The picture is a nice forest at sunset.

I looked at the "Gameplay Studio". It has six objectives: wood 7, stone 5, fibre 4, craft a stone axe, craft a camp kit, reach the campsite. There are no wolves in my game, and no fire, only a "camp kit". Nobody said "wolves are not possible". I had to guess. In Docs I found a long list "Not supported yet" and a line that says only one hostile type, a drone, exists. It says "animals" are not supported. I found that after I searched, a normal person would not.

I pressed "Play in Kiln". It said "Could not start" and "Request failed (503)". I know this is the test setup, but for me "Request failed (503)" is a scary sentence and I do not know what to do.

## What I liked

- Cyrillic works. My title and my description show correctly in every place I looked.
- The build steps are in a list and tell me what is happening. I was never alone with a spinner.
- It says plainly "Not AI" and "nothing is billed". I understood this one.
- The pictures from the real game are good and make me want to see it.

## What frustrated me

- The interface is only in English, even when my browser is Bulgarian. Dates are "2 min ago", "edited just now" and numbers are English. I cannot tell if this is by design.
- It does not understand Bulgarian and does not say it. I wrote a whole sentence and it was thrown away without a word. I thought I did something wrong.
- Words I did not know: "Fire it" (and "What should we fire up?"), "Kiln Check", "Kiln Director", "blueprint", "preset", "Randomise", "Revision", "immutable", "typed rules", "keyword-matching provider", "hotbar", "Ready / Preview / Coming", "Concept art", "Publish locally", "Imagine, Define, Configure, Fire". Many are jokes or brand words. A translator does not help with them.
- My two ideas, nearly the same, made two different games, and the second page did not tell me what it took from my words.
- Wolves: no warning. I found out only by reading the Gameplay page.

## Would I come back, and would I tell anyone?

Maybe, if it understood Bulgarian or at least said clearly "write in English, these words work". I would not tell my friends yet. I would tell them "it is for English speakers".

## What I wish it did

- Say in simple English: "We could not read your text. Please write in English" when it finds no known words.
- Show a list: "we understood: forest, survive. We did not understand: wolves." 
- A simple-English or Bulgarian option, and a small word list for "Fire it" and "Kiln Check".
- Wolves, even simple ones, and a fire I can light.
- A friendlier error than "Request failed (503)".

## Observer notes

**Session log** (Sandbox B, 1280x720, locale bg-BG, 10 browser runs, 1 build; I did not use a second build)

| Step | What the product did | Screenshot |
|---|---|---|
| Home | English-only page, "Fire it" box with an example text | `shots/3073391-home.png` |
| Bulgarian text in home box, Fire it | Went to /new/review with "Your own selection: Forest survival, first person, dusk, small"; Cyrillic text shown back correctly | `shots/3103342-bg-fire.png` |
| English text, Fire it | Review showed "Gallery preset: Deep woods", Combat module, Day light (text check, no good screenshot) | `shots/3250250-en-review.png` (page was scrolled oddly, header drawn in the middle; screenshot not useful) |
| Title "Georgi Вълци в гората", Fire it | Build ran, project p-ed8c5fa44edd, passed Kiln Check | `shots/3204375-done.png` |
| Overview, Gameplay Studio, Publish, Projects | Cyrillic title correct everywhere; no wolves among 6 objectives | `shots/3221739-overview.png`, `shots/3283783-projects.png` |
| Play in Kiln | "Could not start / Request failed (503)" (expected in this sandbox) | `shots/3287765-play-err.png` |
| Docs | Keyword lists are all English; "wolf" is not a known word; "animals" is listed under not supported | none |

**Problems seen**
- Confusion/defect: Bulgarian description is not understood, and no message says so. The review page shows "Your own selection: Forest survival..." as if it was read. Home and /new/review.
- Missing feature: no Bulgarian interface; dates are "2 min ago" / "just now" in English with the browser set to bg-BG.
- Missing feature: when words in the description are not supported (wolves), the review page gave no notice; the user finds out only in Gameplay Studio or Docs. The Docs list does cover "monster, animals", but not "wolf". The English "wolfs" text was not flagged either.
- Confusion: the same idea in Bulgarian and in English gives different results (own selection vs. Deep woods preset with Combat), without explanation.
- Confusion: "Fire it" on the home page does not build; it opens Review. Many brand and jargon words (list above).
- Confusion: "Request failed (503)" on Play is not simple or actionable (here caused by the sandbox, but a real failure would read the same).
- Defect (small): a screenshot taken after scrolling /new/review showed the top bar drawn in the middle of an empty page.
- Good: Cyrillic is stored and shown correctly in title, description, breadcrumb and project list.

**Where the real person would have stopped**
At the Gameplay Studio page: no wolves and no fire. A school-English user would also likely have stopped earlier, at the review page, not sure whether the Bulgarian was understood.

**Not tested**
Playing; the second build; Discover with the Cyrillic title (publish was not clicked); Kiln Studio on desktop; mobile; whether a very long Cyrillic title (48 characters limit) is handled; any real Bulgarian date or number format.
