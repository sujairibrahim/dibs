import pytest

from dibs.cache import Cache
from dibs.github import GitHubClient, GitHubError, is_beginner_label, split_repo


@pytest.mark.parametrize(
    "name",
    [
        "good first issue",
        "Good First Issue",
        "good-first-issue",
        "🌱 Good first issue",
        "Easy",
        "Easy to Fix",
        "Difficulty: Easy",
        "beginner-friendly",
        "Good First Documentation Issue",
    ],
)
def test_beginner_labels(name):
    assert is_beginner_label(name)


@pytest.mark.parametrize(
    "name", ["bug", "good first PR to review", "help wanted", "Difficulty: Medium", "easy close"]
)
def test_not_beginner_labels(name):
    assert not is_beginner_label(name)


def test_split_repo():
    assert split_repo("https://github.com/sympy/sympy/") == ("sympy", "sympy")
    with pytest.raises(GitHubError):
        split_repo("sympy")


def test_auto_label_detection(client):
    labels = client.beginner_labels("acme/widgets")
    assert "good first issue" in labels and "🌱 Good first issue" in labels
    assert "good first PR to review" not in labels and "bug" not in labels


def test_fetch_issues_parses_everything(client, transport):
    issues = client.fetch_issues("acme/widgets", ["good first issue"], limit=50)
    assert len(issues) == 12
    assert transport.calls[0]["labels"] == ["good first issue"]
    by_num = {i.number: i for i in issues}
    assert by_num[4].assignments[0].login == "carol"
    assert by_num[4].assignments[0].assigned_at is not None
    assert [p.number for p in by_num[3].linked_prs] == [11]
    assert by_num[16].comments[0].is_bot
    assert client.last_rate_limit["remaining"] == 4999


def test_limit_trims(client):
    assert len(client.fetch_issues("acme/widgets", ["x"], limit=3)) == 3


def test_graphql_errors_raise():
    c = GitHubClient(transport=lambda q, v: {"errors": [{"message": "Bad credentials"}]})
    with pytest.raises(GitHubError, match="Bad credentials"):
        c.fetch_issues("a/b", ["x"])


def test_cache_avoids_second_request(tmp_path, transport):
    cache = Cache(tmp_path / "c.sqlite3", ttl_seconds=60)
    c = GitHubClient(cache=cache, transport=transport)
    c.fetch_issues("acme/widgets", ["x"])
    c.fetch_issues("acme/widgets", ["x"])
    assert len(transport.calls) == 1
    cache.close()
