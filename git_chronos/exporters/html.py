# Copyright (c) sbgid.com
"""Self-contained HTML report"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from html import escape
from pathlib import Path

from ..analyzer import AnalysisResult
from ..config import Config

# Visual language mirrors exporters/excel.py: slate header, zebra rows.
_CSS = """
:root { --slate: #34495E; --zebra: #ECF0F1; --line: #D5DBDB; }
* { box-sizing: border-box; }
body {
  margin: 0; padding: 2rem 1rem; background: #fff; color: #2c3e50;
  font: 15px/1.5 -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
}
main { max-width: 860px; margin: 0 auto; }
h1 { margin: 0; font-size: 1.75rem; color: var(--slate); }
.subtitle { margin: .25rem 0 1.5rem; font-weight: 700; letter-spacing: .04em; color: var(--slate); }
dl.meta { display: grid; grid-template-columns: max-content 1fr; gap: .25rem 1rem; margin: 0 0 1.5rem; }
dl.meta dt { font-weight: 700; }
dl.meta dd { margin: 0; overflow-wrap: anywhere; }
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }
th { background: var(--slate); color: #fff; padding: .5rem .75rem; text-align: center; }
td { padding: .5rem .75rem; border-bottom: 1px solid var(--line); }
tbody tr:nth-child(even) { background: var(--zebra); }
td.num { text-align: right; white-space: nowrap; }
tfoot td { font-weight: 700; border-top: 3px double var(--slate); border-bottom: 0; }
@media print {
  body { padding: 0; }
  th, tbody tr:nth-child(even) { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
}
"""

_HEADERS = ["Date", "Sessions", "Hours", "Rate", "Amount", "Tasks"]

def _money(symbol: str, value: float) -> str:
    return f"{symbol}{value:,.2f}"


def _slug(text: str, max_len: int = 40) -> str:
    """Filename-safe ASCII slug: 'Ștefan & Co. SRL' -> 'Stefan-Co-SRL'."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^A-Za-z0-9]+", "-", ascii_text).strip("-")[:max_len].strip("-")
    return slug or "client"


def export_html(
    result: AnalysisResult,
    config: Config,
    out_dir: Path,
    period_label: str,
) -> Path:
    """Write the report to a self-contained .html file and return its path."""
    symbol = config.currency_symbol
    rate = result.hourly_rate

    rows: list[str] = []
    total_hours = 0.0
    total_amount = 0.0
    for day in result.days:
        hours = round(day.hours, 2)  # same rounding as the Excel/CSV exports
        amount = hours * rate
        total_hours += hours
        total_amount += amount
        rows.append(
            "<tr>"
            f"<td>{day.day.isoformat()}</td>"
            f'<td class="num">{len(day.sessions)}</td>'
            f'<td class="num">{hours:.2f}</td>'
            f'<td class="num">{_money(symbol, rate)}</td>'
            f'<td class="num">{_money(symbol, amount)}</td>'
            f"<td>{escape(', '.join(day.tasks))}</td>"
            "</tr>"
        )

    meta = [
        ("Developer:", f"{config.developer_name} <{config.developer_email_label}>"),
        ("Client:", config.client_name),
        ("Period:", period_label),
        ("Generated:", datetime.now().strftime("%Y-%m-%d %H:%M")),
        ("Rate:", f"{symbol}{config.hourly_rate:.2f}/h"),
    ]
    meta_html = "\n".join(
        f"<dt>{escape(label)}</dt><dd>{escape(str(value))}</dd>" for label, value in meta
    )
    head_html = "".join(f"<th>{title}</th>" for title in _HEADERS)
    body_html = "\n".join(rows)
    company = escape(config.company_name)

    document = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{company} - Time report</title>
<style>{_CSS}</style>
</head>
<body>
<main>
<h1>{company}</h1>
<p class="subtitle">TIME REPORT / INVOICE</p>
<dl class="meta">
{meta_html}
</dl>
<div class="table-wrap">
<table>
<thead><tr>{head_html}</tr></thead>
<tbody>
{body_html}
</tbody>
<tfoot><tr><td>TOTAL</td><td></td><td class="num">{total_hours:.2f}</td><td></td><td class="num">{_money(symbol, total_amount)}</td><td></td></tr></tfoot>
</table>
</div>
</main>
</body>
</html>
"""

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    filename = f"invoice_{_slug(config.client_name)}_{stamp}.html"
    out_path = Path(out_dir) / filename
    out_path.write_text(document, encoding="utf-8")
    return out_path