# Phase 4B — P2P correctness and final task quality

Date: 2026-12-01. Workspace: `C:\Users\VARUN\Innodata-Hackathon`.
Machine evidence: `evidence/phase4b/`. Raw run artifacts: `agent-work/phase4b-run/`.

## 1. Freeze of prior work

| Artifact | Location |
| --- | --- |
| Git status of both Click checkouts (workspace root is not a git repo) | `agent-work/phase4b-freeze/GIT_STATUS.txt` |
| SHA-256 of all five fixture inputs **before** any edit | `agent-work/phase4b-freeze/fixtures-inputs.sha256` |
| SHA-256 of the three certified packages | `agent-work/phase4b-freeze/certified-packages.sha256` |
| Copies of fixtures, certified packages, pipeline and tests | `agent-work/phase4b-freeze/*-snapshot/` |
| Checksum of every snapshot file | `agent-work/phase4b-freeze/SNAPSHOT.sha256` |

`repositories/click` was already dirty (`M src/click/core.py`, an earlier task's
implementation) and was left untouched; `agent-work/phase4b-worktree` (clean, detached
at `cf19179`) was used as the pristine reference. The shared Click repository was not reset.

## 2. P2P selection replaced

Substring matching against test function names is gone. Selection is now:
AST-diff of the gold patch → package symbol graph (imports, re-exports, call edges) →
tests matched by *resolved references* in four tiers → exact collected node IDs →
two baseline runs + one gold run → manifest with a reason per test.

Details: `evidence/phase4b/P2P_SELECTION.md`. Implementation:
`pipeline/relevance.py` (new) and the rewritten `pipeline/select_p2p.py`.

Cache key = SHA-256 over base commit, sorted test IDs, per-test-file checksums,
`pyproject.toml`/`setup.cfg`/`pytest.ini`/`tox.ini`/all `conftest.py` checksums, Python
version/implementation, pytest version, platform, exact pytest arguments and (gold) the
gold patch checksum. A stale entry is deleted on load, never reused. The previous cache
compared a stored ID list against a 16-character key and could never hit.

Two defects were found and fixed by execution rather than inspection:

* parametrized node IDs were not expanded, so most selections were `NOT_RUN`
  (fixed with `pytest --collect-only` and exact-ID expansion);
* IDs whose parametrization contains whitespace are truncated by the organizer parser
  (`(\S+::\S+)`) and scored as failures. A real oracle run returned `p2p_passed 19/20`
  because of `test_required_argument[  -False-  ]`. Such IDs are now excluded before
  execution and the factory rejects any manifest containing them.

## 3. Original certified vs generated F2P

| Task | Certified F2P | Before | After |
| --- | ---: | ---: | ---: |
| Prog placeholder | 24 | 24 | **24** |
| Command aliases | 54 | 10 | **54** |
| Option constraints | 48 | 3 | **48** |
| Echo styles (no certified original) | – | 9 | 9 |

Every difference was investigated; full reasoning and the evidence for each finding is
in `evidence/phase4b/F2P_COMPARISON.md`. In short: prog-placeholder was already
byte-identical; command-aliases was a strict subset spec whose gold failed 21 of 66
certified tests; option-constraints was a *different public API* whose gold passed only
the 16 backward-compatibility tests. Certified material was reused only where the
specification matched, and both fixtures were rebuilt from the certified spec + gold +
suite after verifying the certified packages reproduce exactly (F2P fail at base, all
pass with gold, P2P pass in both states).

## 4. Duplicate task removed from final selection

`pipeline/task_selection.json` is the configurable selection input:
`included` = prog-placeholder, command-aliases, option-constraints, echo-styles;
`excluded` = option-required-together with the audit reason; `replacement: null` plus
`reserved_slots: 1`. Set `replacement` to a reviewed fixture slug to insert it —
no factory change needed. The excluded fixture and its history are untouched. The
factory refuses a selection where a slug is both included and excluded.

## 5. Mutation testing corrected

`mutation_check` previously wrote an **empty** gold patch — that is the NOP baseline, so
it only re-proved that a task scores 0 without a solution. `pipeline/mutation.py` now
materializes the gold, picks a definition the patch actually changes, applies a
behaviour-breaking edit (remove a raised error, invert a branch test, or drop a return
value), re-diffs it against the pinned base and runs the package's own feature tests
against the mutant **in an isolated copy**. Detection requires the fail-to-pass tests to
fail. NOP and mutation evidence are separate fields in `ValidationResult`
(`nop_reward` vs `mutation`), and the original package is never modified
(`gold_restored: true`).

Certified results (from `evidence/phase4b/certification/*/validation.json`):

| task | mutation | where | mutant F2P | mutant P2P |
| --- | --- | --- | ---: | ---: |
| pallets__click-0001-prog-placeholder | invert_condition | `Command.format_help_text` (core.py:1280) | 0 / 24 | 20 / 20 |
| pallets__click-0002-command-aliases | remove_raise | `Command.__init__` (core.py:1087) | 0 / 54 | 20 / 20 |
| pallets__click-0003-option-constraints | remove_raise | `_validate_parameter_constraint_declarations` (core.py:985) | 0 / 48 | 20 / 20 |
| pallets__click-0004-echo-styles | remove_raise | `style` (termui.py:750) | 0 / 9 | 20 / 20 |

Every mutant breaks all feature tests while leaving the regression set intact — the
tests bite, and they bite the feature rather than unrelated behaviour.

## 6. Telemetry persistence

`pipeline/telemetry.py` now: defaults unknown token counts to `null` (not `0`), keeps
raw provider counters in `provider_usage`, records `usage_notes` when a provider reports
nothing, keeps `rejected_attempts`, and merges by `instance_id` through a temporary file
renamed into place. Regression tests (`tests/test_telemetry.py`, all passing) prove:
first run writes A; second appends B without losing A; third updates A in place without
duplication; rejected attempts stay auditable; a failed write leaves the previous
document byte-identical with no `.tmp` left behind; provider usage is preserved and
summed; unreported usage stays `null`.

`pipeline/generate.py` no longer does `usage.get("n_input_tokens", 0)` — a missing
counter is recorded as unknown with a note, not fabricated as zero.

## 7. Factory gates

`pipeline/factory.py` rejects a task when any of the following holds (each raises and
the attempt is preserved with its error):

* baseline suite unhealthy (full existing suite run once per factory run: 2357 passed);
* no fail-to-pass ids derived by execution (`generate.generate_draft`);
* no pass-to-pass ids collected → `gate: no pass-to-pass regression tests were collected`;
* a P2P test fails at baseline or is unstable (dropped from selection; empty manifest rejects);
* a P2P id overlaps fail-to-pass (`select_p2p` raises, manifest preserved);
* gold patch does not apply (`relevance.PatchError` → task rejected);
* gold and test patches edit the same file (`manifest_gates`);
* fail-to-pass or pass-to-pass manifest missing/empty, or contains an unparseable id;
* structure lint fails;
* oracle ≠ 1.0, nop ≠ 0.0, or the mutation is not detected.

Infrastructure failures stay `infra_error` and are never converted into rewards.
The duplicated feature/provider block in the old factory (features assigned twice, then
re-filtered) was removed.

## 8. Docker / Harbor

The Docker daemon **was available** during this phase (`29.9.3`, Harbor `0.25.0`), so
full certification was executed rather than deferred. `scripts/certify.py` is the
ready-to-run command; it exits 2 with an explicit message when Docker or Harbor is
missing, so a stopped daemon can never be reported as validation.

```bash
# full Harbor certification of the four shipped packages (evidence preserved)
python scripts/certify.py --tasks generated_tasks/phase4b/* --require-count 4 \
  --out evidence/phase4b/certification
```

Result (`evidence/phase4b/certification/summary.md`):

| task | oracle | nop | mutation | result |
| --- | --- | --- | --- | --- |
| pallets__click-0001-prog-placeholder | 1.0 | 0.0 | True | PASS |
| pallets__click-0002-command-aliases | 1.0 | 0.0 | True | PASS |
| pallets__click-0003-option-constraints | 1.0 | 0.0 | True | PASS |
| pallets__click-0004-echo-styles | 1.0 | 0.0 | True | PASS |

## 9. Deliverables

1. **P2P algorithm changes** — `pipeline/relevance.py`, `pipeline/select_p2p.py`,
   `pipeline/p2p_registry.json`; rationale in `evidence/phase4b/P2P_SELECTION.md`.
2. **Exact P2P manifests and overlap report** — `evidence/phase4b/P2P_OVERLAP.md`
   (20 tests per task, each with tier + resolved reference; overlap with F2P: none).
   Raw per-attempt manifests: `agent-work/phase4b-run/factory3/rejected/*/attempt_1/p2p_manifest.{json,md}`.
3. **Original-vs-generated F2P comparison** — `evidence/phase4b/F2P_COMPARISON.md`.
4. **Improved feature test coverage** — fixtures rebuilt from validated material;
   F2P per task 24 / 54 / 48 / 9 (was 24 / 10 / 3 / 9).
5. **Mutation testing evidence** — section 5 above, `evidence/phase4b/certification/*/validation.json`.
6. **Telemetry regression results** — `tests/test_telemetry.py` (7 tests, passing).
7. **Updated factory** — `pipeline/factory.py`, `pipeline/validate.py`,
   `pipeline/mutation.py`, `pipeline/task_selection.json`.
8. **Unit-test results** — `python -m pytest tests -q`: **75 passed, 1 failed**.
   The failure is pre-existing and unrelated: `test_coding_agents.py::
   test_new_source_and_no_final_newline_in_base_patch` also fails on the frozen
   pre-phase-4B snapshot (`agent-work/phase4b-freeze/verify-baseline`), because
   `git apply --check` rejects a patch for a file without a trailing newline on this
   Windows environment.
9. **Ready-to-run Harbor certification command** — section 8.
10. **Changed files and checksums** — `evidence/phase4b/CHANGED_FILES.sha256`.

## Shipped packages

`generated_tasks/phase4b/` (also `agent-work/phase4b-run/factory3/accepted/`):

```
pallets__click-0001-prog-placeholder
pallets__click-0002-command-aliases
pallets__click-0003-option-constraints
pallets__click-0004-echo-styles
```

Four of five slots are filled. The fifth is the reserved replacement slot: choose the
feature after the independent audit, add its fixture, set `replacement` in
`pipeline/task_selection.json` and rerun the factory plus `scripts/certify.py`.
No package was hand-edited after generation; the fixtures are inputs and every package
was regenerated by the factory.

## Known limitations

* Telemetry for these packages reports `model: fixture/reused-certified-material` and
  `null` token counts, because the packages reuse validated fixture material and no
  model call occurred. This is intentional and not a usage claim.
* `echo-styles` has no certified counterpart; its F2P count (9) is what the fixture
  suite yields and was not inflated.
* The benchmark rollout count (k=3 vs k=5) is still unresolved; no benchmark was run.
* One pre-existing unit-test failure described above.
