"""GitHub GraphQL client: one query per page of issues, with everything the free-check needs."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections.abc import Callable
from datetime import datetime

import httpx

from .cache import Cache
from .models import Assignment, Comment, Issue, LinkedPR

GRAPHQL_URL = "https://api.github.com/graphql"

_PR_FIELDS = """
  number url state isDraft createdAt updatedAt
  author { login }
  repository { nameWithOwner }
"""

ISSUES_QUERY = f"""
query($owner: String!, $name: String!, $labels: [String!], $first: Int!, $after: String) {{
  rateLimit {{ cost remaining resetAt }}
  repository(owner: $owner, name: $name) {{
    issues(labels: $labels, states: OPEN, first: $first, after: $after,
           orderBy: {{field: CREATED_AT, direction: DESC}}) {{
      totalCount
      pageInfo {{ hasNextPage endCursor }}
      nodes {{
        number title url createdAt
        labels(first: 20) {{ nodes {{ name }} }}
        assignees(first: 10) {{ nodes {{ login }} }}
        closedByPullRequestsReferences(first: 10, includeClosedPrs: true) {{
          nodes {{ {_PR_FIELDS} }}
        }}
        timelineItems(last: 50, itemTypes: [CROSS_REFERENCED_EVENT, CONNECTED_EVENT,
                                            ASSIGNED_EVENT]) {{
          nodes {{
            __typename
            ... on CrossReferencedEvent {{
              createdAt
              source {{ __typename ... on PullRequest {{ {_PR_FIELDS} }} }}
            }}
            ... on ConnectedEvent {{
              createdAt
              subject {{ __typename ... on PullRequest {{ {_PR_FIELDS} }} }}
            }}
            ... on AssignedEvent {{
              createdAt
              assignee {{ __typename ... on User {{ login }} ... on Bot {{ login }} }}
            }}
          }}
        }}
        comments(last: 30) {{
          totalCount
          nodes {{ author {{ __typename login }} authorAssociation createdAt body url }}
        }}
      }}
    }}
  }}
}}
"""

LABELS_QUERY = """
query($owner: String!, $name: String!, $after: String) {
  repository(owner: $owner, name: $name) {
    labels(first: 100, after: $after) {
      pageInfo { hasNextPage endCursor }
      nodes { name }
    }
  }
}
"""

# Labels that mean "good for newcomers" across repos. Matched after normalising case,
# emoji and punctuation, so "🌱 Good first issue", "good-first-issue" and "Easy" all hit.
_BEGINNER_EXACT = {
    "easy",
    "easy to fix",
    "difficulty easy",
    "beginner",
    "beginner friendly",
    "first timers only",
    "first timer",
    "starter",
    "newcomer",
    "good for newcomers",
    "good first contribution",
}


class GitHubError(RuntimeError):
    pass


def normalise_label(name: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", name.lower()).split())


def is_beginner_label(name: str) -> bool:
    n = normalise_label(name)
    if "good first" in n and " pr" not in f" {n}" and "review" not in n:
        return True
    return n in _BEGINNER_EXACT


def resolve_token() -> str:
    for var in ("GITHUB_TOKEN", "GH_TOKEN"):
        if os.environ.get(var):
            return os.environ[var]
    if shutil.which("gh"):
        out = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    raise GitHubError("No GitHub token found. Set GITHUB_TOKEN, or log in with `gh auth login`.")


def parse_dt(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


Transport = Callable[[str, dict], dict]


class GitHubClient:
    """Thin GraphQL wrapper. `transport` can be swapped out in tests to avoid the network."""

    def __init__(
        self,
        token: str | None = None,
        cache: Cache | None = None,
        transport: Transport | None = None,
    ) -> None:
        self.cache = cache
        self._transport = transport
        self._token = token
        self._http: httpx.Client | None = None
        self.last_rate_limit: dict | None = None

    def _post(self, query: str, variables: dict) -> dict:
        if self._transport is not None:
            return self._transport(query, variables)
        if self._http is None:
            token = self._token or resolve_token()
            self._http = httpx.Client(
                headers={"Authorization": f"bearer {token}", "User-Agent": "dibs-cli"},
                timeout=60,
            )
        resp = self._http.post(GRAPHQL_URL, json={"query": query, "variables": variables})
        if resp.status_code != 200:
            raise GitHubError(f"GitHub API returned {resp.status_code}: {resp.text[:300]}")
        return resp.json()

    def query(self, query: str, variables: dict) -> dict:
        key = Cache.make_key(query, variables)
        if self.cache is not None:
            hit = self.cache.get(key)
            if hit is not None:
                return hit  # type: ignore[return-value]
        payload = self._post(query, variables)
        if payload.get("errors"):
            msgs = "; ".join(e.get("message", "?") for e in payload["errors"])
            raise GitHubError(msgs)
        data = payload["data"]
        if data.get("repository") is None:
            raise GitHubError(
                f"Repository {variables.get('owner')}/{variables.get('name')} not found"
            )
        if data.get("rateLimit"):
            self.last_rate_limit = data["rateLimit"]
        if self.cache is not None:
            self.cache.set(key, data)
        return data

    def beginner_labels(self, repo: str) -> list[str]:
        owner, name = split_repo(repo)
        found: list[str] = []
        after = None
        for _ in range(5):  # at most 500 labels
            data = self.query(LABELS_QUERY, {"owner": owner, "name": name, "after": after})
            labels = data["repository"]["labels"]
            found += [n["name"] for n in labels["nodes"] if is_beginner_label(n["name"])]
            if not labels["pageInfo"]["hasNextPage"]:
                break
            after = labels["pageInfo"]["endCursor"]
        return found

    def fetch_issues(self, repo: str, labels: list[str], limit: int = 50) -> list[Issue]:
        owner, name = split_repo(repo)
        issues: list[Issue] = []
        after = None
        while len(issues) < limit:
            page_size = min(25, limit - len(issues))
            data = self.query(
                ISSUES_QUERY,
                {
                    "owner": owner,
                    "name": name,
                    "labels": labels or None,
                    "first": page_size,
                    "after": after,
                },
            )
            conn = data["repository"]["issues"]
            issues += [parse_issue(repo, node) for node in conn["nodes"]]
            if not conn["pageInfo"]["hasNextPage"]:
                break
            after = conn["pageInfo"]["endCursor"]
        return issues[:limit]


def split_repo(repo: str) -> tuple[str, str]:
    repo = repo.strip().removeprefix("https://github.com/").strip("/")
    parts = repo.split("/")
    if len(parts) != 2 or not all(parts):
        raise GitHubError(f"Expected owner/repo, got {repo!r}")
    return parts[0], parts[1]


def _login(actor: dict | None) -> str:
    return (actor or {}).get("login") or "ghost"


def _is_bot(actor: dict) -> bool:
    login = _login(actor).lower()
    return (
        actor.get("__typename") == "Bot"
        or login.endswith(("[bot]", "-bot"))
        or "migrator" in login  # e.g. sympy-issue-migrator (imported Google Code threads)
    )


def _parse_pr(node: dict) -> LinkedPR:
    return LinkedPR(
        number=node["number"],
        url=node["url"],
        state=node["state"],
        author=_login(node.get("author")),
        repo=node["repository"]["nameWithOwner"],
        created_at=parse_dt(node["createdAt"]),
        updated_at=parse_dt(node.get("updatedAt") or node["createdAt"]),
        is_draft=bool(node.get("isDraft")),
    )


def parse_issue(repo: str, node: dict) -> Issue:
    """Turn one GraphQL issue node into an Issue, merging every source of linked PRs."""
    prs: dict[str, LinkedPR] = {}
    assigned_at: dict[str, datetime] = {}

    for pr in node.get("closedByPullRequestsReferences", {}).get("nodes", []):
        p = _parse_pr(pr)
        prs[p.url] = p
    for item in node.get("timelineItems", {}).get("nodes", []):
        kind = item.get("__typename")
        if kind == "CrossReferencedEvent":
            src = item.get("source") or {}
            if src.get("__typename") == "PullRequest":
                p = _parse_pr(src)
                prs.setdefault(p.url, p)
        elif kind == "ConnectedEvent":
            subj = item.get("subject") or {}
            if subj.get("__typename") == "PullRequest":
                p = _parse_pr(subj)
                prs.setdefault(p.url, p)
        elif kind == "AssignedEvent":
            login = _login(item.get("assignee"))
            # keep the most recent assignment per user
            assigned_at[login] = parse_dt(item["createdAt"])

    assignments = [
        Assignment(login=a["login"], assigned_at=assigned_at.get(a["login"]))
        for a in node.get("assignees", {}).get("nodes", [])
    ]
    comments = []
    for c in node.get("comments", {}).get("nodes", []):
        author = c.get("author") or {}
        comments.append(
            Comment(
                author=_login(author),
                created_at=parse_dt(c["createdAt"]),
                body=c.get("body") or "",
                is_bot=_is_bot(author),
                url=c.get("url", ""),
                author_association=c.get("authorAssociation") or "",
            )
        )
    return Issue(
        repo=repo,
        number=node["number"],
        title=node["title"],
        url=node["url"],
        created_at=parse_dt(node["createdAt"]),
        labels=[n["name"] for n in node.get("labels", {}).get("nodes", [])],
        assignments=assignments,
        linked_prs=sorted(prs.values(), key=lambda p: p.created_at),
        comments=comments,
        total_comments=node.get("comments", {}).get("totalCount", len(comments)),
    )
