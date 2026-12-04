# ForgeBench AI — Results and validation status

## Final task certification

The final certification run completed on 2 December 2026 with Docker 29.9.3 and Harbor 0.25.0.

| Task | Oracle | NOP | Mutation detected | Result |
| --- | ---: | ---: | --- | --- |
| `pallets__click-0001-option-constraints` | 1.0 | 0.0 | Yes | PASS |
| `pallets__click-0001-prog-placeholder` | 1.0 | 0.0 | Yes | PASS |
| `pallets__click-0002-command-aliases` | 1.0 | 0.0 | Yes | PASS |
| `pallets__click-0004-echo-styles` | 1.0 | 0.0 | Yes | PASS |
| `pallets__click-0005-shell-completion-descriptions` | 1.0 | 0.0 | Yes | PASS |

**Certification outcome: 5/5 PASS.** Full per-package evidence is under `evidence/certification_final/`.

## Baseline and pipeline tests

- Pinned Click baseline: **2,351 passed, 0 failed** (107 skipped, 31,000 deselected, 1 xfailed).
- Pipeline unit tests: **79 tests passed**; see `evidence/phase11/unit_tests.log`.

## Generation telemetry and transparency

The five submitted packages were materialized with the offline `FixtureDraftProvider` using previously certified fixture material. The final generation run made **zero model calls**; telemetry records zero model tokens and includes wall time and attempt counts for each task. The shell-completion task records an infrastructure-related first attempt because Docker was initially unavailable, followed by a successful retry.

See the root `pipeline_run.json` for the task-level telemetry and notes.

## Benchmark status

**Not benchmarked.** The planned 15-rollout benchmark using `terminus-2`, `anthropic/claude-haiku-5-5`, and k=3 was not executed. There are no benchmark rollouts or resolve@k scores in this submission. Task hardness is therefore **unmeasured**, and no model-solving performance claim is made.

## Implementation status

| Component | Status |
| --- | --- |
| Offline fixture-based generation used for the final five packages | Executed |
| Structure, gold-apply, oracle, NOP and mutation gates | Executed; all five passed |
| Pinned Click baseline health check | Executed; 2,351 passed, 0 failed |
| Pipeline unit tests | Executed; 79 passed |
| Model-backed authoring provider | Implemented; not exercised for final five |
| Two coding-agent integrations | Implemented; not exercised for final five |
| Frontier-model benchmark / resolve@k | Not run |

## Evidence index

- `evidence/certification_final/summary.md` — human-readable final certification table.
- `evidence/certification_final/summary.json` — machine-readable per-task certification details.
- `evidence/phase11/unit_tests.log` — pipeline unit-test output.
- `evidence/final_freeze.json` and `evidence/FINAL_CHECKSUMS.sha256` — frozen task-package checksums.
- `pipeline_run.json` — generation provider, attempts, wall time and token telemetry.
