# Echo Style Presets

## Objective

Implement support for named style presets in Click's echo and styling
functions. Instead of specifying individual ANSI codes (color, bold, etc.),
users can apply a named preset that combines multiple styles.

## Public interface

```python
click.style(text, fg=None, bg=None, bold=None, dim=None, underline=None,
            blink=None, reverse=None, reset=True, style=None)
click.secho(message, style=None, **kwargs)
```

The `style` parameter accepts a named preset string. Available presets:

- `"success"`: green text
- `"warning"`: yellow text
- `"error"`: red text
- `"info"`: blue text
- `"bold"`: bold text
- `"dim"`: dim text

When `style` is provided, individual `fg`/`bg`/bold/etc. parameters are
ignored (the preset takes full control).

## Required behavior

1. **Style presets work.** `click.style("text", style="success")` returns
   green-colored text.
2. **Preset overrides individual params.** If both `style` and `fg` are
   provided, the preset wins.
3. **Unknown style raises.** An unrecognized style name raises `ValueError`.
4. **Backward compatible.** Calls without `style` behave exactly as before.
5. **secho supports style.** `click.secho("text", style="error")` works.

## Examples

```python
import click

# Success message in green
click.echo(click.style("Done!", style="success"))

# Error message in red
click.echo(click.style("Failed", style="error"))

# Bold text
click.echo(click.style("Important", style="bold"))
```

## Acceptance criteria

- `click.style` accepts a `style` parameter with named presets.
- Presets produce the correct ANSI colors/styles.
- Unknown style names raise `ValueError`.
- `click.secho` supports the `style` parameter.
- Existing `click.style` calls without `style` are unchanged.
