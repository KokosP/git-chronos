# Copyright (c) sbgid.com
"""Markdown export of the time report."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from ..analyzer import AnalysisResult
from ..config import Config

HEADERS = ["Date", "Sessions", "Hours", "Rate", "Amount", "Tasks"]

def _cell(value: str) -> str:
    """Escape a Markdown table cell."""
    return value.replace("|", "\\|").replace("\n", " ")

def export_markdown(
    result: AnalysisResult,
    config: Config,
    out_dir: Path,
    period_label: str,
    repo_label: str | None = None,
) -> Path:
    """Write a Markdown report and return its path.

    The document is a short header (repository, period, rate, total) followed
    by one table row per day. ``repo_label`` defaults to the current working
    directory, so callers that analyzed another repository can pass its path.
    """
    symbol = config.currency_symbol
    repo = repo_label or str(Path.cwd().resolve())
    rate = result.hourly_rate
    total_hours = float(result.total_hours)
    total_amount = float(result.total_amount)

    header = "\n".join([
        "# Git-Chronos Time Report",
        "",
        f"- **Repository:** {repo}",
        f"- **Period:** {period_label}",
        f"- **Rate:** {symbol}{rate:.2f}/h",
        (
            f"- **Total:** {total_hours:.2f} h × {symbol}{rate:.2f}/h "
            f"= {symbol}{total_amount:,.2f}"
        ),
        "",
        "| " + " | ".join(HEADERS) + " |",
        "|------|----------|-------|------|--------|-------|",
    ])

    rows: list[str] = []
    for day in result.days:
        hours = round(day.hours, 2)  # same rounding as the Excel/CSV exports
        rows.append(
            f"| {day.day.isoformat()} "
            f"| {len(day.sessions)} "
            f"| {hours:.2f} "
            f"| {rate:.2f} "
            f"| {hours * rate:.2f} "
            f"| {_cell(', '.join(day.tasks))} |"
        )

    body = "\n".join(rows) if rows else "_No sessions in this period._"
    document = header + "\n" + body + "\n"

    filename = f"git-chronos-report-{datetime.now().strftime('%Y%m%d-%H%M%S')}.md"
    out_path = Path(out_dir) / filename
    out_path.write_text(document, encoding="utf-8")
    return out_path