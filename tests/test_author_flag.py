# Copyright (c) sbgid.com

"""CLI coverage for the repeatable --author override."""

import io
import json

import toml
from git import Actor, Repo
from rich.console import Console
from typer.testing import CliRunner

from git_chronos import cli as cli_module
from git_chronos import config as config_module
from git_chronos.cli import app
from git_chronos.config import init_config


def write_config(path, email="ada@example.com"):
    init_config(path)
    data = toml.load(path)
    data["developer"]["email"] = email
    path.write_text(toml.dumps(data), encoding="utf-8")
    return path


def _repo_with_authors(tmp_path):
    repo_path = tmp_path / "repo"
    with Repo.init(repo_path, mkdir=True) as repo:
        (repo_path / "README.md").write_text("hi\n", encoding="utf-8")
        repo.index.add(["README.md"])
        for address, subject in (
            ("ada@example.com", "ADA-1: own work"),
            ("bob@example.com", "BOB-1: teammate work"),
            ("carol@example.com", "CAR-1: contractor work"),
        ):
            repo.index.commit(
                subject,
                author=Actor("Dev", address),
                committer=Actor("Dev", address),
            )
    return repo_path


def test_author_flag_reports_only_that_authors_commits(tmp_path, monkeypatch):
    config_path = write_config(tmp_path / ".git-chronos.toml")
    monkeypatch.setattr(config_module, "config_path", lambda: config_path)
    repo_path = _repo_with_authors(tmp_path)
    before = config_path.read_text(encoding="utf-8")

    result = CliRunner().invoke(
        app,
        ["analyze", str(repo_path), "--export", "json", "--author", "bob@example.com"],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert set(payload["task_hours"]) == {"BOB-1"}
    assert payload["total_hours"] == 0.5
    assert config_path.read_text(encoding="utf-8") == before


def test_author_flag_is_repeatable(tmp_path, monkeypatch):
    config_path = write_config(tmp_path / ".git-chronos.toml")
    monkeypatch.setattr(config_module, "config_path", lambda: config_path)
    repo_path = _repo_with_authors(tmp_path)

    report = cli_module._build_report(
        repo_path,
        cli_module.Period.month,
        None,
        None,
        None,
        None,
        False,
        Console(file=io.StringIO(), force_terminal=False, width=120),
        authors=["bob@example.com", " carol@example.com "],
    )

    assert report.config.developer_email == ("bob@example.com", "carol@example.com")
    subjects = {
        commit.subject
        for day in report.result.days
        for session in day.sessions
        for commit in session.commits
    }
    assert subjects == {"BOB-1: teammate work", "CAR-1: contractor work"}


def test_author_flag_rejects_blank_email(tmp_path, monkeypatch):
    config_path = write_config(tmp_path / ".git-chronos.toml")
    monkeypatch.setattr(config_module, "config_path", lambda: config_path)
    repo_path = _repo_with_authors(tmp_path)

    result = CliRunner().invoke(app, ["analyze", str(repo_path), "--author", ""])

    assert result.exit_code == 2
    assert "Invalid --author" in result.output


def test_author_flag_without_matching_commits_explains_why(tmp_path, monkeypatch):
    config_path = write_config(tmp_path / ".git-chronos.toml")
    monkeypatch.setattr(config_module, "config_path", lambda: config_path)
    repo_path = _repo_with_authors(tmp_path)

    stream = io.StringIO()
    monkeypatch.setattr(
        cli_module, "console", Console(file=stream, force_terminal=False, width=120)
    )
    result = CliRunner().invoke(
        app, ["analyze", str(repo_path), "--author", "stranger@example.com"]
    )

    assert result.exit_code == 0
    output = stream.getvalue()
    assert "No commits by" in output
    assert "stranger@example.com" in output
    assert "--author" in output
