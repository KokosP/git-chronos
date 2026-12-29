# Copyright (c) sbgid.com

"""TUI skeleton: read-only session browser driven headlessly via Textual's pilot."""

import asyncio
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import toml
from git import Actor, Repo
from textual.widgets import Footer, Input, Static, Tree
from typer.testing import CliRunner

from git_chronos import config as config_module
from git_chronos.analyzer import AnalysisResult, DayReport, Session
from git_chronos.cli import app as cli_app
from git_chronos.config import Config, init_config
from git_chronos.git_parser import Commit
from git_chronos.tui.app import ChronosApp


def _config(tmp_path: Path) -> Config:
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


def _commit(sha: str, when: datetime, subject: str) -> Commit:
    return Commit(sha=sha, timestamp=when, subject=subject)


def _result() -> AnalysisResult:
    d1 = datetime(2026, 11, 13)
    d2 = datetime(2026, 11, 14)
    return AnalysisResult(
        days=[
            DayReport(day=date(2026, 11, 13), sessions=[
                Session(d1.replace(hour=9), d1.replace(hour=11), [
                    _commit("a1b2c3d4e5", d1.replace(hour=10), "ALPHA-1: parser"),
                    _commit("b2c3d4e5f6", d1.replace(hour=11), "ALPHA-1: tests"),
                ], "ALPHA-1"),
                Session(d1.replace(hour=14), d1.replace(hour=15), [
                    _commit("c3d4e5f6a7", d1.replace(hour=15), "docs: readme"),
                ], "docs"),
            ]),
            DayReport(day=date(2026, 11, 14), sessions=[
                Session(d2.replace(hour=10), d2.replace(hour=11, minute=30), [
                    _commit("d4e5f6a7b8", d2.replace(hour=11, minute=30), "fix bug"),
                ], "General"),
            ]),
        ],
        hourly_rate=50.0,
        currency="EUR",
        task_hours={"ALPHA-1": 2.0, "docs": 1.0, "General": 1.5},
    )


def _app(tmp_path: Path) -> ChronosApp:
    return ChronosApp(_result(), _config(tmp_path), "example/repo", "13-14 Nov")


def _run(coro):
    return asyncio.run(coro)


# --- layout -------------------------------------------------------------------


def test_header_shows_repo_period_rate_and_total(tmp_path):
    async def scenario():
        app = _app(tmp_path)
        async with app.run_test():
            return str(app.query_one("#summary", Static).render())

    summary = _run(scenario())

    assert "example/repo" in summary
    assert "13-14 Nov" in summary
    assert "€50.00/h" in summary
    assert "4.5 h" in summary
    assert "€225.00" in summary


def test_tree_lists_days_then_sessions_then_commits(tmp_path):
    async def scenario():
        app = _app(tmp_path)
        async with app.run_test():
            tree = app.query_one("#sessions", Tree)
            return [
                (
                    day.label.plain,
                    [
                        (s.label.plain, [c.label.plain for c in s.children])
                        for s in day.children
                    ],
                )
                for day in tree.root.children
            ]

    days = _run(scenario())

    assert [d[0].split()[0] for d in days] == ["2026-11-13", "2026-11-14"]
    first_day, first_sessions = days[0]
    assert "3.0 h" in first_day and "€150.00" in first_day
    session_label, commit_labels = first_sessions[0]
    assert "09:00-11:00" in session_label
    assert "ALPHA-1" in session_label
    assert "2.0 h" in session_label
    assert commit_labels == ["a1b2c3d 10:00 ALPHA-1: parser", "b2c3d4e 11:00 ALPHA-1: tests"]


def test_footer_is_shown(tmp_path):
    async def scenario():
        app = _app(tmp_path)
        async with app.run_test():
            return len(app.query(Footer))

    assert _run(scenario()) == 1


def test_tree_is_scrollable_and_focused(tmp_path):
    async def scenario():
        app = _app(tmp_path)
        async with app.run_test(size=(80, 8)) as pilot:
            tree = app.query_one("#sessions", Tree)
            focused = app.focused is tree
            can_scroll = tree.max_scroll_y > 0
            await pilot.press("end")
            await pilot.pause()
            return focused, can_scroll, tree.scroll_offset.y, tree.cursor_node.label.plain

    focused, can_scroll, scrolled_to, last = _run(scenario())

    assert focused
    assert can_scroll
    assert scrolled_to > 0
    assert last.startswith("d4e5f6a")


def test_first_day_is_highlighted_on_start(tmp_path):
    async def scenario():
        app = _app(tmp_path)
        async with app.run_test():
            node = app.query_one("#sessions", Tree).cursor_node
            return node.label.plain if node else None

    label = _run(scenario())

    assert label is not None and label.startswith("2026-11-13")


def test_empty_result_shows_placeholder(tmp_path):
    async def scenario():
        empty = AnalysisResult(days=[], hourly_rate=50.0, currency="EUR", task_hours={})
        app = ChronosApp(empty, _config(tmp_path), "example/repo", "Nov")
        async with app.run_test():
            tree = app.query_one("#sessions", Tree)
            return [node.label.plain for node in tree.root.children]

    assert _run(scenario()) == ["No commits in this period."]


# --- filtering ----------------------------------------------------------------


def _outline(tree: Tree) -> list[tuple[str, list[str]]]:
    return [
        (day.label.plain.split()[0], [s.label.plain for s in day.children])
        for day in tree.root.children
    ]


async def _type(pilot, text: str) -> None:
    for char in text:
        await pilot.press(char)


def test_slash_focuses_filter_input(tmp_path):
    async def scenario():
        app = _app(tmp_path)
        async with app.run_test() as pilot:
            await pilot.pause()
            filter_input = app.query_one("#filter", Input)
            tree = app.query_one("#sessions", Tree)
            was_hidden = not filter_input.display
            tree_focused = app.focused is tree
            await pilot.press("/")
            await pilot.pause()
            return was_hidden, tree_focused, filter_input.display, app.focused is filter_input

    was_hidden, tree_focused, shown, focused = _run(scenario())

    assert was_hidden
    assert tree_focused
    assert shown
    assert focused


def test_filter_narrows_sessions_by_task_case_insensitively(tmp_path):
    async def scenario():
        app = _app(tmp_path)
        async with app.run_test() as pilot:
            tree = app.query_one("#sessions", Tree)
            await pilot.press("/")
            await _type(pilot, "alp")  # live filtering on each keystroke
            await pilot.pause()
            partial = _outline(tree)
            await _type(pilot, "ha")
            await pilot.pause()
            summary = str(app.query_one("#summary", Static).render())
            return partial, _outline(tree), summary

    partial, filtered, summary = _run(scenario())

    assert [date for date, _ in partial] == ["2026-11-13"]
    assert [date for date, _ in filtered] == ["2026-11-13"]
    assert len(filtered[0][1]) == 1
    assert "ALPHA-1" in filtered[0][1][0]
    # Summary header stays intact while filtering.
    assert "example/repo" in summary
    assert "€225.00" in summary


def test_filter_omits_days_without_matching_sessions(tmp_path):
    async def scenario():
        app = _app(tmp_path)
        async with app.run_test() as pilot:
            tree = app.query_one("#sessions", Tree)
            await pilot.press("/")
            await _type(pilot, "GENERAL")
            await pilot.pause()
            return _outline(tree)

    outline = _run(scenario())

    assert [date for date, _ in outline] == ["2026-11-14"]
    assert len(outline[0][1]) == 1
    assert "General" in outline[0][1][0]


def test_filter_with_no_matches_shows_no_sessions(tmp_path):
    async def scenario():
        app = _app(tmp_path)
        async with app.run_test() as pilot:
            tree = app.query_one("#sessions", Tree)
            await pilot.press("/")
            await _type(pilot, "zzz")
            await pilot.pause()
            return _outline(tree)

    assert _run(scenario()) == []


def test_typing_in_filter_does_not_quit(tmp_path):
    async def scenario():
        app = _app(tmp_path)
        async with app.run_test() as pilot:
            filter_input = app.query_one("#filter", Input)
            await pilot.press("/")
            await pilot.press("q")
            await pilot.pause()
            return filter_input.value, app.return_code

    value, return_code = _run(scenario())

    assert value == "q"
    assert return_code is None


def test_escape_clears_filter_and_restores_full_tree(tmp_path):
    async def scenario():
        app = _app(tmp_path)
        async with app.run_test() as pilot:
            tree = app.query_one("#sessions", Tree)
            filter_input = app.query_one("#filter", Input)
            await pilot.press("/")
            await _type(pilot, "docs")
            await pilot.pause()
            filtered = _outline(tree)
            await pilot.press("escape")
            await pilot.pause()
            return (
                filtered,
                _outline(tree),
                filter_input.value,
                filter_input.display,
                app.focused is tree,
            )

    filtered, restored, value, shown, tree_focused = _run(scenario())

    assert [date for date, _ in filtered] == ["2026-11-13"]
    assert len(filtered[0][1]) == 1 and "docs" in filtered[0][1][0]
    assert [date for date, _ in restored] == ["2026-11-13", "2026-11-14"]
    assert [len(sessions) for _, sessions in restored] == [2, 1]
    assert value == ""
    assert not shown
    assert tree_focused


def test_enter_keeps_filter_and_returns_to_tree(tmp_path):
    async def scenario():
        app = _app(tmp_path)
        async with app.run_test() as pilot:
            tree = app.query_one("#sessions", Tree)
            filter_input = app.query_one("#filter", Input)
            await pilot.press("/")
            await _type(pilot, "docs")
            await pilot.pause()
            await pilot.press("enter")
            await pilot.pause()
            return _outline(tree), filter_input.value, app.focused is tree

    outline, value, tree_focused = _run(scenario())

    assert [date for date, _ in outline] == ["2026-11-13"]
    assert value == "docs"
    assert tree_focused


# --- exiting ------------------------------------------------------------------


def _exit_code_after(tmp_path: Path, key: str) -> int | None:
    async def scenario():
        app = _app(tmp_path)
        async with app.run_test() as pilot:
            await pilot.press(key)
            await pilot.pause()
            return app.return_code

    return _run(scenario())


def test_q_exits(tmp_path):
    assert _exit_code_after(tmp_path, "q") == 0


def test_ctrl_c_exits(tmp_path):
    assert _exit_code_after(tmp_path, "ctrl+c") == 0


# --- CLI ----------------------------------------------------------------------


def _repo_with_commit(tmp_path: Path, email: str = "ada@example.com") -> Path:
    repo_path = tmp_path / "repo"
    author = Actor("Someone", email)
    when = f"{int((datetime.now(timezone.utc) - timedelta(days=1)).timestamp())} +0000"
    with Repo.init(repo_path, mkdir=True) as repo:
        (repo_path / "a.txt").write_text("a", encoding="utf-8")
        repo.index.add(["a.txt"])
        repo.index.commit("TUI-1: hello", author=author, committer=author,
                          author_date=when, commit_date=when)
    return repo_path


def _use_config(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / ".git-chronos.toml"
    init_config(path)
    data = toml.load(path)
    data["developer"]["email"] = "ada@example.com"
    path.write_text(toml.dumps(data), encoding="utf-8")
    monkeypatch.setattr(config_module, "config_path", lambda: path)


def test_tui_command_runs_the_analysis_pipeline(tmp_path, monkeypatch):
    _use_config(tmp_path, monkeypatch)
    repo_path = _repo_with_commit(tmp_path)
    launched = []
    monkeypatch.setattr(ChronosApp, "run", lambda self, *a, **kw: launched.append(self))

    result = CliRunner().invoke(cli_app, ["tui", str(repo_path), "--rate", "80", "--currency", "gbp"])

    assert result.exit_code == 0, result.output
    assert len(launched) == 1
    tui = launched[0]
    assert tui.result.hourly_rate == 80.0
    assert tui.config.currency == "GBP"
    assert tui.period_label == "Last 30 days"
    assert tui.result.days[0].sessions[0].task == "TUI-1"


def test_tui_command_without_commits_does_not_launch(tmp_path, monkeypatch):
    _use_config(tmp_path, monkeypatch)
    repo_path = _repo_with_commit(tmp_path, email="someone-else@example.com")
    launched = []
    monkeypatch.setattr(ChronosApp, "run", lambda self, *a, **kw: launched.append(self))

    result = CliRunner().invoke(cli_app, ["tui", str(repo_path)])

    assert result.exit_code == 0
    assert launched == []
    assert "No commits" in result.output


def test_tui_shares_analyze_options():
    result = CliRunner().invoke(cli_app, ["tui", "--help"])

    assert result.exit_code == 0
    # typer/click versions differ in how they wrap styled text: the two dashes of a
    # long option may be separate ANSI spans, so assert on the plain text.
    output = re.sub(r"\x1b\[[0-9;]*m", "", result.output)
    for option in ("--period", "--since", "--until", "--all", "--rate", "--currency"):
        assert option in output
