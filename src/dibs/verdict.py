"""Turn an Issue's signals into Free / Claimed / Stale with a human-readable reason."""

from __future__ import annotations

from datetime import datetime, timezone

from .classify import ClaimClassifier
from .models import CommentIntent, Issue, LinkedPR, Status, Verdict

STALE_AFTER_DAYS = 30
PR_STALE_AFTER_DAYS = 90


def ago(then: datetime, now: datetime) -> str:
    days = (now - then).days
    if days <= 0:
        hours = int((now - then).total_seconds() // 3600)
        return "just now" if hours <= 0 else f"{hours}h ago"
    if days < 60:
        return f"{days} day{'s' if days != 1 else ''} ago"
    return f"{days // 30} months ago"


def _pr_active(pr: LinkedPR, now: datetime, max_idle_days: int) -> bool:
    last = pr.updated_at or pr.created_at
    return (now - last).days <= max_idle_days


def _snippet(text: str, n: int = 60) -> str:
    one_line = " ".join(text.split())
    return one_line if len(one_line) <= n else one_line[: n - 1] + "…"


def decide(
    issue: Issue,
    classifier: ClaimClassifier,
    now: datetime | None = None,
    stale_after_days: int = STALE_AFTER_DAYS,
    pr_stale_after_days: int = PR_STALE_AFTER_DAYS,
) -> Verdict:
    """Signals are checked strongest first: active open PR > fresh assignee > fresh claim comment.

    Anything older than `stale_after_days` without an open PR is "stale": somebody said dibs but
    went quiet, so it's probably free again (ask politely first). An open PR with no activity for
    `pr_stale_after_days` is also stale: an abandoned attempt someone could revive.
    """
    now = now or datetime.now(timezone.utc)
    notes: list[str] = []

    same_repo = [p for p in issue.linked_prs if p.repo.lower() == issue.repo.lower()]
    other_repo = [p for p in issue.linked_prs if p.repo.lower() != issue.repo.lower()]
    for p in other_repo:
        if p.state == "OPEN":
            notes.append(f"mentioned in open PR {p.repo}#{p.number} (other repo)")
    closed = [f"#{p.number}" for p in same_repo if p.state == "CLOSED"]
    merged = [f"#{p.number}" for p in same_repo if p.state == "MERGED"]
    if merged:
        notes.append(f"merged PR(s) {', '.join(merged)} reference this (may be partly fixed)")
    if closed:
        notes.append(f"{len(closed)} earlier attempt(s) closed: {', '.join(closed)}")

    # 1. an open pull request in the same repo that is still moving
    open_prs = [p for p in same_repo if p.state == "OPEN"]
    active_prs = [p for p in open_prs if _pr_active(p, now, pr_stale_after_days)]
    abandoned_prs = [p for p in open_prs if p not in active_prs]
    if active_prs:
        p = active_prs[-1]
        draft = "draft " if p.is_draft else ""
        extra = f" (+{len(open_prs) - 1} more)" if len(open_prs) > 1 else ""
        return Verdict(
            Status.CLAIMED,
            f"open {draft}PR #{p.number} by @{p.author}, {ago(p.created_at, now)}{extra}",
            notes,
        )

    # 2. claim comments (with releases cancelling that person's earlier claim)
    intents = classifier.classify(issue.comments)
    active_claims: dict[str, tuple[datetime, str]] = {}
    for comment, intent in zip(issue.comments, intents, strict=True):
        if intent is CommentIntent.CLAIM:
            active_claims[comment.author] = (comment.created_at, comment.body)
        elif intent is CommentIntent.RELEASE:
            active_claims.pop(comment.author, None)
            notes.append(f"@{comment.author} released it {ago(comment.created_at, now)}")
    if len(active_claims) > 1:
        notes.append(f"{len(active_claims)} people asked to work on it")

    # 3. assignees
    fresh_assignee = None
    stale_assignee = None
    for a in issue.assignments:
        when = a.assigned_at
        if when is None or (now - when).days <= stale_after_days:
            fresh_assignee = a
        else:
            stale_assignee = a
    if fresh_assignee:
        when = f", {ago(fresh_assignee.assigned_at, now)}" if fresh_assignee.assigned_at else ""
        return Verdict(Status.CLAIMED, f"assigned to @{fresh_assignee.login}{when}", notes)

    # most recent claim comment
    latest = max(active_claims.items(), key=lambda kv: kv[1][0], default=None)
    if latest and (now - latest[1][0]).days <= stale_after_days:
        who, (when, body) = latest
        return Verdict(
            Status.CLAIMED,
            f'claimed by @{who} {ago(when, now)}: "{_snippet(body)}"',
            notes,
        )

    if abandoned_prs:
        p = max(abandoned_prs, key=lambda x: x.updated_at or x.created_at)
        last = p.updated_at or p.created_at
        return Verdict(
            Status.STALE,
            f"open PR #{p.number} by @{p.author} looks abandoned (last activity {ago(last, now)})",
            notes,
        )
    if stale_assignee:
        return Verdict(
            Status.STALE,
            f"assigned to @{stale_assignee.login} {ago(stale_assignee.assigned_at, now)}, "
            "no open PR",
            notes,
        )
    if latest:
        who, (when, _) = latest
        return Verdict(Status.STALE, f"claimed by @{who} {ago(when, now)}, no open PR", notes)

    if any(p.state == "MERGED" for p in same_repo):
        return Verdict(Status.FREE, "no claim, but check the merged PR first", notes)
    return Verdict(Status.FREE, "no assignee, open PR or claim comment", notes)
