from typer.testing import CliRunner

from novelgraph.cli import app

runner = CliRunner()


def test_stats_command():
    result = runner.invoke(app, ["stats", "pride-and-prejudice"])
    assert result.exit_code == 0, result.output
    assert "pride-and-prejudice" in result.output
    assert " 61 " in result.output


def test_ingest_command():
    result = runner.invoke(app, ["ingest", "sherlock-holmes"])
    assert result.exit_code == 0, result.output
    assert "12 chapters" in result.output


def test_unknown_book():
    result = runner.invoke(app, ["stats", "moby-dick"])
    assert result.exit_code != 0


def test_characters_command():
    result = runner.invoke(app, ["characters", "pride-and-prejudice", "--top", "5"])
    assert result.exit_code == 0, result.output
    assert "Elizabeth Bennet (female)" in result.output
