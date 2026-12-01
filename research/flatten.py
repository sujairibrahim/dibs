"""Flatten the raw corpus into one row per comment with weak-label signals.

Weak signals for "this commenter really did take the issue":
  * pr_after_days:   days from the comment to the first PR (same repo) by the same person that
                     links or mentions the issue (None if they never opened one)
  * assigned_after_days: days from the comment to that person being assigned (None if never)
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "data" / "corpus"
OUT = ROOT / "data" / "comments.jsonl"

# Held-out repos: never looked at while writing patterns; the eval runs on these.
TEST_REPOS = {
    "scikit-learn/scikit-learn",
    "numpy/numpy",
    "fastapi/fastapi",
    "microsoft/vscode",
    "facebook/react",
}
MAINTAINER = {"MEMBER", "OWNER", "COLLABORATOR"}


def dt(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def is_bot(author: dict | None) -> bool:
    a = author or {}
    login = (a.get("login") or "").lower()
    return a.get("__typename") == "Bot" or login.endswith(("[bot]", "-bot")) or "migrator" in login


def main() -> None:
    rows = 0
    with OUT.open("w") as out:
        for path in sorted(CORPUS.glob("*.jsonl")):
            for line in path.open():
                issue = json.loads(line)
                repo = issue["repo"]
                prs: dict[str, dict] = {}
                for p in issue["closedByPullRequestsReferences"]["nodes"]:
                    prs[p["url"]] = p
                assigned: dict[str, list[datetime]] = {}
                for ev in issue["timelineItems"]["nodes"]:
                    t = ev["__typename"]
                    if t in ("CrossReferencedEvent", "ConnectedEvent"):
                        p = ev.get("source") or ev.get("subject") or {}
                        if p.get("url"):
                            prs.setdefault(p["url"], p)
                    elif t == "AssignedEvent" and ev.get("assignee"):
                        assigned.setdefault(ev["assignee"]["login"], []).append(dt(ev["createdAt"]))
                pr_by_author: dict[str, list[dict]] = {}
                for p in prs.values():
                    if p["repository"]["nameWithOwner"].lower() != repo.lower():
                        continue
                    login = (p.get("author") or {}).get("login")
                    if login:
                        pr_by_author.setdefault(login, []).append(p)
                comments = issue["comments"]["nodes"]
                for idx, c in enumerate(comments):
                    author = (c.get("author") or {}).get("login") or "ghost"
                    when = dt(c["createdAt"])
                    later_prs = sorted(
                        (p for p in pr_by_author.get(author, []) if dt(p["createdAt"]) >= when),
                        key=lambda p: p["createdAt"],
                    )
                    later_assign = sorted(a for a in assigned.get(author, []) if a >= when)
                    first_pr = later_prs[0] if later_prs else None
                    row = {
                        "repo": repo,
                        "split": "test" if repo in TEST_REPOS else "train",
                        "issue": issue["number"],
                        "issue_url": issue["url"],
                        "issue_state": issue["state"],
                        "issue_author": (issue.get("author") or {}).get("login"),
                        "idx": idx,
                        "url": c.get("url"),
                        "author": author,
                        "assoc": c.get("authorAssociation"),
                        "maintainer": c.get("authorAssociation") in MAINTAINER,
                        "bot": is_bot(c.get("author")),
                        "created_at": c["createdAt"],
                        "body": c.get("body") or "",
                        "pr_after_days": (dt(first_pr["createdAt"]) - when).total_seconds() / 86400
                        if first_pr
                        else None,
                        "pr_merged": bool(first_pr and first_pr.get("mergedAt")),
                        "assigned_after_days": (later_assign[0] - when).total_seconds() / 86400
                        if later_assign
                        else None,
                        "had_pr_before": any(
                            dt(p["createdAt"]) < when for p in pr_by_author.get(author, [])
                        ),
                    }
                    out.write(json.dumps(row) + "\n")
                    rows += 1
    print(f"{rows} comments -> {OUT}")


if __name__ == "__main__":
    main()
