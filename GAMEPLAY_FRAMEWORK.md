# Universal Gameplay Framework

Composition over inheritance: reusable Godot nodes/resources + lightweight component registry; no game-specific logic keyed on title. Distinguish immutable definitions, mutable runtime instances and presentation. Stable IDs, typed command/event payloads, deterministic ordering, capability tags. Module lifecycle register/validate/init/start/tick/snapshot/restore/stop/dispose. Dependency graph resolved and version checked before assembly; reject cycles, unknown modules and incompatible configurations. Module manifest schema is starter contract; runtime capability registry is authoritative.

| Module | Dependencies | P0 operations / state |
|---|---|---|
| movement | none | walk/run/jump/crouch, velocity, grounded, configurable speeds |
| interaction | movement | query target, interact, range validation |
| attributes | none | health, clamp/modifier, damage/heal/death events |
| inventory | interaction | add/remove/transfer, stacks, weight, atomic transactions |
| gathering | inventory | harvest resource node, depletion, bounded yield |
| crafting | inventory | validate recipe, consume ingredients/grant output atomically |
| combat | attributes, interaction | game damage, cooldown, basic melee or ranged abstraction |
| objectives | interaction | collect/craft/reach/defeat handlers, progress and completion |
| rules | objectives | allowlisted event-condition-action interpreter |
| survival (P1) | attributes | hunger/thirst/temperature/stamina effects |
| construction (P1) | inventory, interaction | snap placement, collisions, ownership, cost |
| npc (P1) | movement, attributes | state machine, navigation, simple hostility |

Items definitions contain ID/name/max stack/weight/tags; item instances have quantity/durability as relevant. Inventory capacity, no negative values, no duplicates, atomic overflow behavior (reject by default). Crafting recipes define input/output quantities; no zero/negative counts; check capacity after consuming ingredients in same transaction. Interactions require target existence, distance and authority. Attributes clamp to bounds; modifier ordering base + additive, then multiplicative, then clamp. Health zero emits death once. Local authority and server authority use same domain operations. Presentation effects are not authoritative.

Rules: events player.joined, area.entered, item.collected, crafting.completed, entity.destroyed, timer.completed, objective.completed; conditions item quantity, attribute threshold, objective ID, team if supported; actions grant/remove item, modify attribute, spawn approved entity, complete objective, notify, end session. Only registered typed primitives. Bound recursion depth 8, 100 rule executions per tick per session initially, entity quotas, deterministic ordering, idempotent rewards. Compiler detects invalid IDs, dependency omissions, obvious cycles and impossible resource requirements; runtime budget guards remain mandatory. No filesystem/network/native calls or script eval.

Objectives: collect item, craft item, reach marker, defeat entity. Prerequisites order objective chains; compiler rejects missing/cyclic references. Validate actual reachability and resource supply by scripted tests. Fixture objective arrays are ordered, initially sequential. Completion persists; once-only rewards keyed by session/player/objective. P1 can add timers and richer conditions. Save data contains schema version, release ID, player state, inventory, world deltas, objective progress. Reject unknown versions or run explicit migrations; atomic saves with last-good backup.

Multiplayer P1: dedicated server validates inputs, movement, interactions, damage, inventories, building and objectives; clients predict/interpolate only. Sequence numbers, rate limits, authentication/session tokens, distance and ownership checks. Begin 2 clients then 4; test latency, disconnect, simultaneous pickups and replay. No public port exposure. Defer public matchmaking, 100-player claims and persistent hosted worlds.
