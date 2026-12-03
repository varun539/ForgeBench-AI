import click
from click.testing import CliRunner


def _invoke_help(command, prog_name, args=None):
    return CliRunner().invoke(
        command, [*(args or []), "--help"], prog_name=prog_name
    )


# ---------------------------------------------------------------------------
# Original acceptance tests
# ---------------------------------------------------------------------------


def test_prog_placeholder_in_help_uses_custom_program_name():
    @click.command(help="Run %(prog)s --verbose for details.")
    def cli():
        pass

    result = CliRunner().invoke(
        cli, ["--help"], prog_name="mytool"
    )

    assert result.exit_code == 0, result.output
    assert "Run mytool --verbose for details." in result.output


def test_prog_placeholder_in_epilog():
    @click.command(
        help="Deployment command.",
        epilog="For more information, run %(prog)s --help."
    )
    def cli():
        pass

    result = CliRunner().invoke(
        cli, ["--help"], prog_name="deploy"
    )

    assert result.exit_code == 0, result.output
    assert "For more information, run deploy --help." in result.output


def test_nested_command_uses_full_command_path():
    @click.group()
    def cli():
        pass

    @cli.command(help="Run %(prog)s --verbose.")
    def deploy():
        pass

    result = CliRunner().invoke(
        cli, ["deploy", "--help"], prog_name="acme"
    )

    assert result.exit_code == 0, result.output
    assert "Run acme deploy --verbose." in result.output


def test_multiple_prog_placeholders_are_replaced():
    @click.command(
        help="Run %(prog)s, then execute %(prog)s again.",
        epilog="Finish with %(prog)s."
    )
    def cli():
        pass

    result = CliRunner().invoke(
        cli, ["--help"], prog_name="worker"
    )

    assert result.exit_code == 0, result.output
    assert "Run worker, then execute worker again." in result.output
    assert "Finish with worker." in result.output


def test_literal_percent_and_unknown_placeholder_are_preserved():
    @click.command(
        help="100% stays literal; %(other)s stays literal; run %(prog)s."
    )
    def cli():
        pass

    result = CliRunner().invoke(
        cli, ["--help"], prog_name="runner"
    )

    assert result.exit_code == 0, result.output
    assert "100% stays literal;" in result.output
    assert "%(other)s stays literal;" in result.output
    assert "run runner." in result.output


def test_help_without_prog_placeholder_remains_unchanged():
    @click.command(help="A normal command with a 100% success rate.")
    def cli():
        pass

    result = CliRunner().invoke(
        cli, ["--help"], prog_name="normal"
    )

    assert result.exit_code == 0, result.output
    assert "A normal command with a 100% success rate." in result.output


# ---------------------------------------------------------------------------
# Feature: long help
# ---------------------------------------------------------------------------


def test_long_help_exact_output_with_custom_program_name():
    @click.command(help="Run %(prog)s --verbose for details.")
    def cli():
        pass

    result = _invoke_help(cli, "mytool")

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: mytool [OPTIONS]\n"
        "\n"
        "  Run mytool --verbose for details.\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
    )


def test_epilog_exact_output_with_custom_program_name():
    @click.command(
        help="Deployment command.",
        epilog="For more information, run %(prog)s --help.",
    )
    def cli():
        pass

    result = _invoke_help(cli, "deploy")

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: deploy [OPTIONS]\n"
        "\n"
        "  Deployment command.\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
        "\n"
        "  For more information, run deploy --help.\n"
    )


def test_three_level_nested_group_uses_full_command_path():
    @click.group()
    def cli():
        pass

    @cli.group()
    def admin():
        pass

    @admin.group()
    def db():
        pass

    @db.command(help="Migrate with %(prog)s.")
    def migrate():
        pass

    result = _invoke_help(cli, "tool", ["admin", "db", "migrate"])

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: tool admin db migrate [OPTIONS]\n"
        "\n"
        "  Migrate with tool admin db migrate.\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
    )


def test_three_level_nested_group_epilog_uses_full_command_path():
    @click.group()
    def cli():
        pass

    @cli.group()
    def admin():
        pass

    @admin.group()
    def db():
        pass

    @db.command(help="Run db.", epilog="See %(prog)s --help.")
    def migrate():
        pass

    result = _invoke_help(cli, "tool", ["admin", "db", "migrate"])

    assert result.exit_code == 0, result.output
    assert "  See tool admin db migrate --help.\n" in result.output
    assert "%(prog)s" not in result.output


def test_multiple_occurrences_in_help_and_epilog_exact_output():
    @click.command(
        help="Run %(prog)s, then execute %(prog)s again.",
        epilog="Finish with %(prog)s, %(prog)s.",
    )
    def cli():
        pass

    result = _invoke_help(cli, "worker")

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: worker [OPTIONS]\n"
        "\n"
        "  Run worker, then execute worker again.\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
        "\n"
        "  Finish with worker, worker.\n"
    )


def test_double_percent_before_prog_placeholder():
    @click.command(help="Run %%(prog)s now.")
    def cli():
        pass

    result = _invoke_help(cli, "worker")

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: worker [OPTIONS]\n"
        "\n"
        "  Run %worker now.\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
    )


def test_literal_percent_signs_are_preserved():
    @click.command(help="Progress is 100% and ends with %; run %(prog)s.")
    def cli():
        pass

    result = _invoke_help(cli, "runner")

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: runner [OPTIONS]\n"
        "\n"
        "  Progress is 100% and ends with %; run runner.\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
    )


def test_unknown_and_differently_cased_placeholders_are_preserved():
    @click.command(help="%(other)s %(prog)d %(PROG)s %s and %(prog)s")
    def cli():
        pass

    result = _invoke_help(cli, "app")

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: app [OPTIONS]\n"
        "\n"
        "  %(other)s %(prog)d %(PROG)s %s and app\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
    )


def test_help_that_is_only_a_placeholder():
    @click.command(help="%(prog)s")
    def cli():
        pass

    result = _invoke_help(cli, "app")

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: app [OPTIONS]\n"
        "\n"
        "  app\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
    )


def test_epilog_that_is_only_a_placeholder():
    @click.command(help="x", epilog="%(prog)s")
    def cli():
        pass

    result = _invoke_help(cli, "app")

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: app [OPTIONS]\n"
        "\n"
        "  x\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
        "\n"
        "  app\n"
    )


def test_custom_path_with_spaces_percent_and_unicode_in_help():
    @click.command(help="Run %(prog)s --help.")
    def cli():
        pass

    prog_name = "my tool 100% \u00fcn\u00efcode"
    result = _invoke_help(cli, prog_name)

    assert result.exit_code == 0, result.output
    assert result.output == (
        f"Usage: {prog_name} [OPTIONS]\n"
        "\n"
        f"  Run {prog_name} --help.\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
    )


def test_custom_path_with_spaces_percent_and_unicode_in_epilog():
    @click.command(help="x", epilog="Done by %(prog)s.")
    def cli():
        pass

    prog_name = "my tool 100% \u00fcn\u00efcode"
    result = _invoke_help(cli, prog_name)

    assert result.exit_code == 0, result.output
    assert result.output == (
        f"Usage: {prog_name} [OPTIONS]\n"
        "\n"
        "  x\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
        "\n"
        f"  Done by {prog_name}.\n"
    )


def test_substitution_happens_before_wrapping():
    @click.command(help="Run %(prog)s with the verbose flag now.")
    def cli():
        pass

    result = _invoke_help(
        cli, "a-very-long-executable-name-that-forces-wrapping"
    )

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: a-very-long-executable-name-that-forces-wrapping [OPTIONS]\n"
        "\n"
        "  Run a-very-long-executable-name-that-forces-wrapping with the verbose flag\n"
        "  now.\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
    )


def test_help_form_feed_truncates_before_substitution():
    @click.command(help="First %(prog)s line.\fHidden %(prog)s tail.")
    def cli():
        pass

    result = _invoke_help(cli, "app")

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: app [OPTIONS]\n"
        "\n"
        "  First app line.\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
    )
    assert "Hidden" not in result.output


def test_epilog_form_feed_does_not_truncate():
    @click.command(help="x", epilog="Before %(prog)s.\fAfter %(prog)s.")
    def cli():
        pass

    result = _invoke_help(cli, "app")

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: app [OPTIONS]\n"
        "\n"
        "  x\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
        "\n"
        "  Before app. After app.\n"
    )


def test_deprecated_command_label_is_preserved():
    @click.command(help="Run %(prog)s.", deprecated=True)
    def cli():
        pass

    result = _invoke_help(cli, "app")

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: app [OPTIONS]\n"
        "\n"
        "  Run app. (DEPRECATED)\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
    )


def test_deprecation_reason_is_not_interpolated():
    @click.command(help="Run %(prog)s.", deprecated="use new %(prog)s")
    def cli():
        pass

    result = _invoke_help(cli, "app")

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: app [OPTIONS]\n"
        "\n"
        "  Run app. (DEPRECATED: use new %(prog)s)\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
    )
    assert result.output.count("%(prog)s") == 1


def test_inserted_text_is_not_recursively_expanded():
    @click.command(help="Run %(prog)s.")
    def cli():
        pass

    result = _invoke_help(cli, "app-%(prog)s")

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: app-%(prog)s [OPTIONS]\n"
        "\n"
        "  Run app-%(prog)s.\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
    )
    assert "app-app-" not in result.output


def test_repeated_rendering_uses_current_program_name():
    @click.command(help="Run %(prog)s.", epilog="Done by %(prog)s.")
    def cli():
        pass

    runner = CliRunner()
    first = runner.invoke(cli, ["--help"], prog_name="first")
    second = runner.invoke(cli, ["--help"], prog_name="second")

    assert first.exit_code == 0, first.output
    assert second.exit_code == 0, second.output
    assert "  Run first.\n" in first.output
    assert "  Done by first.\n" in first.output
    assert "  Run second.\n" in second.output
    assert "  Done by second.\n" in second.output


# ---------------------------------------------------------------------------
# Regression: unaffected values and surfaces
# ---------------------------------------------------------------------------


def test_none_empty_and_whitespace_help_and_epilog():
    expected = (
        "Usage: app [OPTIONS]\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
    )

    for help_value in (None, "", "   ", "\n\n", "\t"):
        for epilog_value in (None, "", "   ", "\n\n", "\t"):

            @click.command(help=help_value, epilog=epilog_value)
            def cli():
                pass

            result = _invoke_help(cli, "app")

            assert result.exit_code == 0, result.output
            assert result.output == expected


def test_no_placeholder_help_and_epilog_are_unchanged():
    @click.command(
        help="A normal command with a 100% success rate.",
        epilog="Done in 100%.",
    )
    def cli():
        pass

    result = _invoke_help(cli, "normal")

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: normal [OPTIONS]\n"
        "\n"
        "  A normal command with a 100% success rate.\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
        "\n"
        "  Done in 100%.\n"
    )


def test_explicit_short_help_is_not_interpolated():
    @click.group()
    def cli():
        pass

    @cli.command(short_help="Run %(prog)s.", help="Long help for %(prog)s.")
    def sub():
        pass

    result = _invoke_help(cli, "acme")

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: acme [OPTIONS] COMMAND [ARGS]...\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
        "\n"
        "Commands:\n"
        "  sub  Run %(prog)s.\n"
    )


def test_help_derived_parent_summary_is_not_interpolated():
    @click.group()
    def cli():
        pass

    @cli.command(help="Run %(prog)s now.")
    def sub():
        pass

    result = _invoke_help(cli, "acme")

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: acme [OPTIONS] COMMAND [ARGS]...\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
        "\n"
        "Commands:\n"
        "  sub  Run %(prog)s now.\n"
    )


def test_option_and_argument_help_are_not_interpolated():
    @click.command(help="Long help.")
    @click.option("--opt", help="Use %(prog)s here.")
    @click.argument("path", help="Path for %(prog)s.")
    def cli(opt, path):
        pass

    result = _invoke_help(cli, "app")

    assert result.exit_code == 0, result.output
    assert result.output == (
        "Usage: app [OPTIONS] PATH\n"
        "\n"
        "  Long help.\n"
        "\n"
        "Positional arguments:\n"
        "  PATH  Path for %(prog)s.\n"
        "\n"
        "Options:\n"
        "  --opt TEXT  Use %(prog)s here.\n"
        "  --help      Show this message and exit.\n"
    )


def test_source_help_and_epilog_are_not_mutated():
    @click.command(help="Run %(prog)s.", epilog="Done by %(prog)s.")
    def cli():
        pass

    runner = CliRunner()
    runner.invoke(cli, ["--help"], prog_name="first")
    runner.invoke(cli, ["--help"], prog_name="second")

    assert cli.help == "Run %(prog)s."
    assert cli.epilog == "Done by %(prog)s."
