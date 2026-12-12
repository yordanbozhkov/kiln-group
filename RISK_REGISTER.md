# Risk register

| Risk | Severity | Mitigation / gate |
|---|---|---|
| Runtime performance below target | Critical | Engine lab; actual GPU evidence; reduce scope transparently |
| Godot extension incompatibility | High | Pin verified stable; heightmap fallback; no fork |
| Games superficially different | Critical | Three objective loops, one runtime, no ID branching |
| Unreachable generated objectives | High | Connectivity and scripted completion tests |
| AI unsupported intents / false success | High | Capability registry, deterministic label, validation |
| Unsafe assets/packages | Critical | Strict allowlist, isolation or disable import, negative tests |
| Inventory duplication / multiplayer authority | Critical | Transactions, replay/concurrency tests, server authority |
| Save/version corruption | High | Immutable releases, migrations, atomic saves/backups |
| Overambitious overnight scope | High | P0 vertical slice first, preserve working build, report partial |
| No GPU/export template/API key | High | Headless tests; explicit not-run gates; no paid dependencies |
| Brand collision | High | Internal use only until legal/domain clearance |
| Unlicensed assets | Critical | Provenance and redistribution gates |
| Concept imagery misrepresents output | High | Label concept art, capture actual runtime |
| Public auth/privacy/moderation gaps | Critical | Loopback only; separate launch readiness gate |
