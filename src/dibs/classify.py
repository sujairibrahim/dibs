"""Claim detection: what does each comment say about who's working on the issue?

Two interchangeable classifiers share one interface, ``classify(comments) -> list[Signal]``:

* ``PatternClassifier``: rules mined from real issue threads (see ``patterns.py``). Offline and
  always available. Returns claim / release / grant / question with a strength and category.
* ``LLMClassifier``: asks OpenAI or Anthropic, only when an API key is in the environment.
"""

from __future__ import annotations

import json
import os
from collections.abc import Sequence
from typing import Protocol

import httpx

from . import patterns as P
from .models import Comment, CommentIntent, Signal


class ClaimClassifier(Protocol):
    name: str

    def classify(self, comments: Sequence[Comment]) -> list[Signal]: ...


def _first(rules: list[P.Rule], text: str) -> tuple[str, str, str] | None:
    for category, strength, rx in rules:
        m = rx.search(text)
        if m:
            return category, strength, m.group(0).strip()
    return None


def _target(comment: Comment) -> str | None:
    """Who a grant/unassign is aimed at: the first @mention that isn't the author."""
    for login in P.mentions(comment.body):
        if login.lower() != comment.author.lower():
            return login
    return None


class PatternClassifier:
    """Rule-based classifier. Order matters: release > grant > claim > question.

    * Releases come first so "I'm no longer working on this" isn't read as a claim.
    * Grants need a maintainer (OWNER/MEMBER/COLLABORATOR) unless the wording is unambiguous
      ("it's all yours", "I've assigned you"). They name a target via @mention; if there is none,
      the verdict logic gives the issue to the most recent non-maintainer who asked for it.
    * A comment that both asks "is this still open?" and states intent ("...I'd like to work on
      it") is a claim; the question alone is not (it rarely leads to a PR; see README).
    """

    name = "patterns"

    def classify_one(self, comment: Comment) -> Signal:
        if comment.is_bot:
            return Signal.none()
        text = P.normalise(comment.body)
        if not text:
            return Signal.none()

        hit = _first(P.RELEASE, text)
        if hit:
            target = _target(comment) if hit[2].lstrip().startswith(("/", ".", "#")) else None
            return Signal(CommentIntent.RELEASE, "", hit[0], target, hit[2])

        grant_rules = P.GRANT_ANYONE + (P.GRANT_MAINTAINER if comment.is_maintainer else [])
        hit = _first(grant_rules, text)
        if hit:
            return Signal(CommentIntent.GRANT, "", hit[0], _target(comment), hit[2])

        hit = _first(P.CLAIM, text)
        if hit and not (comment.is_maintainer and hit[1] == "weak"):
            # (maintainers' "happy to help" is an offer of guidance, not a claim)
            category, strength, evidence = hit
            if _first(P.QUESTION, text) and category == "soft_intent":
                category = "question_with_intent"
            return Signal(CommentIntent.CLAIM, strength, category, None, evidence)

        hit = _first(P.QUESTION, text)
        if hit and not comment.is_maintainer:
            return Signal(CommentIntent.QUESTION, "", hit[0], None, hit[2])
        return Signal.none()

    def classify(self, comments: Sequence[Comment]) -> list[Signal]:
        return [self.classify_one(c) for c in comments]


# Backwards-compatible name from v0.1.
KeywordClassifier = PatternClassifier


LLM_PROMPT = """You label GitHub issue comments by what they say about who is working on the issue.
For each comment choose one label:

- "claim": the author asks to work on it, says they are/will be working on it, or announces their
  PR/fix ("can I take this?", "/assign", "I'll give it a try", "PR incoming").
- "release": the author gives up their own earlier claim
  ("no time anymore, feel free to take over").
- "grant": the author (usually a maintainer) gives the issue to someone else ("@x it's yours",
  "go ahead!"). Put that person's login in "target" if you can tell.
- "question": asks whether it is still open/free/being worked on, without saying they want it.
- "none": anything else (discussion, reviews, thanks, bug reports, quoted text).

Return only JSON: {"labels": [{"label": "...", "target": null}, ...]}, one per comment, in order.

Comments:
"""


class LLMClassifier:
    """Batches all comments of one issue into a single LLM call.

    Falls back to the pattern classifier for any issue where the call or the parse fails, so a
    scan never dies because of the LLM.
    """

    def __init__(self, provider: str, api_key: str, model: str | None = None) -> None:
        self.provider = provider
        self.api_key = api_key
        self.model = model or ("gpt-4o-mini" if provider == "openai" else "claude-3-5-haiku-latest")
        self.name = f"llm:{provider}:{self.model}"
        self._fallback = PatternClassifier()
        self._http = httpx.Client(timeout=60)

    def _prompt(self, comments: Sequence[Comment]) -> str:
        lines = []
        for i, c in enumerate(comments):
            body = P.normalise(c.body)[:1500]
            role = " (maintainer)" if c.is_maintainer else ""
            lines.append(f"[{i}] @{c.author}{role}: {body}")
        return LLM_PROMPT + "\n\n".join(lines)

    def _call(self, prompt: str) -> str:
        if self.provider == "openai":
            r = self._http.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "temperature": 0,
                    "response_format": {"type": "json_object"},
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]
        r = self._http.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": self.api_key, "anthropic-version": "2023-06-01"},
            json={
                "model": self.model,
                "max_tokens": 2048,
                "temperature": 0,
                "messages": [{"role": "user", "content": prompt}],
            },
        )
        r.raise_for_status()
        return "".join(b.get("text", "") for b in r.json()["content"])

    @staticmethod
    def parse(raw: str, n: int) -> list[Signal]:
        start, end = raw.find("{"), raw.rfind("}")
        items = json.loads(raw[start : end + 1])["labels"]
        if len(items) != n:
            raise ValueError(f"expected {n} labels, got {len(items)}")
        out = []
        for item in items:
            if isinstance(item, str):
                item = {"label": item}
            intent = CommentIntent(str(item["label"]).lower())
            target = (item.get("target") or "").lstrip("@") or None
            strength = "strong" if intent is CommentIntent.CLAIM else ""
            out.append(Signal(intent, strength, "llm", target))
        return out

    def classify(self, comments: Sequence[Comment]) -> list[Signal]:
        human = [c for c in comments if not c.is_bot]
        if not human:
            return [Signal.none()] * len(comments)
        try:
            labels = iter(self.parse(self._call(self._prompt(human)), len(human)))
        except Exception:  # network, quota, bad JSON: never fail the scan
            return self._fallback.classify(comments)
        return [Signal.none() if c.is_bot else next(labels) for c in comments]


def get_classifier(prefer: str = "auto") -> ClaimClassifier:
    """`prefer` is "auto" (LLM if a key exists), "patterns" (alias "keyword"), or "llm"."""
    if prefer in ("patterns", "keyword"):
        return PatternClassifier()
    model = os.environ.get("DIBS_LLM_MODEL")
    if os.environ.get("OPENAI_API_KEY"):
        return LLMClassifier("openai", os.environ["OPENAI_API_KEY"], model)
    if os.environ.get("ANTHROPIC_API_KEY"):
        return LLMClassifier("anthropic", os.environ["ANTHROPIC_API_KEY"], model)
    if prefer == "llm":
        raise RuntimeError("--classifier llm needs OPENAI_API_KEY or ANTHROPIC_API_KEY")
    return PatternClassifier()
