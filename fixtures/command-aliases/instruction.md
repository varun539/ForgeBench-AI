# Declarative Command Aliases for Click 8.5.1

## Objective

Implement declarative command aliases for Click commands and groups.

Commands and groups must accept an `aliases` argument that declares the
additional names under which a registered command may be invoked. The
canonical identity of a command is its registration key in
`Group.commands`, not `Command.name` and not any alias.

Example:

```python
@click.group()
def cli():
    pass

@cli.command(aliases=["ls", "l"])
def list_items():
    pass
```

Both `tool ls` and `tool l` must invoke the canonical `list-items` command.

## Frozen core requirements

### A. Command alias declaration

- Accept `aliases` in `Command.__init__`.
- Store aliases as an immutable tuple, in declaration order.
- Support `@click.command`, `@click.group`, and direct construction.
- `None` and an empty sequence mean no aliases.
- Accept ordered sequences of strings.
- Reject bare strings, bytes, non-sequences, mappings, sets, generators,
  and invalid element types.
- Reject empty aliases, aliases containing whitespace, and aliases that
  start with a hyphen.
- Reject duplicate aliases within one declaration.

### B. Registration validation

- Handle `Group.add_command()`.
- Handle `Group(commands=...)` for both mappings and sequences.
- Preserve existing `Group` constructor behavior.
- Preserve dictionary mapping identity.
- Validate the prospective mapping without changing its behavior.
- Detect canonical/alias conflicts in both directions.
- Reject the same aliased command object under a second key in one group.
- Preserve legacy canonical-to-canonical overwrite behavior.
- Remove the old command's alias reachability after overwrite.
- Make failed registration atomic.

### C. Alias resolution

- Exact canonical lookup first.
- Exact alias lookup second.
- Scan registration order and declaration order deterministically.
- Preserve the existing token-normalization flow.
- Do not normalize declared alias values.
- Do not introduce registration-time normalization collision checks.

### D. Canonical context

Alias invocation must preserve:

- `ctx.info_name`
- `ctx.command_path`
- `ctx.parent.invoked_subcommand`
- default-map lookup by canonical key
- `auto_envvar_prefix`

Canonical identity must always come from the registration key. Never
mutate `Command.name`.

### E. Nested commands

- Nested group aliases must work.
- Leaf command aliases must work.
- Chained group segments must resolve aliases independently.
- Preserve existing nested-chain restrictions.

### F. Hidden and deprecated commands

- Hidden commands remain invocable by aliases.
- Existing hidden behavior is unchanged.
- Deprecated commands still emit the existing deprecation warning exactly
  once.

### G. CommandCollection

- Preserve source-alias resolution.
- Preserve the documented typed-info-name asymmetry.
- Do not add cross-source conflict detection or source canonicalization.

### H. Explicit exclusions

Do not implement any of the following:

- Alias help sections.
- Alias entries in parent help.
- Alias shell-completion entries.
- Aliases in `list_commands()`.
- Aliases in `to_info_dict()`.
- Alias entries in `NoSuchCommand` suggestions.

Do not modify these behaviors.

## Compatibility requirements

- Preserve ordinary Click behavior when no aliases are declared.
- Do not introduce new runtime dependencies.
- Do not change command parsing, option handling, or unrelated help
  formatting.
- Do not replace the repository with a different version; implement the
  feature against the pinned baseline.

## Scope

Implement the feature in the Click source code under `src/click/`.

Do not modify the test suite or weaken existing tests. Do not modify the
task verifier, task instructions, or reference solution to make tests
pass.

## Completion criteria

The feature must work with real Click commands and command groups, preserve
existing behavior, and pass the applicable upstream Click test suite.