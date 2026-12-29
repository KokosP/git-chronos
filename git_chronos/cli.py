# Copyright (c) sbgid.com
"""Git-Chronos command-line interface built on Typer."""

from __future__ import annotations

import enum
import os
import re
import platform
import subprocess
import sys
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Optional

import toml
import typer
from git import Repo
from git.exc import GitError
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from . import __version__, config as config_module
from .analyzer import AnalysisResult, analyze_commits
from .config import Config, ConfigError
from .exporters.csv import export_csv
from .exporters.html import export_html
from .exporters.excel import export_excel
from .exporters.json import format_json
from .exporters.markdown import export_markdown
from .exporters.terminal import render_terminal, safe_symbol
from .git_parser import RepositoryError, detect_git_email, get_commits


app = typer.Typer(
    name="git-chronos",
    help="Automatic time tracking and earnings calculation from local Git history.",
    add_completion=False,
    no_args_is_help=True,
)
console = Console()


class Period(str, enum.Enum):
    week = "week"
    month = "month"
    custom = "custom"


class Export(str, enum.Enum):
    terminal = "terminal"
    excel = "excel"
    csv = "csv"
    json = "json"
    html = "html"
    md = "md"
    both = "both"


_FILE_EXPORTS = (Export.excel, Export.csv, Export.both, Export.md)


def _open_file(path: Path, output: Console) -> None:
    """Open a file with the OS default handler, warn on failure."""
    try:
        system = platform.system()
        if system == "Windows":
            os.startfile(str(path))
        elif system == "Darwin":
            subprocess.run(["open", str(path)], check=True, capture_output=True)
        else:
            subprocess.run(["xdg-open", str(path)], check=True, capture_output=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        output.print(f"[yellow]Could not open {path}:[/] {exc}")


def _load_or_fail(output: Console) -> tuple[Config, bool]:
    try:
        return config_module.load_config()
    except ConfigError as exc:
        output.print(f"[bold red]Config error:[/] {exc}")
        raise typer.Exit(code=1) from exc


_RELATIVE_DAY = re.compile(r"^(\d+)d$", re.IGNORECASE)


def _parse_day(value: str, option: str, output: Console) -> date:
    """Read a date bound: ``YYYY-MM-DD``, or ``Nd`` for N days before today (#5)."""
    text = value.strip()
    match = _RELATIVE_DAY.match(text)
    if match:
        days = int(match.group(1))
        if days <= 0:
            output.print(
                f"[bold red]Invalid date for {option}:[/] {value} (expected YYYY-MM-DD or Nd, N > 0)"
            )
            raise typer.Exit(code=2)
        return date.today() - timedelta(days=days)
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        output.print(
            f"[bold red]Invalid date for {option}:[/] {value} (expected YYYY-MM-DD or Nd)"
        )
        raise typer.Exit(code=2)


def _resolve_period(
    period: Period, since: Optional[str], until: Optional[str], output: Console
) -> tuple[date | None, date | None, str]:
    today = date.today()
    if period is Period.week:
        return today - timedelta(days=7), today, "Last 7 days"
    if period is Period.month:
        return today - timedelta(days=30), today, "Last 30 days"
    if since is None:
        output.print(
            "[bold red]--period custom requires --since YYYY-MM-DD or Nd[/] "
            "(--until is optional, defaults to today)"
        )
        raise typer.Exit(code=2)
    since_d = _parse_day(since, "--since", output)
    until_d = _parse_day(until, "--until", output) if until else today
    if until_d < since_d:
        output.print("[bold red]--until must not be earlier than --since[/]")
        raise typer.Exit(code=2)
    return since_d, until_d, f"{since_d.isoformat()} — {until_d.isoformat()}"


@app.command()
def init(
    force: bool = typer.Option(
        False, "--force", help="Overwrite the existing config with defaults."
    ),
) -> None:
    """Create the default ~/.git-chronos.toml configuration file."""
    path = config_module.config_path()
    existed = path.exists()
    if existed and not force:
        console.print(f"[yellow]Config already exists:[/] {path}")
        console.print("Use [bold]--force[/] to overwrite it with defaults.")
        raise typer.Exit(code=0)
    config_module.init_config(overwrite=force)
    console.print(f"[green]Config written to[/] {path}")
    console.print("Edit [bold]developer.email[/] to match your Git author email.")


@app.command()
def status() -> None:
    """Validate the configuration file and show current settings."""
    cfg, created = _load_or_fail(console)
    if created:
        console.print(
            f"[yellow]No config found — created default:[/] {cfg.path}\n"
            "Edit [bold]developer.email[/] to match your Git author email.\n"
        )

    table = Table(title=f"Git-Chronos v{__version__} — config OK", box=None)
    table.add_column("Setting", style="bold cyan")
    table.add_column("Value")
    table.add_row("Config file", str(cfg.path))
    table.add_row("Developer", f"{cfg.developer_name} <{cfg.developer_email_label}>")
    table.add_row(
        "Rate",
        f"{safe_symbol(console, cfg.currency_symbol, cfg.currency)}"
        f"{cfg.hourly_rate:.2f}/h ({cfg.currency})",
    )
    table.add_row("Session gap", f"{cfg.session_gap_hours:g} h")
    table.add_row("Start buffer", f"{cfg.first_commit_buffer_mins} min")
    table.add_row(
        "Min session",
        f"{cfg.min_session_mins} min" if cfg.min_session_mins else "off",
    )
    table.add_row(
        "Round",
        f"{cfg.round_mins} min" if cfg.round_mins else "off",
    )
    table.add_row("Company", cfg.company_name)
    table.add_row("Client", cfg.client_name)
    console.print(table)


config_app = typer.Typer(name="config", help="Show or update configuration values.")


@config_app.command()
def show() -> None:
    """Show all current configuration key/value pairs."""
    cfg, created = _load_or_fail(console)
    if created:
        console.print(
            f"[yellow]No config found — created default:[/] {cfg.path}\n"
            "Edit [bold]developer.email[/] to match your Git author email.\n"
        )

    table = Table(title=f"Git-Chronos v{__version__} — config", box=None)
    table.add_column("Key", style="bold cyan")
    table.add_column("Value")
    table.add_row("developer.name", cfg.developer_name)
    table.add_row("developer.email", cfg.developer_email_label)
    table.add_row("finance.currency", cfg.currency)
    table.add_row("finance.hourly_rate", f"{cfg.hourly_rate:g}")
    table.add_row("algorithm.session_gap_hours", f"{cfg.session_gap_hours:g}")
    table.add_row("algorithm.first_commit_buffer_mins", str(cfg.first_commit_buffer_mins))
    table.add_row("algorithm.min_session_mins", str(cfg.min_session_mins))
    table.add_row("algorithm.round_mins", str(cfg.round_mins))
    table.add_row("reporting.company_name", cfg.company_name)
    table.add_row("reporting.client_name", cfg.client_name)
    table.add_row("reporting.csv_delimiter", repr(cfg.csv_delimiter))
    console.print(table)


@config_app.command("set")
def config_set(
    key: str = typer.Argument(..., help="Dotted key path, e.g. finance.hourly_rate"),
    value: str = typer.Argument(..., help="New value for the key"),
) -> None:
    """Update a single configuration key and re-validate."""
    cfg, _ = _load_or_fail(console)
    path = cfg.path

    # Parse the dotted key path
    parts = key.split(".")
    if len(parts) != 2:
        console.print(f"[bold red]Invalid key:[/] {key} (expected section.field)")
        raise typer.Exit(code=2)
    section, field = parts

    # Load raw TOML to preserve comments
    try:
        raw = toml.load(path)
    except toml.TomlDecodeError as exc:
        console.print(f"[bold red]Config error:[/] Cannot parse {path}: {exc}")
        raise typer.Exit(code=1) from exc

    # Validate section exists
    if section not in raw:
        console.print(f"[bold red]Unknown section:[/] {section}")
        raise typer.Exit(code=2)

    # Validate field exists in section
    if field not in raw[section]:
        console.print(f"[bold red]Unknown key:[/] {key}")
        raise typer.Exit(code=2)

    # Convert value based on field type (without modifying raw yet)
    new_value: Any
    try:
        if section == "developer":
            if field == "name":
                new_value = value
            elif field == "email":
                new_value = value
            else:
                console.print(f"[bold red]Unknown key:[/] {key}")
                raise typer.Exit(code=2)
        elif section == "finance":
            if field == "currency":
                new_value = value.upper()
            elif field == "hourly_rate":
                new_value = float(value)
            else:
                console.print(f"[bold red]Unknown key:[/] {key}")
                raise typer.Exit(code=2)
        elif section == "algorithm":
            if field == "session_gap_hours":
                new_value = float(value)
            elif field == "first_commit_buffer_mins":
                new_value = int(value)
            elif field == "min_session_mins":
                new_value = int(value)
            elif field == "round_mins":
                new_value = int(value)
            else:
                console.print(f"[bold red]Unknown key:[/] {key}")
                raise typer.Exit(code=2)
        elif section == "reporting":
            if field == "company_name":
                new_value = value
            elif field == "client_name":
                new_value = value
            elif field == "csv_delimiter":
                new_value = value
            else:
                console.print(f"[bold red]Unknown key:[/] {key}")
                raise typer.Exit(code=2)
        else:
            console.print(f"[bold red]Unknown section:[/] {section}")
            raise typer.Exit(code=2)
    except ValueError as exc:
        console.print(f"[bold red]Invalid value:[/] {exc}")
        raise typer.Exit(code=2) from exc

    # Apply the new value to raw data
    raw[section][field] = new_value

    # Validate by loading the modified config in-memory
    try:
        # Create a temporary config to validate
        import tempfile
        with tempfile.NamedTemporaryFile(mode='w', suffix='.toml', delete=False) as f:
            f.write(toml.dumps(raw))
            temp_path = Path(f.name)
        try:
            config_module.load_config(temp_path)
        finally:
            temp_path.unlink(missing_ok=True)
    except ConfigError as exc:
        console.print(f"[bold red]Config error:[/] {exc}")
        raise typer.Exit(code=1) from exc

    # Write back only if validation passes
    try:
        path.write_text(toml.dumps(raw), encoding="utf-8")
    except OSError as exc:
        console.print(f"[bold red]Config error:[/] Cannot write {path}: {exc}")
        raise typer.Exit(code=1) from exc

    console.print(f"[green]Updated[/] {key} = {value}")


app.add_typer(config_app)


# Options shared by every command that analyzes a repository, so `analyze` and
# `tui` cannot drift apart.
PATH_ARGUMENT = typer.Argument(Path("."), help="Path to the Git repository to analyze.")
PERIOD_OPTION = typer.Option(Period.month, "--period", "-p", help="Reporting period.")
SINCE_OPTION = typer.Option(None, "--since", help="Start date YYYY-MM-DD or Nd, N days ago (custom period).")
UNTIL_OPTION = typer.Option(
    None, "--until", help="End date YYYY-MM-DD or Nd, N days ago (custom period, default: today)."
)
CURRENCY_OPTION = typer.Option(
    None, "--currency", "-c", help="Override currency, e.g. USD, EUR, GBP."
)
RATE_OPTION = typer.Option(None, "--rate", "-r", help="Override hourly rate from the config.")
ROUND_OPTION = typer.Option(None, "--round", help="Round billable hours up to this many minutes (e.g., 15 for 15-minute increments).")
ALL_BRANCHES_OPTION = typer.Option(
    False, "--all", help="Count commits across all branches, not only HEAD."
)


@dataclass(frozen=True)
class _Report:
    config: Config
    result: AnalysisResult
    period_label: str
    repo_label: str


def _build_report(
    path: Path,
    period: Period,
    since: Optional[str],
    until: Optional[str],
    currency: Optional[str],
    rate: Optional[float],
    all_branches: bool,
    diagnostics: Console,
    allow_empty: bool = False,
    authors: Optional[list[str]] = None,
    round: Optional[int] = None,
) -> _Report:
    """Config -> commits -> analysis, with CLI overrides applied.

    Precedence: CLI flags > ``<repo>/.git-chronos.toml`` > user config.
    ``authors`` overrides the configured email(s) for this run, like the
    currency and rate overrides. Exits with a message on config/repository
    errors, and (unless ``allow_empty``) when the period has no commits by
    the selected author(s).
    """
    cfg, created = _load_or_fail(diagnostics)
    # Per-repository overrides (<repo>/.git-chronos.toml) win over the user
    # config per key; the CLI flags below still win over both.
    try:
        cfg = config_module.merge_repo_config(cfg, path)
    except ConfigError as exc:
        diagnostics.print(f"[bold red]Config error:[/] {exc}")
        raise typer.Exit(code=1) from exc
    if currency:
        cfg = replace(cfg, currency=currency.strip().upper())
    if rate is not None:
        cfg = replace(cfg, hourly_rate=rate)
    if round is not None:
        cfg = replace(cfg, round_mins=round)
    if authors:
        cleaned = tuple(author.strip() for author in authors if author.strip())
        if not cleaned:
            diagnostics.print(
                "[bold red]Invalid --author:[/] an author email is required"
            )
            raise typer.Exit(code=2)
        cfg = replace(cfg, developer_email=cleaned)
    if created:
        diagnostics.print(
            f"[yellow]No config found — created default:[/] {cfg.path}\n"
            "Set [bold]developer.email[/] to your Git author email and re-run.\n"
        )

    if (
        isinstance(cfg.developer_email, str)
        and cfg.developer_email.strip().lower() == config_module.DEFAULT_EMAIL
    ):
        detected_email = detect_git_email(path)
        if detected_email:
            cfg = replace(cfg, developer_email=detected_email)
            diagnostics.print(
                f"[yellow]Using git config user.email ([bold]{escape(detected_email)}[/bold]) "
                f"for this run. Save it as [bold]developer.email[/] in {cfg.path}.[/]"
            )

    since_d, until_d, period_label = _resolve_period(period, since, until, diagnostics)

    try:
        commits = get_commits(
            path, cfg.developer_email, since_d, until_d, all_branches=all_branches
        )
    except RepositoryError as exc:
        diagnostics.print(f"[bold red]Repository error:[/] {exc}")
        raise typer.Exit(code=1) from exc

    if not commits and not allow_empty:
        console.print(
            f"[yellow]No commits by[/] {cfg.developer_email_label} "
            f"[yellow]in {path.resolve()} for the selected period.[/]"
        )
        if authors:
            console.print("Check the [bold]--author[/] value(s) or widen the period.")
        else:
            console.print(
                "Check [bold]developer.email[/] in the config or widen the period."
            )
        raise typer.Exit(code=0)

    result = analyze_commits(
        commits,
        session_gap_hours=cfg.session_gap_hours,
        buffer_mins=cfg.first_commit_buffer_mins,
        hourly_rate=cfg.hourly_rate,
        currency=cfg.currency,
        exclude_shas=cfg.exclude_shas,
        min_session_mins=cfg.min_session_mins,
        round_mins=cfg.round_mins,
    )
    return _Report(cfg, result, period_label, str(Path(path).resolve()))


_LEVELS = {
    "ok": "[bold green]OK  [/]",
    "warn": "[bold yellow]WARN[/]",
    "fail": "[bold red]FAIL[/]",
}


def _repo_author_emails(repo: Repo, limit: int = 5000) -> set[str]:
    """Distinct author emails (lower-cased) of the latest commits across all refs."""
    if not repo.head.is_valid():
        return set()
    emails = {
        (commit.author.email or "").strip().lower()
        for commit in repo.iter_commits(all=True, max_count=limit)
    }
    emails.discard("")
    return emails


@app.command()
def doctor(
    path: Optional[Path] = typer.Argument(
        None,
        help="Git repository to check (default: the current directory, if it is one).",
    ),
) -> None:
    """Check the environment and report what is OK and what needs attention.

    Read-only: nothing is created, changed or deleted.
    """
    failures = 0
    warnings = 0

    def report(level: str, message: str, hint: str | None = None) -> None:
        nonlocal failures, warnings
        if level == "fail":
            failures += 1
        elif level == "warn":
            warnings += 1
        console.print(f"{_LEVELS[level]} {escape(message)}")
        if hint:
            console.print(f"     [dim]hint: {escape(hint)}[/]")

    # 1. Python version
    py = sys.version_info
    py_label = f"Python {py.major}.{py.minor}.{py.micro} (3.10+ required)"
    if py >= (3, 10):
        report("ok", py_label)
    else:
        report("fail", py_label, "Install Python 3.10 or newer, then reinstall git-chronos.")

    # 2. Package version
    report("ok", f"git-chronos {__version__}")

    # 3. Config file. load_config() would CREATE a missing file, so check first:
    #    doctor must never write anything.
    cfg = None
    cfg_file = config_module.config_path()
    if not cfg_file.exists():
        report(
            "fail",
            f"Config file not found: {cfg_file}",
            "Run `git-chronos init` to create it.",
        )
    else:
        try:
            cfg, _ = config_module.load_config(cfg_file)
        except ConfigError as exc:
            report(
                "fail",
                f"Config file is invalid: {exc}",
                f"Fix the file by hand, or run `git-chronos init --force` "
                f"to overwrite {cfg_file.name} with the defaults.",
            )
        else:
            report("ok", f"Config file parses: {cfg_file}")
            for key, value in (
                ("developer.name", cfg.developer_name),
                ("developer.email", cfg.developer_email_label),
                ("finance.currency", cfg.currency),
                ("finance.hourly_rate", f"{cfg.hourly_rate:g}"),
                ("algorithm.session_gap_hours", f"{cfg.session_gap_hours:g}"),
                ("algorithm.first_commit_buffer_mins", cfg.first_commit_buffer_mins),
                ("algorithm.min_session_mins", cfg.min_session_mins),
                ("algorithm.round_mins", cfg.round_mins),
                ("reporting.company_name", cfg.company_name),
                ("reporting.client_name", cfg.client_name),
                ("reporting.csv_delimiter", repr(cfg.csv_delimiter)),
            ):
                console.print(f"       [dim]{key}[/] = {escape(str(value))}")

    # 4. Repository. An explicit PATH must be a repository; the implicit
    #    current directory only produces a warning.
    explicit = path is not None
    repo_path = path if explicit else Path(".")
    shown_path = repo_path.resolve()
    repo: Repo | None = None
    try:
        repo = Repo(repo_path)
    except (GitError, OSError):
        if explicit:
            report(
                "fail",
                f"Not a git repository: {shown_path}",
                "Pass the root folder of a repository, "
                "e.g. `git-chronos doctor ~/work/my-project`.",
            )
        else:
            report(
                "warn",
                f"Current directory is not a git repository: {shown_path}",
                "Run doctor inside a repository, or pass one: `git-chronos doctor PATH`.",
            )
    else:
        report("ok", f"Git repository: {shown_path}")

    # 5. Configured author email vs. emails present in the log
    if repo is not None and cfg is not None:
        try:
            present = _repo_author_emails(repo)
        except (GitError, ValueError) as exc:
            report("warn", f"Could not read the commit log: {exc}")
        else:
            configured = (
                {cfg.developer_email.lower()}
                if isinstance(cfg.developer_email, str)
                else {e.lower() for e in cfg.developer_email}
            )
            matched = configured & present
            if matched:
                report("ok", f"Author email found in the log: {', '.join(sorted(matched))}")
            elif not present:
                report("warn", "The repository has no commits yet.")
            else:
                shown = ", ".join(sorted(present)[:5]) + (" ..." if len(present) > 5 else "")
                report(
                    "warn",
                    f"None of your configured email(s) ({cfg.developer_email_label}) "
                    "appear in the log.",
                    f"Emails in the log: {shown}. Set developer.email to the one you "
                    "commit with (`git config user.email`).",
                )

    console.print()
    if failures:
        extra = f", {warnings} warning(s)" if warnings else ""
        console.print(f"[bold red]{failures} problem(s) found{extra}.[/]")
        raise typer.Exit(code=1)
    if warnings:
        console.print(f"[yellow]No problems, {warnings} warning(s).[/]")
    else:
        console.print("[bold green]All checks passed.[/]")






@app.command()
def analyze(
    path: Path = PATH_ARGUMENT,
    period: Period = PERIOD_OPTION,
    export: Export = typer.Option(
        Export.terminal, "--export", "-e", help="Output format."
    ),
    output: Optional[Path] = typer.Option(
        None,
        "--output",
        "-o",
        help="Output file or directory for Excel and CSV exports.",
    ),
    open_file: bool = typer.Option(
        False,
        "--open",
        help="Open the exported file with the OS default handler.",
    ),
    since: Optional[str] = SINCE_OPTION,
    until: Optional[str] = UNTIL_OPTION,
    currency: Optional[str] = CURRENCY_OPTION,
    rate: Optional[float] = RATE_OPTION,
    all_branches: bool = ALL_BRANCHES_OPTION,
    delimiter: Optional[str] = typer.Option(
        None,
        "--delimiter",
        help="CSV field delimiter: ',', ';', or tab. Overrides [reporting] csv_delimiter.",
    ),
    authors: Optional[list[str]] = typer.Option(
        None,
        "--author",
        "-a",
        help="Analyze commits by this email instead of developer.email "
        "(repeat the flag to analyze several authors).",
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose",
        "-v",
        help="List every counted commit (date-time, short SHA, subject).",
    ),
    round: Optional[int] = ROUND_OPTION,
) -> None:
    """Analyze a repository and report billable time."""
    if output is not None and export not in _FILE_EXPORTS:
        console.print(
            "[bold red]Invalid --output:[/] supported only with "
            "--export excel, csv, or both"
        )
        raise typer.Exit(code=2)

    diagnostics = Console(stderr=True) if export is Export.json else console
    csv_delimiter = None
    if delimiter is not None:
        try:
            csv_delimiter = config_module.parse_csv_delimiter(delimiter)
        except ValueError as exc:
            console.print(f"[bold red]Invalid --delimiter:[/] {exc}")
            raise typer.Exit(code=2)

    report = _build_report(
        path, period, since, until, currency, rate, all_branches, diagnostics,
        allow_empty=export is Export.json,
        authors=authors,
        round=round,
    )
    cfg, result, period_label = report.config, report.result, report.period_label
    if csv_delimiter is not None:
        cfg = replace(cfg, csv_delimiter=csv_delimiter)

    if export is Export.json:
        try:
            payload = format_json(result, period_label)
        except ValueError as exc:
            diagnostics.print(f"[bold red]JSON export error:[/] {exc}")
            raise typer.Exit(code=1) from exc
        typer.echo(payload)
        return

    if export in (Export.terminal, Export.both):
        render_terminal(result, cfg, report.repo_label, period_label, console, verbose=verbose)

    out_dir = Path.cwd()
    out_path = None
    if output is not None:
        destination = output.expanduser()
        if destination.is_dir() or (not destination.exists() and not destination.suffix):
            destination.mkdir(parents=True, exist_ok=True)
            out_dir = destination
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            out_dir = destination.parent
            out_path = destination

    if export in (Export.excel, Export.both):
        saved_path = export_excel(result, cfg, out_dir, period_label, out_path)
        console.print(f"[green]Excel invoice saved:[/] {saved_path}")
        if open_file:
            _open_file(saved_path, console)

    if export is Export.csv:
        saved_path = export_csv(result, cfg, out_dir, period_label, out_path, verbose=verbose)
        console.print(f"[green]CSV report saved:[/] {saved_path}")
        if open_file:
            _open_file(saved_path, console)

    if export is Export.html:
        out_path = export_html(result, cfg, Path.cwd(), period_label)
        console.print(f"[green]HTML report saved:[/] {out_path}")
        if open_file:
            _open_file(out_path, console)

    if export is Export.md:
        saved_path = export_markdown(result, cfg, out_dir, period_label, out_path)
        console.print(f"[green]Markdown report saved:[/] {saved_path}")
        if open_file:
            _open_file(saved_path, console)


@app.command()
def tui(
    path: Path = PATH_ARGUMENT,
    period: Period = PERIOD_OPTION,
    since: Optional[str] = SINCE_OPTION,
    until: Optional[str] = UNTIL_OPTION,
    currency: Optional[str] = CURRENCY_OPTION,
    rate: Optional[float] = RATE_OPTION,
    all_branches: bool = ALL_BRANCHES_OPTION,
    round: Optional[int] = ROUND_OPTION,
) -> None:
    """Browse the analyzed period in an interactive terminal UI."""
    report = _build_report(
        path, period, since, until, currency, rate, all_branches, console,
        round=round,
    )
    # Imported lazily so the other commands don't pay Textual's startup cost.
    from .tui.app import ChronosApp

    ChronosApp(report.result, report.config, report.repo_label, report.period_label).run()
