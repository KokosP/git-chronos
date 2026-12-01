# Contributing to Git-Chronos

Thanks for your interest! The project is small on purpose — contributions of
all sizes are welcome, from typo fixes to new exporters.

## Getting started

1. Look through the [open issues](https://github.com/KokosP/git-chronos/issues),
   especially those labeled `good first issue`.
2. Comment on the issue you'd like to work on so it can be assigned to you.
3. Fork the repository, create a branch and open a pull request that mentions
   the issue (`Closes #N`).

## Development

```bash
pip install -e .
pytest
```

- Python 3.10+, standard library where possible; new dependencies need a
  good reason
- Follow the existing code style (type hints, docstring-light)
- Keep PRs focused: one issue per pull request

## Reporting bugs

Open an issue with the command you ran, the output you got and the output you
expected. Redact anything private from git history before pasting.

The full contributor guide lives in the
[wiki](https://github.com/KokosP/git-chronos/wiki/Contributing).
