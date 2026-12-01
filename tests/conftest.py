import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from dibs.github import GitHubClient

FIXTURES = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


class FakeTransport:
    """Answers GraphQL queries from fixture files, and records what was asked."""

    def __init__(self, issues_fixture: str = "issues_page.json") -> None:
        self.issues_fixture = issues_fixture
        self.calls: list[dict] = []

    def __call__(self, query: str, variables: dict) -> dict:
        self.calls.append(variables)
        if "labels(first: 100" in query:
            return load("labels_page.json")
        return load(self.issues_fixture)


@pytest.fixture
def transport() -> FakeTransport:
    return FakeTransport()


@pytest.fixture
def client(transport: FakeTransport) -> GitHubClient:
    return GitHubClient(token="test", transport=transport)
