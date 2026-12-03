"""Independent acceptance tests for Click option constraints: requires and conflicts_with.

Contract: ``forgebench/click-option-constraints`` against Click 8.5.1
(commit ``cf19179e8e2fd54c601378cec9e0d21bb12b6fb1``).

Two disjoint classes of test live in this module.

F2P (fail-to-pass, feature tests)
    These exercise ``conflicts_with`` / ``requires``. On the untouched
    baseline they fail because Click 8.5.1 rejects the keywords outright
    (``TypeError: __init__() got an unexpected keyword argument``).

    A declaration-validation test must never pass on the baseline by
    accident. ``pytest.raises(TypeError)`` around ``conflicts_with="b"``
    would pass on the baseline for exactly the wrong reason: the baseline
    raises ``TypeError`` because it does not know the keyword at all, not
    because it rejected the value. Every declaration-validation test
    therefore first calls :func:`_require_constraint_support`, which
    constructs and runs a *valid* constraints-enabled command. If the
    feature is missing that call fails the test before the assertion under
    test is ever reached.

P2P (pass-to-pass, regression tests)
    These exercise only pre-existing Click 8.5.1 behavior: parameter
    parsing, required flags, environment variables, callbacks, defaults,
    type conversion and ``ParameterSource`` accounting. None of them
    declare a constraint, so they must pass on the baseline and remain
    unchanged once the feature lands.

No test depends on Task 001 (``%(prog)s`` interpolation) or Task 002
(declarative command aliases); those are separately certified tasks and are
not assumed to be present on this task's baseline.

Assertions deliberately constrain behavior, not error-message wording, with
two documented exceptions: Click's own pre-existing messages for missing and
unknown parameters, and the ``UsageError``-derived exit code 2.
"""

from __future__ import annotations

import pytest

import click
from click.core import ParameterSource
from click.testing import CliRunner

RUNNER = CliRunner()


# ─────────────────────────────────────────────────────────────────────────────
# Feature-presence probe
# ─────────────────────────────────────────────────────────────────────────────


def _require_constraint_support() -> None:
    """Assert the constraints feature exists, by using it successfully.

    Constructs a command that declares both ``conflicts_with`` and
    ``requires`` on a valid graph and invokes it in a state the contract
    says must succeed. On the baseline this raises ``TypeError`` from the
    unknown keyword, failing the caller for the right reason.
    """

    @click.command()
    @click.option("--alpha", conflicts_with=["beta"], requires=["gamma"])
    @click.option("--beta")
    @click.option("--gamma")
    def probe(alpha, beta, gamma):
        click.echo("ok")

    result = RUNNER.invoke(probe, ["--alpha", "1", "--gamma", "2"])

    assert result.exit_code == 0, (
        "a valid constraints-enabled command must run when its constraints "
        f"are satisfied; got exit_code={result.exit_code}, "
        f"exception={result.exception!r}, output={result.output!r}"
    )


def _names_option(output: str, long_name: str) -> bool:
    """True if ``output`` identifies the option, in either common spelling.

    Usage errors may name an option as ``--b`` or as ``'b'``; the contract
    fixes which failures must be reported, not how they are worded.
    """

    short = long_name.lstrip("-")
    return long_name in output or f"'{short}'" in output or f'"{short}"' in output


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# F2P — Declaration validation
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


def test_valid_conflicts_declaration_is_accepted():
    """A conflicts_with declaration on a real option is accepted and usable."""
    _require_constraint_support()

    @click.command()
    @click.option("--a", conflicts_with=["b"])
    @click.option("--b")
    def cmd(a, b):
        click.echo(f"a={a} b={b}")

    result = RUNNER.invoke(cmd, ["--a", "1"])

    assert result.exit_code == 0, result.output
    assert "a=1" in result.output


def test_valid_requires_declaration_is_accepted():
    """A requires declaration on a real option is accepted and usable."""
    _require_constraint_support()

    @click.command()
    @click.option("--a", requires=["b"])
    @click.option("--b")
    def cmd(a, b):
        click.echo(f"a={a} b={b}")

    result = RUNNER.invoke(cmd, ["--a", "1", "--b", "2"])

    assert result.exit_code == 0, result.output
    assert "a=1" in result.output and "b=2" in result.output


def test_tuple_declaration_is_accepted():
    """A tuple is an ordered sequence and is therefore accepted."""
    _require_constraint_support()

    @click.command()
    @click.option("--a", conflicts_with=("b",), requires=("c",))
    @click.option("--b")
    @click.option("--c")
    def cmd(a, b, c):
        click.echo("ran")

    result = RUNNER.invoke(cmd, ["--a", "1", "--c", "3"])

    assert result.exit_code == 0, result.output
    assert "ran" in result.output


def test_bare_string_conflicts_reference_rejected():
    """A bare string is rejected: iterating it would silently split characters."""
    _require_constraint_support()

    with pytest.raises(TypeError):

        @click.command()
        @click.option("--a", conflicts_with="b")
        @click.option("--b")
        def cmd(a, b):
            pass


def test_bare_string_requires_reference_rejected():
    """A bare string is rejected for requires for the same reason."""
    _require_constraint_support()

    with pytest.raises(TypeError):

        @click.command()
        @click.option("--a", requires="b")
        @click.option("--b")
        def cmd(a, b):
            pass


@pytest.mark.parametrize("bad", [{"b"}, {"b": 1}, frozenset({"b"})])
def test_unordered_container_rejected(bad):
    """Unordered containers are rejected so declaration order is well defined."""
    _require_constraint_support()

    with pytest.raises(TypeError):

        @click.command()
        @click.option("--a", conflicts_with=bad)
        @click.option("--b")
        def cmd(a, b):
            pass


@pytest.mark.parametrize("bad", [[1], [None], [b"b"], [("b",)]])
def test_non_string_element_rejected(bad):
    """Constraint targets must be destination-name strings."""
    _require_constraint_support()

    with pytest.raises(TypeError):

        @click.command()
        @click.option("--a", conflicts_with=bad)
        @click.option("--b")
        def cmd(a, b):
            pass


def test_self_reference_rejected():
    """An option may not conflict with itself."""
    _require_constraint_support()

    with pytest.raises(ValueError):

        @click.command()
        @click.option("--a", conflicts_with=["a"])
        def cmd(a):
            pass


def test_self_requirement_rejected():
    """An option may not require itself."""
    _require_constraint_support()

    with pytest.raises(ValueError):

        @click.command()
        @click.option("--a", requires=["a"])
        def cmd(a):
            pass


def test_unknown_destination_rejected():
    """A target that is not a parameter destination of the command is rejected."""
    _require_constraint_support()

    with pytest.raises(ValueError):

        @click.command()
        @click.option("--a", conflicts_with=["nonexistent"])
        @click.option("--b")
        def cmd(a, b):
            pass


def test_unknown_requires_destination_rejected():
    """requires rejects a target that is not a parameter destination."""
    _require_constraint_support()

    with pytest.raises(ValueError):

        @click.command()
        @click.option("--a", requires=["nonexistent"])
        @click.option("--b")
        def cmd(a, b):
            pass


def test_reference_to_argument_rejected():
    """A positional argument is not an option and may not be a constraint target."""
    _require_constraint_support()

    with pytest.raises(ValueError):

        @click.command()
        @click.argument("arg_val")
        @click.option("--a", conflicts_with=["arg_val"])
        def cmd(arg_val, a):
            pass


def test_references_resolve_against_destinations_not_option_names():
    """Constraint targets are parameter destinations, not option spellings."""
    _require_constraint_support()

    @click.command()
    @click.option("--a", "alpha", conflicts_with=["beta"])
    @click.option("--b", "beta")
    def ok_cmd(alpha, beta):
        click.echo("ran")

    assert RUNNER.invoke(ok_cmd, ["--a", "1", "--b", "2"]).exit_code == 2

    with pytest.raises(ValueError):

        @click.command()
        @click.option("--a", "alpha", conflicts_with=["a"])
        @click.option("--b", "beta")
        def bad_cmd(alpha, beta):
            pass


def test_reference_to_argument_in_requires_rejected():
    """requires likewise rejects positional-argument destinations."""
    _require_constraint_support()

    with pytest.raises(ValueError):

        @click.command()
        @click.argument("arg_val")
        @click.option("--a", requires=["arg_val"])
        def cmd(arg_val, a):
            pass


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# F2P — conflicts_with runtime semantics
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


def test_both_conflicting_options_is_a_usage_error():
    """Supplying both sides of a conflict fails with a usage error (exit 2)."""

    @click.command()
    @click.option("--a", conflicts_with=["b"])
    @click.option("--b")
    def cmd(a, b):
        click.echo("ran")

    result = RUNNER.invoke(cmd, ["--a", "1", "--b", "2"])

    assert result.exit_code == 2, result.output
    assert "Error:" in result.output
    assert "ran" not in result.output


@pytest.mark.parametrize("args", [["--a", "1"], ["--b", "2"], []])
def test_one_or_neither_conflicting_option_is_allowed(args):
    """A conflict only triggers when both sides are provided."""

    @click.command()
    @click.option("--a", conflicts_with=["b"])
    @click.option("--b")
    def cmd(a, b):
        click.echo("ran")

    result = RUNNER.invoke(cmd, args)

    assert result.exit_code == 0, result.output
    assert "ran" in result.output


def test_conflict_is_symmetric_and_order_independent():
    """Conflict detection does not depend on declaration or command-line order."""

    @click.command()
    @click.option("--a")
    @click.option("--b", conflicts_with=["a"])
    def cmd(a, b):
        click.echo("ran")

    forward = RUNNER.invoke(cmd, ["--a", "1", "--b", "2"])
    backward = RUNNER.invoke(cmd, ["--b", "2", "--a", "1"])

    assert forward.exit_code == 2, forward.output
    assert backward.exit_code == 2, backward.output
    assert "ran" not in forward.output
    assert "ran" not in backward.output


def test_conflict_with_multiple_targets():
    """A conflict list is honoured for every listed target."""

    @click.command()
    @click.option("--a", conflicts_with=["b", "c"])
    @click.option("--b")
    @click.option("--c")
    def cmd(a, b, c):
        click.echo("ran")

    with_b = RUNNER.invoke(cmd, ["--a", "1", "--b", "2"])
    with_c = RUNNER.invoke(cmd, ["--a", "1", "--c", "3"])
    alone = RUNNER.invoke(cmd, ["--a", "1"])

    assert with_b.exit_code == 2, with_b.output
    assert with_c.exit_code == 2, with_c.output
    assert alone.exit_code == 0, alone.output


def test_transitive_conflict_chain_is_detected():
    """Conflicts form a set of forbidden pairs; a third option does not mask them."""

    @click.command()
    @click.option("--a", conflicts_with=["b"])
    @click.option("--b", conflicts_with=["c"])
    @click.option("--c")
    def cmd(a, b, c):
        click.echo("ran")

    result = RUNNER.invoke(cmd, ["--a", "1", "--b", "2", "--c", "3"])

    assert result.exit_code == 2, result.output
    assert "ran" not in result.output


def test_duplicate_symmetric_declarations_are_consistent():
    """Declaring the same conflict from both sides still reports one usage error."""

    @click.command()
    @click.option("--a", conflicts_with=["b"])
    @click.option("--b", conflicts_with=["a"])
    def cmd(a, b):
        click.echo("ran")

    result = RUNNER.invoke(cmd, ["--a", "1", "--b", "2"])

    assert result.exit_code == 2, result.output
    assert "ran" not in result.output


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# F2P — requires runtime semantics
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


def test_requires_satisfied_allows_the_command():
    """All required companions provided: the command runs."""

    @click.command()
    @click.option("--a", requires=["b"])
    @click.option("--b")
    def cmd(a, b):
        click.echo("ran")

    result = RUNNER.invoke(cmd, ["--a", "1", "--b", "2"])

    assert result.exit_code == 0, result.output
    assert "ran" in result.output


def test_requires_missing_is_a_usage_error():
    """Supplying the trigger without its companion fails with exit code 2."""

    @click.command()
    @click.option("--a", requires=["b"])
    @click.option("--b")
    def cmd(a, b):
        click.echo("ran")

    result = RUNNER.invoke(cmd, ["--a", "1"])

    assert result.exit_code == 2, result.output
    assert "Error:" in result.output
    assert "ran" not in result.output


def test_requires_is_directional():
    """The companion may be supplied alone; only the declaring side triggers."""

    @click.command()
    @click.option("--a", requires=["b"])
    @click.option("--b")
    def cmd(a, b):
        click.echo("ran")

    result = RUNNER.invoke(cmd, ["--b", "2"])

    assert result.exit_code == 0, result.output
    assert "ran" in result.output


def test_requires_all_listed_companions_are_needed():
    """Every name in requires must be provided, not merely one of them."""

    @click.command()
    @click.option("--a", requires=["b", "c"])
    @click.option("--b")
    @click.option("--c")
    def cmd(a, b, c):
        click.echo("ran")

    partial = RUNNER.invoke(cmd, ["--a", "1", "--b", "2"])
    complete = RUNNER.invoke(cmd, ["--a", "1", "--b", "2", "--c", "3"])

    assert partial.exit_code == 2, partial.output
    assert complete.exit_code == 0, complete.output


def test_requires_chain_is_enforced_transitively():
    """If B requires C, providing A and B is not enough."""

    @click.command()
    @click.option("--a", requires=["b"])
    @click.option("--b", requires=["c"])
    @click.option("--c")
    def cmd(a, b, c):
        click.echo("ran")

    partial = RUNNER.invoke(cmd, ["--a", "1", "--b", "2"])
    complete = RUNNER.invoke(cmd, ["--a", "1", "--b", "2", "--c", "3"])

    assert partial.exit_code == 2, partial.output
    assert complete.exit_code == 0, complete.output


def test_circular_requires_terminates_with_a_usage_error():
    """A requires cycle must not hang or recurse forever; it reports exit 2."""

    @click.command()
    @click.option("--a", requires=["b"])
    @click.option("--b", requires=["a"])
    def cmd(a, b):
        click.echo("ran")

    partial = RUNNER.invoke(cmd, ["--a", "1"])
    complete = RUNNER.invoke(cmd, ["--a", "1", "--b", "2"])

    assert partial.exit_code == 2, partial.output
    assert "ran" not in partial.output
    assert complete.exit_code == 0, complete.output


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# F2P — interaction between the two constraint kinds
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


def test_both_constraints_on_one_option_are_honoured():
    """An option may carry conflicts_with and requires at the same time."""

    @click.command()
    @click.option("--a", conflicts_with=["b"], requires=["c"])
    @click.option("--b")
    @click.option("--c")
    def cmd(a, b, c):
        click.echo("ran")

    satisfied = RUNNER.invoke(cmd, ["--a", "1", "--c", "3"])
    conflict = RUNNER.invoke(cmd, ["--a", "1", "--b", "2", "--c", "3"])
    missing_require = RUNNER.invoke(cmd, ["--a", "1"])

    assert satisfied.exit_code == 0, satisfied.output
    assert conflict.exit_code == 2, conflict.output
    assert missing_require.exit_code == 2, missing_require.output


def test_conflict_is_reported_ahead_of_an_unmet_requirement():
    """When both a conflict and a missing companion exist, the conflict wins.

    The contract fixes evaluation order but not message wording, so this
    asserts the structural signal only: the failure names both conflicting
    options. An implementation that reported the missing companion instead
    would not name them.
    """

    @click.command()
    @click.option("--a", conflicts_with=["b"], requires=["c"])
    @click.option("--b")
    @click.option("--c")
    def cmd(a, b, c):
        click.echo("ran")

    result = RUNNER.invoke(cmd, ["--a", "1", "--b", "2"])

    assert result.exit_code == 2, result.output
    assert _names_option(result.output, "--a"), result.output
    assert _names_option(result.output, "--b"), result.output
    assert "ran" not in result.output


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# F2P — what counts as "provided" (ParameterSource semantics)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


def test_ordinary_default_does_not_satisfy_requires():
    """A value filled in from ``default=`` is not a provided value."""

    @click.command()
    @click.option("--a", requires=["b"])
    @click.option("--b", default="from_default")
    def cmd(a, b):
        click.echo("ran")

    result = RUNNER.invoke(cmd, ["--a", "1"])

    assert result.exit_code == 2, result.output
    assert "ran" not in result.output


def test_default_map_value_does_not_satisfy_requires():
    """A value filled in from ``ctx.default_map`` is not a provided value."""

    @click.command()
    @click.option("--a", requires=["b"])
    @click.option("--b")
    def cmd(a, b):
        click.echo("ran")

    result = RUNNER.invoke(cmd, ["--a", "1"], default_map={"b": "from_map"})

    assert result.exit_code == 2, result.output
    assert "ran" not in result.output


def test_default_value_does_not_trigger_a_conflict():
    """An option with a default does not conflict merely because it has a value."""

    @click.command()
    @click.option("--a", default="always")
    @click.option("--b", conflicts_with=["a"])
    def cmd(a, b):
        click.echo("ran")

    result = RUNNER.invoke(cmd, ["--b", "1"])

    assert result.exit_code == 0, result.output
    assert "ran" in result.output


def test_command_line_value_satisfies_requires():
    """A value from the command line is a provided value."""

    @click.command()
    @click.option("--a", requires=["b"])
    @click.option("--b")
    def cmd(a, b):
        click.echo("ran")

    absent = RUNNER.invoke(cmd, ["--a", "1"])
    present = RUNNER.invoke(cmd, ["--a", "1", "--b", "2"])

    assert absent.exit_code == 2, absent.output
    assert present.exit_code == 0, present.output


def test_environment_value_satisfies_requires():
    """A value from an environment variable is a provided value."""

    @click.command()
    @click.option("--a", requires=["b"], envvar="OPT_A")
    @click.option("--b", envvar="OPT_B")
    def cmd(a, b):
        click.echo("ran")

    result = RUNNER.invoke(cmd, [], env={"OPT_A": "1"})

    assert result.exit_code == 2, result.output
    assert "ran" not in result.output


def test_environment_value_counts_for_conflicts():
    """Two conflicting options supplied from the environment still conflict."""

    @click.command()
    @click.option("--a", conflicts_with=["b"], envvar="OPT_A")
    @click.option("--b", envvar="OPT_B")
    def cmd(a, b):
        click.echo("ran")

    result = RUNNER.invoke(cmd, [], env={"OPT_A": "1", "OPT_B": "2"})

    assert result.exit_code == 2, result.output
    assert "ran" not in result.output


def test_prompted_value_satisfies_requires():
    """A value collected by prompting is a provided value."""

    @click.command()
    @click.option("--a", prompt=True, requires=["b"])
    @click.option("--b")
    def cmd(a, b):
        click.echo("ran")

    result = RUNNER.invoke(cmd, [], input="typed\n")

    assert result.exit_code == 2, result.output
    assert "ran" not in result.output


def test_explicitly_provided_false_flag_counts_as_provided():
    """Presence, not truthiness, decides: an explicit ``--no-a`` still counts."""

    @click.command()
    @click.option("--a/--no-a", is_flag=True, default=False, requires=["b"])
    @click.option("--b")
    def cmd(a, b):
        click.echo(f"a={a}")

    result = RUNNER.invoke(cmd, ["--no-a"])

    assert result.exit_code == 2, result.output
    assert "a=" not in result.output


def test_absent_false_valued_flag_does_not_count_as_provided():
    """A flag left at its False default is not provided and triggers nothing."""

    @click.command()
    @click.option("--a/--no-a", is_flag=True, default=False, requires=["b"])
    @click.option("--b")
    def cmd(a, b):
        click.echo(f"a={a}")

    result = RUNNER.invoke(cmd, [])

    assert result.exit_code == 0, result.output
    assert "a=False" in result.output


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# F2P — validation timing and callback behavior
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


def test_command_callback_not_called_on_conflict():
    """Constraint validation runs before the command callback."""
    calls = []

    @click.command()
    @click.option("--a", conflicts_with=["b"])
    @click.option("--b")
    def cmd(a, b):
        calls.append("callback")
        click.echo("ran")

    result = RUNNER.invoke(cmd, ["--a", "1", "--b", "2"])

    assert result.exit_code == 2, result.output
    assert calls == []


def test_command_callback_not_called_on_unmet_require():
    """Constraint validation runs before the command callback for requires too."""
    calls = []

    @click.command()
    @click.option("--a", requires=["b"])
    @click.option("--b")
    def cmd(a, b):
        calls.append("callback")
        click.echo("ran")

    result = RUNNER.invoke(cmd, ["--a", "1"])

    assert result.exit_code == 2, result.output
    assert calls == []


def test_validation_sees_parameters_parsed_after_the_trigger():
    """Validation runs after all parameters are parsed, not incrementally.

    ``--b`` appears after ``--a`` on the command line; the requires check
    must still see it.
    """

    @click.command()
    @click.option("--a", requires=["b"])
    @click.option("--b")
    def cmd(a, b):
        click.echo("ran")

    result = RUNNER.invoke(cmd, ["--a", "1", "--b", "2"])

    assert result.exit_code == 0, result.output
    assert "ran" in result.output


def test_help_works_when_constraints_are_declared():
    """Declaring constraints must not break ``--help``."""

    @click.command()
    @click.option("--a", conflicts_with=["b"], requires=["c"])
    @click.option("--b")
    @click.option("--c")
    def cmd(a, b, c):
        """Command docstring."""
        pass

    result = RUNNER.invoke(cmd, ["--help"])

    assert result.exit_code == 0, result.output
    assert "Command docstring." in result.output


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# P2P — Commands without constraints must behave exactly as before
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


def test_plain_command_runs():
    """A command with ordinary options is unaffected."""

    @click.command()
    @click.option("--a", default="hello")
    @click.option("--b", is_flag=True)
    def cmd(a, b):
        click.echo(f"{a}:{b}")

    assert RUNNER.invoke(cmd, []).output == "hello:False\n"
    assert RUNNER.invoke(cmd, ["--a", "world", "--b"]).output == "world:True\n"


def test_required_option_missing_uses_click_error():
    """Pre-existing required=True behavior and message are preserved."""

    @click.command()
    @click.option("-m", "--message", required=True)
    def cmd(message):
        click.echo(message)

    result = RUNNER.invoke(cmd, [])

    assert result.exit_code == 2
    assert "Missing option '-m' / '--message'." in result.output


def test_required_multiple_option():
    """required=True combined with multiple=True is preserved."""

    @click.command()
    @click.option("-m", "--message", multiple=True, required=True)
    def cmd(message):
        click.echo("\n".join(message))

    ok = RUNNER.invoke(cmd, ["-m", "foo", "-mbar"])
    missing = RUNNER.invoke(cmd, [])

    assert ok.exit_code == 0, ok.output
    assert ok.output == "foo\nbar\n"
    assert missing.exit_code == 2
    assert "Missing option '-m' / '--message'." in missing.output


def test_counting_option_with_range():
    """count=True and IntRange conversion are preserved."""

    @click.command()
    @click.option("-v", count=True, type=click.IntRange(0, 3))
    def cli(v):
        click.echo(f"verbosity={v:d}")

    assert RUNNER.invoke(cli, ["-vvv"]).output == "verbosity=3\n"
    assert RUNNER.invoke(cli, []).output == "verbosity=0\n"
    assert RUNNER.invoke(cli, ["-vvvv"]).exit_code == 2


def test_multiple_option_repeated():
    """multiple=True collects every occurrence."""

    @click.command()
    @click.option("--f", multiple=True)
    def cmd(f):
        click.echo("|".join(f))

    result = RUNNER.invoke(cmd, ["--f", "a", "--f", "b"])

    assert result.exit_code == 0, result.output
    assert result.output == "a|b\n"


def test_multiple_envvar_splits_on_whitespace():
    """A multiple option reads a whitespace-separated environment variable."""

    @click.command()
    @click.option("--arg", multiple=True)
    def cmd(arg):
        click.echo("|".join(arg))

    result = RUNNER.invoke(
        cmd, [], auto_envvar_prefix="TEST", env={"TEST_ARG": "foo bar baz"}
    )

    assert result.exit_code == 0, result.output
    assert result.output == "foo|bar|baz\n"


def test_nargs_envvar_splits_on_whitespace():
    """A nargs=2 option reads two values from one environment variable."""

    @click.command()
    @click.option("--arg", nargs=2)
    def cmd(arg):
        click.echo("|".join(arg))

    result = RUNNER.invoke(
        cmd, [], auto_envvar_prefix="TEST", env={"TEST_ARG": "foo bar"}
    )

    assert result.exit_code == 0, result.output
    assert result.output == "foo|bar\n"


def test_boolean_flag_pair_default_and_explicit():
    """``--on/--off`` keeps its default and honours both spellings."""

    @click.command()
    @click.option("--on/--off", default=True)
    def cmd(on):
        click.echo(str(on))

    assert RUNNER.invoke(cmd, []).output == "True\n"
    assert RUNNER.invoke(cmd, ["--on"]).output == "True\n"
    assert RUNNER.invoke(cmd, ["--off"]).output == "False\n"


def test_type_conversion_int():
    """Type conversion of option values is preserved."""

    @click.command()
    @click.option("--n", type=int)
    def cmd(n):
        click.echo(f"{n!r}")

    ok = RUNNER.invoke(cmd, ["--n", "100"])
    bad = RUNNER.invoke(cmd, ["--n", "not-an-int"])

    assert ok.exit_code == 0, ok.output
    assert ok.output == "100\n"
    assert bad.exit_code == 2
    assert "is not a valid integer" in bad.output


def test_choice_option_rejects_invalid_value():
    """Choice validation is preserved."""

    @click.command()
    @click.option("--c", type=click.Choice(["red", "green"]))
    def cmd(c):
        click.echo(c)

    assert RUNNER.invoke(cmd, ["--c", "red"]).output == "red\n"
    assert RUNNER.invoke(cmd, ["--c", "blue"]).exit_code == 2


def test_parameter_callback_can_replace_the_value():
    """Option callbacks run and their return value replaces the parsed value."""

    def upper(ctx, param, value):
        return value.upper() if value else value

    @click.command()
    @click.option("--name", callback=upper)
    def cmd(name):
        click.echo(str(name))

    result = RUNNER.invoke(cmd, ["--name", "abc"])

    assert result.exit_code == 0, result.output
    assert result.output == "ABC\n"


def test_parameter_source_accounting_is_unchanged():
    """``get_parameter_source`` values that constraints rely on are preserved."""
    sources = {}

    @click.command()
    @click.option("--cli")
    @click.option("--env", envvar="SRC_ENV")
    @click.option("--opt-default", default="d")
    @click.pass_context
    def cmd(ctx, cli, env, opt_default):
        for name in ("cli", "env", "opt_default"):
            sources[name] = ctx.get_parameter_source(name)

    result = RUNNER.invoke(
        cmd, ["--cli", "x"], env={"SRC_ENV": "y"}, default_map={"opt_default": "m"}
    )

    assert result.exit_code == 0, result.output
    assert sources["cli"] is ParameterSource.COMMANDLINE
    assert sources["env"] is ParameterSource.ENVIRONMENT
    assert sources["opt_default"] is ParameterSource.DEFAULT_MAP


def test_default_applies_when_option_absent():
    """A declared default is used when the option is not supplied."""

    @click.command()
    @click.option("--name", default="world")
    def cmd(name):
        click.echo(name)

    assert RUNNER.invoke(cmd, []).output == "world\n"


def test_unknown_option_is_rejected():
    """Unknown options still produce Click's standard error."""

    @click.command()
    def cmd():
        pass

    result = RUNNER.invoke(cmd, ["--nope"])

    assert result.exit_code == 2
    assert "No such option '--nope'." in result.output


def test_help_output_is_unchanged():
    """Help output for a constraint-free command is unchanged."""

    @click.command(help="Run the command.")
    @click.option("--a", help="An option.")
    def cmd(a):
        pass

    result = RUNNER.invoke(cmd, ["--help"])

    assert result.exit_code == 0, result.output
    assert "Usage:" in result.output
    assert "Run the command." in result.output


def test_argument_and_option_mix():
    """Positional arguments and options continue to parse together."""

    @click.command()
    @click.argument("src")
    @click.option("--dest", default="out")
    def cmd(src, dest):
        click.echo(f"{src}->{dest}")

    assert RUNNER.invoke(cmd, ["in"]).output == "in->out\n"
    assert RUNNER.invoke(cmd, ["in", "--dest", "final"]).output == "in->final\n"
