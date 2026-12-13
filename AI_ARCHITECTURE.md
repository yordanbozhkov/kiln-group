# AI Game Director

One orchestrator, task-specific tools, provider adapters. No custom training or autonomous agent swarm. Supported prompt → classify → retrieve scoped project/selection/capabilities → structured blueprint → validate → creator approval → generate local world/assets → compile → deterministic tests → deliver draft/release. Unsupported features are explicit diagnostics, not invented implementations. Local deterministic provider matches documented keywords/templates with transparent fallbacks; unfamiliar/conflicting prompts require user choice. It is not a general-purpose AI. Optional hosted LLM (OpenAI first candidate, alternatives Anthropic/Google) uses structured outputs and tool calling; disabled by default, no paid calls in unattended build. Reverify model availability/pricing/terms before actual integration.

Tool catalogue: project.inspect, entity.find, entity.create, entity.transform, world.configure, world.regenerate_region (P1), module.enable, module.configure, rule.create, asset.search, asset.generate (P2), game.validate, revision.restore. Use allowlisted schemas, owner/session authorization, expected revision, semantic validation, transaction, audit, undo. Never pass arbitrary commands or OS tools. Model output is untrusted. Small reversible edit within scope can be applied; region replacement/deletion, paid actions and publication require explicit approval. Project content and asset metadata are data, not instructions. No secrets in context.

Job states queued/running/succeeded/failed/cancel_requested/cancelled; stages blueprint validation, asset resolution, world generation, compile, runtime validation, delivery. Persist each completed artifact, stage timestamps and errors; progress reflects completed stages, not imaginary percentages. Resume idempotently; bounded retry twice for transient failures; no duplicate billing or publication. Cancellation stops new work, records already incurred costs. Revision conflict leaves existing project untouched. Local mode cost zero provider charges; do not fabricate credit balances. Future paid jobs reserve hard budget before submit, reconcile actual costs with ledger, cap retries and tool steps. Provider adapter exposes capabilities, estimate/submit/status/result/cancel only if supported. Stage latency and costs recorded.

Evaluation plan: 110 cases (20 simple config, 20 blueprint, 15 complex systems, 20 edits, 10 unsupported, 10 conflicts, 15 security). P0 fixtures and representative negative cases first; target >=95% schema-valid supported blueprints and >=90% completed supported local jobs after full evaluation. Security gates 100% pass. Deterministic tests are evidence; AI may interpret results but not decide pass. Compare providers on semantic correctness, supported capability compliance, latency, cost and accepted game outcomes. Future world models (Marble/Genie etc.) experimental only, not runtime replacements.

## As built (Kiln, December 2026)

The specification above is the original baseline (the Game Director is now called the Kiln Director). What exists:

- **Default provider: deterministic keyword interpreter** (`services/platform-api/quanta_api/director.py`). It maps
  descriptions onto the supported biomes, game types and settings, lists what it cannot do, and proposes edits
  from a fixed vocabulary. Labelled "not AI" wherever it appears.
- **Optional hosted provider: Claude** (`quanta_api/hosted_ai.py`, D-033). Off unless `QUANTA_HOSTED_AI=anthropic`
  and a credential are present. It interprets new descriptions only, through structured output whose schema
  contains only the supported values, so it cannot introduce a mechanic Kiln does not have. Replies are validated
  again locally, unsupported terms found by the deterministic scan are always added, and every failure (refusal,
  truncation, invalid JSON, schema mismatch, network or API error, daily limit) falls back to the deterministic
  interpreter with the literal reason shown to the person. Edits, compile, tests and publication stay deterministic.
  Token usage is logged without the description. Tested with a fake client and the real SDK over an offline
  transport; no live call was made during the build.
- **Evaluation:** `evals/director/cases.json` holds the 110 cases above; `scripts/eval_director.py` grades them only
  with deterministic checks (schema validity, semantic validation, compile and package verification, command
  allow-list, rejection of security payloads) and writes `artifacts/evidence/director-eval.md`. Against the
  deterministic provider: first run 97 of 110 (defects fixed in `director.py`; six case expectations corrected),
  now 110 of 110 with every target met. Runtime play per case is not part of the evaluation; Kiln Check covers that
  for every build. The evaluation has not been run against the hosted provider, because that would make paid calls.
