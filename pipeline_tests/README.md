# Pipeline unit tests

Offline test suite for the task-factory pipeline. Uses only the standard-library
`unittest` runner plus the project runtime dependencies (`httpx`, `pydantic`,
`claude-agent-sdk`); no model calls and no network are made.

## Exact command

Run from the submission root (the directory that contains `pipeline/`,
`pipeline_tests/`, `kit/` and `fixtures/`):

```
python -m unittest discover -s pipeline_tests -p "test_*.py" -v
```

On Windows PowerShell, set UTF-8 first so the organizer `check_structure.py`
glyphs print cleanly:

```
$env:PYTHONUTF8="1"
```

Expected result: `Ran 79 tests ... OK`.

## Requirements

- Python 3.12.
- The sibling `pipeline/`, `kit/harness/check_structure.py` and `fixtures/`
  directories must be present (they are part of the submission). `lint()` in
  `pipeline/validate.py` shells out to `kit/harness/check_structure.py`, and the
  deterministic-package tests read `fixtures/`.
- `scripts/bench_report.py` (shipped alongside) for `test_bench_report.py`.

## Note on `test_new_source_and_no_final_newline_in_base_patch`

This test previously errored on Windows. Root cause: `coding_common.save_draft`
wrote `patch.diff` in text mode, so on Windows the patch got CRLF line endings;
`git apply --check` then rejected the no-final-newline hunk ("patch does not
apply"). Fix: write the patch with `newline="\n"` (LF) so it is byte-identical
cross-platform. The assertion was not weakened; the genuine defect was fixed.