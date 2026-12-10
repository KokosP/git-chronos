# Copyright (c) sbgid.com
"""CSV export of the time report."""

from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

from ..analyzer import AnalysisResult
from ..config import Config

HEADERS = ["date", "sessions", "hours", "rate", "amount", "tasks"]

COMMIT_HEADERS = ["timestamp", "sha", "subject"]


def export_csv(
    result: AnalysisResult,
    config: Config,
    out_dir: Path,
    period_label: str,
    out_path: Path | None = None,
    verbose: bool = False,
) -> Path:
    """Write one row per day to a .csv file and return its path.

    When ``verbose`` is true, appends a blank row followed by a ``COMMIT_HEADERS``
    section listing each counted commit (timestamp, short SHA, subject).
    """
    if out_path is None:
        filename = f"git-chronos-report-{datetime.now().strftime('%Y%m%d-%H%M%S')}.csv"
        out_path = Path(out_dir) / filename

    # utf-8-sig adds a BOM so Excel detects UTF-8; newline="" is required by csv
    with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=config.csv_delimiter)
        writer.writerow(HEADERS)
        for day in result.days:
            hours = round(day.hours, 2)
            writer.writerow([
                day.day.isoformat(),
                len(day.sessions),
                f"{hours:.2f}",
                f"{result.hourly_rate:.2f}",
                f"{hours * result.hourly_rate:.2f}",
                ", ".join(day.tasks),
            ])
        total_sessions = sum(len(d.sessions) for d in result.days)
        writer.writerow([
            "TOTAL",
            total_sessions,
            f"{result.total_hours:.2f}",
            "",
            f"{result.total_amount:.2f}",
            "",
        ])
        if verbose:
            writer.writerow([])
            writer.writerow(COMMIT_HEADERS)
            for day in result.days:
                for session in day.sessions:
                    for commit in session.commits:
                        writer.writerow([
                            commit.timestamp.strftime("%Y-%m-%d %H:%M"),
                            commit.sha[:7],
                            commit.subject,
                        ])
    return out_path
