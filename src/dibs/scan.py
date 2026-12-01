"""Glue: fetch issues for a repo and attach a verdict to each one."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .classify import ClaimClassifier
from .github import GitHubClient
from .models import ScanResult, Status
from .verdict import ASSIGN_STALE_AFTER_DAYS, PR_STALE_AFTER_DAYS, STALE_AFTER_DAYS, decide

_ORDER = {Status.FREE: 0, Status.STALE: 1, Status.CLAIMED: 2}


@dataclass
class ScanReport:
    repo: str
    labels: list[str]
    classifier: str
    results: list[ScanResult] = field(default_factory=list)

    def counts(self) -> dict[str, int]:
        out = {s.value: 0 for s in Status}
        for r in self.results:
            out[r.verdict.status.value] += 1
        return out

    def to_dict(self) -> dict:
        return {
            "repo": self.repo,
            "labels": self.labels,
            "classifier": self.classifier,
            "counts": self.counts(),
            "issues": [r.to_dict() for r in self.results],
        }


def scan_repo(
    client: GitHubClient,
    repo: str,
    classifier: ClaimClassifier,
    labels: list[str] | None = None,
    limit: int = 50,
    now: datetime | None = None,
    stale_after_days: int = STALE_AFTER_DAYS,
    pr_stale_after_days: int = PR_STALE_AFTER_DAYS,
    assign_stale_after_days: int = ASSIGN_STALE_AFTER_DAYS,
) -> ScanReport:
    if not labels:
        labels = client.beginner_labels(repo)
        if not labels:
            return ScanReport(repo, [], classifier.name)
    issues = client.fetch_issues(repo, labels, limit=limit)
    results = [
        ScanResult(
            i,
            decide(
                i,
                classifier,
                now=now,
                stale_after_days=stale_after_days,
                pr_stale_after_days=pr_stale_after_days,
                assign_stale_after_days=assign_stale_after_days,
            ),
        )
        for i in issues
    ]
    results.sort(key=lambda r: (_ORDER[r.verdict.status], -r.issue.number))
    return ScanReport(repo, labels, classifier.name, results)
