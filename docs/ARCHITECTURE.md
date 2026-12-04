# ForgeBench AI — Architecture

## 1. Purpose

ForgeBench AI is a command-line pipeline for turning a pinned open-source repository into structured coding tasks that follow the Harbor task-package interface.

This submission targets **pallets/click 8.5.1** at base commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`. It contains five distinct task packages and execution evidence for their mechanical validation.

## 2. End-to-end workflow

```text
Pinned repository + commit
          |
          v
Repository exploration / demand / candidate proposal / audits
          |
          v
Feature specification and acceptance cases
          |
          v
Feature tests (F2P) + regression tests (P2P)
          |
          v
Draft provider
   |                 |
   |                 +--> ModelDraftProvider (implemented; not used for final five)
   +--------------------> FixtureDraftProvider (used for final five)
          |
          v
Gold/test patch construction and execution checks
          |
          v
Factory validation gates
          |
          v
Harbor task package + telemetry + evidence
```

The pipeline separates **draft creation** from **validation**. A draft provider supplies proposed task material. Application-side code constructs patches, checks whether they apply to the pinned base, executes tests, derives the F2P manifest from observed outcomes, and decides whether a package can be accepted.

## 3. Main pipeline components

| Component | Responsibility |
| --- | --- |
| `pipeline/cli.py` | Command-line entry points for the pipeline stages. |
| `pipeline/explore.py`, `demand.py`, `propose.py`, `audit.py` | Repository analysis, candidate discovery, and candidate audits. |
| `pipeline/spec.py` | Feature contract and acceptance-case preparation. |
| `pipeline/test_agent.py` | Feature-test drafting and regression-test discovery. |
| `pipeline/generate.py` | Draft-provider interface, gold/test patch creation, and execution-based F2P derivation. |
| `pipeline/haiku_agent.py`, `reference_agent.py`, `coding.py` | Optional coding-agent integrations. |
| `pipeline/select_p2p.py`, `relevance.py` | Regression-test selection and stability/relevance checks. |
| `pipeline/mutation.py` | Creates a behavior-breaking mutant for validation. |
| `pipeline/validate.py`, `factory.py` | Enforces the package acceptance gates. |
| `pipeline/package_writer.py` | Writes the Harbor-compatible task directory. |
| `pipeline/telemetry.py` | Records per-task generation timing, attempts, provider and usage metadata. |

## 4. Draft providers and the final-generation disclosure

Two provider paths are present:

- **FixtureDraftProvider** reads structured, version-controlled material from `fixtures/<feature>/`. It does not call a model and is deterministic for the same fixture and inputs.
- **ModelDraftProvider** is the model-backed authoring path. It is implemented, but it was not exercised for the final five submitted packages.

The five final packages were generated offline through **FixtureDraftProvider**, reusing previously certified fixture material (specification, gold solution and tests). The final generation run made **zero model API calls** and used **zero model tokens**. The two coding-agent integrations were also not exercised for those final packages. The telemetry file records this explicitly.

This distinction is part of the result, not an implementation detail to omit.

## 5. Harbor task-package structure

Each accepted package under `generated_tasks/` contains:

- `task.toml` — task metadata, pinned base commit, environment and baseline rewards.
- `instruction.md` — the feature specification shown to the coding solver.
- `environment/Dockerfile` — task execution environment.
- `solution/patch.diff` and `solution/solve.sh` — reference implementation.
- `tests/fail_to_pass.json` — feature-test IDs expected to fail on the untouched base and pass with the gold implementation.
- `tests/pass_to_pass.json` — regression-test IDs expected to remain passing.
- `tests/test.sh`, `grade.py`, `run_script.sh`, `parser.py`, and `test_patch.diff` — test runner and grading interface.

## 6. Validation gates

The factory uses several independent checks:

1. **Structure and manifest:** required Harbor files and metadata must be present and consistent.
2. **Gold patch application:** the reference patch must apply to the pinned source tree.
3. **Feature behavior:** feature tests must fail against the unmodified base and pass with the gold implementation.
4. **Regression protection:** selected P2P tests must remain passing.
5. **Harbor oracle baseline:** the gold implementation must receive reward **1.0**.
6. **Harbor NOP baseline:** the untouched implementation must receive reward **0.0**.
7. **Mutation check:** a deliberate behavior-breaking change to the gold implementation must be detected by the feature tests.
8. **Base health:** the selected upstream baseline test suite is run to establish that the starting repository is healthy.

A package is accepted only after the required gates pass. The final certification summary is in `evidence/certification_final/summary.md` and `summary.json`.

## 7. Final task set

The five packages cover different Click capabilities:

| Task | Capability | Main subsystem |
| --- | --- | --- |
| `prog-placeholder` | Substitute `%(prog)s` in command help and epilog | Help rendering |
| `command-aliases` | Declarative command and group aliases | Command registration and resolution |
| `option-constraints` | Cross-option `requires` / `conflicts_with` rules | Option parsing and validation |
| `echo-styles` | Named style presets | Terminal styling |
| `shell-completion-descriptions` | Per-choice completion descriptions | Choice types and shell completion |

The variation rationale is documented in [VARIATION.md](VARIATION.md).

## 8. Recorded results

The final certification record reports:

- **5/5** packages passed certification.
- Every package: oracle **1.0**, NOP **0.0**, mutation detected.
- Click baseline: **2,351 passed, 0 failed**.
- Pipeline unit suite: **79 tests passed**, with the run log in `evidence/phase11/unit_tests.log`.

The authoritative details are in [RESULTS.md](../RESULTS.md) and `evidence/certification_final/`.

## 9. Limitations and unmeasured work

- The final five packages were materialized from previously certified fixtures, not authored by a model in the final run.
- The model-backed authoring path and two coding-agent integrations are implemented but were not exercised for the final five packages.
- The 15-rollout benchmark (`terminus-2`, `anthropic/claude-haiku-5-5`, k=3) was **not run**. Therefore, task hardness / resolve@k is **not benchmarked**; no hardness result is claimed.
- Validation has been demonstrated on the pinned Click repository only. Cross-repository generalization has not been established.

## 10. Reproducing the offline path

Use Python 3.12, uv, Harbor 0.25.x, and a running Docker daemon. From a clean checkout:

```bash
uv sync
uv run --no-active python -m pipeline.cli generate --n 5 --out ./reproduced_tasks
```

For Windows PowerShell, set UTF-8 output before running the organizer harness:

```powershell
$env:PYTHONUTF8 = "1"
uv run --no-active python kit/harness/validate_submission.py .
```

Model API keys are not required for fixture-based generation or Harbor oracle/NOP validation. They are needed only for the optional model-backed authoring and benchmark paths. Never commit API keys or a populated `.env` file.
