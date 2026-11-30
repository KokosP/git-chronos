from pathlib import Path

import pytest
import typer

from git_chronos import cli
from git_chronos.config import Config


def _config(tmp_path: Path, csv_delimiter: str = ";") -> Config:
    return Config(
        developer_name="Ada",
        developer_email="ada@example.test",
        currency="EUR",
        hourly_rate=50.0,
        session_gap_hours=2.0,
        first_commit_buffer_mins=30,
        company_name="Ada Ltd",
        client_name="Customer LLC",
        path=tmp_path / ".git-chronos.toml",
        csv_delimiter=csv_delimiter,
    )


def test_analyze_delimiter_flag_overrides_config(tmp_path, monkeypatch):
    captured = {}
    monkeypatch.setattr(cli, "_load_or_fail", lambda: (_config(tmp_path), False))
    monkeypatch.setattr(cli, "get_commits", lambda *args, **kwargs: [object()])
    monkeypatch.setattr(cli, "analyze_commits", lambda *args, **kwargs: object())
    monkeypatch.setattr(
        cli,
        "export_csv",
        lambda *args, **kwargs: captured.update(kwargs) or tmp_path / "report.csv",
    )

    cli.analyze(
        path=tmp_path,
        period=cli.Period.month,
        export=cli.Export.csv,
        since=None,
        until=None,
        currency=None,
        rate=None,
        delimiter=",",
        all_branches=False,
    )

    assert captured["delimiter"] == ","


def test_analyze_rejects_invalid_delimiter(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_load_or_fail", lambda: (_config(tmp_path), False))

    with pytest.raises(typer.Exit) as exc_info:
        cli.analyze(
            path=tmp_path,
            period=cli.Period.month,
            export=cli.Export.csv,
            since=None,
            until=None,
            currency=None,
            rate=None,
            delimiter="|",
            all_branches=False,
        )

    assert exc_info.value.exit_code == 2
    assert "Invalid --delimiter" in capsys.readouterr().out
