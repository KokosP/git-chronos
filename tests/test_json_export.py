import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
import toml
from git import Repo

from git_chronos.analyzer import analyze_commits
from git_chronos.cli import app
from git_chronos.config import DEFAULT_CONFIG, load_config
from git_chronos.exporters.json import export_json, format_json
from git_chronos.git_parser import Commit


def test_json_file_export(tmp_path):
    config, _ = load_config(tmp_path / "config.toml")
    result = analyze_commits(
        [
            Commit("a", datetime(2026, 11, 13, 9), "DEMO-2: Start"),
            Commit("b", datetime(2026, 11, 13, 13), "DEMO-3: Continue"),
            Commit("c", datetime(2026, 11, 14, 9), "DEMO-2: Finish"),
        ],
        session_gap_hours=2,
        buffer_mins=20,
        hourly_rate=50.0,
        currency="EUR",
    )
    path = export_json(result, config, tmp_path, "Example period")
    assert path.parent == tmp_path
    assert path.suffix == ".json"

    report = json.loads(path.read_text(encoding="utf-8"))
    assert report == {
        "period_label": "Example period",
        "currency": "EUR",
        "hourly_rate": 50.0,
        "days": [
            {"date": "2026-11-13", "sessions": 2, "hours": 0.67,
             "amount": 33.5, "tasks": ["DEMO-2", "DEMO-3"]},
            {"date": "2026-11-14", "sessions": 1, "hours": 0.33,
             "amount": 16.5, "tasks": ["DEMO-2"]},
        ],
        "task_hours": {"DEMO-2": 0.67, "DEMO-3": 0.33},
        "total_hours": 1.0,
        "total_amount": 50.0,
    }
    row = report["days"][0]
    assert date.fromisoformat(row["date"]) == date(2026, 11, 13)
    assert type(row["sessions"]) is int
    assert all(type(row[key]) is float for key in ("hours", "amount"))
    assert all(type(report[key]) is float for key in ("hourly_rate", "total_hours", "total_amount"))


def test_period_total_uses_unrounded_hours():
    result = analyze_commits(
        [
            Commit("a", datetime(2026, 11, 13, 9), "DEMO-2: Start"),
            Commit("b", datetime(2026, 11, 14, 9), "DEMO-2: Finish"),
        ],
        session_gap_hours=2,
        buffer_mins=20,
        hourly_rate=60.0,
        currency="USD",
    )
    report = json.loads(format_json(result, "Example period"))
    daily_amounts = [day["amount"] for day in report["days"]]
    assert daily_amounts == [19.8, 19.8]
    assert sum(daily_amounts) == pytest.approx(39.60)
    assert report["total_amount"] == 40.0
    assert report["total_hours"] == 0.67
    assert report["task_hours"] == {"DEMO-2": 0.67}


@pytest.fixture
def empty_cli_repo(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr("git_chronos.config.config_path", lambda: home / ".git-chronos.toml")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_COUNT", "0")
    monkeypatch.delenv("GIT_CONFIG_PARAMETERS", raising=False)
    template_dir = tmp_path / "empty-template"
    template_dir.mkdir()
    monkeypatch.setenv("GIT_TEMPLATE_DIR", str(template_dir))
    repo_path = tmp_path / "repo"
    Repo.init(repo_path)
    monkeypatch.chdir(repo_path)
    return home


@pytest.fixture
def cli_repo(empty_cli_repo):
    repo = Repo(".")
    timestamp = (datetime.now().astimezone() - timedelta(days=1)).isoformat()
    with repo.git.custom_environment(
        GIT_AUTHOR_NAME="Demo",
        GIT_AUTHOR_EMAIL="you@example.com",
        GIT_AUTHOR_DATE=timestamp,
        GIT_COMMITTER_NAME="Demo",
        GIT_COMMITTER_EMAIL="you@example.com",
        GIT_COMMITTER_DATE=timestamp,
    ):
        repo.git.commit("--allow-empty", "--no-gpg-sign", "-m", "DEMO-2: Example")
    return empty_cli_repo


@pytest.fixture
def run_cli(capsys):
    def invoke(*args):
        with pytest.raises(SystemExit) as exc:
            app(args=list(args))
        return exc.value.code, capsys.readouterr()

    return invoke


@pytest.mark.parametrize("matching", [True, False])
def test_cli_json_stdout(cli_repo, matching, run_cli):
    if not matching:
        config = {**DEFAULT_CONFIG, "developer": {"name": "Demo", "email": "other@example.com"}}
        (cli_repo / ".git-chronos.toml").write_text(toml.dumps(config), encoding="utf-8")

    exit_code, result = run_cli("analyze", ".", "--export", "json")
    assert exit_code == 0, result
    report = json.loads(result.out)
    assert report["total_hours"] == (0.5 if matching else 0.0)
    assert report["total_amount"] == (12.5 if matching else 0.0)
    assert report["task_hours"] == ({"DEMO-2": 0.5} if matching else {})
    assert len(report["days"]) == int(matching)
    assert ("created default" in result.err) is matching


def test_cli_json_error_uses_stderr(cli_repo, run_cli):
    exit_code, result = run_cli("analyze", "missing", "--export", "json")
    assert exit_code == 1
    assert result.out == ""
    assert "Repository error" in result.err


def test_cli_json_repo_without_commits(empty_cli_repo, run_cli):
    exit_code, result = run_cli("analyze", ".", "--export", "json")
    assert exit_code == 1
    assert result.out == ""
    assert "Repository error: Cannot read history" in result.err


@pytest.mark.parametrize(("mode", "terminal", "extension"), [
    ("terminal", True, None),
    ("csv", False, "csv"),
    ("excel", False, "xlsx"),
    ("both", True, "xlsx"),
])
def test_existing_cli_exports(cli_repo, mode, terminal, extension, run_cli):
    exit_code, result = run_cli("analyze", ".", "--export", mode)
    assert exit_code == 0, result
    assert ("GIT-CHRONOS" in result.out) is terminal
    files = list(Path.cwd().glob("*.csv")) + list(Path.cwd().glob("*.xlsx"))
    assert [path.suffix for path in files] == ([f".{extension}"] if extension else [])


@pytest.mark.parametrize("mode", ["markdown", "md"])
def test_cli_markdown_export(cli_repo, mode, run_cli):
    exit_code, result = run_cli("analyze", ".", "--export", mode)
    assert exit_code == 0, result
    assert "Markdown report saved" in result.out

    files = list(Path.cwd().glob("git-chronos-report-*.md"))
    assert len(files) == 1
    content = files[0].read_text(encoding="utf-8")
    assert content.startswith("# Git-Chronos Time Report")
    assert "| Date | Sessions | Hours | Rate | Amount | Tasks |" in content
    assert "| DEMO-2 |" in content

def test_csv_output_uses_exact_file_path(cli_repo, run_cli, tmp_path):
    output = tmp_path / "reports" / "report.csv"

    exit_code, result = run_cli(
        "analyze", ".", "--export", "csv", "--output", str(output)
    )

    assert exit_code == 0, result
    assert output.is_file()
    assert list(output.parent.iterdir()) == [output]


@pytest.mark.parametrize("mode", ["excel", "both"])
def test_excel_output_directory_keeps_generated_filename(
    cli_repo, mode, run_cli, tmp_path
):
    output_dir = tmp_path / "invoices"

    exit_code, result = run_cli(
        "analyze", ".", "--export", mode, "-o", str(output_dir)
    )

    assert exit_code == 0, result
    assert len(list(output_dir.glob("git-chronos-invoice-*.xlsx"))) == 1
