# Copyright (c) sbgid.com
"""Loading and creation of the ``.git-chronos.toml`` configuration file."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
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

    return _config_from_raw(raw, path), created


def _config_from_raw(raw: dict[str, Any], path: Path) -> Config:
    """Validate a parsed config dict and build a ``Config`` pointing at ``path``."""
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

    return cfg


_REPO_OVERRIDE_KEYS: dict[str, frozenset[str]] = {
    "developer": frozenset({"name", "email"}),
    "finance": frozenset({"currency", "hourly_rate"}),
    "algorithm": frozenset(
        {
            "session_gap_hours",
            "first_commit_buffer_mins",
            "min_session_mins",
            "round_mins",
        }
    ),
    "reporting": frozenset({"company_name", "client_name", "csv_delimiter"}),
    "exclude": frozenset({"shas"}),
}


def _raw_from_config(cfg: Config) -> dict[str, Any]:
    """Rebuild the raw dict a ``Config`` came from, for merging overrides."""
    email: Any = (
        list(cfg.developer_email) if isinstance(cfg.developer_email, tuple) else cfg.developer_email
    )
    return {
        "developer": {"name": cfg.developer_name, "email": email},
        "finance": {"currency": cfg.currency, "hourly_rate": cfg.hourly_rate},
        "algorithm": {
            "session_gap_hours": cfg.session_gap_hours,
            "first_commit_buffer_mins": cfg.first_commit_buffer_mins,
            "min_session_mins": cfg.min_session_mins,
            "round_mins": cfg.round_mins,
        },
        "reporting": {
            "company_name": cfg.company_name,
            "client_name": cfg.client_name,
            "csv_delimiter": cfg.csv_delimiter,
        },
        "exclude": {"shas": list(cfg.exclude_shas)},
    }


def merge_repo_config(base: Config, repo_path: Path) -> Config:
    """Merge ``<repo_path>/.git-chronos.toml`` over the user-level ``base``.

    Only keys the repository file defines are overridden (repo wins per
    key); a defined ``exclude.shas`` replaces the user list rather than
    extending it. A missing file returns ``base`` unchanged. Unknown
    sections or keys raise ``ConfigError`` naming the repository file, as
    do invalid values -- the merged result goes through the same
    validation as a user config. The returned config keeps ``base.path``
    (the user config location).
    """
    repo_file = Path(repo_path) / CONFIG_FILENAME
    if not repo_file.exists():
        return base
    try:
        if repo_file.resolve() == base.path.resolve():
            return base
    except OSError:
        pass

    try:
        overrides = toml.load(repo_file)
    except toml.TomlDecodeError as exc:
        raise ConfigError(f"Cannot parse {repo_file}: {exc}") from exc
    except OSError as exc:
        raise ConfigError(f"Cannot read {repo_file}: {exc}") from exc

    if not isinstance(overrides, dict):
        raise ConfigError(f"{repo_file}: must be a set of [section] tables")
    for section, values in overrides.items():
        if section not in _REPO_OVERRIDE_KEYS:
            raise ConfigError(f"{repo_file}: unknown section [{section}]")
        if not isinstance(values, dict):
            raise ConfigError(f"{repo_file}: [{section}] must be a table")
        for key in values:
            if key not in _REPO_OVERRIDE_KEYS[section]:
                raise ConfigError(f"{repo_file}: unknown key {section}.{key}")

    merged = _raw_from_config(base)
    for section, values in overrides.items():
        merged.setdefault(section, {}).update(values)

    return replace(_config_from_raw(merged, repo_file), path=base.path)
