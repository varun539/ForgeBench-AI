import pytest
from click.testing import CliRunner
import click


def test_required_together_all_present_works():
    @click.command()
    @click.option("--opt-a", is_flag=True, required_together=["--opt-b"])
    @click.option("--opt-b", is_flag=True, required_together=["--opt-a"])
    def cli(opt_a, opt_b):
        pass

    runner = CliRunner()
    result = runner.invoke(cli, [])
    assert result.exit_code == 0

    result = runner.invoke(cli, ["--opt-a", "--opt-b"])
    assert result.exit_code == 0


def test_required_together_missing_partner_raises():
    @click.command()
    @click.option("--opt-a", is_flag=True, required_together=["--opt-b"])
    @click.option("--opt-b", is_flag=True, required_together=["--opt-a"])
    def cli(opt_a, opt_b):
        pass

    runner = CliRunner()
    result = runner.invoke(cli, ["--opt-a"])
    assert result.exit_code != 0
    assert "requires" in result.output.lower()

    result = runner.invoke(cli, ["--opt-b"])
    assert result.exit_code != 0
    assert "requires" in result.output.lower()


def test_option_without_required_together_unchanged():
    @click.command()
    @click.option("--opt-a", is_flag=True)
    def cli(opt_a):
        pass

    runner = CliRunner()
    result = runner.invoke(cli, [])
    assert result.exit_code == 0

    result = runner.invoke(cli, ["--opt-a"])
    assert result.exit_code == 0
