# Copyright (c) sbgid.com

"""CLI coverage for the `config` command group."""

from pathlib import Path

import toml
from typer.testing import CliRunner

from git_chronos import config as config_module
from git_chronos.cli import app
from git_chronos.config import init_config


def write_config(path: Path, **kwargs) -> Path:
    """Write a config file with optional overrides."""
    init_config(path)
    data = toml.load(path)
    data["developer"]["email"] = "ada@example.com"
    for key, value in kwargs.items():
        # Split on first underscore to get section and field
        parts = key.split("_", 1)
        section = parts[0]
        field = parts[1] if len(parts) > 1 else key
        if section in data:
            data[section][field] = value
    path.write_text(toml.dumps(data), encoding="utf-8")
    return path


class TestConfigCommand:
    """Tests for `git-chronos config show` (show current values)."""

    def test_config_prints_all_key_value_pairs(self, tmp_path, monkeypatch):
        """`config show` should print all current key/value pairs as a table."""
        config_path = write_config(tmp_path / ".git-chronos.toml")
        monkeypatch.setattr(config_module, "config_path", lambda: config_path)

        result = CliRunner().invoke(app, ["config", "show"])

        assert result.exit_code == 0, result.output
        # Check that all sections and keys are shown
        assert "developer.name" in result.output
        assert "developer.email" in result.output
        assert "finance.currency" in result.output
        assert "finance.hourly_rate" in result.output
        assert "algorithm.session_gap_hours" in result.output
        assert "algorithm.first_commit_buffer_mins" in result.output
        assert "algorithm.min_session_mins" in result.output
        assert "reporting.company_name" in result.output
        assert "reporting.client_name" in result.output
        assert "reporting.csv_delimiter" in result.output

    def test_config_shows_custom_values(self, tmp_path, monkeypatch):
        """`config show` should show custom values from the config file."""
        config_path = write_config(
            tmp_path / ".git-chronos.toml",
            finance_hourly_rate=85.0,
            finance_currency="EUR",
            developer_name="Ada Lovelace",
        )
        monkeypatch.setattr(config_module, "config_path", lambda: config_path)

        result = CliRunner().invoke(app, ["config", "show"])

        assert result.exit_code == 0, result.output
        assert "Ada Lovelace" in result.output
        assert "85" in result.output
        assert "EUR" in result.output

    def test_config_exits_with_error_on_invalid_config(self, tmp_path, monkeypatch):
        """`config show` should exit with error when config is invalid."""
        config_path = tmp_path / ".git-chronos.toml"
        init_config(config_path)
        data = toml.load(config_path)
        data["developer"]["email"] = "ada@example.com"
        data["finance"]["hourly_rate"] = -10  # Invalid: negative
        config_path.write_text(toml.dumps(data), encoding="utf-8")
        monkeypatch.setattr(config_module, "config_path", lambda: config_path)

        result = CliRunner().invoke(app, ["config", "show"])

        assert result.exit_code == 1, result.output
        assert "Config error" in result.output


class TestConfigSetCommand:
    """Tests for `git-chronos config set <key> <value>`."""

    def test_config_set_updates_a_single_key(self, tmp_path, monkeypatch):
        """`config set` should update a single key in the TOML file."""
        config_path = write_config(tmp_path / ".git-chronos.toml")
        monkeypatch.setattr(config_module, "config_path", lambda: config_path)

        result = CliRunner().invoke(app, ["config", "set", "finance.hourly_rate", "85"])

        assert result.exit_code == 0, result.output
        # Verify the file was updated
        data = toml.load(config_path)
        assert data["finance"]["hourly_rate"] == 85.0

    def test_config_set_validates_value(self, tmp_path, monkeypatch):
        """`config set` should validate the value and reject invalid ones."""
        config_path = write_config(tmp_path / ".git-chronos.toml")
        monkeypatch.setattr(config_module, "config_path", lambda: config_path)

        result = CliRunner().invoke(app, ["config", "set", "finance.hourly_rate", "--", "-5"])

        assert result.exit_code == 1, result.output
        assert "Config error" in result.output or "error" in result.output.lower()
        # Verify the file was NOT updated
        data = toml.load(config_path)
        assert data["finance"]["hourly_rate"] == 25.0  # Original default

    def test_config_set_preserves_file_on_validation_failure(self, tmp_path, monkeypatch):
        """`config set` must not modify the file when validation fails."""
        config_path = write_config(tmp_path / ".git-chronos.toml")
        monkeypatch.setattr(config_module, "config_path", lambda: config_path)
        original_content = config_path.read_text(encoding="utf-8")

        # Try to set an invalid negative hourly rate
        result = CliRunner().invoke(app, ["config", "set", "finance.hourly_rate", "--", "-100"])

        assert result.exit_code == 1, result.output
        # File content should be completely unchanged
        assert config_path.read_text(encoding="utf-8") == original_content

    def test_config_set_updates_developer_email(self, tmp_path, monkeypatch):
        """`config set` should update developer.email."""
        config_path = write_config(tmp_path / ".git-chronos.toml")
        monkeypatch.setattr(config_module, "config_path", lambda: config_path)

        result = CliRunner().invoke(app, ["config", "set", "developer.email", "new@example.com"])

        assert result.exit_code == 0, result.output
        data = toml.load(config_path)
        assert data["developer"]["email"] == "new@example.com"

    def test_config_set_updates_csv_delimiter(self, tmp_path, monkeypatch):
        """`config set` should update csv_delimiter."""
        config_path = write_config(tmp_path / ".git-chronos.toml")
        monkeypatch.setattr(config_module, "config_path", lambda: config_path)

        result = CliRunner().invoke(app, ["config", "set", "reporting.csv_delimiter", ";"])

        assert result.exit_code == 0, result.output
        data = toml.load(config_path)
        assert data["reporting"]["csv_delimiter"] == ";"

    def test_config_set_rejects_invalid_csv_delimiter(self, tmp_path, monkeypatch):
        """`config set` should reject invalid CSV delimiter values."""
        config_path = write_config(tmp_path / ".git-chronos.toml")
        monkeypatch.setattr(config_module, "config_path", lambda: config_path)

        result = CliRunner().invoke(app, ["config", "set", "reporting.csv_delimiter", "|"])

        assert result.exit_code == 1, result.output
        assert "Config error" in result.output or "unsupported CSV delimiter" in result.output

    def test_config_set_rejects_invalid_key(self, tmp_path, monkeypatch):
        """`config set` should reject unknown keys."""
        config_path = write_config(tmp_path / ".git-chronos.toml")
        monkeypatch.setattr(config_module, "config_path", lambda: config_path)

        result = CliRunner().invoke(app, ["config", "set", "invalid.key", "value"])

        assert result.exit_code == 2, result.output
        assert "error" in result.output.lower() or "unknown" in result.output.lower()

    def test_config_set_updates_min_session_mins(self, tmp_path, monkeypatch):
        """`config set` should update algorithm.min_session_mins."""
        config_path = write_config(tmp_path / ".git-chronos.toml")
        monkeypatch.setattr(config_module, "config_path", lambda: config_path)

        result = CliRunner().invoke(app, ["config", "set", "algorithm.min_session_mins", "15"])

        assert result.exit_code == 0, result.output
        data = toml.load(config_path)
        assert data["algorithm"]["min_session_mins"] == 15

    def test_config_set_rejects_negative_min_session_mins(self, tmp_path, monkeypatch):
        """`config set` should reject negative min_session_mins."""
        config_path = write_config(tmp_path / ".git-chronos.toml")
        monkeypatch.setattr(config_module, "config_path", lambda: config_path)

        result = CliRunner().invoke(app, ["config", "set", "algorithm.min_session_mins", "--", "-5"])

        assert result.exit_code == 1, result.output
        assert "Config error" in result.output or "error" in result.output.lower()

    def test_config_set_updates_session_gap_hours(self, tmp_path, monkeypatch):
        """`config set` should update algorithm.session_gap_hours."""
        config_path = write_config(tmp_path / ".git-chronos.toml")
        monkeypatch.setattr(config_module, "config_path", lambda: config_path)

        result = CliRunner().invoke(app, ["config", "set", "algorithm.session_gap_hours", "3.5"])

        assert result.exit_code == 0, result.output
        data = toml.load(config_path)
        assert data["algorithm"]["session_gap_hours"] == 3.5

    def test_config_set_rejects_zero_session_gap_hours(self, tmp_path, monkeypatch):
        """`config set` should reject zero session_gap_hours."""
        config_path = write_config(tmp_path / ".git-chronos.toml")
        monkeypatch.setattr(config_module, "config_path", lambda: config_path)

        result = CliRunner().invoke(app, ["config", "set", "algorithm.session_gap_hours", "0"])

        assert result.exit_code == 1, result.output
        assert "Config error" in result.output or "error" in result.output.lower()

    def test_config_set_updates_first_commit_buffer_mins(self, tmp_path, monkeypatch):
        """`config set` should update algorithm.first_commit_buffer_mins."""
        config_path = write_config(tmp_path / ".git-chronos.toml")
        monkeypatch.setattr(config_module, "config_path", lambda: config_path)

        result = CliRunner().invoke(app, ["config", "set", "algorithm.first_commit_buffer_mins", "45"])

        assert result.exit_code == 0, result.output
        data = toml.load(config_path)
        assert data["algorithm"]["first_commit_buffer_mins"] == 45

    def test_config_set_updates_company_name(self, tmp_path, monkeypatch):
        """`config set` should update reporting.company_name."""
        config_path = write_config(tmp_path / ".git-chronos.toml")
        monkeypatch.setattr(config_module, "config_path", lambda: config_path)

        result = CliRunner().invoke(app, ["config", "set", "reporting.company_name", "New Company"])

        assert result.exit_code == 0, result.output
        data = toml.load(config_path)
        assert data["reporting"]["company_name"] == "New Company"

    def test_config_set_updates_client_name(self, tmp_path, monkeypatch):
        """`config set` should update reporting.client_name."""
        config_path = write_config(tmp_path / ".git-chronos.toml")
        monkeypatch.setattr(config_module, "config_path", lambda: config_path)

        result = CliRunner().invoke(app, ["config", "set", "reporting.client_name", "New Client"])

        assert result.exit_code == 0, result.output
        data = toml.load(config_path)
        assert data["reporting"]["client_name"] == "New Client"

    def test_config_set_updates_currency(self, tmp_path, monkeypatch):
        """`config set` should update finance.currency."""
        config_path = write_config(tmp_path / ".git-chronos.toml")
        monkeypatch.setattr(config_module, "config_path", lambda: config_path)

        result = CliRunner().invoke(app, ["config", "set", "finance.currency", "GBP"])

        assert result.exit_code == 0, result.output
        data = toml.load(config_path)
        assert data["finance"]["currency"] == "GBP"

    def test_config_set_updates_developer_name(self, tmp_path, monkeypatch):
        """`config set` should update developer.name."""
        config_path = write_config(tmp_path / ".git-chronos.toml")
        monkeypatch.setattr(config_module, "config_path", lambda: config_path)

        result = CliRunner().invoke(app, ["config", "set", "developer.name", "Grace Hopper"])

        assert result.exit_code == 0, result.output
        data = toml.load(config_path)
        assert data["developer"]["name"] == "Grace Hopper"

    def test_config_set_missing_key_argument(self, tmp_path, monkeypatch):
        """`config set` should error when key is missing."""
        config_path = write_config(tmp_path / ".git-chronos.toml")
        monkeypatch.setattr(config_module, "config_path", lambda: config_path)

        result = CliRunner().invoke(app, ["config", "set"])

        assert result.exit_code != 0

    def test_config_set_missing_value_argument(self, tmp_path, monkeypatch):
        """`config set` should error when value is missing."""
        config_path = write_config(tmp_path / ".git-chronos.toml")
        monkeypatch.setattr(config_module, "config_path", lambda: config_path)

        result = CliRunner().invoke(app, ["config", "set", "finance.hourly_rate"])

        assert result.exit_code != 0
