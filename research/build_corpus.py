"""Download a research corpus of beginner-issue threads (read-only GitHub GraphQL).

For every issue we keep all comments (author, association, time, body) plus the timeline
events we use as weak labels: assignments and PRs that link or mention the issue.

    python research/build_corpus.py            # writes data/corpus/<owner>__<repo>.jsonl
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from dibs.cache import Cache
from dibs.github import GitHubClient, GitHubError, split_repo

OUT = Path(__file__).resolve().parents[1] / "data" / "corpus"

REPOS: dict[str, list[str]] = {
    "scikit-learn/scikit-learn": ["good first issue", "Easy"],
    "sympy/sympy": ["good first issue", "Easy to Fix"],
    "matplotlib/matplotlib": ["🌱 Good first issue", "Difficulty: Easy"],
    "huggingface/transformers": ["Good First Issue", "Good First Documentation Issue"],
    "huggingface/datasets": ["good first issue"],
    "langchain-ai/langchain": ["help wanted"],
    "numpy/numpy": ["sprintable"],
    "pytorch/pytorch": ["good first issue", "newcomer", "easy"],
    "fastapi/fastapi": ["good first issue"],
    "microsoft/vscode": ["good first issue"],
    "facebook/react": ["good first issue", "good first issue (taken)"],
}

PR = "number url state createdAt mergedAt author { login } repository { nameWithOwner }"

QUERY = f"""
query($owner: String!, $name: String!, $labels: [String!], $after: String) {{
  rateLimit {{ cost remaining resetAt }}
  repository(owner: $owner, name: $name) {{
    issues(labels: $labels, states: [OPEN, CLOSED], first: 20, after: $after,
           orderBy: {{field: UPDATED_AT, direction: DESC}}) {{
      pageInfo {{ hasNextPage endCursor }}
      nodes {{
        number url title state createdAt closedAt
        author {{ login }}
        labels(first: 20) {{ nodes {{ name }} }}
        closedByPullRequestsReferences(first: 20, includeClosedPrs: true) {{ nodes {{ {PR} }} }}
        timelineItems(first: 100, itemTypes: [ASSIGNED_EVENT, UNASSIGNED_EVENT,
                                              CROSS_REFERENCED_EVENT, CONNECTED_EVENT]) {{
          nodes {{
            __typename
            ... on AssignedEvent {{ createdAt actor {{ login }}
                                   assignee {{ ... on User {{ login }} }} }}
            ... on UnassignedEvent {{ createdAt actor {{ login }}
                                     assignee {{ ... on User {{ login }} }} }}
            ... on CrossReferencedEvent {{ createdAt
                                          source {{ __typename ... on PullRequest {{ {PR} }} }} }}
            ... on ConnectedEvent {{ createdAt
                                    subject {{ __typename ... on PullRequest {{ {PR} }} }} }}
          }}
        }}
        comments(first: 100) {{
          totalCount
          nodes {{ author {{ __typename login }} authorAssociation createdAt body url }}
        }}
      }}
    }}
  }}
}}
"""


def fetch(client: GitHubClient, repo: str, labels: list[str], max_issues: int) -> list[dict]:
    owner, name = split_repo(repo)
    out: list[dict] = []
    after = None
    while len(out) < max_issues:
        for attempt in range(4):
            try:
                data = client.query(
                    QUERY, {"owner": owner, "name": name, "labels": labels, "after": after}
                )
                break
            except (GitHubError, Exception) as e:  # 502s on big pages happen
                print(f"  retry {attempt + 1}: {str(e)[:120]}", file=sys.stderr)
                time.sleep(3 * (attempt + 1))
        else:
            break
        conn = data["repository"]["issues"]
        out += conn["nodes"]
        rl = data.get("rateLimit") or {}
        print(f"  {repo}: {len(out)} issues (rate limit left {rl.get('remaining')})")
        if not conn["pageInfo"]["hasNextPage"]:
            break
        after = conn["pageInfo"]["endCursor"]
    return out[:max_issues]


def main() -> None:
    max_issues = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    OUT.mkdir(parents=True, exist_ok=True)
    client = GitHubClient(cache=Cache(ttl_seconds=7 * 24 * 3600))
    for repo, labels in REPOS.items():
        path = OUT / f"{repo.replace('/', '__')}.jsonl"
        issues = fetch(client, repo, labels, max_issues)
        with path.open("w") as f:
            for issue in issues:
                f.write(json.dumps({"repo": repo, **issue}) + "\n")
        n_comments = sum(len(i["comments"]["nodes"]) for i in issues)
        print(f"{repo}: {len(issues)} issues, {n_comments} comments -> {path.name}")


if __name__ == "__main__":
    main()
