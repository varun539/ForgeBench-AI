# Demo Script — ForgeBench AI Track 1 (10 minutes)

**Team:** The Boys  
**Track:** Track 1 — Coding Task Factory  
**Repository:** `pallets/click` @ `8.5.1` (commit `cf19179e`)

---

## 0:00–0:45  Hook & Problem Statement
- "We built a **task factory**, not a task template."
- Input: one pinned repo. Output: **five substantively different, mechanically sound, hard** Harbor tasks.
- Key claim: every task passes **oracle=1.0, nop=0.0, mutation-detected** — proven by execution, not assertion.

---

## 0:45–1:30  Architecture Overview (1 slide)
```
explore → demand → propose → validate → spec → tests → generate → factory gates → package
```
- **Offline FixtureDraftProvider** produced the final 5 packages (0 model calls, 0 tokens).
- Model-backed path (`ModelDraftProvider` + two coding agents) is implemented but **not used** for the final run — transparency first.
- All gates enforced in `factory.py`: structure, gold-applies, oracle, nop, mutation, base-health, P2P.

---

## 1:30–3:00  The Five Tasks — Why They're Different (2 slides)
| # | Package | Capability | Subsystem | Behavioral Shape | Integration Depth |
|---|---------|------------|-----------|------------------|-------------------|
| 1 | `prog-placeholder` | `%(prog)s` interpolation | `core.py` help | Pure output transform | Shallow |
| 2 | `command-aliases` | Declarative aliases | `core.py` command reg/resolution | Stateful + identity preservation | **Deep** |
| 3 | `option-constraints` | `conflicts_with`/`requires` | `core.py` option parsing | Constraint solving + precedence | **Deep** |
| 4 | `echo-styles` | Named style presets | `termui.py` | Pure function + preset precedence | Shallow–moderate |
| 5 | `shell-completion-descriptions` | `completion_descriptions` on `Choice` | `types.py` → `shell_completion.py` | Data plumbing + eager validation | Moderate |

**Four axes of variation:** capability, behavioral shape, subsystem, integration depth.  
A solver cannot reuse one implementation for another.

---

## 3:00–4:30  Soundness Evidence (live demo)
```bash
# Structure lint
python kit/harness/check_structure.py generated_tasks/pallets__click-0001-prog-placeholder
# → 0 errors, 0 warnings (all 5 packages)

# Full Harbor certification (oracle/nop/mutation)
python scripts/certify.py --tasks generated_tasks/pallets__click-0001-prog-placeholder ... --require-count 5
# → All 5: oracle=1.0, nop=0.0, mutation_ok=True
```
- Evidence preserved under `evidence/certification_final/<package>/`
- Mutation: real behavior-breaking operator applied, feature tests detect it.
- Base-health: existing click suite passes at pinned commit.

---

## 4:30–5:30  Generation Transparency (1 slide)
- `pipeline_run.json` records **model_calls: 0**, **tokens: 0** for every task.
- Generation provider: `FixtureDraftProvider (offline)` — reuses certified fixtures.
- No API keys used, no model invocations, no fabricated usage.
- Benchmark model (`anthropic/claude-haiku-5-5`, `terminus-2`, k=3) **not run** — finalist API credits reserved.

---

## 5:30–6:30  Reproducibility (live demo)
```bash
git clone <submission> && cd <submission>
uv sync
uv pip install pytest
export PYTHONUTF8=1
python -m pipeline.cli generate --n 5 --skip-base-health
# → Reproduces the same 5 packages from fixtures/ (deterministic)
python kit/harness/validate_submission.py submission
# → 0 errors, 0 warnings
```

---

## 6:30–8:00  Certification Deep Dive: Task 005 (shell-completion-descriptions)
- **Attempt 1:** Infrastructure failure — Docker daemon not running (nop: no grading produced).
- **Attempt 2:** Success — oracle=1.0, nop=0.0, mutation_ok=True.
- `pipeline_run.json` records both attempts transparently.
- Evidence: `evidence/certification_final/pallets__click-0005-shell-completion-descriptions/`
  - `validation.json` → all gates green
  - `harbor/mutation/mutant/.../result.json` → mutation detected
  - `harbor/selfcheck/oracle/.../result.json` → reward 1.0
  - `harbor/selfcheck/nop/.../result.json` → reward 0.0

---

## 8:00–9:00  Limitations & Honest Disclosure
- **Benchmark not executed** — no `ANTHROPIC_API_KEY` in generation env; trajectory/ absent (Hardness = "not benchmarked", no penalty per SUBMISSION.md).
- **Zero model calls for final generation** — explicitly disclosed, not a usage claim.
- **Model-backed path** — implemented, not exercised; quality not claimed as execution-validated.
- **k=3 vs k=5** — guide says k=3; Word assignment said k=5; we follow the guide.
- **Windows cp1252** — the organizer `check_structure.py` prints `✓`/`✗`; run the harness with `PYTHONUTF8=1` (no-op on UTF-8 systems). Kit left unmodified.
- **Unit tests** — 79/79 pass from a clean extraction (`pipeline_tests/`); the former no-final-newline `git apply` error was a real CRLF patch-writing defect, now fixed at the source (no assertion weakened).

---

## 9:00–10:00  Submission Package & Q&A
```
The Boys_Track1.zip  (SHA-256: recompute at release with
                      `sha256sum The Boys_Track1.zip` / `Get-FileHash`; recorded in the final report)
├── README.md
├── docs/VARIATION.md
├── docs/RESULTS.md
├── pipeline_run.json
├── pipeline/                 # Full pipeline source
├── pipeline_tests/           # Offline unit suite (79 tests) + scripts/ + pyproject.toml
├── generated_tasks/          # 5 raw Harbor packages
├── evidence/                 # Certification + frozen checksums + phase11 PoC/logs
│   ├── certification_final/  # Per-package oracle/nop/mutation evidence
│   ├── FINAL_CHECKSUMS.sha256
│   ├── final_freeze.json
│   └── phase11/              # Unit-test log + Click vendoring PoC
└── kit/                      # Participant kit (harness, docs)
```
- Validator: **0 errors, 0 warnings** (run with `PYTHONUTF8=1` on Windows).
- Unit tests: **79/79 pass** from a clean extraction.
- All package checksums match `final_freeze.json`.
- No secrets, no rejected packages, no dev artifacts.

---

## Appendix: Commands for Judges to Reproduce
```bash
# Validate submission
python kit/harness/validate_submission.py The Boys_Track1.zip

# Verify checksums
python scripts/freeze_checksums.py <extracted_submission>

# Run offline generation (no API keys)
python -m pipeline.cli generate --n 5 --skip-base-health

# Run unit tests (from the submission root)
PYTHONUTF8=1 python -m unittest discover -s pipeline_tests -p 'test_*.py' -v
```