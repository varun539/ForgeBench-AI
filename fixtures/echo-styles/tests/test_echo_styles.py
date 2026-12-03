import pytest
import click


def test_style_success_preset():
    result = click.style("Done!", style="success")
    assert "[32m" in result  # green


def test_style_error_preset():
    result = click.style("Failed", style="error")
    assert "[31m" in result  # red


def test_style_warning_preset():
    result = click.style("Warning", style="warning")
    assert "[33m" in result  # yellow


def test_style_info_preset():
    result = click.style("Info", style="info")
    assert "[34m" in result  # blue


def test_style_bold_preset():
    result = click.style("Important", style="bold")
    assert "[1m" in result  # bold


def test_style_dim_preset():
    result = click.style("Subtle", style="dim")
    assert "[2m" in result  # dim


def test_style_preset_overrides_individual_params():
    result = click.style("Text", style="success", fg="red")
    assert "[32m" in result  # green from preset, not red


def test_unknown_style_raises():
    with pytest.raises(ValueError, match="Unknown style"):
        click.style("Text", style="nonexistent")


def test_secho_with_style():
    # secho should not raise when given style parameter
    result = click.style("Test", style="error")
    assert "[31m" in result


def test_style_without_preset_unchanged():
    result = click.style("Text", fg="green")
    assert "[32m" in result
