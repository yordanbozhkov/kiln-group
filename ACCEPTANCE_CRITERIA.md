# Acceptance criteria and evidence matrix

Pass only with actual evidence; fail or not run otherwise. P0 local pre-alpha is reviewable only if core journey works; missing security gates block any unsafe feature. Performance goals and P1 are separate, not implied by P0.

| ID | Gate | Evidence |
|---|---|---|
| AC01 | Setup/launch from documented clean checkout | command logs, health |
| AC02 | Project CRUD, duplicate, persistent revision history | API/browser tests, restart |
| AC03 | Supported prompt/template creates valid editable blueprint | fixtures and UI test, development label |
| AC04 | Unsupported/conflicting requests explicit | negative cases |
| AC05 | Job produces actual data-only package, immutable release | manifest, hashes, stage log |
| AC06 | Godot loads valid release; rejects invalid/hash mismatch/version | native test |
| AC07 | Movement/interaction/gather/loot/craft/objective functional | scripted runtime + manual capture if available |
| AC08 | Three showcase specs, one runtime, no ID branching | source review, release IDs, objective completion logs |
| AC09 | Same seed/config/version yields same canonical world data | hash comparison |
| AC10 | Revision conflict, undo/redo, save/reload and release isolation | integration tests |
| AC11 | Invalid commands leave state unchanged | negative test snapshots |
| AC12 | Rules bounded, inventory atomic, duplicate request no reward duplication | unit/integration tests |
| AC13 | Native editor select/place/transform/save/playtest | native test, actual screenshot |
| AC14 | Discover/search/library launches actual release | browser + bridge test |
| AC15 | Asset catalogue/provenance and safe import or explicitly unavailable | validation tests |
| AC16 | Kiln Dusk tokens (formerly Quanta tokens), accurate enabled controls, no fake stats | screenshot/UI audit |
| AC17 | Keyboard/focus/reduced motion, responsive web and 1280x720 editor | browser and manual audit |
| AC18 | Authorization, traversal, origin/token, schema/limits tests pass | negative suite |
| AC19 | Local-only, no keys/charges/public deployment | config and logs inspection |
| AC20 | Reproducible tests, documented limitations and build report | evidence index |
| ENG01 | 512m full workload 60 FPS avg, 45 FPS 1% lows, <4GB RAM and VRAM on recommended hardware | actual GPU benchmark |
| ENG02 | local generation <60s, cached launch <15s | measured timings + workload |
| ENG03 | 60-minute soak no crash | logs |
| ENG04 | Windows export and Linux headless export | actual artifacts and launch tests |
| P101 | Regional regen preserves unrelated chunks | hashes |
| P102 | Four-client authoritative session maintains 30Hz configured simulation | server/client logs, latency, replay tests |
| P103 | Supported survival/construction/NPC modules work | integration tests |

Morning manual review: launch → create project → edit blueprint → generate → play → complete objective → exit → edit transform/settings → undo → regenerate → play revised release → browse Discover and launch second/third games → inspect logs and report. Check screenshots against actual runtime, not concept art. Record untested manual steps honestly.
