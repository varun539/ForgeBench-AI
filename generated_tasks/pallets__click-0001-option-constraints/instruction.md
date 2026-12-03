# Declarative Option Constraints for Click 8.5.1

## Objective

Implement two declarative option parameters, `conflicts_with` and `requires`,
for `click.Option` against the pinned Click 8.5.1 baseline
(`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`).

```python
@click.command()
@click.option("--alpha", conflicts_with=["beta"], requires=["gamma"])
@click.option("--beta")
@click.option("--gamma")
def cmd(alpha, beta, gamma):
    ...
```

Constraint targets are **parameter destination names** (`Option.name`), not
command-line spellings.

## A. `conflicts_with`

- Supplying both options raises a `click.UsageError` (exit code 2).
- Supplying one or neither option is allowed.
- Relationships are symmetric even when only one side declares the other.
- Declaration and command-line order do not affect the result.
- Multiple targets are supported.
- Duplicate symmetric declarations behave consistently.

## B. `requires`

- Supplying the declaring option without every required companion raises a
  `click.UsageError`.
- Supplying both options succeeds; supplying the companion alone succeeds.
- Requirements are directional and every listed companion is required.
- Chains are enforced transitively.
- Circular requirements must terminate safely.

## C. Declaration validation

Accept ordered lists and tuples of strings. Reject:

- Bare strings and bytes, mappings and unordered collections, non-string
  elements (`TypeError`).
- Empty or whitespace-only names, duplicate names, self-references, unknown
  destinations, positional-argument destinations, and ambiguous duplicate
  destinations (`ValueError`).

`None` or an absent declaration means no constraint. Cross-option reference
validation must run once the complete command parameter list is available,
not inside an individual `Option` constructor.

## D. Presence semantics

Use Click's parameter source tracking. A parameter counts as explicitly
supplied only when its source is more explicit than
`ParameterSource.DEFAULT_MAP`. Command-line, environment, and prompted values
count; ordinary defaults and `default_map` values do not. An explicitly
provided false-valued flag counts; an absent flag does not. Never use
`bool(value)` to decide presence.

## E. Validation timing

Validate after all parameters are parsed and their sources are recorded, but
before the command callback executes. A violation must prevent the callback
from running. When both a conflict and an unmet requirement exist, the
conflict takes precedence.

## F. Compatibility

- Preserve behavior for commands without constraints.
- Preserve parsing, type conversion, callbacks, defaults, environment
  variables, prompts, required options, and help output.
- Do not add unrelated features (no aliases, option groups, or response
  files) and do not depend on other ForgeBench tasks.
- Do not replace the repository with a different Click version.
- Do not modify the test suite, verifier, instructions, or reference
  solution to make tests pass.

## Completion criteria

The frozen suite under `tests/` must pass completely, and the relevant
upstream Click test suite must remain green.
