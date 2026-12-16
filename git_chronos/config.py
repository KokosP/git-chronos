# Copyright (c) sbgid.com
"""Loading and creation of the ``.git-chronos.toml`` configuration file."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import toml

CONFIG_FILENAME = ".git-chronos.toml"

DEFAULT_EMAIL = "you@example.com"

DEFAULT_CONFIG: dict[str, Any] = {
    "developer": {
        "name": "Your Name",
        "email": DEFAULT_EMAIL,
    },
    "finance": {
        "currency": "USD",
        "hourly_rate": 25.0,
    },
    "algorithm": {
        "session_gap_hours": 2.0,
        "first_commit_buffer_mins": 30,
        "min_session_mins": 0,
        "round_mins": 0,
    },
    "reporting": {
        "company_name": "Freelance Inc.",
        "client_name": "Best Customer LLC",
        "csv_delimiter": ",",
    },
}

ALLOWED_CSV_DELIMITERS = (",", ";", "\t")


def parse_csv_delimiter(value: str) -> str:
    """Normalize a CSV delimiter; accept ``,``, ``;``, or tab (also written ``\\t``)."""
    delimiter = "\t" if value == r"\t" else value
    if delimiter not in ALLOWED_CSV_DELIMITERS:
        raise ValueError(
            f"unsupported CSV delimiter {value!r}; use ',', ';', or '\\t' (tab)"
        )
    return delimiter


MIN_SHA_PREFIX = 7
_SHA_PATTERN = re.compile(rf"[0-9a-f]{{{MIN_SHA_PREFIX},40}}")


def parse_exclude_shas(value: Any) -> tuple[str, ...]:
    """Normalize ``[exclude] shas``: full or short (7+ chars) hex SHAs, lowercased."""
    if not isinstance(value, list):
        raise ValueError("must be a list of commit SHAs")
    shas: list[str] = []
    for item in value:
        sha = item.strip().lower() if isinstance(item, str) else None
        if sha is None or not _SHA_PATTERN.fullmatch(sha):
            raise ValueError(
                f"{item!r} is not a commit SHA "
                f"({MIN_SHA_PREFIX}-40 hexadecimal characters)"
            )
        shas.append(sha)
    return tuple(shas)


CURRENCY_SYMBOLS = {
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "CHF": "CHF ",
    "CAD": "CA$",
    "AUD": "A$",
    "NZD": "NZ$",
    "JPY": "¥",
    "CNY": "¥",
    "KRW": "₩",
    "INR": "₹",
    "BRL": "R$",
    "PLN": "zł",
    "CZK": "Kč",
    "TRY": "₺",
    "AED": "AED ",
    "RUB": "₽",
    "UAH": "₴",
    "KZT": "₸",
    "BYN": "Br",
}

_REQUIRED_KEYS = {
    "developer": ("name", "email"),
    "finance": ("currency", "hourly_rate"),
    "algorithm": ("session_gap_hours", "first_commit_buffer_mins"),
    "reporting": ("company_name", "client_name"),
}


class ConfigError(Exception):
    """Raised when the configuration file is missing or invalid."""


@dataclass(frozen=True)
class Config:
    developer_name: str
    developer_email: str | tuple[str, ...]
    currency: str
    hourly_rate: float
    session_gap_hours: float
    first_commit_buffer_mins: int
    company_name: str
    client_name: str
    path: Path
    csv_delimiter: str = ","
    exclude_shas: tuple[str, ...] = ()
    min_session_mins: int = 0
    round_mins: int = 0

    @property
    def developer_email_label(self) -> str:
        if isinstance(self.developer_email, str):
            return self.developer_email
        return ", ".join(self.developer_email)

    @property
    def currency_symbol(self) -> str:
        return CURRENCY_SYMBOLS.get(self.currency.upper(), self.currency)


def config_path() -> Path:
    return Path.home() / CONFIG_FILENAME


def init_config(path: Path | None = None, overwrite: bool = False) -> Path:
    path = path or config_path()
    if path.exists() and not overwrite:
        return path
    path.write_text(toml.dumps(DEFAULT_CONFIG), encoding="utf-8")
    return path


def load_config(path: Path | None = None) -> tuple[Config, bool]:
    """Load the configuration, creating the default file if needed.

    Returns a ``(config, created)`` tuple where ``created`` is True when the
    file did not exist and a fresh default one was written.
    """
    path = path or config_path()
    created = not path.exists()
    if created:
        init_config(path)

    try:
        raw = toml.load(path)
    except toml.TomlDecodeError as exc:
        raise ConfigError(f"Cannot parse {path}: {exc}") from exc

    for section, keys in _REQUIRED_KEYS.items():
        if section not in raw:
            raise ConfigError(f"{path}: missing [{section}] section")
        for key in keys:
            if key not in raw[section]:
                raise ConfigError(f"{path}: missing {section}.{key}")

    email = raw["developer"]["email"]
    if isinstance(email, list) and email and all(
        isinstance(item, str) and item.strip() for item in email
    ):
        email = tuple(item.strip() for item in email)
    elif not isinstance(email, str):
        raise ConfigError(f"{path}: developer.email must be a string or a non-empty list of emails")

    try:
        raw_delimiter = raw["reporting"].get("csv_delimiter", ",")
        if not isinstance(raw_delimiter, str):
            raise ConfigError(f"{path}: reporting.csv_delimiter must be a string")
        try:
            csv_delimiter = parse_csv_delimiter(raw_delimiter)
        except ValueError as exc:
            raise ConfigError(f"{path}: reporting.csv_delimiter: {exc}") from exc

        exclude = raw.get("exclude", {})
        if not isinstance(exclude, dict):
            raise ConfigError(f"{path}: [exclude] must be a table")
        try:
            exclude_shas = parse_exclude_shas(exclude.get("shas", []))
        except ValueError as exc:
            raise ConfigError(f"{path}: exclude.shas: {exc}") from exc

        cfg = Config(
            developer_name=str(raw["developer"]["name"]),
            developer_email=email,
            currency=str(raw["finance"]["currency"]).upper(),
            hourly_rate=float(raw["finance"]["hourly_rate"]),
            session_gap_hours=float(raw["algorithm"]["session_gap_hours"]),
            first_commit_buffer_mins=int(raw["algorithm"]["first_commit_buffer_mins"]),
            min_session_mins=int(raw["algorithm"].get("min_session_mins", 0)),
            round_mins=int(raw["algorithm"].get("round_mins", 0)),
            company_name=str(raw["reporting"]["company_name"]),
            client_name=str(raw["reporting"]["client_name"]),
            path=path,
            csv_delimiter=csv_delimiter,
            exclude_shas=exclude_shas,
        )
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{path}: invalid value ({exc})") from exc

    if cfg.hourly_rate < 0:
        raise ConfigError(f"{path}: finance.hourly_rate must be >= 0")
    if cfg.session_gap_hours <= 0:
        raise ConfigError(f"{path}: algorithm.session_gap_hours must be > 0")
    if cfg.first_commit_buffer_mins < 0:
        raise ConfigError(f"{path}: algorithm.first_commit_buffer_mins must be >= 0")
    if cfg.min_session_mins < 0:
        raise ConfigError(f"{path}: algorithm.min_session_mins must be >= 0")
    if cfg.round_mins < 0:
        raise ConfigError(f"{path}: algorithm.round_mins must be >= 0")

    return cfg, created
