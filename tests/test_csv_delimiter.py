# Copyright (c) sbgid.com

"""Config and CLI coverage for the CSV delimiter option."""

from pathlib import Path

import pytest
import toml
from git import Actor, Repo
from typer.testing import CliRunner

from git_chronos import config as config_module
from git_chronos.cli import app
from git_chronos.config import ConfigError, init_config, load_config, parse_csv_delimiter


def write_config(path: Path, **reporting) -> Path:
    init_config(path)
    data = toml.load(path)
    data["developer"]["email"] = "ada@example.com"
    data["reporting"].update(reporting)
    path.write_text(toml.dumps(data), encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("value", "expected"),
    [(",", ","), (";", ";"), ("\t", "\t"), (r"\t", "\t")],
)
def test_parse_csv_delimiter_accepts_supported_values(value, expected):
    assert parse_csv_delimiter(value) == expected


@pytest.mark.parametrize("value", ["", "|", ":", ";;", "tab", " "])
def test_parse_csv_delimiter_rejects_unsupported_values(value):
    with pytest.raises(ValueError, match="unsupported CSV delimiter"):
        parse_csv_delimiter(value)


def test_load_config_defaults_csv_delimiter_to_comma(tmp_path):
    path = tmp_path / ".git-chronos.toml"
    init_config(path)
    data = toml.load(path)
    data["reporting"].pop("csv_delimiter", None)
    path.write_text(toml.dumps(data), encoding="utf-8")

    cfg, _ = load_config(path)
    assert cfg.csv_delimiter == ","


def test_load_config_reads_csv_delimiter(tmp_path):
    path = write_config(tmp_path / ".git-chronos.toml", csv_delimiter=";")
    cfg, _ = load_config(path)
    assert cfg.csv_delimiter == ";"


def test_load_config_reads_escaped_tab_delimiter(tmp_path):
    path = write_config(tmp_path / ".git-chronos.toml", csv_delimiter=r"\t")
    cfg, _ = load_config(path)
    assert cfg.csv_delimiter == "\t"


def test_load_config_rejects_invalid_csv_delimiter(tmp_path):
    path = write_config(tmp_path / ".git-chronos.toml", csv_delimiter="|")
    with pytest.raises(ConfigError, match=r"reporting\.csv_delimiter"):
        load_config(path)


def test_analyze_rejects_invalid_delimiter(tmp_path, monkeypatch):
    config_path = write_config(tmp_path / ".git-chronos.toml")
    monkeypatch.setattr(config_module, "config_path", lambda: config_path)

    result = CliRunner().invoke(app, ["analyze", str(tmp_path), "--delimiter", "|"])
    assert result.exit_code == 2
    assert "Invalid --delimiter" in result.output
    assert "unsupported CSV delimiter" in result.output


def _repo_with_commit(tmp_path: Path) -> Path:
    repo_path = tmp_path / "repo"
    with Repo.init(repo_path, mkdir=True) as repo:
        (repo_path / "README.md").write_text("hi\n", encoding="utf-8")
        repo.index.add(["README.md"])
        repo.index.commit(
            "Initial commit",
            author=Actor("Ada", "ada@example.com"),
            committer=Actor("Ada", "ada@example.com"),
        )
    return repo_path


def test_analyze_delimiter_flag_overrides_config(tmp_path, monkeypatch):
    config_path = write_config(tmp_path / ".git-chronos.toml", csv_delimiter=",")
    monkeypatch.setattr(config_module, "config_path", lambda: config_path)
    repo_path = _repo_with_commit(tmp_path)
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(
        app,
        ["analyze", str(repo_path), "--export", "csv", "--delimiter", ";"],
    )
    assert result.exit_code == 0, result.output
    csv_files = list(tmp_path.glob("git-chronos-report-*.csv"))
    assert len(csv_files) == 1
    header = csv_files[0].read_text(encoding="utf-8-sig").splitlines()[0]
    assert header.startswith("date;sessions;hours;")


def test_invalid_delimiter_is_rejected_before_creating_a_config(tmp_path, monkeypatch):
    config_path = tmp_path / ".git-chronos.toml"
    monkeypatch.setattr(config_module, "config_path", lambda: config_path)

    result = CliRunner().invoke(app, ["analyze", str(tmp_path), "--delimiter", "|"])

    assert result.exit_code == 2
    assert "Invalid --delimiter" in result.output
    assert not config_path.exists()
