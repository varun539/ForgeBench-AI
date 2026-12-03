# ForgeBench AI — Track 1 Task Factory (Team: The Boys)

A pipeline that turns a supplied open-source repository (here `pallets/click` @ `8.5.1`)
into **five substantively different, mechanically sound, hard** Harbor task packages, plus
the evidence that proves they are sound (oracle = 1.0, nop = 0.0, mutation detected).

> **Generation transparency.** The five final packages in this submission were produced by
> the **offline `FixtureDraftProvider` with zero model calls**. They reuse previously
> certified fixture material (spec + gold + tests). No model was invoked to author these
> five packages, and `pipeline_run.json` records `model_calls: 0` and `0` tokens for every
> task. The model-backed authoring path (`ModelDraftProvider`) is implemented but was **not**
> used for the final generation run.

---

## 1. Project overview

- **Input:** one pinned repository + ref (`pallets/click`, base commit
  `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, tag `8.5.1`).
- **Output:** five Harbor task packages under `generated_tasks/`, each with
  `task.toml`, `instruction.md`, `environment/Dockerfile`, `solution/patch.diff`,
  `tests/` (test patch + `fail_to_pass.json` + `pass_to_pass.json`).
- **Soundness gate (per package):** structure lint passes, gold patch applies to the
  pinned base, Harbor **oracle = 1.0**, **nop = 0.0**, and a real behaviour-breaking
  **mutation is detected** by the fail-to-pass tests.
- **Hardness (optional):** `resolve@3` of the benchmark model
  (`anthropic/claude-haiku-5-5`, agent `terminus-2`, k = 3). **Not yet run** — see
  §10 and `RESULTS.md`.

## 2. Architecture

The pipeline is a sequence of stages; each stage's output is the next stage's input and is
preserved on disk for audit (`runs/<run_id>/…`).

```
explore → demand → propose → validate → spec → tests → coding(haiku/reference)
        → generate(FixtureDraftProvider | ModelDraftProvider) → factory gates → package
```

Key modules (`pipeline/`):

| Module | Responsibility |
| --- | --- |
| `cli.py` | Stage entry points (`explore`, `demand`, `propose`, `validate`, `spec`, `tests`, `code`, `generate`). |
| `config.py` | All constants: repo, base commit, models, budgets, paths, benchmark model/agent/k. |
| `explore.py`, `demand.py`, `propose.py`, `audit.py`, `spec.py` | Repo mapping, demand mining, candidate proposal, novelty/value/difficulty audits, spec + case tables + blind quizzes. |
| `test_agent.py` | Drafts feature tests mapped to acceptance criteria; locates existing regression tests. |
| `haiku_agent.py`, `reference_agent.py`, `coding.py`, `coding_common.py` | Two independent coding agents (Claude Haiku via the Agent SDK; an advanced model via OpenRouter). |
| `generate.py` | `FixtureDraftProvider` (offline) and `ModelDraftProvider` (Claude Agent SDK); builds gold/test diffs, proves the feature is missing at base, derives `fail_to_pass` **by execution**. |
| `relevance.py`, `select_p2p.py` | AST-diff the gold patch, resolve references, select pass-to-pass tests by execution (two baseline runs + one gold run). |
| `mutation.py` | Apply a real behaviour-breaking mutation to the gold in an isolated copy. |
| `validate.py` | Per-package gates: manifest → lint → gold-apply → oracle/nop → mutation. |
| `factory.py` | Enforces every gate; refuses to accept an unsound task; infra failures stay `infra_error`. |
| `package_writer.py` | Writes the organizer-compatible Harbor package atomically. |
| `telemetry.py` | `pipeline_run.json` persistence; unknown usage stays unknown (never fabricated as 0). |

Generation and validation are **separate**: a provider only *proposes* raw material; all
diffs, applicability, feature-absence and fail-to-pass derivation are application code
confirmed by execution.

## 3. Installation requirements

- **Python:** 3.12 (tested on 3.12.0).
- **Harbor CLI:** 0.25.x (tested on 0.25.0), required for oracle/nop/mutation and benchmark.
- **Docker:** a running Docker daemon (Docker Desktop 4.100.1, Engine 29.9.3) for Harbor.
- **pytest:** required by the certification base-health gate and the offline test suite
  (`uv pip install pytest`, or add it to your dev dependencies).
- **uv:** 0.13.x (dependency/venv manager).
- **Network:** required for `explore`/`demand`/audits (GitHub + model APIs) and for the
  benchmark agent. The packages use `network_mode = "public"` so the benchmark agent can
  install itself and reach the model API.
- **API keys (only for model-backed stages / benchmark, never committed):**
  `ANTHROPIC_API_KEY` (Claude Agent SDK + benchmark) and `OPENROUTER_API_KEY` (reference
  agent). The final offline generation used **neither**.

## 4. Clean-checkout setup

```bash
git clone <this-repo> innodata-hack && cd innodata-hack
uv sync                                   # create .venv from uv.lock (incl. dev group: pytest)
cp .env.example .env                       # then fill keys locally; NEVER commit .env
export PYTHONUTF8=1                        # Windows: avoids cp1252 crash in the validator
```

`uv sync` installs the runtime dependencies plus the `dev` dependency group
(`pytest`, used by the certification base-health gate). The offline unit suite
under `pipeline_tests/` runs on the standard-library `unittest` runner and needs
no extra packages beyond the runtime dependencies.

`.env` is loaded automatically by `pipeline/config.py`. Do not paste keys into commands,
logs, source, or the submission archive.

## 5. Exact generation commands

Run from the repository root. Full stage-by-stage instructions are in `run_pipeline.md`.
The final five packages were produced **offline** from certified fixtures (no model calls):

```bash
# Offline, deterministic generation of the five packages from fixtures/ (0 model calls):
uv run --no-active python -m pipeline.cli generate --n 5
# (The factory + offline FixtureDraftProvider materialize, validate and package each task.)

# Model-backed authoring path (implemented, NOT used for the final run):
export ANTHROPIC_API_KEY=...            # env only
uv run --no-active python -m pipeline.cli explore https://github.com/pallets/click --ref 8.5.1
uv run --no-active python -m pipeline.cli demand  "$PIPELINE_RUN_ID"
uv run --no-active python -m pipeline.cli propose "$PIPELINE_RUN_ID" --n 15
uv run --no-active python -m pipeline.cli validate "$PIPELINE_RUN_ID"
uv run --no-active python -m pipeline.cli spec    "$PIPELINE_RUN_ID"
uv run --no-active python -m pipeline.cli tests   "$PIPELINE_RUN_ID"
uv run --no-active python -m pipeline.cli code    "$PIPELINE_RUN_ID" --agent both --execute
```

## 6. Exact validation commands

```bash
# Per-package structure lint:
uv run --no-active python kit/harness/check_structure.py generated_tasks/*

# Full Harbor certification (oracle 1.0 / nop 0.0 / mutation detected), evidence preserved:
uv run --no-active python scripts/certify.py \
  --tasks generated_tasks/pallets__click-0001-prog-placeholder \
          generated_tasks/pallets__click-0002-command-aliases \
          generated_tasks/pallets__click-0001-option-constraints \
          generated_tasks/pallets__click-0004-echo-styles \
          generated_tasks/pallets__click-0005-shell-completion-descriptions \
  --require-count 5 --out evidence/phase4b/certification

# Whole-submission completeness check (run last, on the exact folder/zip you send):
uv run --no-active python kit/harness/validate_submission.py submission

# Offline pipeline unit tests (no model spend); run from the submission root:
PYTHONUTF8=1 python -m unittest discover -s pipeline_tests -p 'test_*.py' -v
# (On Windows PowerShell:  $env:PYTHONUTF8="1"  first. Expected: Ran 79 tests ... OK)
```

## 7. How the offline `FixtureDraftProvider` works

`FixtureDraftProvider` (`pipeline/generate.py`) reads a structured feature directory:

```
feature.json      # Feature.model_dump(): slug, source_files_to_modify/add, new_test_file, …
instruction.md    # the spec shown to the solver
gold/<relpath>    # complete new contents for each modified/added source file
tests/<relpath>   # complete new contents for each added test file
```

It returns a `RawDraft` (spec + complete source files + complete test files). The engine
then, with **no model**: builds unified gold/test diffs, checks they apply to a fresh clone
at the pinned base, runs the new tests at base (must fail) and with the gold (must pass),
and derives `fail_to_pass` from the actual pytest results. This is deterministic and is what
produced the five final packages. `pipeline_run.json` therefore records `model_calls: 0`.

## 8. How model-backed generation works (implemented, not used for the final run)

`ModelDraftProvider` authors a `RawDraft` with the Claude Agent SDK (`pipeline.agent.run_stage`,
model `GENERATION_MODEL = claude-opus-5-5`), returning complete source + test files. The same
application-side validation then runs. It needs `ANTHROPIC_API_KEY`. The two coding agents
(`haiku_agent.py`, `reference_agent.py`) independently implement the same proposals from the
same pinned commit; reference quality is established by execution, not model strength. **None
of these model paths were exercised for the final five packages.**

## 9. Benchmark reproduction commands

```bash
export ANTHROPIC_API_KEY=...            # env only; the authorized competition allocation
scripts/bench_all.sh                    # all five packages, terminus-2 / claude-haiku-5-5 / k=3
# or one package:
scripts/bench_all.sh generated_tasks/pallets__click-0001-prog-placeholder
```

`bench_all.sh` runs `harbor run -p <pkg> -a terminus-2 -m anthropic/claude-haiku-5-5 -k 3 -o bench/<iid> --no-delete -y`
for each package, then calls `scripts/bench_report.py` to validate every rollout, copy the
official trajectory layout, exclude infrastructure failures, and compute `resolve@3`.

## 10. Expected output structure

```
submission/
  README.md                     this file
  pipeline_run.json             per-task telemetry (generation: 0 model calls)
  RESULTS.md                    benchmark resolve@3 + validation scorecard
  pipeline/                     pipeline source
  generated_tasks/              the five raw packages
  evidence/
    certification/              per-package oracle/nop/mutation evidence + raw harbor runs
    FINAL_CHECKSUMS.sha256      frozen SHA-256 of every package file
    final_freeze.json           per-package aggregate checksum + network_mode
  trajectory/                   (PENDING) <iid>/<model>/rollout_N/{result.json,verifier/…}
  docs/VARIATION.md             variation strategy writeup
```

## 11. Known limitations

- **Benchmark not run.** `ANTHROPIC_API_KEY` was unavailable in the generation environment,
  so the 15-rollout benchmark has **not** executed. `trajectory/` is intentionally absent
  (Hardness = "not benchmarked", no penalty). No benchmark evidence is claimed.
- **Zero model calls for the final generation.** The five packages reuse certified fixture
  material; this is stated in `pipeline_run.json` and is not a usage claim.
- **Benchmark rollout count (k=3 vs k=5)** was previously unresolved; this submission uses
  the guide's k = 3.
- **Unit tests: 79/79 pass from a clean extraction** (`pipeline_tests/`). The former
  `test_coding_agents.py::test_new_source_and_no_final_newline_in_base_patch` error was a
  genuine cross-platform defect, now fixed at the source: `coding_common.save_draft` wrote
  `patch.diff` in text mode, so on Windows the patch received CRLF line endings and
  `git apply --check` rejected the no-final-newline hunk. The patch is now written with
  `newline="\n"` (LF) so it is byte-identical on every platform. No assertion was weakened.
- **Cross-platform validator output.** The organizer `check_structure.py` prints `✓`/`✗`
  (U+2713/2717), which are not in Windows cp1252 and crash a default console. The kit is
  left unmodified; run the harness with `PYTHONUTF8=1` (no-op on UTF-8 systems, forces UTF-8
  on Windows). See §6.
- Model-backed stages and the two coding agents are implemented but were not exercised for
  the final packages; their quality is not claimed as execution-validated here.

## 12. Phase 11 reproducibility & engineering improvements

This revision improves reproducibility and engineering evidence **without changing the five
certified packages** (their frozen SHA-256 in `evidence/final_freeze.json` are unchanged).

- **Offline unit tests shipped and green.** The pipeline unit suite is now included under
  `pipeline_tests/` (with `scripts/bench_report.py` and a `pyproject.toml` `dev` group), and
  passes 79/79 from a clean extraction. Log: `evidence/phase11/unit_tests.log`.
- **Cross-platform patch writing fixed.** `coding_common.save_draft` and
  `test_agent.save_feature` now write diffs with `newline="\n"` so patches are LF on every
  OS (fixes the Windows no-final-newline `git apply` failure at the root, not by weakening
  the test).
- **Cross-platform validator output.** Run the organizer harness with `PYTHONUTF8=1` so the
  `✓`/`✗` glyphs do not crash a cp1252 Windows console (no-op elsewhere).
- **Click source vendoring — PoC + decision.** A self-contained git bundle of
  `pallets/click` reconstructs the exact pinned commit `cf19179…` offline (verified). It was
  **not** applied to the five packages because re-certification (Harbor oracle/nop/mutation)
  cannot be run here and bundling would duplicate ~5.65 MB ×5. The recipe and verifier are in
  `evidence/phase11/click_vendoring_poc/`; the shipped Dockerfiles keep the pinned `git clone`.

## 13. Member contribution disclosure

Team **The Boys**. Confirmed contribution split:

| Member | Share | Contribution |
| --- | --- | --- |
| Varun B | 60% | Pipeline architecture, generation/validation/factory stages, certification and evidence, submission packaging. |
| Azim saadth | 40% | Spec/test design, fixtures, variation strategy, validation and documentation. |