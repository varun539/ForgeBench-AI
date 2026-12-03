# Original certified vs generated fail-to-pass coverage (phase 4B, item 3)

## Summary

| Task | Original certified F2P | Fixture F2P before this phase | Fixture F2P after this phase | Resolution |
| --- | ---: | ---: | ---: | --- |
| Prog placeholder | 24 | 24 | **24** | Already identical: same test file, byte for byte. |
| Command aliases | 54 | 10 | **54** | Fixture spec was a strict subset; certified spec + gold + suite reused verbatim. |
| Option constraints | 48 | 3 | **48** | Fixture implemented a *different* public API; certified contract restored. |

The generated packages are produced by the factory from `fixtures/<slug>/` (spec text,
gold sources, test sources). The comparison below is about those inputs and the
packages regenerated from them, not about hand-edited package files.

## Method

1. Extracted each certified package's test file by applying `tests/test_patch.diff`
   with `git apply` (exact bytes, no manual transcription).
2. Re-applied each certified `solution/patch.diff` to the pinned commit
   `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` and ran the certified suite:
   all F2P fail at base, all F2P and P2P pass with gold (`agent-work/phase4b-audit/certified-repro.json`).
3. Ran the *fixture* gold against the *certified* suite to test whether the two
   specifications actually describe the same behaviour.
4. Compared instruction text, gold behaviour and test assertions before reusing
   anything, as required when a specification differs.

## Finding 1 — Prog placeholder: no discrepancy

The fixture test file `fixtures/prog-placeholder/tests/test_outputs.py` is byte-identical
to the certified test file (626 lines). The certified manifest is 24 F2P + 7 P2P = 31
tests, and the fixture suite collects exactly those 31. Nothing was missing; the
reported 24/24 was already correct.

## Finding 2 — Command aliases: the fixture spec was a strict subset

The certified instruction (`Declarative Command Aliases for Click 8.5.1`, sections A–H)
requires far more than the fixture instruction:

| Certified requirement | Fixture instruction |
| --- | --- |
| `aliases` stored as an immutable tuple in declaration order | not specified |
| Reject bare strings, bytes, mappings, sets, generators, duplicates, empty, whitespace, leading-hyphen | only "non-empty without whitespace or leading dashes" |
| Registration validation for `Group.add_command` **and** `Group(commands=...)`, both mapping and sequence forms | not specified |
| Canonical identity is the registration key; canonical lookup before alias lookup; deterministic scan order | "canonical precedence" only |
| Atomic failed registration; old alias unreachable after canonical overwrite | not specified |
| `ctx.info_name`, `ctx.command_path`, `invoked_subcommand`, default-map and `auto_envvar_prefix` preserved | not specified |
| Nested groups, hidden, deprecated and `CommandCollection` behaviour | not specified |
| Explicit exclusions (no alias help sections, no completion entries, no `list_commands`/`to_info_dict` entries) | not specified |

Empirical check: the fixture gold passes **45 of 66** certified tests and fails 21.
The two specifications therefore do not describe the same feature, and merging tests
blindly would have produced a task whose gold does not satisfy its own tests.

Resolution: reuse the certified specification, gold and test suite verbatim, because
that material is independently validated and reproduces exactly (54/54 F2P pass with
gold, 0/54 at base, 12/12 P2P in both states). The fixture now collects 66 tests.

## Finding 3 — Option constraints: different public API, not lost coverage

The certified `pallets__click-0001-command-constraints` feature implements
`conflicts_with` / `requires` on `click.Option`, keyed by **parameter destination
names**, with declaration validation and transitive/circular `requires` handling.

The fixture implemented `mutually_exclusive=[...]` keyed by **command-line spellings**
— a different parameter name, different accepted values, different semantics.

Empirical check: the fixture gold passes **16 of 64** certified tests — exactly the 16
backward-compatibility tests that every Click feature passes — and fails all 48 F2P.
There is no behaviour overlap between the two specifications, so the 48 → 3 drop was
not a smaller test suite for the same feature; it was a different feature.

Resolution: restore the certified contract (spec text, gold, 48 F2P + 16 P2P suite).
Merging the two suites was rejected because it would mix two incompatible public APIs
into one task. The dropped `mutually_exclusive` variant is preserved in the freeze
snapshot (`agent-work/phase4b-freeze/fixtures-snapshot/option-constraints/`) and is not
shipped.

## Consequences for the final set

`option-required-together` remains excluded by `pipeline/task_selection.json` because it
overlaps `option-constraints`; restoring `requires`/`conflicts_with` does not re-create
that overlap because the excluded feature is not shipped.

`echo-styles` never had a certified counterpart, so there is no original count to
compare. Its fixture suite collects 12 tests of which 9 are fail-to-pass (3 are
backward-compatibility tests that pass at base). It is reported as-is rather than
inflated.

## Integrity

* Certified packages were never modified; their SHA-256 manifest is
  `agent-work/phase4b-freeze/certified-packages.sha256`.
* Pre-change fixture inputs: `agent-work/phase4b-freeze/fixtures-inputs.sha256`.
* Pre-change pipeline/tests/fixtures snapshot: `agent-work/phase4b-freeze/SNAPSHOT.sha256`.
