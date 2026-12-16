# Copyright (c) sbgid.com
"""Billable-time engine: groups commits into work sessions per day."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from .git_parser import Commit

TASK_PATTERN = re.compile(r"^\s*([A-Za-z]+-\d+|[a-zA-Z][\w-]*)\s*:")
DEFAULT_TASK = "General"
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


@dataclass
class Session:
    start: datetime
    end: datetime
    commits: list[Commit]
    task: str
    min_minutes: float = 0.0

    @property
    def minutes(self) -> float:
        return max((self.end - self.start).total_seconds() / 60, self.min_minutes, 0.0)


@dataclass
class DayReport:
    day: date
    sessions: list[Session] = field(default_factory=list)
    round_mins: int = 0

    @property
    def hours(self) -> float:
        total_minutes = sum(s.minutes for s in self.sessions)
        if self.round_mins > 0:
            # Round UP to nearest increment
            import math
            total_minutes = math.ceil(total_minutes / self.round_mins) * self.round_mins
        return total_minutes / 60

    @property
    def tasks(self) -> list[str]:
        seen: list[str] = []
        for s in self.sessions:
            if s.task not in seen:
                seen.append(s.task)
        return seen


@dataclass
class AnalysisResult:
    days: list[DayReport]
    hourly_rate: float
    currency: str
    task_hours: dict[str, float]

    @property
    def total_hours(self) -> float:
        return sum(d.hours for d in self.days)

    @property
    def total_amount(self) -> float:
        return self.total_hours * self.hourly_rate

    @property
    def longest_streak(self) -> int:
        """Longest run of consecutive calendar days with at least one session."""
        best = run = 0
        prev: date | None = None
        for day in sorted({d.day for d in self.days if d.sessions}):
            run = run + 1 if prev is not None and day - prev == timedelta(days=1) else 1
            best = max(best, run)
            prev = day
        return best

    @property
    def busiest_weekday(self) -> str | None:
        """Weekday with the most commits; ties pick the earliest (Monday first)."""
        counts = [0] * 7
        for d in self.days:
            counts[d.day.weekday()] += sum(len(s.commits) for s in d.sessions)
        if not any(counts):
            return None
        return WEEKDAYS[counts.index(max(counts))]


def _detect_task(group: list[Commit]) -> str:
    for commit in group:
        match = TASK_PATTERN.match(commit.subject)
        if match:
            return match.group(1)
    return DEFAULT_TASK


def analyze_commits(
    commits: list[Commit],
    session_gap_hours: float,
    buffer_mins: int,
    hourly_rate: float,
    currency: str,
    exclude_shas: Sequence[str] = (),
    min_session_mins: int = 0,
    round_mins: int = 0,
) -> AnalysisResult:
    """Group commits into sessions and compute billable hours.

    Rules:
    - commits are sorted chronologically and grouped by calendar day;
    - a gap between consecutive commits larger than ``session_gap_hours``
      closes the current session (the gap itself is unpaid rest);
    - ``buffer_mins`` is added before the first commit of every session,
      since code is written before it is committed;
    - a session shorter than ``min_session_mins`` bills that minimum, so a
      quick fix is not free (0 disables the floor);
    - a session is attributed to the first task pattern found in its
      commit subjects (``TASK-123:``, ``feature:``, ...);
    - commits whose SHA starts with any of ``exclude_shas`` are left out
      entirely, as if they had never been made;
    - when ``round_mins`` > 0, each day's total is rounded UP to the nearest
      increment (e.g., 15 for 15-minute billing increments).
    """
    prefixes = tuple(sha.lower() for sha in exclude_shas)
    kept = [c for c in commits if not (prefixes and c.sha.lower().startswith(prefixes))]

    by_day: dict[date, list[Commit]] = defaultdict(list)
    for commit in sorted(kept, key=lambda c: c.timestamp):
        by_day[commit.timestamp.date()].append(commit)

    gap = timedelta(hours=session_gap_hours)
    buffer = timedelta(minutes=buffer_mins)
    days: list[DayReport] = []
    task_hours: dict[str, float] = defaultdict(float)

    for day, day_commits in sorted(by_day.items()):
        groups: list[list[Commit]] = [[day_commits[0]]]
        for prev, cur in zip(day_commits, day_commits[1:]):
            if cur.timestamp - prev.timestamp <= gap:
                groups[-1].append(cur)
            else:
                groups.append([cur])

        report = DayReport(day=day, round_mins=round_mins)
        for group in groups:
            session = Session(
                start=group[0].timestamp - buffer,
                end=group[-1].timestamp,
                commits=group,
                task=_detect_task(group),
                min_minutes=min_session_mins,
            )
            report.sessions.append(session)
            task_hours[session.task] += session.minutes / 60
        days.append(report)

    return AnalysisResult(
        days=days,
        hourly_rate=hourly_rate,
        currency=currency,
        task_hours=dict(task_hours),
    )
