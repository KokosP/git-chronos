# Copyright (c) sbgid.com

"""Per-repository overrides via ``<repo>/.git-chronos.toml`` (#49)."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import toml
from git import Actor, Repo
from typer.testing import CliRunner

from git_chronos import config as config_module
from git_chronos.cli import app
from git_chronos.config import (
    ConfigError,
    init_config,
    load_config,
    merge_repo_config,
)


def _write_user_config(path: Path) -> Path:
    init_config(path)
    data = toml.load(path)
    data["developer"]["email"] = "ada@example.com"
    data["algorithm"]["first_commit_buffer_mins"] = 0
    data["exclude"] = {"shas": ["aaaaaaa"]}
    path.write_text(toml.dumps(data), encoding="utf-8")
    return path


def _write_repo_config(repo_path: Path, data: dict) -> Path:
    repo_path.mkdir(parents=True, exist_ok=True)
    path = repo_path / ".git-chronos.toml"
    path.write_text(toml.dumps(data), encoding="utf-8")
    return path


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
                f"commit {i}",
                author=author,
                committer=author,
                author_date=when,
                commit_date=when,
            )
            shas.append(commit.hexsha)
    return repo_path, shas[1]


# --- merge_repo_config --------------------------------------------------------


def test_missing_repo_file_returns_user_config_unchanged(tmp_path):
    base, _ = load_config(_write_user_config(tmp_path / ".git-chronos.toml"))
    repo_path = tmp_path / "repo"
    repo_path.mkdir()

    assert merge_repo_config(base, repo_path) == base


def test_repo_file_overrides_only_the_keys_it_defines(tmp_path):
    base, _ = load_config(_write_user_config(tmp_path / ".git-chronos.toml"))
    repo_path = tmp_path / "repo"
    _write_repo_config(
        repo_path,
        {
            "finance": {"hourly_rate": 99.0},
            "reporting": {"client_name": "Repo Client"},
        },
    )

    merged = merge_repo_config(base, repo_path)

    assert merged.hourly_rate == 99.0
    assert merged.client_name == "Repo Client"
    # Everything else still comes from the user config.
    assert merged.currency == base.currency == "USD"
    assert merged.company_name == base.company_name
    assert merged.developer_email == base.developer_email
    assert merged.session_gap_hours == base.session_gap_hours
    assert merged.path == base.path


def test_repo_file_can_override_email_algorithm_and_exclude(tmp_path):
    base, _ = load_config(_write_user_config(tmp_path / ".git-chronos.toml"))
    repo_path = tmp_path / "repo"
    _write_repo_config(
        repo_path,
        {
            "developer": {"email": ["ada@example.com", "bob@example.com"]},
            "algorithm": {"session_gap_hours": 4.0},
            "exclude": {"shas": ["B1C2D3E"]},
        },
    )

    merged = merge_repo_config(base, repo_path)

    assert merged.developer_email == ("ada@example.com", "bob@example.com")
    assert merged.session_gap_hours == 4.0
    # A defined exclude.shas replaces the user list instead of extending it.
    assert merged.exclude_shas == ("b1c2d3e",)


def test_empty_repo_file_changes_nothing(tmp_path):
    base, _ = load_config(_write_user_config(tmp_path / ".git-chronos.toml"))
    repo_path = tmp_path / "repo"
    repo_path.mkdir()
    (repo_path / ".git-chronos.toml").write_text("", encoding="utf-8")

    assert merge_repo_config(base, repo_path) == base


def test_repo_file_that_is_the_user_config_is_not_remerged(tmp_path):
    config_path = _write_user_config(tmp_path / ".git-chronos.toml")
    data = toml.load(config_path)
    data["bogus"] = {"x": 1}  # load_config ignores unknown user sections
    config_path.write_text(toml.dumps(data), encoding="utf-8")
    base, _ = load_config(config_path)

    assert merge_repo_config(base, tmp_path) == base


@pytest.mark.parametrize(
    ("overrides", "match"),
    [
        ({"bogus": {"x": 1}}, r"unknown section \[bogus\]"),
        ({"finance": {"bogus": 1}}, r"unknown key finance\.bogus"),
        ({"finance": {"hourly_rate": -1}}, r"finance\.hourly_rate must be >= 0"),
        ({"reporting": {"csv_delimiter": "|"}}, r"reporting\.csv_delimiter"),
        ({"exclude": {"shas": ["zzzzzzz"]}}, r"exclude\.shas"),
        ({"developer": {"email": []}}, r"developer\.email"),
        ({"finance": "not-a-table"}, r"\[finance\] must be a table"),
    ],
)
def test_invalid_repo_file_is_rejected(tmp_path, overrides, match):
    base, _ = load_config(_write_user_config(tmp_path / ".git-chronos.toml"))
    repo_path = tmp_path / "repo"
    repo_file = _write_repo_config(repo_path, overrides)

    with pytest.raises(ConfigError, match=match) as excinfo:
        merge_repo_config(base, repo_path)
    assert str(repo_file) in str(excinfo.value)


def test_unparseable_repo_file_is_rejected(tmp_path):
    base, _ = load_config(_write_user_config(tmp_path / ".git-chronos.toml"))
    repo_path = tmp_path / "repo"
    repo_path.mkdir()
    (repo_path / ".git-chronos.toml").write_text("[finance\nhourly_rate =", encoding="utf-8")

    with pytest.raises(ConfigError, match=r"Cannot parse"):
        merge_repo_config(base, repo_path)


# --- CLI ----------------------------------------------------------------------


def test_analyze_uses_repo_hourly_rate(tmp_path, monkeypatch):
    config_path = _write_user_config(tmp_path / ".git-chronos.toml")
    monkeypatch.setattr(config_module, "config_path", lambda: config_path)
    repo_path, _ = _repo_with_two_commits(tmp_path)
    _write_repo_config(repo_path, {"finance": {"hourly_rate": 50.0}})

    result = CliRunner().invoke(app, ["analyze", str(repo_path), "--export", "json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["hourly_rate"] == 50.0
    assert payload["total_hours"] == 1.0
    assert payload["total_amount"] == 50.0


def test_analyze_without_repo_file_keeps_user_config(tmp_path, monkeypatch):
    config_path = _write_user_config(tmp_path / ".git-chronos.toml")
    monkeypatch.setattr(config_module, "config_path", lambda: config_path)
    repo_path, _ = _repo_with_two_commits(tmp_path)

    result = CliRunner().invoke(app, ["analyze", str(repo_path), "--export", "json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["hourly_rate"] == 25.0
    assert payload["total_amount"] == 25.0


def test_analyze_uses_repo_csv_delimiter(tmp_path, monkeypatch):
    config_path = _write_user_config(tmp_path / ".git-chronos.toml")
    monkeypatch.setattr(config_module, "config_path", lambda: config_path)
    repo_path, _ = _repo_with_two_commits(tmp_path)
    _write_repo_config(repo_path, {"reporting": {"csv_delimiter": ";"}})
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(app, ["analyze", str(repo_path), "--export", "csv"])

    assert result.exit_code == 0, result.output
    csv_files = list(tmp_path.glob("git-chronos-report-*.csv"))
    assert len(csv_files) == 1
    header = csv_files[0].read_text(encoding="utf-8-sig").splitlines()[0]
    assert header.startswith("date;sessions;hours;")


def test_analyze_rate_flag_wins_over_repo_file(tmp_path, monkeypatch):
    config_path = _write_user_config(tmp_path / ".git-chronos.toml")
    monkeypatch.setattr(config_module, "config_path", lambda: config_path)
    repo_path, _ = _repo_with_two_commits(tmp_path)
    _write_repo_config(repo_path, {"finance": {"hourly_rate": 50.0}})

    result = CliRunner().invoke(
        app, ["analyze", str(repo_path), "--export", "json", "--rate", "10"]
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["hourly_rate"] == 10.0
    assert payload["total_amount"] == 10.0


def test_analyze_applies_repo_exclude_list(tmp_path, monkeypatch):
    config_path = _write_user_config(tmp_path / ".git-chronos.toml")
    monkeypatch.setattr(config_module, "config_path", lambda: config_path)
    repo_path, second_sha = _repo_with_two_commits(tmp_path)
    _write_repo_config(repo_path, {"exclude": {"shas": [second_sha[:7]]}})

    result = CliRunner().invoke(app, ["analyze", str(repo_path), "--export", "json"])

    assert result.exit_code == 0, result.output
    # Without the repo exclusion the two commits form a 1-hour session.
    assert json.loads(result.stdout)["total_hours"] == 0.0


def test_analyze_rejects_invalid_repo_file(tmp_path, monkeypatch):
    config_path = _write_user_config(tmp_path / ".git-chronos.toml")
    monkeypatch.setattr(config_module, "config_path", lambda: config_path)
    repo_path, _ = _repo_with_two_commits(tmp_path)
    repo_file = _write_repo_config(repo_path, {"finance": {"hourly_rate": -5}})

    result = CliRunner().invoke(app, ["analyze", str(repo_path)])

    assert result.exit_code == 1
    assert "Config error" in result.output
    # Rich wraps long paths; joining the tokens undoes the line break.
    assert str(repo_file) in "".join(result.output.split())
    assert "finance.hourly_rate" in result.output
