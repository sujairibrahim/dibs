"""Claim detection. Most phrasings below are real comments from the research corpus."""

from datetime import datetime, timezone

import pytest

from dibs.classify import LLMClassifier, PatternClassifier, get_classifier
from dibs.models import Comment, CommentIntent, Signal

T = datetime(2026, 11, 1, tzinfo=timezone.utc)
clf = PatternClassifier()


def sig(body: str, assoc: str = "NONE", is_bot: bool = False, author: str = "someone") -> Signal:
    return clf.classify_one(Comment(author, T, body, is_bot=is_bot, author_association=assoc))


@pytest.mark.parametrize(
    "body, category",
    [
        ("/assigntome", "command"),  # pytorch's bot command
        ("/assign", "command"),
        (".take", "command"),
        ("#self-assign", "command"),
        ("Take", "command"),  # scikit-learn sprint style
        ("Can I work on this?", "ask"),
        ("hello，could I work on this issue as my first one ？", "ask"),  # full-width punctuation
        ("Mind if I fix this one?", "ask"),
        ("Please assign this to me", "ask"),
        ("can this issue be assigned to me @maintainer?", "ask"),
        ("Hi, would it be alright if I could work on this issue? Thank you", "ask"),
        ("Working on `SimpleImputer`", "declaration"),
        ("I'm on it", "declaration"),
        ("I'll take `tvp`", "declaration"),
        ("claiming `funnel` 🙋", "declaration"),
        ("I'd like to claim GPT-2 (PyTorch).", "declaration"),
        ("I can work on deit!", "declaration"),
        ("i going to try to work on videomae!", "soft_intent"),
        ("Thanks, will work on it soon.", "declaration"),
        ("Me and @NicolasMillerr will be working on `GaussianProcessClassifier`", "declaration"),
        ("I working on this issue first.", "declaration"),  # non-native phrasing
        ("Should be opening a PR on this soon.", "progress"),
        ("Hey @nhunzaker I raised a PR for the change #13412", "progress"),
        ("I have a fix for this issue and will send it ASAP; FYI.", "progress"),
        ("Change in progress lib/matplotlib/contour.py #", "progress"),
        ("Hi! I'd like to try my hand at this, as my first issue.", "soft_intent"),
        ("I want to solve this issue", "soft_intent"),
        ("Hi, I can take this up 🙌🏻", "declaration"),
        ("happy to give this a stab. new to the project", "soft_intent"),
        ("Hi, interested in working on this issue!", "soft_intent"),
        ("I'll give mt5 a shot", "soft_intent"),
    ],
)
def test_claims(body, category):
    s = sig(body)
    assert s.intent is CommentIntent.CLAIM, s
    assert s.category == category, s


def test_question_plus_intent_is_a_claim():
    s = sig("Is this issue still open? I'd like to work on it if not.")
    assert s.intent is CommentIntent.CLAIM
    assert s.category in ("question_with_intent", "ask", "declaration", "soft_intent")


@pytest.mark.parametrize(
    "body",
    [
        "is this issue still open?",
        "Is anyone working on this?",
        "Do you still need a contributor here?",
        "any update on this?",
    ],
)
def test_availability_questions(body):
    assert sig(body).intent is CommentIntent.QUESTION


@pytest.mark.parametrize(
    "body",
    [
        "Sorry, I'm no longer working on this.",
        "I won't be able to finish this, feel free to take it over",
        "Please unassign me",
        "@Ishanned sure go ahead I don't have time this week for it",
        "heya, i was originally working on glpn, but please feel free to take it over.",
        "unclaiming `xlnet` — poor fit for the pattern. will pick a different one",
        "I'm stepping back from this issue.",
    ],
)
def test_releases(body):
    assert sig(body).intent is CommentIntent.RELEASE


def test_slash_unassign_targets_the_mentioned_user():
    s = sig("/unassign @PyDevC", assoc="CONTRIBUTOR")
    assert s.intent is CommentIntent.RELEASE and s.target == "PyDevC"


@pytest.mark.parametrize(
    "body, target",
    [
        ("OPT is all yours @alissadb! 🤩", "alissadb"),
        ("@jansonsport feel free to work on it", "jansonsport"),
        ("Please go ahead @matt256 ! We do not assign issues though.", "matt256"),
        ("Sure! You are very welcome to give it a go!", None),
        ("/assign @newcomer", "newcomer"),
    ],
)
def test_maintainer_grants(body, target):
    s = sig(body, assoc="MEMBER")
    assert s.intent is CommentIntent.GRANT, s
    assert s.target == target


def test_go_ahead_from_non_maintainer_is_not_a_grant():
    assert sig("go ahead and try it with the latest version", assoc="NONE").intent is not (
        CommentIntent.GRANT
    )


def test_unambiguous_grant_from_anyone():
    # react's core team shows up as CONTRIBUTOR, not MEMBER
    s = sig("@M-Izadmehr This issue is all yours! 😄", assoc="CONTRIBUTOR")
    assert s.intent is CommentIntent.GRANT and s.target == "M-Izadmehr"


def test_maintainer_soft_offer_is_not_a_claim():
    assert sig("Happy to help if you get stuck!", assoc="MEMBER").intent is CommentIntent.NONE


@pytest.mark.parametrize(
    "body",
    [
        "Thanks for the report, confirmed on main.",
        "This happens because the parser drops the last token.",
        "Duplicate of #123",
        "> can I work on this?\n\nPlease read the contributing guide first.",  # quoted
        "Run `/assign` to claim an issue.",  # inline code
        "Have a same issue.",
        "i think we should replace the current part of code with this one",
        "feel free to take a look at other good first issues",
        "we can update the doc-string to explain semantics",
        "in ~2 weeks, we will open-source a clean notebook",
        "the only way i could resolve this is by manually applying the chat template",
        "I'm working on a project that uses this library and hit the same bug.",
    ],
)
def test_not_claims(body):
    assert sig(body).intent is CommentIntent.NONE, sig(body)


def test_please_dont_is_not_a_grant():
    s = sig("please don't assign anymore issues until your opened prs are merged", "COLLABORATOR")
    assert s.intent is not CommentIntent.GRANT


def test_bots_are_ignored():
    assert sig("/assign", is_bot=True).intent is CommentIntent.NONE


def test_get_classifier_defaults_to_patterns_without_keys(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert get_classifier().name == "patterns"
    assert get_classifier("keyword").name == "patterns"
    with pytest.raises(RuntimeError):
        get_classifier("llm")


def test_get_classifier_picks_llm_when_key_present(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    assert get_classifier().name.startswith("llm:openai")
    assert get_classifier("patterns").name == "patterns"


def test_llm_parse_and_fallback(monkeypatch):
    llm = LLMClassifier("openai", "sk-test")
    parsed = LLMClassifier.parse(
        'ok {"labels": [{"label": "claim"}, {"label": "grant", "target": "@bob"}, "none"]}', 3
    )
    assert [p.intent for p in parsed] == [
        CommentIntent.CLAIM,
        CommentIntent.GRANT,
        CommentIntent.NONE,
    ]
    assert parsed[1].target == "bob"

    def boom(prompt):
        raise ConnectionError("no network in tests")

    monkeypatch.setattr(llm, "_call", boom)
    comments = [Comment("a", T, "can I work on this?"), Comment("b", T, "nice")]
    assert [s.intent for s in llm.classify(comments)] == [CommentIntent.CLAIM, CommentIntent.NONE]


def test_llm_maps_labels_back_around_bots(monkeypatch):
    llm = LLMClassifier("anthropic", "test")
    monkeypatch.setattr(llm, "_call", lambda prompt: '{"labels": [{"label": "claim"}]}')
    comments = [Comment("bot", T, "/assign", is_bot=True), Comment("a", T, "mine!")]
    assert [s.intent for s in llm.classify(comments)] == [CommentIntent.NONE, CommentIntent.CLAIM]
