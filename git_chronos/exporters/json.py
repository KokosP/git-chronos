# Copyright (c) sbgid.com
"""JSON export of the time report."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from ..analyzer import AnalysisResult
from ..config import Config


def format_json(result: AnalysisResult, period_label: str) -> str:
    """Serialize a report for stdout or a file."""
    days = []
    for day in result.days:
        hours = round(day.hours, 2)
        days.append({
            "date": day.day.isoformat(),
            "sessions": len(day.sessions),
            "hours": hours,
            "amount": round(hours * result.hourly_rate, 2),
            "tasks": day.tasks,
        })

    return json.dumps({
        "period_label": period_label,
        "currency": result.currency,
        "hourly_rate": result.hourly_rate,
        "days": days,
        "task_hours": {task: round(hours, 2) for task, hours in result.task_hours.items()},
        "total_hours": round(float(result.total_hours), 2),
        "total_amount": round(float(result.total_amount), 2),
    }, indent=2, allow_nan=False)


def export_json(
    result: AnalysisResult,
    config: Config,
    out_dir: Path,
    period_label: str,
) -> Path:
    """Write a JSON file and return its path."""
    filename = f"git-chronos-report-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    out_path = Path(out_dir) / filename
    out_path.write_text(format_json(result, period_label) + "\n", encoding="utf-8")
    return out_path
