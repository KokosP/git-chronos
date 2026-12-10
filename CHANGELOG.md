# Changelog

All notable changes to Git-Chronos are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- Interactive read-only session browser: `git-chronos tui [PATH]` (Textual) (#26)
- Exclude specific commits from billing via `[exclude] shas` (full or 7+ char short SHAs) (#27)
- Stats panel in the terminal report: longest commit streak and busiest weekday (#22)
- Configurable CSV delimiter via `[reporting] csv_delimiter` and `analyze --delimiter` (#20)
- CSV report export via `--export csv` (UTF-8 BOM, opens cleanly in Excel) (#7)
- HTML report export via `--export html`: self-contained file, works offline (#24)
- Markdown report export via `--export markdown` (or `--export md`) (#45)
- Support for multiple git author emails in `developer.email` (#8)
- Unit tests for the analyzer and the exporters (#6, #15)

## [0.1.0] - 2026-11

### Added
- `git-chronos init` — interactive creation of `.git-chronos.toml`
- `git-chronos status` — show the loaded configuration
- `git-chronos analyze` — session-based billable time from git history
- Rich terminal dashboard with per-task and per-day summaries
- Styled Excel invoice export with SUM formulas
- Commit attribution by task prefixes, all-refs counting (`--all`)
- Per-run `--currency` / `--rate` / `--from` overrides
- Console fallback glyphs for limited encodings
