"""`--since 7d` / `--until 30d`: relative date bounds (#5)."""

import io
from datetime import date, timedelta

import pytest
import typer
from rich.console import Console

from git_chronos.cli import _parse_day


def _console() -> Console:
    return Console(file=io.StringIO(), force_terminal=False)


def test_relative_day_counts_back_from_today():
    assert _parse_day("7d", "--since", _console()) == date.today() - timedelta(days=7)
    assert _parse_day("30d", "--until", _console()) == date.today() - timedelta(days=30)


def test_absolute_date_still_parses():
    assert _parse_day("2026-10-01", "--since", _console()) == date(2026, 10, 1)


def test_bad_relative_day_exits_with_two():
    for value in ("0d", "-7d", "d", "7days"):
        with pytest.raises(typer.Exit) as exc:
            _parse_day(value, "--since", _console())
        assert exc.value.exit_code == 2
