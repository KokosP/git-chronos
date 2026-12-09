# Copyright (c) sbgid.com

"""Commit exclusion: [exclude] shas config and analyzer filtering."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import toml
from git import Actor, Repo
from typer.testing import CliRunner

from git_chronos import config as config_module
from git_chronos.analyzer import analyze_commits
from git_chronos.cli import app
from git_chronos.config import ConfigError, init_config, load_config
from git_chronos.git_parser import Commit

SHA_A = "a" * 40
SHA_B = "b1c2d3e4f5" + "0" * 30
SHA_C = "c" * 40


def _commit(sha: str, hour: int, minute: int = 0) -> Commit:
    return Commit(sha=sha, timestamp=datetime(2026, 11, 13, hour, minute), subject="Update")


def _analyze(commits, exclude_shas=()):
    return analyze_commits(
        commits,
        session_gap_hours=2,
        buffer_mins=0,
        hourly_rate=50.0,
        currency="USD",
        exclude_shas=exclude_shas,
    )


# --- analyzer -----------------------------------------------------------------


def test_excluded_full_sha_is_dropped_from_hours():
    commits = [_commit(SHA_A, 9), _commit(SHA_B, 10), _commit(SHA_C, 11)]

    result = _analyze(commits, exclude_shas=(SHA_C,))

    assert result.total_hours == 1.0
    assert result.total_amount == 50.0
    assert [c.sha for c in result.days[0].sessions[0].commits] == [SHA_A, SHA_B]


def test_short_sha_prefix_excludes_commit():
    commits = [_commit(SHA_A, 9), _commit(SHA_B, 10), _commit(SHA_C, 11)]

    result = _analyze(commits, exclude_shas=("b1c2d3e",))

    assert [c.sha for c in result.days[0].sessions[0].commits] == [SHA_A, SHA_C]


def test_excluding_every_commit_of_a_day_drops_the_day():
    commits = [_commit(SHA_A, 9), _commit(SHA_B, 10)]

    result = _analyze(commits, exclude_shas=(SHA_A, SHA_B))

    assert result.days == []
    assert result.total_hours == 0


def test_no_exclusions_keeps_current_behavior():
    commits = [_commit(SHA_A, 9), _commit(SHA_B, 10), _commit(SHA_C, 11)]

    assert _analyze(commits).total_hours == 2.0


# --- config -------------------------------------------------------------------


def _write_config(path: Path, exclude: dict | None = None) -> Path:
    init_config(path)
    data = toml.load(path)
    data["developer"]["email"] = "ada@example.com"
    if exclude is not None:
        data["exclude"] = exclude
    path.write_text(toml.dumps(data), encoding="utf-8")
    return path


def test_absent_exclude_section_excludes_nothing(tmp_path):
    cfg, _ = load_config(_write_config(tmp_path / ".git-chronos.toml"))

    assert cfg.exclude_shas == ()


def test_empty_shas_list_excludes_nothing(tmp_path):
    cfg, _ = load_config(_write_config(tmp_path / ".git-chronos.toml", {"shas": []}))

    assert cfg.exclude_shas == ()


def test_shas_are_read_and_normalized_to_lowercase(tmp_path):
    path = _write_config(tmp_path / ".git-chronos.toml", {"shas": [" B1C2D3E ", SHA_A]})

    cfg, _ = load_config(path)

    assert cfg.exclude_shas == ("b1c2d3e", SHA_A)


@pytest.mark.parametrize(
    "shas",
    [
        "b1c2d3e",          # not a list
        ["b1c2d3"],         # shorter than 7 characters
        ["zzzzzzz"],        # not hexadecimal
        [1234567],          # not a string
        ["a" * 41],         # longer than a SHA-1
    ],
)
def test_invalid_shas_are_rejected(tmp_path, shas):
    path = _write_config(tmp_path / ".git-chronos.toml", {"shas": shas})

    with pytest.raises(ConfigError, match=r"exclude\.shas"):
        load_config(path)


# --- CLI ----------------------------------------------------------------------


def _repo_with_two_commits(tmp_path: Path) -> tuple[Path, str]:
    repo_path = tmp_path / "repo"
    author = Actor("Ada", "ada@example.com")
    start = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(days=1)
    shas = []
    with Repo.init(repo_path, mkdir=True) as repo:
        for i, offset in enumerate((0, 60)):
            (repo_path / f"f{i}.txt").write_text(str(i), encoding="utf-8")
            repo.index.add([f"f{i}.txt"])
            when = f"{int((start + timedelta(minutes=offset)).timestamp())} +0000"
            commit = repo.index.commit(
                f"commit {i}", author=author, committer=author,
                author_date=when, commit_date=when,
            )
            shas.append(commit.hexsha)
    return repo_path, shas[1]


def test_analyze_applies_exclusions_from_config(tmp_path, monkeypatch):
    repo_path, second_sha = _repo_with_two_commits(tmp_path)
    config_path = _write_config(tmp_path / ".git-chronos.toml", {"shas": [second_sha[:7]]})
    data = toml.load(config_path)
    data["algorithm"]["first_commit_buffer_mins"] = 0
    config_path.write_text(toml.dumps(data), encoding="utf-8")
    monkeypatch.setattr(config_module, "config_path", lambda: config_path)

    result = CliRunner().invoke(app, ["analyze", str(repo_path), "--export", "json"])

    assert result.exit_code == 0, result.output
    # Without the exclusion the two commits form a 1-hour session.
    assert json.loads(result.stdout)["total_hours"] == 0.0
