"""Behavioural statistics on the corpus: do claims turn into PRs, and when do they go stale?

    python research/analyze.py      # prints a report, writes research/stats.json

Unit of analysis: the first claim (or availability question) each non-maintainer posts on an
issue. "Converted" = that person later opened a PR in the same repo that links or mentions the
issue. Claims made in the last 120 days before the corpus snapshot are excluded from conversion
rates, so recent claims don't look like failures just because they haven't had time yet.
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from common import ROOT, dt, load, to_comment  # noqa: E402

from dibs.classify import PatternClassifier  # noqa: E402
from dibs.models import CommentIntent  # noqa: E402

SNAPSHOT = datetime(2026, 12, 1, tzinfo=timezone.utc)
MIN_AGE_DAYS = 120


def pct(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(q * len(xs)))], 1)


def main() -> None:
    rows = load()
    clf = PatternClassifier()
    by_issue: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        by_issue[(r["repo"], r["issue"])].append(r)

    firsts: list[dict] = []  # one per (issue, person): first claim or question
    claimants_per_issue: dict[tuple, list[tuple]] = defaultdict(list)
    grants: list[dict] = []
    releases = 0
    for key, thread in by_issue.items():
        thread.sort(key=lambda r: r["idx"])
        seen: set[str] = set()
        last_asker = None
        for r in thread:
            if r["bot"]:
                continue
            s = clf.classify_one(to_comment(r))
            if s.intent is CommentIntent.RELEASE:
                releases += 1
            if s.intent is CommentIntent.GRANT:
                grants.append(
                    {
                        "repo": r["repo"],
                        "issue": r["issue"],
                        "target": s.target or last_asker,
                        "at": r["created_at"],
                    }
                )
            if r["maintainer"] or s.intent not in (CommentIntent.CLAIM, CommentIntent.QUESTION):
                continue
            last_asker = r["author"]
            if r["author"] in seen:
                continue
            seen.add(r["author"])
            kind = s.category if s.intent is CommentIntent.CLAIM else "question_only"
            item = {**r, "kind": kind, "strength": s.strength, "evidence": s.evidence}
            firsts.append(item)
            if s.intent is CommentIntent.CLAIM:
                claimants_per_issue[key].append((dt(r["created_at"]), r["author"], r))

    # People who asked "is this open?" and later claimed are counted under their question;
    # move them to "question_then_claim" so "question_only" really means only a question.
    claimed_people = {
        (f["repo"], f["issue"], f["author"]) for f in firsts if f["kind"] != "question_only"
    }
    for f in firsts:
        if f["kind"] == "question_only":
            later = [
                r
                for r in by_issue[(f["repo"], f["issue"])]
                if r["author"] == f["author"]
                and r["idx"] > f["idx"]
                and clf.classify_one(to_comment(r)).intent is CommentIntent.CLAIM
            ]
            if later:
                f["kind"] = "question_then_claim"
    del claimed_people

    mature = [f for f in firsts if (SNAPSHOT - dt(f["created_at"])).days >= MIN_AGE_DAYS]
    out: dict = {
        "n_comments": len(rows),
        "n_issues": len(by_issue),
        "n_first_signals": len(firsts),
        "n_mature": len(mature),
        "releases": releases,
    }

    print(f"corpus: {len(rows)} comments, {len(by_issue)} issues")
    print(
        f"first claim/question per person: {len(firsts)} ({len(mature)} older than "
        f"{MIN_AGE_DAYS} days)\n"
    )
    print("| Category | n | has a linked PR by them | ...within 30 days | median days to PR |")
    print("|---|---:|---:|---:|---:|")
    cats = Counter(f["kind"] for f in mature)
    out["by_category"] = {}
    for cat, n in cats.most_common():
        group = [f for f in mature if f["kind"] == cat]
        conv = [f for f in group if f["pr_after_days"] is not None or f["had_pr_before"]]
        after = [f for f in group if f["pr_after_days"] is not None]
        conv30 = [f for f in conv if f["had_pr_before"] or f["pr_after_days"] <= 30]
        med = statistics.median(f["pr_after_days"] for f in after) if after else None
        out["by_category"][cat] = {
            "n": n,
            "pr_rate": round(len(conv) / n, 3),
            "pr_rate_30d": round(len(conv30) / n, 3),
            "median_days_to_pr": round(med, 1) if med else None,
        }
        print(
            f"| {cat} | {n} | {len(conv) / n:.0%} | {len(conv30) / n:.0%} | {med:.1f} |"
            if med is not None
            else f"| {cat} | {n} | 0% | 0% | - |"
        )

    claims = [f for f in mature if f["kind"] not in ("question_only",)]
    claims = [f for f in claims if not f["had_pr_before"]]  # claims made before any PR
    conv = [f for f in claims if f["pr_after_days"] is not None]
    lat = [f["pr_after_days"] for f in conv]
    out["all_claims"] = {
        "n": len(claims),
        "pr_rate": round(len(conv) / len(claims), 3),
        "latency_days": {
            "p50": pct(lat, 0.5),
            "p75": pct(lat, 0.75),
            "p90": pct(lat, 0.9),
            "p95": pct(lat, 0.95),
        },
    }
    print(
        f"\nClaims made before any PR of theirs: {len(conv)}/{len(claims)} = "
        f"{len(conv) / len(claims):.0%} went on to open a linked PR"
    )
    print(
        f"Days from claim to PR (converted only): p50={pct(lat, 0.5)} p75={pct(lat, 0.75)} "
        f"p90={pct(lat, 0.9)} p95={pct(lat, 0.95)}"
    )

    # Hazard view: if there's no PR after d days, how likely is one later?
    print("\nIf no PR after d days, chance the claimant still opens one:")
    out["still_converts_after"] = {}
    for d in (3, 7, 14, 21, 30, 45, 60, 90):
        alive = [f for f in claims if f["pr_after_days"] is None or f["pr_after_days"] > d]
        later = [f for f in alive if f["pr_after_days"] is not None]
        share_done = sum(1 for x in lat if x <= d) / len(lat)
        out["still_converts_after"][d] = {
            "p_later_pr": round(len(later) / len(alive), 3),
            "share_of_prs_already_opened": round(share_done, 3),
        }
        print(
            f"  d={d:>3}: {len(later) / len(alive):5.1%} still convert  "
            f"({share_done:.0%} of all eventual PRs already opened by then)"
        )

    # Collisions: a second person claims while the first claim is < 30 days old.
    collide = 0
    gaps = []
    for _key, cl in claimants_per_issue.items():
        cl.sort(key=lambda x: x[0])
        hit = False
        for (t1, a1, r1), (t2, a2, _r2) in zip(cl, cl[1:], strict=False):
            if a1 != a2 and (t2 - t1).days <= 30:
                hit = True
            if r1["pr_after_days"] is None and a1 != a2:
                gaps.append((t2 - t1).days)
        collide += hit
    out["issues_with_claims"] = len(claimants_per_issue)
    out["issues_with_collision_30d"] = collide
    out["days_until_next_claim_after_unconverted_claim"] = (
        {"p50": pct(gaps, 0.5), "p25": pct(gaps, 0.25), "p75": pct(gaps, 0.75)} if gaps else None
    )
    print(
        f"\nIssues with a claim: {len(claimants_per_issue)}; with two different claimants "
        f"within 30 days: {collide} ({collide / len(claimants_per_issue):.0%})"
    )
    if gaps:
        print(
            f"After a claim that never became a PR, the next person claimed after "
            f"p25={pct(gaps, 0.25)} / p50={pct(gaps, 0.5)} / p75={pct(gaps, 0.75)} days"
        )

    # Grants: does the person given the issue open a PR?
    g_ok = 0
    g_n = 0
    for g in grants:
        if not g["target"] or (SNAPSHOT - dt(g["at"])).days < MIN_AGE_DAYS:
            continue
        g_n += 1
        thread = by_issue[(g["repo"], g["issue"])]
        if any(r["author"] == g["target"] and r["pr_after_days"] is not None for r in thread):
            g_ok += 1
    out["grants"] = {
        "n": len(grants),
        "n_mature_with_target": g_n,
        "target_opened_pr": round(g_ok / g_n, 3) if g_n else None,
    }
    print(
        f"\nMaintainer grants: {len(grants)} ({g_n} mature with a target); "
        f"{g_ok / max(g_n, 1):.0%} of targets opened a linked PR. Releases: {releases}"
    )

    # Assignment -> PR latency (from the raw timelines)
    alat, a_n = [], 0
    for path in sorted((ROOT / "data" / "corpus").glob("*.jsonl")):
        for line in path.open():
            issue = json.loads(line)
            prs = list(issue["closedByPullRequestsReferences"]["nodes"])
            for ev in issue["timelineItems"]["nodes"]:
                p = ev.get("source") or ev.get("subject")
                if p and p.get("url"):
                    prs.append(p)
            for ev in issue["timelineItems"]["nodes"]:
                if ev["__typename"] != "AssignedEvent" or not ev.get("assignee"):
                    continue
                who, at = ev["assignee"]["login"], dt(ev["createdAt"])
                if (SNAPSHOT - at).days < MIN_AGE_DAYS:
                    continue
                theirs = [
                    dt(p["createdAt"]) for p in prs if (p.get("author") or {}).get("login") == who
                ]
                if any(t < at for t in theirs):
                    continue  # assigned after they already opened the PR
                a_n += 1
                later = [(t - at).total_seconds() / 86400 for t in theirs if t >= at]
                if later:
                    alat.append(min(later))
    if alat:
        out["assignments"] = {
            "n": a_n,
            "pr_rate": round(len(alat) / a_n, 3),
            "latency_days": {
                "p50": pct(alat, 0.5),
                "p75": pct(alat, 0.75),
                "p90": pct(alat, 0.9),
                "p95": pct(alat, 0.95),
            },
        }
        print(
            f"\nAssignments (before any PR): {a_n}; {len(alat) / a_n:.0%} led to a PR by the "
            f"assignee; days to PR p50={pct(alat, 0.5)} p75={pct(alat, 0.75)} "
            f"p90={pct(alat, 0.9)} p95={pct(alat, 0.95)}"
        )

    (ROOT / "research" / "stats.json").write_text(json.dumps(out, indent=2, default=str))

    # examples per category for the README
    ex: dict[str, list] = defaultdict(list)
    for f in firsts:
        if len(ex[f["kind"]]) < 6 and len(f["body"]) < 160:
            ex[f["kind"]].append({"url": f["url"], "text": " ".join(f["body"].split())})
    (ROOT / "research" / "examples.json").write_text(json.dumps(ex, indent=1))


if __name__ == "__main__":
    main()
