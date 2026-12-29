<div align="center">

# Git-Chronos

**Turn your Git history into billable hours — and invoices.**

[![PyPI](https://img.shields.io/pypi/v/git-chronos)](https://pypi.org/project/git-chronos/)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

A local-first CLI for freelancers and contract developers. No timers to forget,
no cloud, no AI services — your `.git` folder already knows when you worked.

</div>

---

![Git-Chronos demo](docs/demo.gif)

---

## Why

You write code first, commit second — Git-Chronos reads your commit history and
reconstructs billable sessions automatically:

- **Zero manual tracking** — hours are derived from real commits, not timers.
- **Session-aware** — gaps longer than a threshold count as unpaid breaks; a warm-up buffer is added before each session's first commit.
- **Task attribution** — `TASK-123:` or `feature:` prefixes map sessions to tasks.
- **Four report styles** — a Rich terminal dashboard, a corporate Excel invoice with real `=SUM()` formulas, a plain CSV for spreadsheets and scripts, and a self-contained HTML invoice you can email or archive.
- **Private by design** — 100% offline; nothing leaves your machine.

---

## Installation

Python **3.10+** is required.

```bash
pip install git-chronos
```

Or straight from GitHub:

```bash
pip install git+https://github.com/KokosP/git-chronos
```

Or from source:

```bash
git clone https://github.com/KokosP/git-chronos
cd git-chronos
pip install .
```

---

## Docker

Build the image from the repository root:

```bash
docker build -t git-chronos .
```

Git-Chronos reads the repository's local `.git` directory, so mount the
repository at `/repo` when running the container. For the current directory:

```bash
docker run --rm -v "$PWD:/repo:ro" git-chronos analyze /repo
```

Replace `$PWD` with an absolute repository path to analyze a different project.
The read-only (`:ro`) mount lets Git-Chronos inspect the repository without
changing it.

Git-Chronos also needs a configuration file with your Git author email. Create
a persistent Docker configuration directory, then edit the generated
`$HOME/.config/git-chronos/.git-chronos.toml` before analyzing a repository:

```bash
mkdir -p "$HOME/.config/git-chronos"
docker run --rm \
  -v "$HOME/.config/git-chronos:/root" \
  git-chronos init
```

Mount that configuration together with the repository:

```bash
docker run --rm \
  -v "$PWD:/repo:ro" \
  -v "$HOME/.config/git-chronos:/root" \
  git-chronos analyze /repo
```

---

## Quick start

```bash
git-chronos init        # creates ~/.git-chronos.toml
git-chronos status      # validates config, shows your rate
git-chronos analyze .   # analyzes the repo in the current directory
```

Set `developer.email` in the config to your `git config user.email` — only your
commits are counted.

If you commit from multiple addresses, list them in the `[developer]` section:

```toml
email = ["work@example.com", "personal@example.com"]
```

Need a one-off report for someone else's commits? `--author` overrides
`developer.email` for a single run and leaves the config file untouched:

```bash
git-chronos analyze . --author coworker@example.com
git-chronos analyze . --author a@example.com --author b@example.com
```

---

## Commands

| Command | Description |
|---|---|
| `git-chronos init` | Creates the default `~/.git-chronos.toml` config file (`--force` to overwrite) |
| `git-chronos status` | Validates the config and prints current settings |
| `git-chronos analyze [PATH]` | Analyzes the repository at `PATH` (default: `.`) |
| `git-chronos tui [PATH]` | Opens the analyzed period in an interactive, read-only terminal UI |

### `analyze` options

| Flag | Description |
|---|---|
| `--period`, `-p` | `week`, `month` (default), or `custom` |
| `--export`, `-e` | `terminal` (default), `excel`, `csv`, `json`, `html`, `md`, or `both` (terminal + excel) |
| `--since` / `--until` | Date bounds `YYYY-MM-DD` or `Nd` for N days ago (required for `--period custom`) |
| `--currency`, `-c` | Override currency for this run (`USD`, `EUR`, `GBP`, …) |
| `--rate`, `-r` | Override the hourly rate for this run |
| `--all` | Count commits across all branches and tags, not only HEAD |
| `--delimiter` | CSV field delimiter: `,`, `;`, or tab. Overrides `[reporting] csv_delimiter` |
| `--author`, `-a` | Analyze another author's commits for this run. Repeat the flag for several authors; overrides `developer.email` |
| `--output`, `-o` | Output file or directory for `excel`, `csv`, and `both` exports |

```bash
git-chronos analyze ~/work/client-app --period month --export both
git-chronos analyze . --period custom --since 7d              # the last 7 days
git-chronos analyze . --period custom --since 2026-10-01 --until 2026-10-15
git-chronos analyze . --all --currency EUR --rate 40
git-chronos analyze . --author coworker@example.com
git-chronos analyze . --export csv
git-chronos analyze . --export csv --delimiter ";"
git-chronos analyze . --export csv -o report.csv
git-chronos analyze . --export excel -o ~/invoices/
git-chronos analyze . --export html
git-chronos analyze . --export md
git-chronos analyze . --export md -o report.md
```

`tui` takes the same `--period`, `--since`/`--until`, `--currency`, `--rate` and
`--all` options as `analyze`. It shows the summary (repository, period, rate,
total) above a scrollable tree of days, sessions and commits. Navigate with the
arrow keys, collapse or expand a node with Enter, press `/` to filter sessions
by task name (case-insensitive) and `Esc` to clear the filter, and quit with
`q` or Ctrl+C.

```bash
git-chronos tui . --period custom --since 2026-10-01
```

---

## Terminal dashboard

![Terminal report](docs/demo-terminal.svg)

The [Rich](https://github.com/Textualize/rich) panel shows:

- **Header** — developer, client, company, repository, period, rate.
- **Daily breakdown** — sessions, hours, an activity bar, amount, and tasks per day.
- **Per-task breakdown** — hours and money per detected task.
- **Finance line** — `Total due: 8.2 h × $25.00 = $206.25`.

On terminals with a limited legacy encoding the glyphs fall back to ASCII
(`#`, `-`, currency codes) — the numbers stay the same.

## Excel invoice

`--export excel` writes a styled `.xlsx` next to your working directory:

![Excel invoice](docs/demo-excel.svg)

- Slate Gray (`#34495E`) header with white text, alternating row shading.
- Formats: dates `YYYY-MM-DD`, hours `0.0`, money `"$"#,##0.00`.
- **Real formulas**: per-day `=Hours*Rate` and `=SUM(...)` totals — the invoice
  recalculates if you edit it.

## CSV report

`--export csv` writes a plain `.csv` (`git-chronos-report-YYYYMMDD-HHMMSS.csv`)
to your working directory, one row per day:

```csv
date,sessions,hours,rate,amount,tasks
2026-10-21,2,4.08,25.00,102.00,General
2026-10-23,2,1.62,25.00,40.50,General
```

- Columns: `date, sessions, hours, rate, amount, tasks`.
- Raw numbers with no currency symbols, so the columns stay numeric. Dates are `YYYY-MM-DD`.
- UTF-8 with a BOM, so Excel opens it correctly.
- Default delimiter is a comma. Use `--delimiter ";"` or `[reporting] csv_delimiter`
  if your locale (for example Excel in many European countries) expects semicolons.
  Tab is also accepted (`--delimiter '\t'` or `csv_delimiter = "\t"`).
- A CSV has no formatting: Excel may show `########` for dates until the column
  is auto-fitted. Use `--export excel` for a styled invoice.

## Markdown report

`--export md` writes a self-contained `.md` file to your working directory (or
to a custom path with `-o`):

```bash
git-chronos analyze . --export md
git-chronos analyze . --export md -o report.md
```

The file contains a small header (company, developer, client, period, rate) and
a markdown table with one row per day:

```markdown
# Freelance Inc.

**TIME REPORT / INVOICE**

- **Developer:** Ivan Ivanov <ivan@developer.dev>
- **Client:** Best Customer LLC
- **Period:** Last 30 days
- **Generated:** 2026-11-15 14:30
- **Rate:** $25.00/h

| Date | Sessions | Hours | Rate | Amount | Tasks |
|------|----------|-------|------|--------|-------|
| 2026-10-21 | 2 | 4.08 | $25.00 | $102.00 | General |
| 2026-10-23 | 2 | 1.62 | $25.00 | $40.50 | General |
| **TOTAL** | | **5.70** | | **$142.50** | |
```

Perfect for pasting into docs, wikis, PR comments, or Notion.

---

## JSON report

`--export json` writes a single JSON object to stdout and sends diagnostics to
stderr. Pipe the report to another command or redirect it to a file.

```bash
git-chronos analyze . --export json | python -m json.tool
```

```json
{
  "period_label": "Last 30 days",
  "currency": "USD",
  "hourly_rate": 25.0,
  "days": [
    {"date": "2026-11-13", "sessions": 1, "hours": 1.0, "amount": 25.0, "tasks": ["DEMO-2"]}
  ],
  "task_hours": {"DEMO-2": 1.0},
  "total_hours": 1.0,
  "total_amount": 25.0
}
```

Daily hours and amounts follow CSV rounding. Task hours and period totals are
rounded after aggregation, so totals can differ from the sum of rounded rows.
With no matching commits, `days` and `task_hours` are empty and both totals are zero.
With the default history selection, a newly initialized repository with no commits
exits with code 1 and reports a history error on stderr.

The Python `export_json()` file exporter uses second-resolution filenames.
Calls in the same second to the same output directory can overwrite the first file.

---

## Configuration

`git-chronos init` writes `~/.git-chronos.toml`:

```toml
[developer]
name = "Ivan Ivanov"
email = "ivan@developer.dev"       # Filter: only count commits by this author

[finance]
currency = "USD"                   # ISO code: USD, EUR, GBP, RUB, ...
hourly_rate = 25.0                 # Hourly rate (price per 1 hour)

[algorithm]
session_gap_hours = 2.0            # Max. break between commits (in hours)
first_commit_buffer_mins = 30      # "Warm-up" time before the first commit of a session
min_session_mins = 0               # Optional: bill every session at least N minutes (0 = off)

[reporting]
company_name = "Freelance Inc."
client_name = "Best Customer LLC"
csv_delimiter = ","                # Optional: ",", ";", or "\t" (tab)

[exclude]                          # Optional section
shas = ["3f9c2a1", "b7e04d5"]      # Commits never billed: full or short (7+ chars) SHAs
```

Excluded commits are left out of the report entirely, as if they had never
been made: they don't open or extend a session and don't appear in any export.
A short SHA excludes every commit whose SHA starts with it.

Known symbols: `$`, `€`, `£`, `¥`, `₹`, `₽`, `₴`, `₸` and more — any other ISO
code is used as-is (`SEK25.00`).

### Per-repository overrides

If the analyzed repository contains a `.git-chronos.toml` in its root, the
keys defined there override the user config for that repository only:

```toml
[finance]
hourly_rate = 40.0                  # different rate for this client

[exclude]
shas = ["3f9c2a1"]                  # commits never billed in this repo
```

Only the keys present in the repo file are overridden; everything else
still comes from `~/.git-chronos.toml`. A repo `exclude.shas` list replaces
the user list rather than extending it, so repeat any user SHAs you still
want excluded. CLI flags (`--rate`, `--currency`, `--author`, `--round`)
still take precedence for a single run. With no repo file, behavior is
unchanged. Unknown sections or keys in the repo file are rejected.

---

## How the time is counted

```mermaid
flowchart LR
    A[commits<br/>by your email] --> B[grouped<br/>by day]
    B --> C{gap between<br/>commits}
    C -->|&le; session_gap_hours| D[same session<br/>billable]
    C -->|&gt; session_gap_hours| E[break<br/>unpaid]
    D --> F[+ first_commit_buffer_mins<br/>per session]
    E --> F
    F --> G[task prefix?<br/>TASK-123: / feature:]
    G --> H[report:<br/>hours &times; rate = amount]
```

1. Commits are read via GitPython (HEAD, or every ref with `--all`) and filtered
   by `developer.email`; commits listed in `[exclude] shas` are dropped.
2. Sorted chronologically, grouped by calendar day.
3. Consecutive commits within `session_gap_hours` form one session; the gap
   between sessions is rest and is not billed.
4. `first_commit_buffer_mins` is added before each session's first commit —
   code exists before it is committed.
5. With `min_session_mins` above 0, a shorter session bills that minimum, so a
   two-minute fix on a freelance contract is not free.
6. A session inherits the task from the first commit message matching
   `PREFIX-123:` or `word:`; otherwise it is `General`.

---

## Project structure

```text
git-chronos/
├── .dockerignore
├── Dockerfile
├── git_chronos/
│   ├── __init__.py
│   ├── cli.py                 # Typer commands: init / status / analyze / tui
│   ├── config.py              # ~/.git-chronos.toml loading & validation
│   ├── git_parser.py          # Commit extraction via GitPython
│   ├── analyzer.py            # Sessions, buffers, task detection
│   ├── tui/
│   │   └── app.py             # Textual session browser (git-chronos tui)
│   └── exporters/
│       ├── __init__.py
│       ├── csv.py             # Plain .csv report (stdlib csv)
│       ├── excel.py           # Styled .xlsx invoice (openpyxl)
│       ├── html.py            # Self-contained .html invoice (stdlib)
│       └── terminal.py        # Rich dashboard
├── docs/                      # Demo assets for this README
├── pyproject.toml
├── README.md
└── LICENSE
```

## Tech stack

| Library | Purpose |
|---|---|
| `typer` | Command-line interface |
| `gitpython` | Reading local Git history |
| `toml` | Config parsing |
| `rich` | Terminal dashboard |
| `openpyxl` | Excel invoice generation |
| `textual` | Interactive terminal UI (`git-chronos tui`) |

No external APIs. No AI services. Python 3.10+.

---

<div align="center">

If Git-Chronos saved you a timesheet, consider giving it a
[star](https://github.com/KokosP/git-chronos) — it helps other freelancers find it.

</div>

---

## License

This project is licensed under the [MIT License](LICENSE).

Copyright (c) sbgid.com
