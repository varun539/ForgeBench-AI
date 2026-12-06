# Harbor task validation tools

This directory contains the public, participant-facing validation utilities included with the ForgeBench AI project. Run the commands below from the repository root.

These tools are pre-submission checks. They do not replace the event's official participant brief, final judging, or portal requirements.

## 1. Fast package structure check

Offline; no Docker or model API key required:

~~~powershell
$tasks = Get-ChildItem generated_tasks -Directory | Where-Object { Test-Path (Join-Path $_.FullName "task.toml") } | ForEach-Object { $_.FullName }
uv run --no-active python kit/harness/check_structure.py $tasks
~~~

Fix every ERROR before building containers.

## 2. Harbor oracle/NOP self-check

Requires Docker Desktop running and Harbor CLI 0.25.x. No model API key is needed:

~~~bash
uv run --no-active bash kit/harness/selfcheck.sh generated_tasks/*
~~~

The oracle baseline applies the reference solution and should score 1.0 with all feature and regression tests passing. The NOP baseline leaves the base implementation unchanged and should fail at least one feature test while keeping regression tests green.

## 3. Whole-submission completeness check

Offline; no Docker or model API key required:

~~~powershell
uv run --no-active python kit/harness/validate_submission.py .
~~~

This checks for task packages, package structure, likely leaked API keys/tokens, a valid pipeline_run.json with telemetry matching the submitted task IDs, pipeline source, a README, and a variation writeup. It is a completeness and hygiene check, not a score predictor or final judge.

For the recommended clean setup and one-command Windows validation, see [the project User Guide](../../docs/USER_GUIDE.md).
