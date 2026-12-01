from datetime import datetime, timezone

import pytest

from dibs.classify import KeywordClassifier, LLMClassifier, get_classifier
from dibs.models import Comment, CommentIntent

T = datetime(2026, 11, 1, tzinfo=timezone.utc)
clf = KeywordClassifier()


def intent(body: str, is_bot: bool = False) -> CommentIntent:
    return clf.classify_one(Comment("someone", T, body, is_bot=is_bot))


@pytest.mark.parametrize(
    "body",
    [
        "Can I work on this?",
        "can i take this issue",
        "Hi! I'd like to work on this.",
        "I would love to take this up",
        "/assign",
        "/take",
        "I'm working on it",
        "I am currently working on this, PR soon",
        "Please assign this to me",
        "Could you please assign it to me?",
        "Let me take a look and fix it",
        "I’ll open a PR tonight",  # curly apostrophe
        "Is this still available? I'd be happy to help",
    ],
)
def test_claims(body):
    assert intent(body) is CommentIntent.CLAIM


@pytest.mark.parametrize(
    "body",
    [
        "Sorry, I'm no longer working on this.",
        "I won't be able to finish this, feel free to take it",
        "Please unassign me",
    ],
)
def test_releases(body):
    assert intent(body) is CommentIntent.RELEASE


@pytest.mark.parametrize(
    "body",
    [
        "Thanks for the report, confirmed on main.",
        "This happens because the parser drops the last token.",
        "Duplicate of #123",
        "> can I work on this?\n\nPlease read the contributing guide first.",  # quoted
        "Run `/assign` to claim an issue.",  # inline code
    ],
)
def test_not_claims(body):
    assert intent(body) is CommentIntent.NONE


def test_bots_are_ignored():
    assert intent("/assign", is_bot=True) is CommentIntent.NONE


def test_get_classifier_defaults_to_keyword_without_keys(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert get_classifier().name == "keyword"
    with pytest.raises(RuntimeError):
        get_classifier("llm")


def test_get_classifier_picks_llm_when_key_present(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    assert get_classifier().name.startswith("llm:openai")
    assert get_classifier("keyword").name == "keyword"


def test_llm_parse_and_fallback(monkeypatch):
    llm = LLMClassifier("openai", "sk-test")
    assert LLMClassifier.parse('ok {"labels": ["claim", "none"]}', 2) == [
        CommentIntent.CLAIM,
        CommentIntent.NONE,
    ]

    def boom(prompt):
        raise ConnectionError("no network in tests")

    monkeypatch.setattr(llm, "_call", boom)
    comments = [Comment("a", T, "can I work on this?"), Comment("b", T, "nice")]
    assert llm.classify(comments) == [CommentIntent.CLAIM, CommentIntent.NONE]


def test_llm_maps_labels_back_around_bots(monkeypatch):
    llm = LLMClassifier("anthropic", "test")
    monkeypatch.setattr(llm, "_call", lambda prompt: '{"labels": ["claim"]}')
    comments = [Comment("bot", T, "/assign", is_bot=True), Comment("a", T, "mine!")]
    assert llm.classify(comments) == [CommentIntent.NONE, CommentIntent.CLAIM]
