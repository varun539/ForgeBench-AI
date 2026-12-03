# P2P selection: what changed and why (phase 4B, items 2 and 9)

## The problem with the old selector

`pipeline/select_p2p.py` used to:

1. pull function names out of the patch's hunk headers,
2. keep any test whose **function name contained one of those names as a substring**,
3. cap the survivors at 40.

Substring matching is not evidence. `test_styling` matched `style`; a patch touching
`Command` selected every test whose name happened to contain "command"; the 40-test cap
was the only thing keeping the manifest bounded, so the cap — not relevance — decided
what was selected. The cache was also broken: it compared the stored `test_ids` list
against a 16-character cache key, so it could never hit, and it ignored test source
changes entirely.

## The new algorithm

```
gold patch ──► changed symbols (AST diff of base vs patched files)
                         │
                         ▼
        package graph: imports, definitions, reference edges
                         │
                         ▼
   existing tests matched by resolved references, ranked in tiers
                         │
                         ▼
   exact pytest node IDs (parametrization expanded by --collect-only)
                         │
                         ▼
   baseline clone: 2 runs  ──►  gold clone: 1 run  ──►  manifest
```

### 1. Changed symbols (`pipeline/relevance.py:changed_symbols`)

The patch is applied to a scratch copy of the touched files and both versions are
parsed with `ast`. A definition is "changed" when its structural fingerprint differs.
Classes are compared on their header and class-level statements only, so adding one
method does not report the whole class as changed. Base content always comes from the
pinned commit (`git show <commit>:<path>`), never from the working tree — the shared
Click checkout carries an unrelated uncommitted change and reading it would describe
the wrong baseline.

### 2. Package graph (`pipeline/relevance.py:PackageGraph`)

Imports, definitions and referenced names of every module under `src/click` are
indexed. A name used in a test is resolved through real imports, including re-exports
(`click.option` → `click.decorators.option`) and package-relative imports
(`from .termui import style` inside `click/__init__.py` resolves to `click.termui`).

### 3. Ranking tiers (`pipeline/relevance.py:relevant_tests`)

| Tier | Meaning |
| ---: | --- |
| 0 | test references a definition this patch changes |
| 1 | test references the class that owns a changed method |
| 2 | test references a definition that calls or constructs the changed one (`click.command` → `Command.__init__`) |
| 3 | test references another public definition of a module this patch changes (the purely-additive case) |

Candidate files are bounded by the reviewed map in `pipeline/p2p_registry.json`
(changed module → test modules), by the feature spec's declared regression files, and
by any file with a tier-0 hit. Ordering: tier, then declared-file, then reviewed scope,
then number of matched symbols, then node ID. This is deterministic and every choice is
recorded.

### 4. Exact node IDs and harness representability

`pytest --collect-only` expands parametrized functions to exact IDs. Variants of one
function are capped at 3 (`P2P_MAX_VARIANTS_PER_TEST`) so a single heavily parametrized
test cannot fill the manifest.

IDs containing whitespace are excluded before execution. The organizer parser matches
`(PASSED|FAILED|...)\s+(\S+::\S+)` and `run_script.sh` splits file lists on whitespace,
so such an ID is truncated and can never match the manifest — it would silently count
as a failed regression test. This was found by a real oracle failure (`p2p_passed 19/20`)
on a package whose manifest contained `test_required_argument[  -False-  ]`.

### 5. Verification

* Baseline: a pristine clone at the pinned commit, the exact IDs run **twice**
  (`P2P_STABILITY_RUNS`); a test must pass both times or it is dropped as unstable.
* Gold: a second pristine clone with the gold patch applied; a test must pass there
  too.
* Overlap with fail-to-pass is forbidden and fails the task.
* No test is selected without a documented reason, and the manifest is re-checked for
  internal consistency (`manifest_is_consistent`) before it is written.

### 6. Cache

`results/p2p_cache/<namespace>/<key>.json` with separate `baseline` and `gold`
namespaces. The fingerprint contains base commit, sorted test IDs, SHA-256 of every
test file, SHA-256 of `pyproject.toml`/`setup.cfg`/`pytest.ini`/`tox.ini`/all
`conftest.py`, Python version and implementation, pytest version, platform, the exact
pytest arguments, and — for gold — the SHA-256 of the gold patch. A load checks
`schema`, `key` **and** the full fingerprint; any mismatch deletes the entry instead of
reusing it. Unknown or changed inputs therefore cannot produce stale results.

## What every selected test carries

`<attempt>/p2p_manifest.json` and `.md` record, per test: node ID, tier and label, the
reference found in the test and the symbol it resolved to, the hop distance, baseline
statuses for every run, gold status, the final decision and its reason. Rejected
candidates and IDs excluded before execution are recorded with their reasons, and the
manifest states the fail-to-pass overlap (must be "none").

## Behaviour on the shipped tasks

`p2p_manifest.json` for each accepted task lists 20 selected tests, each with a
reference-based reason, all passing twice at baseline and once with gold. No manifest
overlaps its fail-to-pass set. `evidence/phase4b/P2P_OVERLAP.md` is generated from the
regenerated packages.
