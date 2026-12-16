# Copyright (c) sbgid.com

"""Tests for the --round option and algorithm.round_mins config key."""

from datetime import datetime

import pytest

from git_chronos.analyzer import analyze_commits
from git_chronos.git_parser import Commit


def make_commit(hour: int, minute: int, subject: str = "Update", day: int = 13) -> Commit:
    return Commit(
        sha=f"{day:02d}{hour:02d}{minute:02d}",
        timestamp=datetime(2026, 11, day, hour, minute),
        subject=subject,
    )


class TestRoundOption:
    """Tests for the --round option (round_mins config key)."""

    def test_round_15_turns_2_4_hours_into_2_5_hours(self):
        """--round 15 should round 2.4h up to 2.5h per day."""
        # Create commits totaling 2.4 hours (144 minutes) on day 13
        # 9:00 to 11:24 = 2h 24m = 144 minutes = 2.4h
        commits = [
            make_commit(9, 0),
            make_commit(10, 0),
            make_commit(11, 0),
            make_commit(11, 24),  # 2h 24m = 144 minutes = 2.4h
        ]

        result = analyze_commits(
            commits=commits,
            session_gap_hours=2,
            buffer_mins=0,
            hourly_rate=50.0,
            currency="USD",
            round_mins=15,
        )

        # Day total should be rounded UP to nearest 15 min increment
        # 2.4h -> 2.5h (150 minutes)
        assert result.total_hours == 2.5, f"Expected 2.5h, got {result.total_hours}h"
        assert result.total_amount == 125.0, f"Expected $125.00, got ${result.total_amount}"

    def test_round_15_applies_per_day_not_per_session(self):
        """Rounding should apply to daily totals, not individual sessions."""
        # Day 13: 9:00 to 10:00 = 1h (one session)
        # Day 14: 10:00 to 10:18 = 18 min (one session)
        commits = [
            make_commit(9, 0, day=13),
            make_commit(9, 30, day=13),
            make_commit(10, 0, day=13),
            make_commit(10, 0, day=14),
            make_commit(10, 18, day=14),
        ]

        result = analyze_commits(
            commits=commits,
            session_gap_hours=2,
            buffer_mins=0,
            hourly_rate=50.0,
            currency="USD",
            round_mins=15,
        )

        # Day 13: 1h (already at 15-min increment)
        # Day 14: 18 min -> rounded to 30 min = 0.5h
        assert result.days[0].hours == 1.0, f"Day 13: expected 1.0h, got {result.days[0].hours}h"
        assert result.days[1].hours == 0.5, f"Day 14: expected 0.5h, got {result.days[1].hours}h"
        assert result.total_hours == 1.5, f"Expected 1.5h total, got {result.total_hours}h"

    def test_round_30_turns_1_15_hours_into_1_5_hours(self):
        """--round 30 should round 1.25h up to 1.5h."""
        commits = [
            make_commit(9, 0),
            make_commit(10, 15),  # 1h 15m = 1.25h
        ]

        result = analyze_commits(
            commits=commits,
            session_gap_hours=2,
            buffer_mins=0,
            hourly_rate=50.0,
            currency="USD",
            round_mins=30,
        )

        # 1.25h -> 1.5h (rounded UP to nearest 30 min)
        assert result.total_hours == 1.5, f"Expected 1.5h, got {result.total_hours}h"

    def test_round_0_keeps_current_behavior(self):
        """round_mins = 0 should keep current behavior (no rounding)."""
        commits = [
            make_commit(9, 0),
            make_commit(9, 7),  # 7 minutes = 0.1167h
        ]

        result = analyze_commits(
            commits=commits,
            session_gap_hours=2,
            buffer_mins=0,
            hourly_rate=50.0,
            currency="USD",
            round_mins=0,
        )

        # Should be exactly 7 minutes = 0.1167h
        assert result.total_hours == pytest.approx(7 / 60), f"Expected {7/60}h, got {result.total_hours}h"

    def test_round_already_at_increment_stays_unchanged(self):
        """If hours are already at the increment, they should stay unchanged."""
        commits = [
            make_commit(9, 0),
            make_commit(11, 0),  # 2h exactly
        ]

        result = analyze_commits(
            commits=commits,
            session_gap_hours=2,
            buffer_mins=0,
            hourly_rate=50.0,
            currency="USD",
            round_mins=15,
        )

        # 2h is already at 15-min increment
        assert result.total_hours == 2.0, f"Expected 2.0h, got {result.total_hours}h"

    def test_round_rounds_up_not_down(self):
        """Rounding should always round UP, not to nearest."""
        commits = [
            make_commit(9, 0),
            make_commit(9, 7),  # 7 minutes
        ]

        result = analyze_commits(
            commits=commits,
            session_gap_hours=2,
            buffer_mins=0,
            hourly_rate=50.0,
            currency="USD",
            round_mins=15,
        )

        # 7 min -> 15 min (rounded UP)
        assert result.total_hours == 0.25, f"Expected 0.25h, got {result.total_hours}h"

    def test_round_with_multiple_days(self):
        """Test rounding across multiple days."""
        # Day 13: 6 min -> 15 min (rounded UP)
        # Day 14: 2h exactly (already at 15-min increment)
        commits = [
            make_commit(9, 0, day=13),
            make_commit(9, 6, day=13),
            make_commit(9, 0, day=14),
            make_commit(10, 30, day=14),
            make_commit(11, 0, day=14),
        ]

        result = analyze_commits(
            commits=commits,
            session_gap_hours=2,
            buffer_mins=0,
            hourly_rate=50.0,
            currency="USD",
            round_mins=15,
        )

        # Day 13: 6 min -> 15 min = 0.25h
        # Day 14: 2h (already at increment)
        assert result.days[0].hours == 0.25, f"Day 13: expected 0.25h, got {result.days[0].hours}h"
        assert result.days[1].hours == 2.0, f"Day 14: expected 2.0h, got {result.days[1].hours}h"
        assert result.total_hours == 2.25, f"Expected 2.25h total, got {result.total_hours}h"


class TestRoundConfigValidation:
    """Tests for round_mins config validation."""

    def test_negative_round_mins_raises_error(self, tmp_path):
        """Negative round_mins should raise ConfigError."""
        from git_chronos.config import ConfigError, init_config, load_config
        import toml

        init_config(tmp_path / ".git-chronos.toml")
        data = toml.load(tmp_path / ".git-chronos.toml")
        data["developer"]["email"] = "test@example.com"
        data["algorithm"]["round_mins"] = -1
        (tmp_path / ".git-chronos.toml").write_text(toml.dumps(data), encoding="utf-8")

        with pytest.raises(ConfigError, match="algorithm.round_mins must be >= 0"):
            load_config(tmp_path / ".git-chronos.toml")

    def test_default_round_mins_is_zero(self, tmp_path):
        """Default round_mins should be 0 (disabled)."""
        from git_chronos.config import init_config, load_config

        init_config(tmp_path / ".git-chronos.toml")
        cfg, _ = load_config(tmp_path / ".git-chronos.toml")

        assert cfg.round_mins == 0




def test_round_option_and_config_cli(tmp_path, monkeypatch) -> None:
    import re
    from typer.testing import CliRunner
    from git_chronos.cli import app

    def _plain(output: str) -> str:
        return re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", output)

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("TERM", "dumb")

    runner = CliRunner()

    for subcmd in ("analyze", "tui"):
        res_help = runner.invoke(app, [subcmd, "--help"])
        assert res_help.exit_code == 0, _plain(res_help.output)
        assert "--round" in _plain(res_help.output)

    res_set = runner.invoke(app, ["config", "set", "algorithm.round_mins", "15"])
    assert res_set.exit_code == 0, _plain(res_set.output)

    res_bad = runner.invoke(app, ["config", "set", "algorithm.round_mins", "-5"])
    assert res_bad.exit_code != 0

    res_show = runner.invoke(app, ["config", "show"])
    assert res_show.exit_code == 0, _plain(res_show.output)
    assert "algorithm.round_mins" in _plain(res_show.output)

    res_status = runner.invoke(app, ["status"])
    assert res_status.exit_code == 0, _plain(res_status.output)
    assert "15 min" in _plain(res_status.output)

    res_doctor = runner.invoke(app, ["doctor"])
    assert res_doctor.exit_code == 0, _plain(res_doctor.output)
    assert "algorithm.round_mins" in _plain(res_doctor.output)
