# ForgeBench AI — Track 1 AI Task Factory

**Team:** The Boys  
**Repository:** [varun539/ForgeBench-AI](https://github.com/varun539/ForgeBench-AI)  
**Source project:** [pallets/click](https://github.com/pallets/click) 8.5.1  
**Pinned base commit:** `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`

ForgeBench AI is a pipeline that converts a pinned software repository into structured coding tasks in the Harbor task-package format. This repository contains five distinct Click feature tasks, the pipeline source, fixtures, validation tooling, and evidence.

**New here?** Start with the [User Guide](docs/USER_GUIDE.md) for clean setup, Windows PowerShell instructions, generation, and validation. Windows users can run `scripts/validate.ps1` to execute the offline repository checks.

> **Final-generation transparency:** The five submitted packages were materialized through the offline `FixtureDraftProvider`, reusing previously certified fixture material (specification, gold solution and tests). The final generation made **zero model API calls** and used **zero model tokens**. The model-backed authoring path and two coding-agent integrations are implemented but were **not exercised** for these five final packages.

## What ForgeBench AI produces

Each generated task is a self-contained Harbor package containing a feature specification, pinned source revision, Dockerfile, reference solution, feature tests, regression tests, and grading scripts.

The submitted task set covers five different capabilities:

| Task | Feature |
| --- | --- |
| `prog-placeholder` | Support `%(prog)s` substitution in command help and epilog |
| `command-aliases` | Declarative command and group aliases |
| `option-constraints` | Cross-option `requires` and `conflicts_with` rules |
| `echo-styles` | Named terminal style presets |
| `shell-completion-descriptions` | Per-choice descriptions in shell completion |

## How the solution works

The pipeline separates task drafting from evidence-based validation:

```text
Repository + pinned commit
        |
        v
Explore / demand / propose / audit
        |
        v
Feature specification + acceptance cases
        |
        v
Feature tests (F2P) + regression tests (P2P)
        |
        v
Draft provider (fixtures or model-backed)
        |
        v
Gold patch + test patch + execution checks
        |
        v
Structure / gold / oracle / NOP / mutation gates
        |
        v
Harbor task package + telemetry + evidence
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for component responsibilities and validation details, and [docs/VARIATION.md](docs/VARIATION.md) for the five-task variation strategy.

## Validation results

The final Harbor certification record reports:

- **5 of 5** task packages passed.
- Every task achieved oracle reward **1.0** and NOP reward **0.0**.
- Mutation detection succeeded for all five tasks.
- The pinned Click baseline suite reported **2,351 passed and 0 failed**.
- The pipeline unit-test log records **79 passing tests**.

Primary evidence:
- [Final certification summary](evidence/certification_final/summary.md)
- [Final certification data](evidence/certification_final/summary.json)
- [Pipeline telemetry](pipeline_run.json)
- [Unit-test log](evidence/phase11/unit_tests.log)
- [Validation scorecard and benchmark status](RESULTS.md)

## Important limitations

- The final five tasks were generated from previously certified fixtures; the final run did not use a model to author them.
- The model-backed generation provider and the two coding-agent integrations are implemented but were not exercised for the final five packages.
- The 15-rollout coding-agent benchmark was **not run**. Task hardness / resolve@k is therefore **not benchmarked**. No benchmark performance claim is made.
- Validation was performed on the pinned Click 8.5.1 source revision. Generalization to Zod, JsonCpp, or other repositories has not been demonstrated.

## Setup

### Requirements

- Git
- Python 3.12
- uv
- Harbor CLI 0.25.x (installed by `uv sync --locked`)
- Docker Desktop with a running daemon for Harbor validation and task generation
- Network access to clone the pinned Click source and build task Dockerfiles

### Clean checkout

```bash
git clone https://github.com/varun539/ForgeBench-AI.git
cd ForgeBench-AI
uv sync --locked
mkdir -p repositories
git clone https://github.com/pallets/click.git repositories/click
git -C repositories/click checkout --detach cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
git -C repositories/click rev-parse HEAD
```

The repository includes a committed `uv.lock` generated with Python 3.12. Use `uv sync --locked` to install the exact resolved dependency set without changing the lockfile. The Click checkout is pinned separately to `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`; the final line above should print that exact SHA.

Optional model-backed stages and the benchmark read API keys from environment variables / a local `.env` file. A safe template is provided as `.env.example`:

```bash
cp .env.example .env
```

On Windows PowerShell use `Copy-Item .env.example .env`. Leave optional values empty unless you are using an authorized model-backed workflow. Never commit a populated `.env` or share API keys.

## Reproduce the fixture-based generation

Run from the repository root. This writes a new output directory and does not overwrite the checked-in accepted packages:

```bash
uv run --no-active python -m pipeline.cli generate --n 5 --out ./reproduced_tasks --repo ./repositories/click
```

The final submitted packages were created using this offline fixture path. It does not require model API keys, but Harbor / Docker are needed for full package validation.

## Validation commands

On Windows PowerShell, run the repository validation script from the project root:

```powershell
.\scripts\validate.ps1
```

It syncs the locked dependencies, checks all five task package structures, runs the pipeline unit tests, and invokes the whole-submission validator. It does not repeat Docker-based Harbor certification or run the optional model benchmark; the committed certification evidence is linked above.

On Linux/macOS, run the equivalent checks:

```bash
export PYTHONUTF8=1
uv sync --locked
uv run --no-active python kit/harness/check_structure.py generated_tasks/*
uv run --no-active python -m unittest discover -s pipeline_tests -p "test_*.py" -v
uv run --no-active python kit/harness/validate_submission.py .
```

Harbor certification can be rerun with `scripts/certify.py`; see the command and task list in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [RESULTS.md](RESULTS.md).

## Repository layout

```text
pipeline/             Generation, selection, validation and packaging code
fixtures/             Version-controlled offline fixture inputs
generated_tasks/     Five accepted Harbor task packages
pipeline_tests/       Pipeline unit tests
scripts/              Validation, packaging, certification, checksum and benchmark utilities
kit/harness/          Organizer-provided package/submission validation tools
kit/docs/             Harbor interface and validation reference
docs/                 Architecture, variation and demo documentation
evidence/             Certification, checksum and test evidence
pipeline_run.json     Per-task generation telemetry
RESULTS.md            Validation scorecard and benchmark status
```

## Team contributions

| Member | Contribution share | Work |
| --- | ---: | --- |
| Varun B | 60% | Pipeline architecture, generation / validation / factory stages, certification, evidence and submission packaging |
| Azim saadth | 40% | Specification and test design, fixtures, variation strategy, validation and documentation |

For the live demonstration plan, see [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md).
