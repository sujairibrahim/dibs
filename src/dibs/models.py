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
    RELEASE = "release"  # "I'm no longer working on this", "feel free to take it over"
    GRANT = "grant"  # a maintainer gives the issue to someone: "@x it's all yours"
    QUESTION = "question"  # "is this still open?" with no stated intent
    NONE = "none"


MAINTAINER_ASSOCIATIONS = frozenset({"OWNER", "MEMBER", "COLLABORATOR"})


@dataclass(frozen=True)
class Signal:
    """What one comment says about who is working on the issue."""

    intent: CommentIntent
    strength: str = ""  # "strong" | "weak" for claims, "" otherwise
    category: str = ""  # which pattern family fired, e.g. "command", "ask", "progress"
    target: str | None = None  # for grants/releases aimed at someone else: their login
    evidence: str = ""  # the matched text, for explanations and debugging

    @classmethod
    def none(cls) -> Signal:
        return cls(CommentIntent.NONE)


@dataclass(frozen=True)
class Comment:
    author: str
    created_at: datetime
    body: str
    is_bot: bool = False
    url: str = ""
    author_association: str = ""  # OWNER | MEMBER | COLLABORATOR | CONTRIBUTOR | NONE | ...

    @property
    def is_maintainer(self) -> bool:
        return self.author_association in MAINTAINER_ASSOCIATIONS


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
