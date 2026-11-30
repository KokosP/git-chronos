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


@pytest.mark.parametrize("delimiter", ["|", "", "tab", "\\n"])
def test_rejects_invalid_csv_delimiters(tmp_path, delimiter):
    config_path = tmp_path / ".git-chronos.toml"
    write_config(config_path, "work@example.test")
    data = toml.load(config_path)
    data["reporting"]["csv_delimiter"] = delimiter
    config_path.write_text(toml.dumps(data), encoding="utf-8")

    with pytest.raises(ConfigError, match=r"csv_delimiter"):
        load_config(config_path)


@pytest.mark.parametrize(
    ("delimiter", "expected"),
    [(",", ","), (";", ";"), ("\t", "\t"), (r"\t", "\t")],
)
def test_accepts_supported_csv_delimiters(tmp_path, delimiter, expected):
    config_path = tmp_path / ".git-chronos.toml"
    write_config(config_path, "work@example.test")
    data = toml.load(config_path)
    data["reporting"]["csv_delimiter"] = delimiter
    config_path.write_text(toml.dumps(data), encoding="utf-8")

    config, _ = load_config(config_path)

    assert config.csv_delimiter == expected
