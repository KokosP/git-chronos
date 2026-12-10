import pytest
import toml
from git import Actor, Repo

from git_chronos.config import ConfigError, init_config, load_config
from git_chronos.git_parser import get_commits


def write_config(path, email):
    init_config(path)
    data = toml.load(path)
    data["developer"]["email"] = email
    path.write_text(toml.dumps(data), encoding="utf-8")


@pytest.mark.parametrize(
    ("email", "subjects"),
    [
        ("work@example.test", {"Work commit"}),
        (["work@example.test", " PERSONAL@example.test "], {"Work commit", "Personal commit"}),
    ],
)
def test_filters_history_by_configured_author_emails(tmp_path, email, subjects):
    config_path = tmp_path / ".git-chronos.toml"
    write_config(config_path, email)
    config, _ = load_config(config_path)

    repo_path = tmp_path / "repo"
    with Repo.init(repo_path, mkdir=True) as repo:
        committer = Actor("Committer", "committer@example.test")
        for address, subject in (
            ("Work@example.test", "Work commit"),
            ("personal@example.test", "Personal commit"),
            ("other@example.test", "Other commit"),
        ):
            repo.index.commit(subject, author=Actor("Author", address), committer=committer)

    assert {commit.subject for commit in get_commits(repo_path, config.developer_email)} == subjects


@pytest.mark.parametrize("email", [[], [""]])
def test_rejects_empty_author_email_lists(tmp_path, email):
    config_path = tmp_path / ".git-chronos.toml"
    write_config(config_path, email)

    with pytest.raises(ConfigError, match=r"developer\.email"):
        load_config(config_path)


def test_detect_git_email_reads_repo_config(tmp_path):
    repo_path = tmp_path / "repo"
    with Repo.init(repo_path, mkdir=True) as repo:
        with repo.config_writer() as writer:
            writer.set_value("user", "email", "local@example.test")

    from git_chronos.git_parser import detect_git_email

    assert detect_git_email(repo_path) == "local@example.test"
    assert detect_git_email(tmp_path / "missing") is None


def test_build_report_autodetects_git_email_only_for_placeholder(tmp_path, monkeypatch):
    import io
    import typer
    from rich.console import Console
    from git_chronos import cli as cli_module
    from git_chronos import config as config_module

    repo_path = tmp_path / "repo"
    with Repo.init(repo_path, mkdir=True) as repo:
        with repo.config_writer() as writer:
            writer.set_value("user", "email", "detected@example.test")
        repo.index.commit(
            "feat: initial commit",
            author=Actor("Dev", "detected@example.test"),
            committer=Actor("Dev", "detected@example.test"),
        )
        repo.index.commit(
            "feat: real author commit",
            author=Actor("Real", "real@example.test"),
            committer=Actor("Real", "real@example.test"),
        )

    cfg_path = tmp_path / ".git-chronos.toml"
    init_config(cfg_path)
    monkeypatch.setattr(config_module, "config_path", lambda: cfg_path)

    # 1) Placeholder + detectable email => uses detected email and prints notice
    stream = io.StringIO()
    diag = Console(file=stream, force_terminal=False, width=120)
    report = cli_module._build_report(
        repo_path, cli_module.Period.month, None, None, None, None, False, diag
    )
    assert report.config.developer_email == "detected@example.test"
    assert "Using git config user.email" in stream.getvalue()
    assert "detected@example.test" in stream.getvalue()

    # 2) Placeholder + undetectable email => keeps friendly "No commits by" exit
    monkeypatch.setattr(cli_module, "detect_git_email", lambda _p: None)
    out_stream = io.StringIO()
    monkeypatch.setattr(cli_module, "console", Console(file=out_stream, force_terminal=False, width=120))
    with pytest.raises(typer.Exit) as exc:
        cli_module._build_report(
            repo_path, cli_module.Period.month, None, None, None, None, False, diag
        )
    assert exc.value.exit_code == 0
    assert "No commits by" in out_stream.getvalue()

    # 3) Real configured email => never overridden
    write_config(cfg_path, "real@example.test")
    monkeypatch.setattr(cli_module, "detect_git_email", lambda _p: "detected@example.test")
    stream3 = io.StringIO()
    diag3 = Console(file=stream3, force_terminal=False, width=120)
    report3 = cli_module._build_report(
        repo_path, cli_module.Period.month, None, None, None, None, False, diag3
    )
    assert report3.config.developer_email == "real@example.test"
    assert "Using git config user.email" not in stream3.getvalue()
