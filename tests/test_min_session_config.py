"""Config coverage for the optional ``algorithm.min_session_mins`` key."""

from pathlib import Path

import pytest
import toml

from git_chronos.config import ConfigError, init_config, load_config


def write_config(path: Path, **algorithm) -> Path:
    init_config(path)
    data = toml.load(path)
    data["developer"]["email"] = "ada@example.com"
    data["algorithm"].update(algorithm)
    path.write_text(toml.dumps(data), encoding="utf-8")
    return path


def test_default_config_disables_the_minimum(tmp_path):
    path = init_config(tmp_path / ".git-chronos.toml")

    assert toml.load(path)["algorithm"]["min_session_mins"] == 0

    cfg, _ = load_config(path)

    assert cfg.min_session_mins == 0


def test_min_session_mins_reads_a_positive_value(tmp_path):
    path = write_config(tmp_path / ".git-chronos.toml", min_session_mins=15)

    cfg, _ = load_config(path)

    assert cfg.min_session_mins == 15


def test_min_session_mins_must_not_be_negative(tmp_path):
    path = write_config(tmp_path / ".git-chronos.toml", min_session_mins=-1)

    with pytest.raises(ConfigError, match="algorithm.min_session_mins must be >= 0"):
        load_config(path)


def test_config_without_the_key_still_loads(tmp_path):
    path = init_config(tmp_path / ".git-chronos.toml")
    data = toml.load(path)
    data["developer"]["email"] = "ada@example.com"
    del data["algorithm"]["min_session_mins"]
    path.write_text(toml.dumps(data), encoding="utf-8")

    cfg, _ = load_config(path)

    assert cfg.min_session_mins == 0
