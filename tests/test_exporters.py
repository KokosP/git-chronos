# Copyright (c) sbgid.com

"""Exporter coverage with in-memory results: no git repository, no config file."""

import csv
import io
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook
from rich.console import Console

from git_chronos.analyzer import AnalysisResult, DayReport, Session
from git_chronos.config import Config
from git_chronos.exporters.csv import COMMIT_HEADERS, HEADERS as CSV_HEADERS
from git_chronos.exporters.csv import export_csv
from git_chronos.exporters.excel import export_excel
from git_chronos.exporters.markdown import export_markdown
from git_chronos.exporters.terminal import render_terminal
from git_chronos.git_parser import Commit


def _config(tmp_path):
    return Config(
        developer_name="Ada",
        developer_email="ada@example.com",
        currency="EUR",
        hourly_rate=50.0,
        session_gap_hours=2.0,
        first_commit_buffer_mins=30,
        company_name="Ada Ltd",
        client_name="Customer LLC",
        path=tmp_path / ".git-chronos.toml",
    )


def _result():
    return AnalysisResult(
        days=[
            DayReport(day=date(2026, 11, 13), sessions=[
                Session(datetime(2026, 11, 13, 9), datetime(2026, 11, 13, 11), [], "alpha"),
                Session(datetime(2026, 11, 13, 14), datetime(2026, 11, 13, 15), [], "beta"),
            ]),
            DayReport(day=date(2026, 11, 14), sessions=[
                Session(datetime(2026, 11, 14, 10), datetime(2026, 11, 14, 11, 30), [], "alpha"),
            ]),
        ],
        hourly_rate=50.0,
        currency="EUR",
        task_hours={"alpha": 3.5, "beta": 1.0},
    )


def test_csv_exporter_writes_headers_and_one_row_per_day(tmp_path):
    path = export_csv(_result(), _config(tmp_path), tmp_path, "13-14 Nov")

    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))

    assert rows[0] == CSV_HEADERS
    assert rows[1][:5] == ["2026-11-13", "2", "3.00", "50.00", "150.00"]
    assert rows[1][5] == "alpha, beta"
    assert rows[2][:5] == ["2026-11-14", "1", "1.50", "50.00", "75.00"]
    assert rows[3][:5] == ["TOTAL", "3", "4.50", "", "225.00"]
    assert len(rows) == 4


def test_csv_exporter_uses_semicolon_delimiter(tmp_path):
    path = export_csv(
        _result(), replace(_config(tmp_path), csv_delimiter=";"), tmp_path, "13-14 Nov"
    )
    header = path.read_text(encoding="utf-8-sig").splitlines()[0]
    assert header == "date;sessions;hours;rate;amount;tasks"

    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle, delimiter=";"))

    assert rows[0] == CSV_HEADERS
    assert rows[1][:5] == ["2026-11-13", "2", "3.00", "50.00", "150.00"]
    assert rows[1][5] == "alpha, beta"


def test_csv_exporter_uses_tab_delimiter(tmp_path):
    path = export_csv(
        _result(), replace(_config(tmp_path), csv_delimiter="\t"), tmp_path, "13-14 Nov"
    )
    header = path.read_text(encoding="utf-8-sig").splitlines()[0]
    assert header == "date\tsessions\thours\trate\tamount\ttasks"

    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle, delimiter="\t"))

    assert rows[0] == CSV_HEADERS
    assert rows[1][:5] == ["2026-11-13", "2", "3.00", "50.00", "150.00"]


def test_excel_exporter_writes_data_and_sum_formulas(tmp_path):
    path = export_excel(_result(), _config(tmp_path), tmp_path, "13-14 Nov")

    wb = load_workbook(path)
    ws = wb["Invoice"]
    assert ws["A1"].value == "Ada Ltd"
    assert ws["B6"].value == "13-14 Nov"
    assert [ws.cell(row=10, column=c).value for c in range(1, 7)] == [
        "Date", "Sessions", "Hours", "Rate", "Amount", "Tasks"
    ]
    assert ws["A11"].value.date() == date(2026, 11, 13)
    assert ws["C11"].value == 3.0
    assert ws["E11"].value == "=C11*D11"
    assert ws["F11"].value == "alpha, beta"
    assert ws["A13"].value == "TOTAL"
    assert ws["C13"].value == "=SUM(C11:C12)"
    assert ws["E13"].value == "=SUM(E11:E12)"


def test_terminal_exporter_renders_with_a_non_utf8_console(tmp_path):
    class AsciiStream(io.StringIO):
        encoding = "ascii"

    stream = AsciiStream()
    console = Console(file=stream, force_terminal=False, width=100)

    render_terminal(_result(), _config(tmp_path), "example/repo", "13-14 Nov", console=console)

    output = stream.getvalue()
    assert "GIT-CHRONOS" in output
    assert "2026-11-13" in output
    assert "alpha" in output
    assert "Total due" in output
    assert "EUR" in output  # fallback for the unsupported euro symbol


def _result_with_commits():
    c1 = Commit(sha="abcdef1234567890", timestamp=datetime(2026, 11, 13, 9, 30), subject="alpha: initial work")
    c2 = Commit(sha="1234567abcdef000", timestamp=datetime(2026, 11, 13, 10, 45), subject="alpha: follow up")
    return AnalysisResult(
        days=[
            DayReport(day=date(2026, 11, 13), sessions=[
                Session(datetime(2026, 11, 13, 9), datetime(2026, 11, 13, 10, 45), [c1, c2], "alpha"),
            ]),
        ],
        hourly_rate=50.0,
        currency="EUR",
        task_hours={"alpha": 1.75},
    )


def test_terminal_exporter_verbose_lists_commits(tmp_path):
    res = _result_with_commits()
    cfg = _config(tmp_path)

    quiet_stream = io.StringIO()
    render_terminal(res, cfg, "example/repo", "13 Nov", console=Console(file=quiet_stream, force_terminal=False, width=100))
    assert "Commits counted" not in quiet_stream.getvalue()
    assert "abcdef1" not in quiet_stream.getvalue()

    verbose_stream = io.StringIO()
    render_terminal(res, cfg, "example/repo", "13 Nov", console=Console(file=verbose_stream, force_terminal=False, width=100), verbose=True)
    out = verbose_stream.getvalue()
    assert "Commits counted" in out
    assert "2026-11-13 09:30" in out
    assert "abcdef1" in out
    assert "alpha: initial work" in out
    assert "1234567" in out


def test_csv_exporter_verbose_appends_commit_section(tmp_path):
    path = export_csv(_result_with_commits(), _config(tmp_path), tmp_path, "13 Nov", verbose=True)
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))

    assert rows[0] == CSV_HEADERS
    assert rows[2][:5] == ["TOTAL", "1", "1.75", "", "87.50"]
    assert rows[3] == []
    assert rows[4] == COMMIT_HEADERS
    assert rows[5] == ["2026-11-13 09:30", "abcdef1", "alpha: initial work"]
    assert rows[6] == ["2026-11-13 10:45", "1234567", "alpha: follow up"]


def test_markdown_exporter_renders_table_and_totals(tmp_path):
    path = export_markdown(_result(), _config(tmp_path), tmp_path, "13-14 Nov")

    content = path.read_text(encoding="utf-8")

    # Header section
    assert "# Ada Ltd" in content
    assert "**TIME REPORT / INVOICE**" in content
    assert "**Developer:** Ada <ada@example.com>" in content
    assert "**Client:** Customer LLC" in content
    assert "**Period:** 13-14 Nov" in content
    assert "**Rate:** €50.00/h" in content

    # Table header
    assert "| Date | Sessions | Hours | Rate | Amount | Tasks |" in content
    assert "|------|----------|-------|------|--------|-------|" in content

    # Data rows
    assert "| 2026-11-13 | 2 | 3.00 | €50.00 | €150.00 | alpha, beta |" in content
    assert "| 2026-11-14 | 1 | 1.50 | €50.00 | €75.00 | alpha |" in content

    # Total row
    assert "| **TOTAL** | | **4.50** | | **€225.00** | |" in content

    # File extension
    assert path.suffix == ".md"
