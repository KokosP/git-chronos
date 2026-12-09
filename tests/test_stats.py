# Copyright (c) sbgid.com

"""Fun stats: longest commit streak and busiest weekday."""

import io
from datetime import date, datetime, timedelta

from rich.console import Console

from git_chronos.analyzer import AnalysisResult, DayReport, Session
from git_chronos.config import Config
from git_chronos.exporters.terminal import render_terminal
from git_chronos.git_parser import Commit


def _day(d: date, commits: int = 1) -> DayReport:
    start = datetime(d.year, d.month, d.day, 9)
    session_commits = [
        Commit(sha=f"{d:%m%d}{i}", timestamp=start + timedelta(minutes=i), subject="x")
        for i in range(commits)
    ]
    return DayReport(day=d, sessions=[Session(start, start + timedelta(hours=1), session_commits, "General")])


def _result(*days: DayReport) -> AnalysisResult:
    return AnalysisResult(days=list(days), hourly_rate=50.0, currency="EUR", task_hours={})


def test_longest_streak_counts_consecutive_calendar_days():
    # Mon 2 - Wed 4 Nov (3 days), gap, Fri 6 - Sat 7 (2 days), gap, Mon 9 (1 day)
    result = _result(
        _day(date(2026, 11, 2)),
        _day(date(2026, 11, 3)),
        _day(date(2026, 11, 4)),
        _day(date(2026, 11, 6)),
        _day(date(2026, 11, 7)),
        _day(date(2026, 11, 9)),
    )

    assert result.longest_streak == 3


def test_longest_streak_crosses_month_boundary():
    result = _result(_day(date(2026, 10, 31)), _day(date(2026, 11, 1)))

    assert result.longest_streak == 2


def test_longest_streak_ignores_days_without_sessions():
    empty = DayReport(day=date(2026, 11, 3))
    result = _result(_day(date(2026, 11, 2)), empty, _day(date(2026, 11, 4)))

    assert result.longest_streak == 1


def test_longest_streak_is_zero_without_days():
    assert _result().longest_streak == 0


def test_busiest_weekday_uses_commit_counts_not_day_counts():
    # Two Mondays with 1 commit each vs one Thursday with 5 commits
    result = _result(
        _day(date(2026, 11, 2), commits=1),
        _day(date(2026, 11, 9), commits=1),
        _day(date(2026, 11, 5), commits=5),
    )

    assert result.busiest_weekday == "Thursday"


def test_busiest_weekday_tie_picks_earliest_weekday():
    # Friday listed first, Tuesday later, both 3 commits
    result = _result(
        _day(date(2026, 11, 6), commits=3),
        _day(date(2026, 11, 10), commits=3),
    )

    assert result.busiest_weekday == "Tuesday"


def test_busiest_weekday_is_none_without_commits():
    assert _result().busiest_weekday is None


def _config(tmp_path):
    return Config(
        developer_name="Ada",
        developer_email="ada@example.com",
        currency="EUR",
        hourly_rate=50.0,
        session_gap_hours=2.0,
        first_commit_buffer_mins=30,
        company_name="Ada Ltd",
        client_name="Customer LLC",
        path=tmp_path / ".git-chronos.toml",
    )


def _render(result, tmp_path) -> str:
    stream = io.StringIO()
    console = Console(file=stream, force_terminal=False, width=100)
    render_terminal(result, _config(tmp_path), "example/repo", "Nov", console=console)
    return stream.getvalue()


def test_terminal_report_shows_stats_panel(tmp_path):
    result = _result(
        _day(date(2026, 11, 2), commits=2),
        _day(date(2026, 11, 3), commits=4),
    )

    output = _render(result, tmp_path)

    assert "Longest streak: 2 days" in output
    assert "Busiest weekday: Tuesday" in output


def test_terminal_report_omits_stats_without_days(tmp_path):
    output = _render(_result(), tmp_path)

    assert "Longest streak" not in output
