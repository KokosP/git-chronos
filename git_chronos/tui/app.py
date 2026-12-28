# Copyright (c) sbgid.com
"""Read-only session browser: days -> sessions -> commits."""

from __future__ import annotations

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.widgets import Footer, Input, Static, Tree

from ..analyzer import AnalysisResult, DayReport, Session
from ..config import Config
from ..git_parser import Commit

SHORT_SHA = 7


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def summary_text(
    result: AnalysisResult, config: Config, repo_label: str, period_label: str
) -> Text:
    symbol = config.currency_symbol
    return Text.assemble(
        ("Repository  ", "bold cyan"), repo_label, "\n",
        ("Period      ", "bold cyan"), period_label, "\n",
        ("Rate        ", "bold cyan"), f"{symbol}{result.hourly_rate:.2f}/h", "\n",
        ("Total       ", "bold cyan"),
        (
            f"{result.total_hours:.1f} h = {symbol}{result.total_amount:,.2f}",
            "bold green",
        ),
    )


def day_label(day: DayReport, rate: float, symbol: str) -> Text:
    return Text.assemble(
        (day.day.isoformat(), "bold"),
        f"  {_plural(len(day.sessions), 'session')}  {day.hours:.1f} h  ",
        (f"{symbol}{day.hours * rate:,.2f}", "green"),
    )


def session_label(session: Session) -> Text:
    return Text.assemble(
        f"{session.start:%H:%M}-{session.end:%H:%M}  {session.minutes / 60:.1f} h  ",
        (session.task, "bold"),
        (f"  ({_plural(len(session.commits), 'commit')})", "dim"),
    )


def commit_label(commit: Commit) -> Text:
    return Text.assemble(
        (commit.sha[:SHORT_SHA], "yellow"),
        (f" {commit.timestamp:%H:%M} ", "dim"),
        commit.subject,
    )


class ChronosApp(App[None]):
    """Browse an analyzed period without changing anything."""

    TITLE = "Git-Chronos"
    # The filter Input precedes the tree in the DOM; focus the tree, not the
    # hidden Input, when the app starts.
    AUTO_FOCUS = "#sessions"
    CSS = """
    #summary {
        padding: 1 2;
        border-bottom: solid $primary;
    }
    #filter {
        display: none;
        visibility: hidden;
    }
    #filter.visible {
        display: block;
        visibility: visible;
    }
    #sessions {
        height: 1fr;
    }
    """
    BINDINGS = [
        Binding("q", "quit", "Quit"),
        # Textual binds Ctrl+C to a "press Ctrl+Q to quit" hint; quit directly instead.
        Binding("ctrl+c", "quit", "Quit", show=False, priority=True),
        Binding("/", "focus_filter", "Filter"),
        Binding("escape", "clear_filter", "Clear filter", show=False, priority=True),
    ]

    def __init__(
        self,
        result: AnalysisResult,
        config: Config,
        repo_label: str,
        period_label: str,
    ) -> None:
        super().__init__()
        self.result = result
        self.config = config
        self.repo_label = repo_label
        self.period_label = period_label

    def compose(self) -> ComposeResult:
        yield Static(
            summary_text(self.result, self.config, self.repo_label, self.period_label),
            id="summary",
        )
        yield Input(
            placeholder="Filter by task name... (Esc to clear)", id="filter"
        )
        yield self._session_tree()
        yield Footer()

    def on_mount(self) -> None:
        # Tree starts with no highlighted line; put the cursor on the first day.
        self.query_one("#sessions", Tree).cursor_line = 0

    def action_focus_filter(self) -> None:
        filter_input = self.query_one("#filter", Input)
        filter_input.add_class("visible")
        filter_input.focus()

    def action_clear_filter(self) -> None:
        filter_input = self.query_one("#filter", Input)
        # Clearing the value fires on_input_changed, which rebuilds the full tree.
        filter_input.value = ""
        filter_input.remove_class("visible")
        self.query_one("#sessions", Tree).focus()

    def on_input_changed(self, event: Input.Changed) -> None:
        self._apply_filter(event.value)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        # Keep the filter applied; hand keyboard navigation back to the tree.
        event.input.remove_class("visible")
        self.query_one("#sessions", Tree).focus()

    def _apply_filter(self, filter_text: str) -> None:
        tree = self.query_one("#sessions", Tree)
        tree.clear()
        self._populate_session_tree(tree, filter_text)
        tree.root.expand()
        if tree.root.children:
            tree.cursor_line = 0

    def _session_tree(self, filter_text: str = "") -> Tree[None]:
        tree: Tree[None] = Tree("Sessions", id="sessions")
        tree.show_root = False
        self._populate_session_tree(tree, filter_text)
        tree.root.expand()
        return tree

    def _populate_session_tree(self, tree: Tree[None], filter_text: str = "") -> None:
        needle = filter_text.strip().lower()
        symbol = self.config.currency_symbol
        for day in self.result.days:
            sessions = [
                session
                for session in day.sessions
                if not needle or needle in session.task.lower()
            ]
            if needle and not sessions:
                continue
            day_node = tree.root.add(day_label(day, self.result.hourly_rate, symbol), expand=True)
            for session in sessions:
                session_node = day_node.add(session_label(session), expand=True)
                for commit in session.commits:
                    session_node.add_leaf(commit_label(commit))
        if not self.result.days:
            tree.root.add_leaf(Text("No commits in this period.", style="dim"))
