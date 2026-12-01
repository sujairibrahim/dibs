from dibs.classify import PatternClassifier as KeywordClassifier
from dibs.github import parse_issue
from dibs.models import Status
from dibs.verdict import decide

from .conftest import NOW, load


def verdicts():
    nodes = load("issues_page.json")["data"]["repository"]["issues"]["nodes"]
    clf = KeywordClassifier()
    return {n["number"]: decide(parse_issue("acme/widgets", n), clf, now=NOW) for n in nodes}


V = verdicts()


def test_free():
    assert V[1].status is Status.FREE
    assert "no assignee" in V[1].reason


def test_open_pr_from_closing_reference():
    assert V[2].status is Status.CLAIMED
    assert V[2].reason.startswith("open PR #10 by @alice")


def test_open_pr_from_cross_reference():
    assert V[3].status is Status.CLAIMED
    assert "#11 by @bob" in V[3].reason


def test_fresh_assignee_is_claimed():
    assert V[4].status is Status.CLAIMED
    assert V[4].reason == "assigned to @carol, 3 days ago"


def test_old_assignee_is_stale():
    assert V[5].status is Status.STALE
    assert "assigned to @dave" in V[5].reason and "no open PR" in V[5].reason


def test_fresh_claim_comment():
    assert V[6].status is Status.CLAIMED
    assert V[6].reason.startswith("claimed by @erin 3 days ago")


def test_old_claim_comment_is_stale():
    assert V[7].status is Status.STALE
    assert "@frank" in V[7].reason


def test_release_cancels_claim():
    assert V[8].status is Status.FREE
    assert any("released" in n for n in V[8].notes)


def test_abandoned_open_pr_is_stale():
    assert V[9].status is Status.STALE
    assert "#12" in V[9].reason and "abandoned" in V[9].reason


def test_closed_pr_is_a_note_not_a_claim():
    assert V[13].status is Status.FREE
    assert any("#14" in n for n in V[13].notes)


def test_pr_in_other_repo_does_not_claim():
    assert V[15].status is Status.FREE
    assert any("someone/fork-tool#99" in n for n in V[15].notes)


def test_bot_comment_does_not_claim():
    assert V[16].status is Status.FREE


def test_recorded_matplotlib_issue():
    """Real GraphQL response for matplotlib#22803, recorded 2026-12-01.

    It has an open PR (#31361) with no activity since March 2026, so it should be stale.
    """
    node = load("recorded_matplotlib_22803.json")["data"]["repository"]["issues"]["nodes"][0]
    issue = parse_issue("matplotlib/matplotlib", node)
    v = decide(issue, KeywordClassifier(), now=NOW)
    assert v.status is Status.STALE
    assert "#31361" in v.reason


# --- claim tracking with grants, releases and questions -------------------------------------

from datetime import timedelta  # noqa: E402

from dibs.models import Comment, Issue  # noqa: E402
from dibs.verdict import track_claims  # noqa: E402


def _c(author, days_ago, body, assoc="NONE"):
    return Comment(author, NOW - timedelta(days=days_ago), body, author_association=assoc)


def _issue(*comments):
    return Issue("acme/widgets", 1, "t", "u", NOW - timedelta(days=100), comments=list(comments))


def test_grant_without_mention_goes_to_latest_asker():
    comments = [
        _c("newbie", 3, "Is this still open? I'd love to work on it"),
        _c("maint", 2, "Sure! Go ahead.", "MEMBER"),
    ]
    clf = KeywordClassifier()
    claims, _ = track_claims(comments, clf.classify(comments), NOW)
    assert claims["newbie"].granted_by == "maint"
    v = decide(_issue(*comments), clf, now=NOW)
    assert v.status is Status.CLAIMED and v.reason.startswith("given to @newbie by @maint")


def test_question_alone_is_not_a_claim_but_is_noted():
    v = decide(_issue(_c("a", 2, "is this issue still open?")), KeywordClassifier(), now=NOW)
    assert v.status is Status.FREE
    assert any("still open" in n for n in v.notes)


def test_handoff_release_then_new_claim():
    comments = [
        _c("first", 10, "I'll take this"),
        _c("first", 5, "No time anymore, feel free to take it over"),
        _c("second", 1, "/take"),
    ]
    v = decide(_issue(*comments), KeywordClassifier(), now=NOW)
    assert v.status is Status.CLAIMED and "@second" in v.reason
    assert any("@first released" in n for n in v.notes)


def test_claim_goes_stale_after_14_days():
    v = decide(_issue(_c("x", 20, "Can I work on this?")), KeywordClassifier(), now=NOW)
    assert v.status is Status.STALE
    v = decide(_issue(_c("x", 10, "Can I work on this?")), KeywordClassifier(), now=NOW)
    assert v.status is Status.CLAIMED
