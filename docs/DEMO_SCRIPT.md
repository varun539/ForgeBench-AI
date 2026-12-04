# Demo Script — ForgeBench AI Track 1 (10 minutes)

**Team:** The Boys  
**Track:** Track 1 — Coding Task Factory  
**Repository:** `pallets/click` 8.5.1  
**Base commit:** `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`

This script is for the participant kit's 10-minute presentation + live-demo slot. The separate portal Demo Video Link can use an edited recording of the same real execution.

## 0:00–0:45 — Introduction and problem

**Show:** ForgeBench AI title, team name and repository.

**Say:**  
"We are Team The Boys, and this is ForgeBench AI. It is a command-line task factory that turns a pinned software repository into structured Harbor coding tasks. A reliable coding task needs more than a prompt: it needs an unambiguous specification, a reference implementation, feature tests, regression tests, a reproducible environment and grading logic."

## 0:45–1:30 — Architecture

**Show:** [Architecture document](ARCHITECTURE.md) and the pipeline diagram.

**Say:**  
"Our pipeline separates drafting from validation. It prepares the feature and test material, constructs reference and test patches, then checks package structure, patch applicability, feature behavior, regression behavior and mutation detection before accepting a task."

**Disclose:**  
"The final five submitted packages were materialized using our offline FixtureDraftProvider from previously certified fixture material. That final generation run made zero model API calls. The model-backed authoring path and coding-agent integrations are implemented but were not used for these five final packages."

## 1:30–3:00 — The five task capabilities

**Show:** `generated_tasks/` and [Variation strategy](VARIATION.md).

Briefly introduce:
1. Program-name placeholder substitution in command help and epilog.
2. Declarative command aliases.
3. Cross-option `requires` and `conflicts_with` constraints.
4. Named terminal output style presets.
5. Shell-completion descriptions for choices.

Explain that these cover different Click subsystems and behavioral shapes, rather than five rewordings of one feature.

## 3:00–5:00 — Live generation

**Show:** PowerShell terminal, Docker availability and the real generation command.

First confirm the environment:

```powershell
docker info --format '{{.ServerVersion}}'
harbor --version
```

From the ForgeBench AI repository root, run:

```powershell
$env:PYTHONUTF8 = "1"
uv run --no-active python -m pipeline.cli generate --n 1 --feature prog-placeholder --out ./demo-output --repo <PATH_TO_PINNED_CLICK_CLONE>
```

Replace `<PATH_TO_PINNED_CLICK_CLONE>` with the local Click checkout at the pinned base commit.

**Say:**  
"We are generating one task for the program-name placeholder feature. The pipeline writes it to a separate output directory, then validates it using the Harbor and Docker environment. This is the fixture-based path used in our submitted final generation, so it does not make model API calls."

Show the accepted task result and the corresponding `pipeline_run.json` output. Do not simulate terminal output or claim the run is instantaneous.

## 5:00–6:15 — Inspect the Harbor package

**Show:** the generated accepted task directory and these files:
- `instruction.md` — task specification.
- `task.toml` — Harbor metadata and baseline configuration.
- `environment/Dockerfile` — task container environment.
- `solution/patch.diff` and `solve.sh` — reference implementation.
- `tests/fail_to_pass.json` and `pass_to_pass.json` — feature and regression test manifests.
- `tests/grade.py` and `test.sh` — verifier grading entry.

Explain briefly how each component contributes to an executable, gradable task.

## 6:15–8:00 — Validation evidence

**Show:** [Final certification summary](../evidence/certification_final/summary.md) and, if useful, `summary.json`.

**Say:**  
"Our final certification records all five packages passing. Each package received oracle reward 1.0, NOP reward 0.0, and successful mutation detection. The pinned Click baseline suite reported 2,351 passing tests and zero failures. Our pipeline unit-test log records 79 passing tests."

Explain the baselines:
- Oracle applies the reference solution and should score 1.0.
- NOP leaves the base implementation unchanged and should score 0.0.
- Mutation deliberately breaks behavior to check that the feature tests detect the defect.

## 8:00–9:00 — Limitations and honest status

**Show:** [Results and validation status](../RESULTS.md) and `pipeline_run.json`.

State clearly:
- Final generation used fixture material and zero model calls.
- Model-backed generation and coding-agent integrations were not exercised for the final five packages.
- The 15-rollout benchmark was not run; hardness / resolve@k is not benchmarked.
- Validation was demonstrated on the pinned Click repository; cross-repository generalization is not established.

## 9:00–10:00 — Close and questions

**Show:** GitHub repository and closing title.

**Say:**  
"ForgeBench AI brings task specification, package generation and mechanical validation into one reproducible workflow. Our current evidence demonstrates five mechanically validated task packages on the pinned Click repository. Thank you."

## Optional slides

Slides are optional and limited to five by the participant submission instructions. Suggested structure:
1. Problem and ForgeBench AI.
2. Pipeline architecture.
3. Five task variations.
4. Harbor validation and evidence.
5. Limitations and next steps.

## Recording checklist

- Capture the real terminal execution.
- Make terminal text and task files readable at 1080p.
- Hide desktop notifications and personal information.
- Narrate clearly; no simulated results or fabricated benchmark claims.
- Preserve the fixture-based / zero-model-call disclosure.
- Keep the separate uploaded video consistent with the live-demo evidence.
