# Newcomer descriptions: what the keyword interpreter reads

Deterministic, offline. No model is called and none grades. A strict hit means every expectation of the case was met.
The development set came from the review panel and was in view while the interpreter was changed. The fresh set was
written afterwards and before it was run. Both are small and were written by the builder, not by real newcomers.

| Set | Cases | Strict hits | Strict rate | Expectations met |
|---|---|---|---|---|
| development | 17 | 17 | 100% | 58 of 58 (100%) |
| fresh | 40 | 38 | 95% | 134 of 136 (98%) |

## Cases that were not strict hits

- `fresh-07` (fresh) "collect scrap metal from a junkyard and escape before the guards catch you": genre='scavenging' (a default), expected 'scavenging' read from the words
- `fresh-36` (fresh) "scavange a wearhouse": biome='industrial' (a default), expected 'industrial' read from the words
