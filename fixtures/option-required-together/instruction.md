# Required-Together Option Constraints

## Objective

Implement support for required-together option constraints in Click.
When options are declared as required-together, using one without the
others raises a usage error. This is the inverse of mutually exclusive
constraints.

## Public interface

```python
click.Option(..., required_together=["--other-opt", ...])
```

The `required_together` parameter accepts a list of option name strings.
When one of the required-together options is used on the command line,
all others in the group must also be present.

## Required behavior

1. **Required together.** If `--opt-a` and `--opt-b` are declared required
   together, using `--opt-a` without `--opt-b` raises `UsageError`.
2. **All present is fine.** Using all required-together options together
   works normally.
3. **None present is fine.** Using none of the required-together options
   works normally.
4. **Clear error message.** The error message names the missing options.
5. **Backward compatible.** Options without `required_together` behave
   exactly as before.

## Examples

```python
import click
from click.testing import CliRunner

@click.command()
@click.option("--opt-a", required_together=["--opt-b"])
@click.option("--opt-b", required_together=["--opt-a"])
def cli(opt_a, opt_b):
    pass

runner = CliRunner()
result = runner.invoke(cli, [])
assert result.exit_code == 0
result = runner.invoke(cli, ["--opt-a", "--opt-b"])
assert result.exit_code == 0
result = runner.invoke(cli, ["--opt-a"])
assert result.exit_code != 0
assert "required" in result.output.lower()
```

## Acceptance criteria

- `click.Option` accepts a `required_together` parameter.
- Using one required-together option without the others raises `UsageError`.
- Using all required-together options together works normally.
- Using none of the required-together options works normally.
- Error message names the missing options.
