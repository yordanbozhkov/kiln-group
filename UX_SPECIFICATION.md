# UX specification

## Global shell
Public header: logo, Create, Studios, Discover, Play, Resources; right sign in/get started only if functional, otherwise Local preview / Open Studio. Authenticated/local shell: sidebar Home/Create/Projects/Studios/Discover/Library, contextual project workspace; top search and settings. No fake account menus, notifications or credit balances. Use one canonical navigation model, not repeated navigation. Preserve selection and scroll on back. Browser routes below; native editor/play launched by validated local bridge.

| Route / surface | Layout and primary action | Required behavior |
|---|---|---|
| / | cinematic hero + tagline, create CTA, six studio tiles, showcase cards, how it works, footer | create routes /create; discover real local releases; future studios marked planned; trailer only if actual video exists |
| /create | prompt at top, recent projects, supported templates, studio shortcuts | submit supported intent or template; persist draft; show provider mode; no fabricated activity |
| /projects | searchable project grid/list, sort modified, new project | CRUD, duplicate, confirmation, empty and error states |
| /projects/:id | title/status, latest revision, preview, next actions | open studio, validate, play, restore revision, view diagnostics |
| /projects/:id/game | steps Imagine/Define/Configure/Generate/Play | editable blueprint, unsupported notices, dependency checks, approve actual job; stage progress, retry/cancel, launch |
| /projects/:id/world | left environment settings, central preview/map, right details | seed, dimensions, biome, elevation, density, lighting, spawn; preview revision, apply, undo; region edit P1 |
| /projects/:id/gameplay | module list, configuration pane, objectives/rules | enable supported modules, show dependencies, edit values, add typed rules, validate; reject impossible combinations |
| /projects/:id/assets | filter/search catalogue, inspect selected asset | preview, provenance, place into project, safe import only if validation ready |
| /projects/:id/characters | archetype and behavior settings | P1 only; planned label until real capability |
| /projects/:id/sound | ambience and audio settings | curated P1/P2 only; no fake waveform/generation |
| /projects/:id/playtest | validation checklist, launch, latest results | actual test status, errors, runtime logs, open player, stop session |
| /projects/:id/publish | release summary, validation, version | local immutable release, explicit confirmation; no public publishing |
| /discover | local showcase feature, search/filter, grid | filter real releases, empty state, no popularity until measured |
| /games/:id | actual screenshot or labelled concept art, summary, requirements, version, play/save | verify compatibility, launch status/error, library entry, remix if rights allow |
| /library | saved and recently played, installed state | remove/save, launch, actual last played, no fake updates |
| /settings | preferences, motion, graphics, local data | persist settings, reset confirmation, diagnostics |
| /usage | actual local job history | zero provider cost in local mode; paid features disabled |
| /download | system requirements, native install/launch guidance | actual build availability, not a fictional download |
| /docs | supported intents, controls, setup, known limitations | accurate content |
| /community | planned feature notice or omit nav | no simulated community accounts |

## Core flow
New project → choose template or prompt → blueprint shows name, genre, world, player count, modules, objectives, assets and supported limitations → creator edits → validate → explicit generate → persisted job stages → compiled validated package → Play (safe bridge) → runtime objective feedback → exit → edit world or gameplay → revision saved → regenerate/release. Back preserves draft; conflict offers reload or duplicate, never silently overwrites. Cancellation preserves completed artifacts, never marks failed stage complete. Unavailable runtime displays setup guidance. Offline API failure preserves typed input and offers retry. New project empty state has one primary action and example. Release validation blocks missing refs, inaccessible objectives, unsupported modules/assets.

## Native editor
Top: project breadcrumb, saved/revision indicator, undo/redo, play/stop, validate. Left 240px hierarchy tabs Scene/Assets; center viewport, camera view, select/move/rotate/scale/focus, local/world axis; right 300px inspector transform and supported gameplay properties; bottom collapsible asset tray/diagnostics; Kiln Director drawer closed by default. Selection sync between hierarchy and viewport, highlight selected object. Orbit/fly, F focus, W/E/R or documented transform shortcuts, Ctrl+Z/Ctrl+Shift+Z, Ctrl+S; avoid collisions with fly keys via mode. Drag preview then commit validated transform once; cancel restores prior state. Numeric inspector edits validate on commit, invalid fields remain visible with reason. Add asset at valid location, delete with confirmation if referenced. Undo/redo use revisions/commands, not destructive history rewrite. Playtest snapshot isolated from edit state; exiting does not commit runtime changes. Save status reflects durable write. Kiln Director proposes scoped changes with before/after, apply/decline and undo; unsupported tasks explicit. No marketing upsell or credits panel inside viewport.

## Native player
Launch screen real package loading; settings, input hints, pause/resume, quit to platform, objective tracker, inventory/crafting only if module active, interact feedback, health when enabled, failure/retry. Save/reload release-specific state. First-person mouse/keyboard, Esc pause, documented interaction key. No third-person promise until implemented. Optional LAN session invite/connect only after authority tests. Controls visible and readable; windowed/fullscreen and volume options when implemented.
