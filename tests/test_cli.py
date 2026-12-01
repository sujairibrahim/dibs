import json

from typer.testing import CliRunner

from dibs import cli
from dibs.github import GitHubClient

from .conftest import FakeTransport

runner = CliRunner()


def fake_client(monkeypatch):
    transport = FakeTransport()
    monkeypatch.setattr(
        cli, "GitHubClient", lambda cache=None: GitHubClient(token="t", transport=transport)
    )
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


def test_scan_json(monkeypatch):
    fake_client(monkeypatch)
    result = runner.invoke(cli.app, ["scan", "acme/widgets", "--json", "--no-cache"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["classifier"] == "patterns"
    assert sum(data["counts"].values()) == 12
    statuses = [i["status"] for i in data["issues"]]
    assert statuses == sorted(statuses, key=["free", "stale", "claimed"].index)


def test_scan_table_only_free(monkeypatch):
    fake_client(monkeypatch)
    result = runner.invoke(cli.app, ["scan", "acme/widgets", "--only", "free", "--no-cache"])
    assert result.exit_code == 0, result.output
    assert "FREE" in result.stdout and "CLAIMED" not in result.stdout


def test_bad_only(monkeypatch):
    fake_client(monkeypatch)
    result = runner.invoke(cli.app, ["scan", "acme/widgets", "--only", "maybe", "--no-cache"])
    assert result.exit_code != 0
