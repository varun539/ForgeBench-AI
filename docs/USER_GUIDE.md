# ForgeBench AI — User Guide

This guide explains how to set up ForgeBench AI, reproduce its offline fixture-based generation path, and validate the checked-in submission. Commands are written for Windows PowerShell first; equivalent shell commands are included where useful.

## 1. What is included

- The ForgeBench AI pipeline under **pipeline/**.
- Five accepted Harbor task packages under **generated_tasks/**.
- Offline feature fixtures under **fixtures/**.
- Pipeline tests under **pipeline_tests/**.
- The organizer's public package and submission checks under **kit/harness/**.
- Certification records, telemetry and supporting logs under **evidence/**.

The final five packages were materialized using the offline **FixtureDraftProvider** from previously certified fixture material. This path made zero model API calls and used zero model tokens. Model-backed authoring and the coding-agent benchmark are optional paths; the model-backed path was not used for the final five, and the 15-rollout benchmark was not run. See [RESULTS.md](../RESULTS.md).

## 2. Requirements

- Git
- Python 3.12
- uv
- Docker Desktop (required for Harbor task generation and Harbor oracle/NOP checks)
- Network access for cloning Click and building task containers

The locked project dependencies include Harbor CLI 0.25.x. No model API key is needed for fixture-based generation, structure validation, unit tests, or Harbor oracle/NOP self-checks.

## 3. Clean setup — Windows PowerShell

Open PowerShell and run:

~~~powershell
git clone https://github.com/varun539/ForgeBench-AI.git
cd ForgeBench-AI

uv sync --locked

New-Item -ItemType Directory -Force repositories | Out-Null
git clone https://github.com/pallets/click.git repositories/click
git -C repositories/click checkout --detach cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
git -C repositories/click rev-parse HEAD

uv run --no-active python -m pipeline.cli --help
uv run --no-active harbor --version
docker info --format '{{.ServerVersion}}'
~~~

The Click rev-parse command must print:

~~~text
cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
~~~

Docker Desktop must be running before you run generation or Harbor checks.

## 4. Run offline fixture-based generation

From the ForgeBench AI repository root:

~~~powershell
uv run --no-active python -m pipeline.cli generate --n 5 --out .\reproduced_tasks --repo .\repositories\click
~~~

The task selection is read from **pipeline/task_selection.json**. The fixture provider reads the selected feature material from **fixtures/**. The command writes a new output directory and does not overwrite the checked-in **generated_tasks/** packages.

This command executes the base-health and Harbor validation gates, so Docker must be running. It does not call a model API. The generated output is for reproduction/testing; the already-certified submission packages remain under **generated_tasks/**.

## 5. Validate the checked-in project

Run this single PowerShell script:

~~~powershell
.\scripts\validate.ps1
~~~

The script:
1. Installs the exact locked dependency set with **uv sync --locked**.
2. Confirms that exactly five task packages are present.
3. Runs the offline Harbor package-structure checker on all five packages.
4. Runs the pipeline unit-test suite.
5. Runs the whole-submission validator, including its secret scan and telemetry/package matching checks.

You can skip only the unit-test stage by running:

~~~powershell
.\scripts\validate.ps1 -SkipUnitTests
~~~

The script does **not** rerun Docker-based Harbor certification, mutation testing, or the model benchmark. Those results are represented by the committed evidence in **evidence/certification_final/** and **RESULTS.md**.

## 6. Optional Harbor oracle/NOP self-check

To rerun the organizer's public Harbor baselines, use Git Bash or WSL from the repository root, with Docker Desktop running:

~~~bash
uv run --no-active bash kit/harness/selfcheck.sh generated_tasks/*
~~~

This runs the Harbor **oracle** and **nop** agents. It does not run the separate mutation gate or the coding-agent benchmark. The final five packages already have full certification evidence under **evidence/certification_final/**.

## 7. Build the official team ZIP — Windows PowerShell

After pulling the latest **main** branch and running the validation script, create the team archive with:

~~~powershell
.\scripts\package_submission.ps1
~~~

The script creates **dist/The Boys_Track1.zip**. It stages only the required project source, five accepted task packages, documentation, telemetry, and evidence; it does not include the Git history, virtual environment, local Click clone, local cache, or generated reproduction output. It validates the staging folder first and then validates the actual ZIP. It removes the ZIP if the archive check fails.

The default team name is **The Boys**. To use a different portal team name, pass it as an argument, for example **.\scripts\package_submission.ps1 -TeamName "Your Team"**. The resulting archive is named with the required **_Track1.zip** suffix.

Do not edit the staged folder or ZIP after validation. Upload the generated ZIP together with the GitHub repository link and the accessible demo video link required by the portal.

## 7. Pipeline stages that use model APIs

The exploratory authoring workflow (repository exploration, demand mining, candidate proposal, audits, specification drafting, and model-backed generation) may make paid model API calls. Those commands are separate from the offline fixture path. Do not add API keys to source files or commit a populated **.env**; use environment variables or a local ignored **.env** file only when intentionally running those optional stages.

## 8. Key files

| File | Purpose |
| --- | --- |
| **README.md** | Project overview and result summary |
| **docs/ARCHITECTURE.md** | Pipeline architecture and validation gates |
| **docs/VARIATION.md** | Rationale for the five distinct task capabilities |
| **docs/DEMO_SCRIPT.md** | Ten-minute live demo outline |
| **RESULTS.md** | Certification results and benchmark limitations |
| **pipeline_run.json** | Per-task final-generation telemetry |
| **evidence/certification_final/summary.md** | Human-readable final Harbor certification |
| **evidence/certification_final/summary.json** | Machine-readable final certification data |
