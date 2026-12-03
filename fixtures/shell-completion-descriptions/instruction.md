# FROZEN Specification — T005 `shell-completion-descriptions`

**Status:** FROZEN (independent test finalization)
**Baseline:** `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` (Click 8.5.1)
**Subsystem:** `click/types.py` (`Choice`), consumed by `click/shell_completion.py`
**Gold:** intentionally NOT implemented (out of scope for the test architect).

---

## 0. Specification review — material corrections to `REPLACEMENT_SPEC.md`

The original `REPLACEMENT_SPEC.md` was reviewed against the **actual baseline
source** and **executed** on a pristine checkout. Several of its claims are
false for this baseline and would have produced invalid (accidentally passing)
fail-to-pass tests. The frozen contract below corrects them.

| # | Original spec claim | Baseline reality (verified) | Correction |
|---|---------------------|-----------------------------|------------|
| C1 | "Zsh/Fish/PowerShell formatters must be changed to render `help`" | `ZshComplete`, `FishComplete`, `PowerShellComplete.format_completion` **already render `item.help`** at baseline (incl. `_` sentinel, `\n`/`\t` escaping). | Formatters are **not** part of the feature. They already work. No formatter F2P tests (they would pass at baseline). |
| C2 | "`Option.shell_complete` must handle `CompletionItem` with `help` from callbacks" | `Parameter.shell_complete` **already** returns custom-callback results and converts `list[str]` → `CompletionItem`. | Already present. Not part of the feature; protected by P2P only. |
| C3 | "`CompletionItem` enhancements (already exists, now used)" as a deliverable | `CompletionItem(value, type, help)` already exists and works. | Not a deliverable. |
| C4 | F2P manifest of ~20 tests across Choice + callbacks + all formatters | Only `Choice.completion_descriptions` is absent; the other ~16 would pass at baseline. | F2P reduced to the **genuinely absent** behaviour (12 tests), all verified to fail at baseline for the right reason. |
| C5 | `Choice` stores `self.choices = list(choices)` | Baseline stores `self.choices = tuple(choices)` and is generic over the choice value type. | Spec must not force `list`; the implementation keeps the existing `tuple`. Tests assert observable behaviour only. |
| C6 | Validation "keys must be subset of choices; values must be strings" with `ValueError`/`TypeError` | Not present at baseline (feature absent) — correct to specify. | Retained; error **messages** are part of the contract because tests match on them. |

**Net effect:** the feature is narrower and cleaner than the original spec
implied. The single genuinely novel capability is a declarative
`completion_descriptions` mapping on the built-in `Choice` type, plus
`Choice.shell_complete` populating `CompletionItem.help` from it.

---

## 1. Feature

`click.Choice` accepts an optional `completion_descriptions` mapping so that
value completions carry human-readable help text. The help flows through
Click's real completion infrastructure into the zsh / fish / PowerShell
payloads (the formatters already render `help`; bash does not, by design).

## 2. Public interface (frozen)

```python
click.Choice(
    choices,
    case_sensitive: bool = True,
    completion_descriptions: dict[str, str] | None = None,   # NEW
)
```

* `completion_descriptions` maps a choice value to a help string.
* Stored as `self.completion_descriptions` (empty dict when `None`/omitted).
* `Choice.shell_complete(ctx, param, incomplete)` returns
  `CompletionItem(value, help=<desc or None>)` for each choice matching the
  `incomplete` prefix, honouring `case_sensitive` exactly as the baseline does.

## 3. Required behaviour (frozen contract)

1. **Descriptions present:** each matching choice yields
   `CompletionItem(value, help=description)`.
2. **Filtering:** `incomplete`-prefix filtering is identical to baseline;
   only matching choices are returned, each with its own help.
3. **Partial subset:** choices without a description complete normally with
   `help is None`.
4. **Empty mapping:** `completion_descriptions={}` behaves like omission
   (`help is None`).
5. **Case-insensitive:** with `case_sensitive=False`, matching is
   case-insensitive and the matched item still carries its help.
6. **Invalid key:** a description key not in `choices` raises
   `ValueError` whose message contains `not in choices`, at `Choice`
   construction.
7. **Non-string value:** a non-`str` description value raises `TypeError`
   whose message contains `must be strings`, at `Choice` construction.
8. **End-to-end:** a `Choice` option with descriptions, completed through
   `ShellComplete.get_completions` + `format_completion`, produces zsh / fish
   / PowerShell output that contains the description text.

## 4. Backward compatibility (frozen)

* `Choice(choices)` / `Choice(choices, case_sensitive=...)` without the new
  parameter is unchanged (plain `CompletionItem(value)`, `help is None`).
* Existing `CompletionItem`, custom `shell_complete` callbacks, and all shell
  formatters are untouched.
* These behaviours already hold at baseline and are protected by the
  pass-to-pass manifest, **not** re-asserted as fail-to-pass.

## 5. Error handling (frozen)

* `ValueError` (message contains `not in choices`) for an unknown key.
* `TypeError` (message contains `must be strings`) for a non-string value.
* Both raised eagerly in `Choice.__init__`.

## 6. Source file to modify

| File | Change |
|------|--------|
| `src/click/types.py` | `Choice.__init__` accepts + validates `completion_descriptions`; `Choice.shell_complete` populates `CompletionItem.help`. |

`src/click/core.py` and `src/click/shell_completion.py` require **no** change
(their relevant behaviour already exists at baseline).

## 7. Out of scope (do not test as F2P)

Formatter help rendering, custom-callback `CompletionItem` handling,
`CompletionItem` metadata, bash formatter behaviour — all pre-existing.
