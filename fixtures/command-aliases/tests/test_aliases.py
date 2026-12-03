"""Independent acceptance tests for declarative command aliases.

Contract: ``forgebench/click-command-aliases`` (Click 8.5.1, frozen core scope).
The feature must be implemented in ``src/click``. Tests that declare aliases
fail on the pinned baseline because ``aliases`` is not accepted; tests that do
not declare aliases are backward-compatibility regressions.

Tests deliberately assert only behavior that the frozen contract specifies.
"""

import pytest

import click
from click.testing import CliRunner

RUNNER = CliRunner()


def run(cli, args, **kwargs):
    return RUNNER.invoke(cli, args, **kwargs)


def require_alias_support():
    """Fail non-vacuously when the alias API is absent.

    Every test that asserts an invalid-input rejection calls this first, so a
    bare baseline ``TypeError`` for the unknown ``aliases`` keyword cannot be
    mistaken for the contract's validation.
    """
    cmd = click.Command("_probe", aliases=["_probe_alias"])
    assert cmd.aliases == ("_probe_alias",)
    assert isinstance(cmd.aliases, tuple)


# ---------------------------------------------------------------------------
# A. Declaration
# ---------------------------------------------------------------------------


def test_command_aliases_default_to_empty_tuple():
    assert click.Command("plain").aliases == ()


def test_aliases_are_stored_as_an_immutable_tuple_in_declaration_order():
    require_alias_support()
    cmd = click.Command("serve", aliases=["s", "srv"])
    assert cmd.aliases == ("s", "srv")
    assert isinstance(cmd.aliases, tuple)
    assert click.Command("serve", aliases=("s",)).aliases == ("s",)

    with pytest.raises(TypeError):
        cmd.aliases[0] = "other"


def test_none_and_empty_sequences_mean_no_aliases():
    require_alias_support()
    assert click.Command("plain", aliases=None).aliases == ()
    assert click.Command("plain", aliases=[]).aliases == ()
    assert click.Command("plain", aliases=()).aliases == ()

    @click.group()
    def cli():
        pass

    @cli.command(aliases=[])
    def plain():
        click.echo("plain")

    assert run(cli, ["plain"]).output == "plain\n"


def test_direct_command_construction_with_aliases():
    require_alias_support()
    calls = []
    cmd = click.Command("serve", aliases=["s"], callback=lambda: calls.append("serve"))
    cli = click.Group("cli")
    cli.add_command(cmd)

    result = run(cli, ["s"])

    assert result.exit_code == 0, result.output
    assert calls == ["serve"]
    assert cmd.name == "serve"


def test_command_decorator_declares_aliases():
    require_alias_support()

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["hi"])
    def hello():
        click.echo("hello")

    result = run(cli, ["hi"])

    assert result.exit_code == 0, result.output
    assert result.output == "hello\n"


def test_group_decorators_declare_aliases():
    require_alias_support()

    @click.group()
    def cli():
        pass

    @cli.group(aliases=["adm"])
    def admin():
        pass

    @admin.command(aliases=["ls"])
    def list_items():
        click.echo("items")

    @click.group(aliases=["cfg"])
    def config():
        pass

    @config.command()
    def show():
        click.echo("cfg")

    cli.add_command(config)

    assert run(cli, ["adm", "ls"]).output == "items\n"
    assert run(cli, ["cfg", "show"]).output == "cfg\n"


def test_multiple_aliases_all_dispatch_the_same_command():
    require_alias_support()

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["li", "ls"])
    def list_items():
        click.echo("items")

    for name in ("list-items", "li", "ls"):
        result = run(cli, [name])
        assert result.exit_code == 0, result.output
        assert result.output == "items\n"


def test_canonical_invocation_after_alias_declaration():
    require_alias_support()

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["s"])
    def serve():
        click.echo("served")

    result = run(cli, ["serve"])

    assert result.exit_code == 0, result.output
    assert result.output == "served\n"


# ---------------------------------------------------------------------------
# B. Alias syntax validation
# ---------------------------------------------------------------------------


def test_bare_string_aliases_are_rejected():
    require_alias_support()
    with pytest.raises(TypeError):
        click.Command("serve", aliases="s")


def test_non_sequence_aliases_are_rejected():
    require_alias_support()
    with pytest.raises(TypeError):
        click.Command("serve", aliases=123)


def test_non_string_alias_elements_are_rejected():
    require_alias_support()
    for value in (1, None, b"s", ("s",)):
        with pytest.raises(TypeError):
            click.Command("serve", aliases=["valid", value])


def test_empty_alias_is_rejected():
    require_alias_support()
    for aliases in ([""], ["s", ""]):
        with pytest.raises(ValueError):
            click.Command("serve", aliases=aliases)


def test_whitespace_in_alias_is_rejected():
    require_alias_support()
    for alias in ("a b", "a\tb", " a", "a ", "a\nb"):
        with pytest.raises(ValueError):
            click.Command("serve", aliases=[alias])


def test_option_like_alias_is_rejected():
    require_alias_support()
    for alias in ("-s", "--serve", "-"):
        with pytest.raises(ValueError):
            click.Command("serve", aliases=[alias])


def test_duplicate_alias_in_one_declaration_is_rejected():
    require_alias_support()
    for aliases in (["s", "s"], ["s", "srv", "s"]):
        with pytest.raises(ValueError):
            click.Command("serve", aliases=aliases)


# ---------------------------------------------------------------------------
# C/D. Canonical identity and registration conflicts
# ---------------------------------------------------------------------------


def test_alias_equal_to_own_registration_key_is_rejected_by_add_command():
    require_alias_support()
    cli = click.Group("cli")
    with pytest.raises(ValueError):
        cli.add_command(click.Command("serve", aliases=["serve"]))
    assert list(cli.commands) == []


def test_alias_equal_to_own_registration_key_is_rejected_by_group_constructor():
    require_alias_support()
    with pytest.raises(ValueError):
        click.Group("cli", commands=[click.Command("serve", aliases=["serve"])])

    with pytest.raises(ValueError):
        click.Group(
            "cli", commands={"serve": click.Command("internal", aliases=["serve"])}
        )


def test_alias_equal_to_renamed_registration_key_is_rejected():
    require_alias_support()
    cli = click.Group("cli")
    cmd = click.Command("internal", aliases=["list"])
    with pytest.raises(ValueError):
        cli.add_command(cmd, name="list")
    assert list(cli.commands) == []


def test_alias_colliding_with_another_canonical_key_is_rejected():
    require_alias_support()
    cli = click.Group("cli")
    cli.add_command(click.Command("alpha", callback=lambda: click.echo("alpha")))

    with pytest.raises(ValueError):
        cli.add_command(click.Command("beta", aliases=["alpha"]))

    assert list(cli.commands) == ["alpha"]
    assert run(cli, ["alpha"]).output == "alpha\n"


def test_alias_colliding_with_another_alias_is_rejected():
    require_alias_support()
    cli = click.Group("cli")
    cli.add_command(click.Command("alpha", aliases=["x"]))
    before = dict(cli.commands)

    with pytest.raises(ValueError):
        cli.add_command(click.Command("beta", aliases=["x"]))

    assert cli.commands == before
    assert list(cli.commands) == ["alpha"]


def test_new_canonical_key_colliding_with_an_existing_alias_is_rejected():
    require_alias_support()
    cli = click.Group("cli")
    cli.add_command(
        click.Command("alpha", aliases=["beta"], callback=lambda: click.echo("alpha"))
    )

    with pytest.raises(ValueError):
        cli.add_command(click.Command("beta"))

    assert list(cli.commands) == ["alpha"]
    # The alias still belongs to alpha after the rejected registration.
    assert run(cli, ["beta"]).output == "alpha\n"


def test_rejected_registration_is_atomic():
    require_alias_support()
    cli = click.Group("cli")
    existing = click.Command(
        "serve", aliases=["s"], callback=lambda: click.echo("served")
    )
    cli.add_command(existing)
    before = dict(cli.commands)

    with pytest.raises(ValueError):
        cli.add_command(click.Command("other", aliases=["serve"]))

    assert cli.commands == before
    assert cli.commands["serve"] is existing
    assert run(cli, ["s"]).output == "served\n"

    rejected = run(cli, ["other"])
    assert rejected.exit_code == 2
    assert "No such command 'other'." in rejected.output


def test_canonical_overwrite_stays_silent_and_drops_replaced_aliases():
    require_alias_support()
    cli = click.Group("cli")
    cli.add_command(
        click.Command("serve", aliases=["s"], callback=lambda: click.echo("old"))
    )
    replacement = click.Command("serve", callback=lambda: click.echo("new"))

    cli.add_command(replacement)

    assert cli.commands["serve"] is replacement
    assert run(cli, ["serve"]).output == "new\n"

    result = run(cli, ["s"])
    assert result.exit_code == 2
    assert "No such command 's'." in result.output


def test_reregistering_same_aliased_command_under_same_key_is_allowed():
    require_alias_support()
    cli = click.Group("cli")
    cmd = click.Command("serve", aliases=["s"], callback=lambda: click.echo("served"))
    cli.add_command(cmd)
    cli.add_command(cmd)

    assert list(cli.commands) == ["serve"]
    assert run(cli, ["s"]).output == "served\n"


def test_same_aliased_command_under_a_second_key_is_rejected():
    require_alias_support()
    cli = click.Group("cli")
    cmd = click.Command("serve", aliases=["s"])
    cli.add_command(cmd)

    with pytest.raises(ValueError):
        cli.add_command(cmd, name="second")

    assert list(cli.commands) == ["serve"]


# ---------------------------------------------------------------------------
# D. Group constructor paths
# ---------------------------------------------------------------------------


def test_group_commands_dict_resolves_aliases_and_keeps_mapping_identity():
    require_alias_support()
    cmd = click.Command("serve", aliases=["s"], callback=lambda: click.echo("served"))
    commands = {"serve": cmd}
    cli = click.Group("cli", commands=commands)

    assert cli.commands is commands
    assert run(cli, ["s"]).output == "served\n"

    cli.add_command(click.Command("sync", callback=lambda: click.echo("synced")))
    assert "sync" in commands


def test_group_commands_dict_validates_aliases():
    require_alias_support()
    alpha = click.Command("alpha", aliases=["beta"])
    beta = click.Command("beta")
    commands = {"alpha": alpha, "beta": beta}

    with pytest.raises(ValueError):
        click.Group("cli", commands=commands)

    assert commands == {"alpha": alpha, "beta": beta}


def test_group_commands_sequence_resolves_aliases_and_drops_unnamed_commands():
    require_alias_support()
    unnamed = click.Command(None)
    aliased = click.Command("x", aliases=["ex"], callback=lambda: click.echo("x"))
    cli = click.Group("cli", commands=[unnamed, aliased])

    assert list(cli.commands) == ["x"]
    assert run(cli, ["ex"]).output == "x\n"


def test_group_commands_sequence_validates_aliases():
    require_alias_support()
    with pytest.raises(ValueError):
        click.Group(
            "cli",
            commands=[click.Command("alpha", aliases=["beta"]), click.Command("beta")],
        )


# ---------------------------------------------------------------------------
# C/F. Canonical identity and context
# ---------------------------------------------------------------------------


def test_registered_name_differs_from_command_name():
    require_alias_support()
    seen = {}

    @click.command("internal", aliases=["ls"])
    @click.pass_context
    def cmd(ctx):
        seen["info_name"] = ctx.info_name
        seen["command_path"] = ctx.command_path

    cli = click.Group("cli")
    cli.add_command(cmd, name="list")

    result = run(cli, ["ls"], prog_name="tool")

    assert result.exit_code == 0, result.output
    assert seen == {"info_name": "list", "command_path": "tool list"}
    assert cmd.name == "internal"


def test_alias_context_matches_canonical_context():
    require_alias_support()
    events = []

    @click.group()
    @click.pass_context
    def cli(ctx):
        events.append(("group", ctx.invoked_subcommand))

    @cli.command(aliases=["s"])
    @click.pass_context
    def serve(ctx):
        events.append(
            (
                "sub",
                ctx.info_name,
                ctx.command_path,
                ctx.parent.invoked_subcommand,
            )
        )

    canonical = run(cli, ["serve"], prog_name="tool")
    alias = run(cli, ["s"], prog_name="tool")

    assert canonical.exit_code == 0, canonical.output
    assert alias.exit_code == 0, alias.output
    assert events == [
        ("group", "serve"),
        ("sub", "serve", "tool serve", "serve"),
        ("group", "serve"),
        ("sub", "serve", "tool serve", "serve"),
    ]


def test_alias_help_uses_canonical_command_path():
    require_alias_support()

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["s"])
    def serve():
        pass

    result = run(cli, ["s", "--help"], prog_name="tool")

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: tool serve [OPTIONS]\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
    )


def test_default_map_is_looked_up_by_canonical_key():
    require_alias_support()

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["s"])
    @click.option("--port", default=0)
    def serve(port):
        click.echo(port)

    result = run(cli, ["s"], default_map={"serve": {"port": 7000}})

    assert result.exit_code == 0, result.output
    assert result.output == "7000\n"


def test_default_map_keyed_by_alias_is_ignored():
    require_alias_support()

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["s"])
    @click.option("--port", default=0)
    def serve(port):
        click.echo(port)

    result = run(cli, ["s"], default_map={"s": {"port": 7000}})

    assert result.exit_code == 0, result.output
    assert result.output == "0\n"


def test_auto_envvar_prefix_uses_canonical_name():
    require_alias_support()

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["s"])
    @click.option("--port", default=0)
    def serve(port):
        click.echo(port)

    result = run(
        cli,
        ["s"],
        prog_name="tool",
        auto_envvar_prefix="APP",
        env={"APP_SERVE_PORT": "7100", "APP_S_PORT": "7200"},
    )

    assert result.exit_code == 0, result.output
    assert result.output == "7100\n"


def test_alias_invocation_does_not_mutate_command_name():
    require_alias_support()
    cmd = click.Command("internal", aliases=["ls"], callback=lambda: click.echo("ok"))
    cli = click.Group("cli")
    cli.add_command(cmd, name="list")

    result = run(cli, ["ls"])

    assert result.exit_code == 0, result.output
    assert cmd.name == "internal"
    assert cmd.aliases == ("ls",)


def test_alias_invocation_parses_parameters_like_canonical_invocation():
    require_alias_support()

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["s"])
    @click.option("--count", type=int, default=1)
    @click.argument("name")
    def serve(count, name):
        click.echo(f"{count}:{name}")

    canonical = run(cli, ["serve", "--count", "3", "bob"])
    alias = run(cli, ["s", "--count", "3", "bob"])

    assert canonical.exit_code == 0, canonical.output
    assert alias.exit_code == 0, alias.output
    assert canonical.output == alias.output == "3:bob\n"


# ---------------------------------------------------------------------------
# E. Resolution and normalization
# ---------------------------------------------------------------------------


def test_token_normalization_applies_to_alias_input():
    require_alias_support()
    seen = {}

    @click.group(context_settings={"token_normalize_func": str.lower})
    def cli():
        pass

    @cli.command(aliases=["s"])
    @click.pass_context
    def serve(ctx):
        seen["info_name"] = ctx.info_name

    result = run(cli, ["S"])

    assert result.exit_code == 0, result.output
    assert seen == {"info_name": "serve"}


def test_declared_alias_is_not_normalized_at_registration():
    require_alias_support()

    @click.group(context_settings={"token_normalize_func": str.lower})
    def cli():
        pass

    @cli.command(aliases=["S"])
    def serve():
        click.echo("ran")

    result = run(cli, ["s"])

    assert result.exit_code == 2, result.output
    assert "No such command 's'." in result.output


def test_raw_alias_match_takes_precedence_over_normalized_lookup():
    require_alias_support()
    seen = []

    @click.group(context_settings={"token_normalize_func": str.lower})
    def cli():
        pass

    @cli.command(aliases=["S"])
    @click.pass_context
    def upper(ctx):
        seen.append(ctx.info_name)
        click.echo("upper")

    @cli.command(aliases=["s"])
    @click.pass_context
    def lower(ctx):
        seen.append(ctx.info_name)
        click.echo("lower")

    assert run(cli, ["S"]).output == "upper\n"
    assert run(cli, ["s"]).output == "lower\n"
    assert seen == ["upper", "lower"]


# ---------------------------------------------------------------------------
# G. Nested groups and chaining
# ---------------------------------------------------------------------------


def test_nested_leaf_alias_resolves_with_canonical_path():
    require_alias_support()

    @click.group()
    def cli():
        pass

    @cli.group()
    def admin():
        pass

    @admin.command(aliases=["mg"])
    @click.pass_context
    def migrate(ctx):
        click.echo(f"{ctx.info_name}|{ctx.command_path}")

    result = run(cli, ["admin", "mg"], prog_name="tool")

    assert result.exit_code == 0, result.output
    assert result.output == "migrate|tool admin migrate\n"


def test_chain_group_resolves_aliases_at_every_position():
    require_alias_support()
    cli = click.Group("cli", chain=True)
    cli.add_command(click.Command("build", aliases=["b"], callback=lambda: click.echo("build")))
    cli.add_command(click.Command("deploy", aliases=["d"], callback=lambda: click.echo("deploy")))

    result = run(cli, ["b", "d"], prog_name="tool")

    assert result.exit_code == 0, result.output
    assert result.output == "build\ndeploy\n"


def test_chain_group_preserves_canonical_subcontexts():
    require_alias_support()
    seen = []

    @click.group(chain=True)
    def cli():
        pass

    @cli.command(aliases=["b"])
    @click.pass_context
    def build(ctx):
        seen.append((ctx.info_name, ctx.command_path))

    @cli.command(aliases=["d"])
    @click.pass_context
    def deploy(ctx):
        seen.append((ctx.info_name, ctx.command_path))

    result = run(cli, ["b", "d"], prog_name="tool")

    assert result.exit_code == 0, result.output
    assert seen == [("build", "tool build"), ("deploy", "tool deploy")]


def test_chain_group_rejects_subgroups_even_with_aliases():
    require_alias_support()
    cli = click.Group("cli", chain=True)

    with pytest.raises(RuntimeError):
        cli.add_command(click.Group("sub", aliases=["s"]))


# ---------------------------------------------------------------------------
# H. Hidden and deprecated commands
# ---------------------------------------------------------------------------


def test_hidden_command_is_invocable_by_alias_but_stays_hidden():
    require_alias_support()

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["sh"])
    def shown():
        click.echo("shown")

    @cli.command(hidden=True, aliases=["h"])
    def secret():
        click.echo("secret")

    result = run(cli, ["h"])
    assert result.exit_code == 0, result.output
    assert result.output == "secret\n"

    help_result = run(cli, ["--help"], prog_name="tool")
    assert help_result.output == (
        "Usage: tool [OPTIONS] COMMAND [ARGS]...\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
        "\n"
        "Commands:\n"
        "  shown\n"
    )
    assert "secret" not in help_result.output

    completions = [item.value for item in cli.shell_complete(click.Context(cli), "")]
    assert completions == ["shown"]


def test_deprecated_command_invoked_by_alias_warns_once():
    require_alias_support()

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["o"], deprecated=True)
    def old():
        click.echo("old")

    result = run(cli, ["o"])

    assert result.exit_code == 0, result.output
    assert result.output.count("DeprecationWarning") == 1
    assert "The command 'old' is deprecated." in result.output
    assert "old\n" in result.output


# ---------------------------------------------------------------------------
# I. CommandCollection
# ---------------------------------------------------------------------------


def test_command_collection_resolves_source_alias_with_typed_info_name():
    require_alias_support()
    seen = []

    source = click.Group("source")

    @source.command(aliases=["al"])
    @click.pass_context
    def real(ctx):
        seen.append((ctx.info_name, ctx.command_path))

    collection = click.CommandCollection("cc", sources=[source])

    alias_result = run(collection, ["al"], prog_name="tool")
    assert alias_result.exit_code == 0, alias_result.output
    assert seen == [("al", "tool al")]

    canonical_result = run(collection, ["real"], prog_name="tool")
    assert canonical_result.exit_code == 0, canonical_result.output
    assert seen[-1] == ("real", "tool real")

    assert collection.list_commands(click.Context(collection)) == ["real"]


# ---------------------------------------------------------------------------
# F. Custom Group subclass compatibility
# ---------------------------------------------------------------------------


def test_custom_get_command_is_not_rewritten_without_a_declared_alias():
    require_alias_support()
    seen = []

    class ShimGroup(click.Group):
        def get_command(self, ctx, cmd_name):
            if cmd_name == "shim":
                return self.commands["real"]
            return super().get_command(ctx, cmd_name)

    cli = ShimGroup("cli")

    @click.command("real", aliases=["re"])
    @click.pass_context
    def real(ctx):
        seen.append(ctx.info_name)

    cli.add_command(real)

    shim = run(cli, ["shim"], prog_name="tool")
    assert shim.exit_code == 0, shim.output
    assert seen == ["shim"]

    alias = run(cli, ["re"], prog_name="tool")
    assert alias.exit_code == 0, alias.output
    assert seen == ["shim", "real"]


# ---------------------------------------------------------------------------
# J. Explicit exclusions
# ---------------------------------------------------------------------------


def test_aliases_are_not_listed_in_parent_help():
    require_alias_support()

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["s"])
    def serve():
        pass

    @cli.command()
    def sync():
        pass

    result = run(cli, ["--help"], prog_name="tool")

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: tool [OPTIONS] COMMAND [ARGS]...\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
        "\n"
        "Commands:\n"
        "  serve\n"
        "  sync\n"
    )


def test_aliases_are_not_listed_in_command_help():
    require_alias_support()

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["s"])
    def serve():
        pass

    result = run(cli, ["s", "--help"], prog_name="tool")

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: tool serve [OPTIONS]\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
    )
    assert "lias" not in result.output


def test_aliases_are_not_shell_completion_candidates():
    require_alias_support()

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["s", "srv"])
    def serve():
        pass

    @cli.command()
    def sync():
        pass

    ctx = click.Context(cli)
    assert [item.value for item in cli.shell_complete(ctx, "")] == ["serve", "sync"]
    assert [item.value for item in cli.shell_complete(ctx, "s")] == ["serve", "sync"]
    assert [item.value for item in cli.shell_complete(ctx, "srv")] == []


def test_aliases_are_not_in_list_commands():
    require_alias_support()

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["s"])
    def serve():
        pass

    @cli.command()
    def sync():
        pass

    assert cli.list_commands(click.Context(cli)) == ["serve", "sync"]


def test_aliases_are_not_in_to_info_dict():
    require_alias_support()

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["s"])
    def serve():
        pass

    @cli.command()
    def sync():
        pass

    command_info = cli.commands["serve"].to_info_dict(click.Context(cli.commands["serve"]))
    assert set(command_info) == {
        "name",
        "params",
        "help",
        "epilog",
        "short_help",
        "hidden",
        "deprecated",
    }

    group_info = cli.to_info_dict(click.Context(cli))
    assert set(group_info["commands"]) == {"serve", "sync"}


def test_aliases_are_not_no_such_command_suggestions():
    require_alias_support()

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["xyzz"])
    def push():
        pass

    result = run(cli, ["xyz"], prog_name="tool")

    assert result.exit_code == 2, result.output
    assert "No such command 'xyz'." in result.output
    assert "xyzz" not in result.output
    assert "Did you mean" not in result.output


# ---------------------------------------------------------------------------
# Backward compatibility (no aliases declared)
# ---------------------------------------------------------------------------


def test_alias_free_command_help_is_unchanged():
    @click.command()
    def solo():
        pass

    result = run(solo, ["--help"], prog_name="tool")

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: tool [OPTIONS]\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
    )


def test_alias_free_group_help_is_unchanged():
    @click.group()
    def cli():
        pass

    @cli.command()
    def alpha():
        pass

    @cli.command(hidden=True)
    def secret():
        pass

    result = run(cli, ["--help"], prog_name="tool")

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: tool [OPTIONS] COMMAND [ARGS]...\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
        "\n"
        "Commands:\n"
        "  alpha\n"
    )


def test_alias_free_suggestions_are_unchanged():
    @click.group()
    def cli():
        pass

    @cli.command()
    def alpha():
        pass

    @cli.command()
    def beta():
        pass

    result = run(cli, ["alpa"], prog_name="tool")

    assert result.exit_code == 2, result.output
    assert result.output == (
        "Usage: tool [OPTIONS] COMMAND [ARGS]...\n"
        "Try 'tool --help' for help.\n"
        "\n"
        "Error: No such command 'alpa'. Did you mean 'alpha'?\n"
    )


def test_alias_free_unknown_command_has_no_suggestion():
    @click.group()
    def cli():
        pass

    @cli.command()
    def alpha():
        pass

    result = run(cli, ["zzz"], prog_name="tool")

    assert result.exit_code == 2, result.output
    assert result.output == (
        "Usage: tool [OPTIONS] COMMAND [ARGS]...\n"
        "Try 'tool --help' for help.\n"
        "\n"
        "Error: No such command 'zzz'.\n"
    )


def test_alias_free_list_commands_is_canonical_only():
    @click.group()
    def cli():
        pass

    @cli.command()
    def alpha():
        pass

    @cli.command()
    def beta():
        pass

    assert cli.list_commands(click.Context(cli)) == ["alpha", "beta"]


def test_alias_free_to_info_dict_shape_is_unchanged():
    @click.command()
    def solo():
        pass

    info = solo.to_info_dict(click.Context(solo))

    assert set(info) == {
        "name",
        "params",
        "help",
        "epilog",
        "short_help",
        "hidden",
        "deprecated",
    }
    assert info["name"] == "solo"


def test_alias_free_completion_is_unchanged():
    @click.group()
    def cli():
        pass

    @cli.command()
    def alpha():
        pass

    @cli.command()
    def beta():
        pass

    @cli.command(hidden=True)
    def secret():
        pass

    ctx = click.Context(cli)
    assert [item.value for item in cli.shell_complete(ctx, "")] == ["alpha", "beta"]
    assert [item.value for item in cli.shell_complete(ctx, "a")] == ["alpha"]


def test_alias_free_hidden_command_behavior_is_unchanged():
    @click.group()
    def cli():
        pass

    @cli.command()
    def alpha():
        pass

    @cli.command(hidden=True)
    def secret():
        click.echo("secret")

    assert run(cli, ["secret"]).output == "secret\n"

    help_result = run(cli, ["--help"], prog_name="tool")
    assert "secret" not in help_result.output
    assert [item.value for item in cli.shell_complete(click.Context(cli), "")] == [
        "alpha"
    ]


def test_alias_free_nested_invocation_is_unchanged():
    @click.group()
    def cli():
        pass

    @cli.group()
    def admin():
        pass

    @admin.command()
    @click.pass_context
    def migrate(ctx):
        click.echo(f"{ctx.info_name}|{ctx.command_path}")

    result = run(cli, ["admin", "migrate"], prog_name="tool")

    assert result.exit_code == 0, result.output
    assert result.output == "migrate|tool admin migrate\n"


def test_alias_free_chain_invocation_is_unchanged():
    @click.group(chain=True)
    def cli():
        pass

    @cli.command()
    def build():
        click.echo("build")

    @cli.command()
    def deploy():
        click.echo("deploy")

    result = run(cli, ["build", "deploy"], prog_name="tool")

    assert result.exit_code == 0, result.output
    assert result.output == "build\ndeploy\n"


def test_custom_group_prefix_resolution_keeps_typed_info_name():
    seen = {}

    class PrefixGroup(click.Group):
        def get_command(self, ctx, cmd_name):
            rv = super().get_command(ctx, cmd_name)
            if rv is not None:
                return rv
            matches = [
                name for name in self.list_commands(ctx) if name.startswith(cmd_name)
            ]
            if len(matches) == 1:
                return self.commands[matches[0]]
            return None

    cli = PrefixGroup("cli")

    @click.command("push")
    @click.pass_context
    def push(ctx):
        seen["info_name"] = ctx.info_name
        seen["command_path"] = ctx.command_path

    cli.add_command(push)

    result = run(cli, ["pus"], prog_name="tool")

    assert result.exit_code == 0, result.output
    assert seen == {"info_name": "pus", "command_path": "tool pus"}


def test_alias_free_direct_command_construction_is_unchanged():
    cmd = click.Command("solo", callback=lambda: click.echo("ok"))
    cli = click.Group("cli")
    cli.add_command(cmd)

    assert run(cli, ["solo"]).output == "ok\n"
