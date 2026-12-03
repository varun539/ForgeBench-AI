# Benchmark results (resolve@3)

**Status: PENDING** — `ANTHROPIC_API_KEY` was not available in the generation environment. The 15-rollout benchmark has **not** executed. No benchmark evidence is claimed. `trajectory/` is intentionally absent (Hardness = "not benchmarked", no penalty per `SUBMISSION.md`).

---

## Target configuration (when run)

- Model: `anthropic/claude-haiku-5-5`
- Agent: `terminus-2`
- k: 3
- Total target rollouts: 15 (3 per task × 5 tasks)

---

## Per-task resolve@3 (to be filled after benchmark)

| Task | Rollout 1 | Rollout 2 | Rollout 3 | Resolve@3 |
|---|---|---|---|---|
| Prog placeholder | — | — | — | — |
| Command aliases | — | — | — | — |
| Option constraints | — | — | — | — |
| Echo styles | — | — | — | — |
| Shell completion | — | — | — | — |

---

## Distribution (to be filled)

- 0/3: — task(s)
- 1/3: — task(s)
- 2/3: — task(s)
- 3/3: — task(s)

---

## Infrastructure failures and reruns

- None recorded (benchmark not run).

---

## Token usage and cost (to be filled after benchmark)

- Input tokens: —
- Output tokens: —
- Cached tokens: —
- Cost: —

---

## Validation scorecard (offline gates — all PASS)

| Task | Structure lint | Gold applies | Oracle=1.0 | NOP=0.0 | Mutation detected |
|---|---|---|---|---|---|
| Prog placeholder | ✓ | ✓ | ✓ | ✓ | ✓ |
| Command aliases | ✓ | ✓ | ✓ | ✓ | ✓ |
| Option constraints | ✓ | ✓ | ✓ | ✓ | ✓ |
| Echo styles | ✓ | ✓ | ✓ | ✓ | ✓ |
| Shell completion | ✓ | ✓ | ✓ | ✓ | ✓ |

All five packages pass the factory gates (structure, manifest, gold-apply, oracle, nop, mutation). Evidence is under `evidence/phase4b/certification/`.

---

## Working vs. incomplete functionality

| Component | Status |
|---|---|
| Pipeline stages (explore → demand → propose → validate → spec → tests → code → generate) | Implemented, auditable |
| Offline FixtureDraftProvider (used for final 5 packages) | Working, 0 model calls |
| Model-backed ModelDraftProvider | Implemented, not exercised for final run |
| Two coding agents (Haiku + Reference) | Implemented, not exercised for final run |
| Factory gates (structure, oracle, nop, mutation, base-health, P2P) | Working, evidence preserved |
| P2P selection (relevance + stability + manifest) | Working, cacheable |
| Mutation check (real behaviour-breaking mutation) | Working, evidence preserved |
| Harbor certification (`scripts/certify.py`) | Working |
| Checksum freeze (`scripts/freeze_checksums.py`) | Working |
| Benchmark runner (`scripts/bench_all.sh` + `bench_report.py`) | Implemented, pending API key |
| Pipeline unit tests (`pipeline_tests/`, 79 tests) | Working — 79/79 pass from clean extraction |
| Submission validator | Working — 0 errors, 0 warnings (run with `PYTHONUTF8=1` on Windows) |
| Documentation (README, VARIATION.md, RESULTS.md, DEMO_SCRIPT.md) | Complete |

---

## Reproduction

Offline unit tests (no API key, no network) — from the submission root:

```bash
PYTHONUTF8=1 python -m unittest discover -s pipeline_tests -p "test_*.py" -v
# -> Ran 79 tests ... OK   (log: evidence/phase11/unit_tests.log)
```

When `ANTHROPIC_API_KEY` is available (benchmark — not run here):

```bash
export ANTHROPIC_API_KEY=...
scripts/bench_all.sh
# Results will be written to RESULTS.md and trajectory/
```