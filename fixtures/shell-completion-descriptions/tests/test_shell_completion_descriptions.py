"""Independent feature tests for ``shell-completion-descriptions``.

Feature under test (T005): ``click.Choice`` accepts a ``completion_descriptions``
mapping so that value completions carry human-readable help text. The help text
must flow through Click's real completion infrastructure
(``ShellComplete.get_completions`` / ``format_completion``) into the
zsh / fish / PowerShell completion payloads.

Design constraints honoured by this file:

* Every test exercises *observable* completion behaviour through the public API
  (``Choice.shell_complete`` and the real ``ShellComplete`` formatters). No test
  asserts on private attributes or on the concrete implementation of the gold.
* Every test in this module is a genuine fail-to-pass test: at the pinned
  baseline ``cf19179e`` the ``completion_descriptions`` parameter does not exist,
  so each test fails because the feature is absent (never because of an
  unrelated error or an accidental pass).
* Backwards-compatibility behaviour that already exists at the baseline
  (plain ``Choice`` completion, ``CompletionItem`` metadata, custom callbacks,
  formatter help rendering) is *not* re-asserted here as fail-to-pass; it is
  protected by the pass-to-pass manifest instead.
"""

from __future__ import annotations

import pytest

import click
from click.shell_completion import (
    CompletionItem,
    FishComplete,
    PowerShellComplete,
    ShellComplete,
    ZshComplete,
)


def _completions(cli, args, incomplete):
    """Drive completion through Click's real infrastructure."""
    comp = ShellComplete(cli, {}, cli.name, "_CLICK_COMPLETE")
    return comp.get_completions(args, incomplete)


def _formatted(shell_cls, cli, args, incomplete):
    """Return the formatted completion payload a shell would receive."""
    comp = shell_cls(cli, {}, cli.name, "_CLICK_COMPLETE")
    items = comp.get_completions(args, incomplete)
    return "\n".join(comp.format_completion(item) for item in items)


# ---------------------------------------------------------------------------
# Choice.completion_descriptions -> shell_complete
# ---------------------------------------------------------------------------


class TestChoiceCompletionDescriptions:
    def test_choice_with_descriptions_shell_complete(self):
        choice = click.Choice(
            ["json", "yaml", "toml"],
            completion_descriptions={
                "json": "JavaScript Object Notation",
                "yaml": "YAML Ain't Markup Language",
                "toml": "Tom's Obvious Minimal Language",
            },
        )
        items = choice.shell_complete(None, None, "j")
        assert [i.value for i in items] == ["json"]
        assert items[0].help == "JavaScript Object Notation"

    def test_choice_descriptions_filtered_by_incomplete(self):
        choice = click.Choice(
            ["json", "yaml"],
            completion_descriptions={"json": "JSON", "yaml": "YAML"},
        )
        items = choice.shell_complete(None, None, "")
        assert [i.value for i in items] == ["json", "yaml"]
        assert [i.help for i in items] == ["JSON", "YAML"]

    def test_choice_descriptions_help_only_on_matched(self):
        choice = click.Choice(
            ["json", "yaml"],
            completion_descriptions={"json": "JSON", "yaml": "YAML"},
        )
        items = choice.shell_complete(None, None, "y")
        assert len(items) == 1
        assert items[0].value == "yaml"
        assert items[0].help == "YAML"

    def test_choice_descriptions_partial_subset(self):
        # Only some choices are described; the rest must still complete, with no help.
        choice = click.Choice(
            ["json", "yaml"],
            completion_descriptions={"json": "JSON"},
        )
        items = choice.shell_complete(None, None, "")
        by_value = {i.value: i.help for i in items}
        assert by_value == {"json": "JSON", "yaml": None}

    def test_choice_empty_descriptions_no_help(self):
        choice = click.Choice(["a", "b"], completion_descriptions={})
        items = choice.shell_complete(None, None, "a")
        assert [i.value for i in items] == ["a"]
        assert items[0].help is None

    def test_choice_descriptions_case_insensitive(self):
        choice = click.Choice(
            ["json", "yaml"],
            case_sensitive=False,
            completion_descriptions={"json": "JSON", "yaml": "YAML"},
        )
        items = choice.shell_complete(None, None, "J")
        assert [i.value for i in items] == ["json"]
        assert items[0].help == "JSON"

    def test_choice_invalid_description_key_raises(self):
        with pytest.raises(ValueError, match="not in choices"):
            click.Choice(["a"], completion_descriptions={"x": "X"})

    def test_choice_non_string_description_raises(self):
        with pytest.raises(TypeError, match="must be strings"):
            click.Choice(["a"], completion_descriptions={"a": 123})


# ---------------------------------------------------------------------------
# End-to-end: descriptions flow through the real shell formatters
# ---------------------------------------------------------------------------


class TestChoiceDescriptionsEndToEnd:
    def _cli(self):
        @click.command()
        @click.option(
            "--format",
            type=click.Choice(
                ["json", "yaml"],
                completion_descriptions={"json": "JSON", "yaml": "YAML"},
            ),
        )
        def cli(format):
            pass

        return cli

    def test_choice_descriptions_zsh_complete_output(self):
        out = _formatted(ZshComplete, self._cli(), ["--format"], "j")
        assert "json" in out
        assert "JSON" in out

    def test_choice_descriptions_fish_complete_output(self):
        out = _formatted(FishComplete, self._cli(), ["--format"], "j")
        assert "json" in out
        assert "JSON" in out

    def test_choice_descriptions_powershell_complete_output(self):
        out = _formatted(PowerShellComplete, self._cli(), ["--format"], "j")
        assert "json" in out
        assert "JSON" in out

    def test_choice_descriptions_via_get_completions(self):
        items = _completions(self._cli(), ["--format"], "y")
        assert len(items) == 1
        assert items[0].value == "yaml"
        assert items[0].help == "YAML"
        # The item is a real CompletionItem carrying the description.
        assert isinstance(items[0], CompletionItem)
