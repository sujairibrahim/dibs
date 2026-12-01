"""`dibs scan owner/repo` — the command-line front end."""

from __future__ import annotations

import json
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from . import __version__
from .cache import Cache
from .classify import get_classifier
from .github import GitHubClient, GitHubError
from .models import Status
from .scan import ScanReport, scan_repo
from .verdict import ASSIGN_STALE_AFTER_DAYS, PR_STALE_AFTER_DAYS, STALE_AFTER_DAYS

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Find good first issues that nobody has called dibs on yet.",
)
console = Console()
err = Console(stderr=True)

_STYLE = {Status.FREE: "bold green", Status.STALE: "yellow", Status.CLAIMED: "red"}


def _version(value: bool) -> None:
    if value:
        console.print(f"dibs {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool, typer.Option("--version", callback=_version, is_eager=True, help="Show version.")
    ] = False,
) -> None:
    pass


def render(report: ScanReport, only: str | None, show_notes: bool) -> None:
    if not report.results:
        console.print(
            f"No open issues in {report.repo} with labels: {', '.join(report.labels)}. "
            "Nothing to call dibs on."
        )
        return
    table = Table(
        title=f"{report.repo}  ·  labels: {', '.join(report.labels)}",
        caption=f"classifier: {report.classifier}",
        show_lines=False,
        expand=False,
    )
    table.add_column("#", justify="right", style="cyan", no_wrap=True)
    table.add_column("Status", no_wrap=True)
    table.add_column("Title", max_width=50)
    table.add_column("Why", max_width=60)
    for r in report.results:
        if only and r.verdict.status.value != only:
            continue
        why = r.verdict.reason
        if show_notes and r.verdict.notes:
            why += "\n[dim]" + "; ".join(r.verdict.notes) + "[/dim]"
        table.add_row(
            f"[link={r.issue.url}]{r.issue.number}[/link]",
            f"[{_STYLE[r.verdict.status]}]{r.verdict.status.value.upper()}[/]",
            r.issue.title,
            why,
        )
    console.print(table)
    c = report.counts()
    console.print(
        f"[bold green]{c['free']} free[/]  ·  [yellow]{c['stale']} stale[/]  ·  "
        f"[red]{c['claimed']} claimed[/]  (of {len(report.results)} open labelled issues)"
    )


@app.command()
def scan(
    repo: Annotated[str, typer.Argument(help="GitHub repo as owner/name.")],
    label: Annotated[
        list[str] | None,
        typer.Option(
            "--label",
            "-l",
            help="Issue label to search (repeatable, OR-ed). Default: auto-detect labels like "
            "'good first issue', 'Easy', 'beginner'.",
        ),
    ] = None,
    limit: Annotated[int, typer.Option("--limit", "-n", min=1, help="Max issues.")] = 50,
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON instead of a table.")] = False,
    only: Annotated[
        str | None,
        typer.Option(help="Only show one status: free, stale or claimed."),
    ] = None,
    classifier: Annotated[
        str, typer.Option(help="auto (LLM if an API key is set), patterns, or llm.")
    ] = "auto",
    stale_days: Annotated[
        int, typer.Option(help="Claim comments older than this (no PR) are 'stale'.")
    ] = STALE_AFTER_DAYS,
    pr_stale_days: Annotated[
        int, typer.Option(help="Open PRs with no activity for this long count as abandoned.")
    ] = PR_STALE_AFTER_DAYS,
    assign_stale_days: Annotated[
        int, typer.Option(help="Assignments older than this (no PR) are 'stale'.")
    ] = ASSIGN_STALE_AFTER_DAYS,
    ttl: Annotated[int, typer.Option(help="Cache lifetime in seconds.")] = 3600,
    no_cache: Annotated[bool, typer.Option("--no-cache", help="Skip the SQLite cache.")] = False,
    notes: Annotated[bool, typer.Option("--notes/--no-notes", help="Show extra notes.")] = True,
) -> None:
    """Scan a repo's beginner issues and say which are really free."""
    if only and only not in {s.value for s in Status}:
        raise typer.BadParameter("--only must be free, stale or claimed")
    cache = None if no_cache else Cache(ttl_seconds=ttl)
    client = GitHubClient(cache=cache)
    try:
        clf = get_classifier(classifier)
        with err.status(f"Scanning {repo}…"):
            report = scan_repo(
                client,
                repo,
                clf,
                labels=label,
                limit=limit,
                stale_after_days=stale_days,
                pr_stale_after_days=pr_stale_days,
                assign_stale_after_days=assign_stale_days,
            )
    except (GitHubError, RuntimeError) as e:
        err.print(f"[red]error:[/] {e}")
        raise typer.Exit(1) from e
    finally:
        if cache is not None:
            cache.close()

    if not report.labels:
        err.print(f"[yellow]No beginner-style labels found in {repo}. Try --label.[/]")
        raise typer.Exit(1)
    if as_json:
        data = report.to_dict()
        if only:
            data["issues"] = [i for i in data["issues"] if i["status"] == only]
        print(json.dumps(data, indent=2))
    else:
        render(report, only, notes)


@app.command("clear-cache")
def clear_cache() -> None:
    """Delete everything in the local cache."""
    cache = Cache()
    n = cache.clear()
    cache.close()
    console.print(f"Removed {n} cached responses.")


if __name__ == "__main__":
    app()
