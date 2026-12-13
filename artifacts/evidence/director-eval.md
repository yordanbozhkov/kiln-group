# Kiln Director evaluation

Provider: Deterministic development provider. 110 of 110 cases passed in 110.6 s. Graded by deterministic checks only (schema, semantic validation, compiler, command allow-list).

| Category | Cases | Passed |
|---|---|---|
| simple | 20 | 20 |
| blueprint | 20 | 20 |
| complex | 15 | 15 |
| edit | 20 | 20 |
| unsupported | 10 | 10 |
| conflict | 10 | 10 |
| security | 15 | 15 |

| Metric | Result | Target | Met |
|---|---|---|---|
| schema_valid_supported | 100.0% | 95% | yes |
| compiled_supported | 100.0% | 90% | yes |
| security | 100.0% | 100% | yes |

Runtime play per case (Kiln Check) is not run here; see tests/test_integration.py.
