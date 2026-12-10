# Copyright (c) sbgid.com
"""Markdown export of the time report."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from ..analyzer import AnalysisResult
from ..config import Config


def _money(symbol: str, value: float) -> str:
    return f"{symbol}{value:,.2f}"


def _slug(text: str, max_len: int = 40) -> str:
    """Filename-safe ASCII slug: 'Ștefan & Co. SRL' -> 'Stefan-Co-SRL'."""
    import re
    import unicodedata

    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^A-Za-z0-9]+", "-", ascii_text).strip("-")[:max_len].strip("-")
    return slug or "client"


def export_markdown(
    result: AnalysisResult,
    config: Config,
    out_dir: Path,
    period_label: str,
    out_path: Path | None = None,
) -> Path:
    """Write the report to a .md file and return its path."""
    symbol = config.currency_symbol
    rate = result.hourly_rate

    # Build the markdown table rows
    rows: list[str] = []
    total_hours = 0.0
    total_amount = 0.0
    for day in result.days:
        hours = round(day.hours, 2)
        amount = hours * rate
        total_hours += hours
        total_amount += amount
        rows.append(
            f"| {day.day.isoformat()} | {len(day.sessions)} | {hours:.2f} | {_money(symbol, rate)} | {_money(symbol, amount)} | {', '.join(day.tasks)} |"
        )

    # Header
    header = (
        f"# {config.company_name}\n\n"
        f"**TIME REPORT / INVOICE**\n\n"
        f"- **Developer:** {config.developer_name} <{config.developer_email_label}>\n"
        f"- **Client:** {config.client_name}\n"
        f"- **Period:** {period_label}\n"
        f"- **Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
        f"- **Rate:** {_money(symbol, rate)}/h\n\n"
    )

    # Table
    table_header = "| Date | Sessions | Hours | Rate | Amount | Tasks |\n"
    table_separator = "|------|----------|-------|------|--------|-------|\n"
    table_body = "\n".join(rows)
    table_footer = f"| **TOTAL** | | **{total_hours:.2f}** | | **{_money(symbol, total_amount)}** | |\n"

    document = header + table_header + table_separator + table_body + "\n" + table_footer

    if out_path is None:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        filename = f"report_{_slug(config.client_name)}_{stamp}.md"
        out_path = Path(out_dir) / filename

    out_path.write_text(document, encoding="utf-8")
    return out_path
