# Product specification

## Vision and users
Kiln (working name; formerly Quanta) makes creating games as accessible as playing them. Build the game you've always wanted to play. Fire up a world. Primary users: PC gamers with ideas but no coding background, modders, indie creators and players. Start with Windows-native 3D survival/exploration/scavenging; expand to competitive multiplayer, RPG, racing and simulations only after reusable systems are proven. No copying protected game IP. Product-first specialised tools inspired by Higgsfield; shared discovery and library akin to game platforms. Distinction: actual playable data-driven PC games, not generated videos or browser-only mockups.

## Scope and priorities
| Capability | P0 mandatory | P1 stretch | P2 deferred |
|---|---|---|---|
| Web | Homepage, dashboard, project CRUD, templates, blueprint, generation status, discovery, library | Onboarding preferences, usage UI, release history | Public accounts/social/marketplace |
| Runtime | First-person movement, interaction, health, inventory, gathering, crafting, loot, basic game combat, objectives, save/load | Survival attributes, modular construction, simple NPCs, third person | Vehicles, battle royale, economy, advanced physics |
| World | Seeded forest/island/industrial maps, props, spawn, lighting, repeatable output | Regional regeneration, weather, roads | Voxel destruction, advanced terrain and world models |
| Studio | Basic native viewport, hierarchy, select/transform/place, undo, save, playtest | More advanced inspectors, character/audio configuration | Professional terrain sculpting, advanced animation |
| AI | Deterministic supported-intent/template provider, schemas, authoring validation, explicit limitations | Optional hosted LLM adapter, durable paid-provider jobs only if separately approved | Custom training, arbitrary code execution (not allowed initially) |
| Assets | Curated or original procedural assets, search, preview, provenance, safe import | Isolated processing, optional generation adapter | Marketplace distribution |
| Play | Actual local releases, safe launch, game details, recent play, local library | Private 2–4-player authoritative LAN | Public matchmaking, hosting, monetization |

P0 includes the basic native editor but the first working runtime and end-to-end web journey precede it in execution. No public registration, live payments or cloud deployment. Development mode runs on loopback only. No unsupported enabled controls.

## User stories and acceptance
- As a creator I can create, rename, duplicate and delete a project (confirm delete; restore revisions, not necessarily deleted projects). All mutations persist. Project IDs are generated, never path fragments.
- As a beginner I can select a supported template or enter a supported description; see what was interpreted, change settings, identify unsupported requests; approve generation. The deterministic provider is explicitly labelled and supports documented intents, not arbitrary AI.
- As a creator I can change environment, movement, inventory, recipes and objectives through typed commands with expected revision, see changes, undo/redo and recover from conflicts. Invalid changes do not mutate data.
- As a player I can launch a compiled game, move, interact, gather/loot, craft where enabled and complete its objective, then return to Kiln. Save state belongs to a release and is not overwritten by editing a draft.
- As a creator I can validate a draft, make a local immutable release, inspect diagnostics and launch it from Discover; I can remix only permitted data/assets. Unsupported runtime versions fail safely.
- As a player I can search/filter real local games, add/remove library entries and see actual last-played times. No fictitious popularity or community activity.

## Showcase fixtures
Afterlight: forest survival-lite; gather wood and stone and craft a camp kit. The Last Coast: island exploration; collect signal components and reach rescue marker. Sector 17: industrial scavenging; collect supplies and reach exit, optional basic hostile NPC if P1 ready. All are original working titles; all must use same runtime binary, generic data-defined objective handlers and no game-ID branching. Actual visuals and capability labels depend on runtime evidence. Aim for 10–20 minute prototype loops, not asserted playtime. Optional stretch: shelter placement and survival needs in Afterlight.
