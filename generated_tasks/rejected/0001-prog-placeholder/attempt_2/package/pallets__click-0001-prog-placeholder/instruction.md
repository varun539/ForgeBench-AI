# Support %(prog)s in Command Help and Epilog

## Objective

Implement support for the `%(prog)s` placeholder in Click command help text and epilog text.

When Click renders a command's `--help` output, every occurrence of `%(prog)s` in the command's long help description and epilog must be replaced with the actual invocation path of that command.

## Expected behavior

For example:

    @click.command(help="Run %(prog)s --verbose for details.")
    def cli():
        pass

When invoked with the program name `mytool`, the help output should contain:

    Run mytool --verbose for details.

The implementation must also support:

1. Multiple occurrences of `%(prog)s` in the same text.
2. Custom executable names supplied at invocation time.
3. Nested commands, using the full invocation path of the nested command.
4. Substitution in both the long help description and epilog.
5. Help text and epilog that do not contain the placeholder.

## Compatibility requirements

- Preserve ordinary literal percent signs, such as `100%`.
- Do not interpret unrelated formatting tokens as Python format expressions.
- Unsupported placeholders must remain unchanged.
- Do not introduce new runtime dependencies.
- Do not change command parsing, option handling, or unrelated help formatting.
- Preserve existing Click behavior when the placeholder is absent.

## Scope

Implement the feature in the Click source code under `src/click/`.

Do not modify the test suite or weaken existing tests.

Do not modify the task verifier, task instructions, or reference solution to make tests pass.

## Completion criteria

The feature must work with real Click commands and command groups, preserve existing behavior, and pass the applicable upstream Click test suite.