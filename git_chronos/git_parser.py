# Copyright (c) sbgid.com
"""Extraction of commit history from a local Git repository via GitPython."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from configparser import NoOptionError, NoSectionError
from datetime import date, datetime
from pathlib import Path

from git import GitCommandError, InvalidGitRepositoryError, NoSuchPathError, Repo


def detect_git_email(repo_path: str | Path) -> str | None:
    """Read ``user.email`` from git config (repository first, then global)."""
    try:
        repo = Repo(str(Path(repo_path).resolve()))
    except (InvalidGitRepositoryError, NoSuchPathError):
        return None
    try:
        with repo.config_reader("repository") as reader:
            value = str(reader.get_value("user", "email", default="")).strip()
            if value:
                return value
    except (NoSectionError, NoOptionError, OSError, ValueError):
        pass
    try:
        value = str(repo.git.config("--global", "--get", "user.email")).strip()
        if value:
            return value
    except GitCommandError:
        pass
    return None


class RepositoryError(Exception):
    """Raised when the target path is not a readable Git repository."""


@dataclass(frozen=True)
class Commit:
    sha: str
    timestamp: datetime
    subject: str


def _iter_refs(repo: Repo):
    """Yield unique commits reachable from every ref (branches, tags,
    remote-tracking refs). Stash commits are skipped: they are not work."""
    seen: set[str] = set()
    for ref in repo.refs:
        if ref.name == "stash":
            continue
        try:
            for item in repo.iter_commits(ref):
                if item.hexsha not in seen:
                    seen.add(item.hexsha)
                    yield item
        except (GitCommandError, ValueError):
            continue


def get_commits(
    repo_path: str | Path,
    email: str | Sequence[str],
    since: date | None = None,
    until: date | None = None,
    all_branches: bool = False,
) -> list[Commit]:
    """Return commits authored by any given email in chronological order.

    ``since`` / ``until`` are inclusive calendar-day bounds; ``None`` removes
    the corresponding bound. By default only the history of the current
    branch (HEAD) is read; ``all_branches=True`` counts every ref.
    """
    try:
        repo = Repo(str(Path(repo_path).resolve()))
    except (InvalidGitRepositoryError, NoSuchPathError) as exc:
        raise RepositoryError(f"Not a Git repository: {repo_path}") from exc

    addresses = (email,) if isinstance(email, str) else email
    needles = {address.strip().lower() for address in addresses if address.strip()}
    commits: list[Commit] = []
    try:
        iterator = _iter_refs(repo) if all_branches else repo.iter_commits()
        for item in iterator:
            author_email = (item.author.email or "").lower()
            if needles and author_email not in needles:
                continue
            ts = item.committed_datetime
            if since and ts.date() < since:
                continue
            if until and ts.date() > until:
                continue
            subject = item.message.strip().splitlines()[0] if item.message else ""
            commits.append(Commit(sha=item.hexsha[:8], timestamp=ts, subject=subject))
    except ValueError as exc:
        raise RepositoryError(f"Cannot read history in {repo_path}: {exc}") from exc

    return sorted(commits, key=lambda c: c.timestamp)
