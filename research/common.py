"""Shared helpers for the research scripts."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from dibs.models import Comment

ROOT = Path(__file__).resolve().parents[1]
COMMENTS = ROOT / "data" / "comments.jsonl"
LABELED = ROOT / "data" / "eval" / "test_labeled.jsonl"


def dt(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def load(path: Path = COMMENTS) -> list[dict]:
    return [json.loads(line) for line in path.open()]


def to_comment(r: dict) -> Comment:
    return Comment(
        author=r["author"],
        created_at=dt(r["created_at"]),
        body=r["body"],
        is_bot=r.get("bot", False),
        url=r.get("url") or "",
        author_association=r.get("assoc") or "",
    )


def weak_positives(rows: list[dict], window_days: float = 60) -> list[dict]:
    """First comment per (issue, person) by a non-maintainer, non-issue-author who opened a PR
    linked to the issue within `window_days` of that comment and had no PR on it before."""
    seen: set[tuple] = set()
    out = []
    for r in rows:
        if r["bot"]:
            continue
        key = (r["repo"], r["issue"], r["author"])
        if key in seen:
            continue
        seen.add(key)
        if (
            not r["maintainer"]
            and r["author"] != r["issue_author"]
            and r["pr_after_days"] is not None
            and 0 <= r["pr_after_days"] <= window_days
            and not r["had_pr_before"]
        ):
            out.append(r)
    return out
