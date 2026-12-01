"""Turn an Issue's signals into Free / Claimed / Stale with a human-readable reason."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone

from .classify import ClaimClassifier
from .models import Comment, CommentIntent, Issue, LinkedPR, Signal, Status, Verdict

# Thresholds come from research/analyze.py (1,562 beginner issues, 11 repos):
# - claim comments: 95% of claimants who ever open a PR do so within 14 days; after 14 quiet
#   days only 3% still do.
# - assignments: slower tail (p90 = 19 days), so they get 30.
# - open PRs: no activity for 90 days = abandoned attempt.
STALE_AFTER_DAYS = 14
ASSIGN_STALE_AFTER_DAYS = 30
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


@dataclass
class Claim:
    who: str
    when: datetime
    body: str
    strength: str = "strong"
    granted_by: str | None = None

    def describe(self, now: datetime, short: bool = False) -> str:
        if self.granted_by:
            return f"given to @{self.who} by @{self.granted_by} {ago(self.when, now)}"
        text = f"claimed by @{self.who} {ago(self.when, now)}"
        return text if short else f'{text}: "{_snippet(self.body)}"'


def track_claims(
    comments: Sequence[Comment], signals: Sequence[Signal], now: datetime
) -> tuple[dict[str, Claim], list[str]]:
    """Replay the thread in order and return who still holds a claim, plus notes.

    * a claim by X (strong or weak) makes X a claimant
    * a grant ("@X it's yours", "go ahead") makes X a claimant; with no @mention it goes to the
      latest non-maintainer who asked
    * a release by X (or "/unassign @X") drops X's claim
    * availability questions ("is this still open?") are only counted, never a claim
    """
    claims: dict[str, Claim] = {}
    notes: list[str] = []
    questions = 0
    last_asker: str | None = None
    for c, sig in zip(comments, signals, strict=True):
        if sig.intent is CommentIntent.CLAIM:
            claims[c.author] = Claim(c.author, c.created_at, c.body, sig.strength or "strong")
            if not c.is_maintainer:
                last_asker = c.author
        elif sig.intent is CommentIntent.GRANT:
            who = sig.target or last_asker
            if who and who.lower() != c.author.lower():
                claims[who] = Claim(who, c.created_at, c.body, "strong", granted_by=c.author)
        elif sig.intent is CommentIntent.RELEASE:
            who = sig.target or c.author
            if claims.pop(who, None) is not None:
                notes.append(f"@{who} released it {ago(c.created_at, now)}")
        elif sig.intent is CommentIntent.QUESTION:
            questions += 1
            if not c.is_maintainer:
                last_asker = c.author
    if len(claims) > 1:
        notes.append(f"{len(claims)} people asked to work on it")
    if questions:
        notes.append(f"{questions} 'is this still open?' question(s)")
    return claims, notes


def decide(
    issue: Issue,
    classifier: ClaimClassifier,
    now: datetime | None = None,
    stale_after_days: int = STALE_AFTER_DAYS,
    pr_stale_after_days: int = PR_STALE_AFTER_DAYS,
    assign_stale_after_days: int = ASSIGN_STALE_AFTER_DAYS,
) -> Verdict:
    """Signals are checked strongest first: active open PR > fresh assignee > fresh claim comment.

    A claim comment older than `stale_after_days` (or an assignment older than
    `assign_stale_after_days`) without an open PR is "stale": somebody said dibs but went
    quiet, so it's probably free again (ask politely first). An open PR with no activity for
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

    # 2. claim comments, grants and releases
    claims, claim_notes = track_claims(issue.comments, classifier.classify(issue.comments), now)
    notes += claim_notes

    # 3. assignees
    fresh_assignee = None
    stale_assignee = None
    for a in issue.assignments:
        when = a.assigned_at
        if when is None or (now - when).days <= assign_stale_after_days:
            fresh_assignee = a
        else:
            stale_assignee = a
    if fresh_assignee:
        since = f", {ago(fresh_assignee.assigned_at, now)}" if fresh_assignee.assigned_at else ""
        return Verdict(Status.CLAIMED, f"assigned to @{fresh_assignee.login}{since}", notes)

    # most recent claim comment (or a maintainer's grant)
    latest = max(claims.values(), key=lambda c: c.when, default=None)
    if latest and (now - latest.when).days <= stale_after_days:
        return Verdict(Status.CLAIMED, latest.describe(now), notes)

    if abandoned_prs:
        p = max(abandoned_prs, key=lambda x: x.updated_at or x.created_at)
        last = p.updated_at or p.created_at
        return Verdict(
            Status.STALE,
            f"open PR #{p.number} by @{p.author} looks abandoned (last activity {ago(last, now)})",
            notes,
        )
    if stale_assignee and stale_assignee.assigned_at:
        return Verdict(
            Status.STALE,
            f"assigned to @{stale_assignee.login} {ago(stale_assignee.assigned_at, now)}, "
            "no open PR",
            notes,
        )
    if latest:
        return Verdict(Status.STALE, f"{latest.describe(now, short=True)}, no open PR", notes)

    if any(p.state == "MERGED" for p in same_repo):
        return Verdict(Status.FREE, "no claim, but check the merged PR first", notes)
    return Verdict(Status.FREE, "no assignee, open PR or claim comment", notes)
