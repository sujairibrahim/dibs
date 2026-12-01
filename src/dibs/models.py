"""Plain data types shared by the fetcher, the classifiers and the verdict logic."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import Enum


class Status(str, Enum):
    FREE = "free"
    CLAIMED = "claimed"
    STALE = "stale"


class CommentIntent(str, Enum):
    CLAIM = "claim"  # "can I work on this?", "/assign", "I'm on it"
    RELEASE = "release"  # "I'm no longer working on this", "feel free to take it"
    NONE = "none"


@dataclass(frozen=True)
class Comment:
    author: str
    created_at: datetime
    body: str
    is_bot: bool = False
    url: str = ""


@dataclass(frozen=True)
class LinkedPR:
    number: int
    url: str
    state: str  # OPEN | CLOSED | MERGED
    author: str
    repo: str  # owner/name of the PR's repository
    created_at: datetime
    updated_at: datetime | None = None  # last activity on the PR
    is_draft: bool = False


@dataclass(frozen=True)
class Assignment:
    login: str
    assigned_at: datetime | None  # None when the timeline doesn't show when


@dataclass
class Issue:
    repo: str
    number: int
    title: str
    url: str
    created_at: datetime
    labels: list[str] = field(default_factory=list)
    assignments: list[Assignment] = field(default_factory=list)
    linked_prs: list[LinkedPR] = field(default_factory=list)
    comments: list[Comment] = field(default_factory=list)
    total_comments: int = 0


@dataclass
class Verdict:
    status: Status
    reason: str
    notes: list[str] = field(default_factory=list)


@dataclass
class ScanResult:
    issue: Issue
    verdict: Verdict

    def to_dict(self) -> dict:
        return {
            "repo": self.issue.repo,
            "number": self.issue.number,
            "title": self.issue.title,
            "url": self.issue.url,
            "created_at": self.issue.created_at.isoformat(),
            "labels": self.issue.labels,
            "assignees": [a.login for a in self.issue.assignments],
            "linked_prs": [
                {
                    **asdict(p),
                    "created_at": p.created_at.isoformat(),
                    "updated_at": p.updated_at.isoformat() if p.updated_at else None,
                }
                for p in self.issue.linked_prs
            ],
            "comments": self.issue.total_comments,
            "status": self.verdict.status.value,
            "reason": self.verdict.reason,
            "notes": self.verdict.notes,
        }
