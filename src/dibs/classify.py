"""Claim detection: decide whether a comment is someone calling dibs on the issue.

Two interchangeable classifiers share one interface:

* ``KeywordClassifier``: regex baseline, no network, always available.
* ``LLMClassifier``: asks OpenAI or Anthropic, only when an API key is in the environment.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Sequence
from typing import Protocol

import httpx

from .models import Comment, CommentIntent


class ClaimClassifier(Protocol):
    name: str

    def classify(self, comments: Sequence[Comment]) -> list[CommentIntent]: ...


_QUOTE_OR_CODE = re.compile(r"(^>.*$)|(```.*?```)|(`[^`]*`)", re.MULTILINE | re.DOTALL)

_RELEASE = [
    r"\bno longer (working|able to work) on\b",
    r"\b(i'?m|i am) not (working|able to work) on (this|it)\b",
    r"\b(i )?(won'?t|will not|can'?t|cannot) (be able to )?(work on|continue|finish|"
    r"get to) (this|it)\b",
    r"\bunassign me\b",
    r"\bfeel free to (take|pick|grab) (this|it)( over| up)?\b",
    r"\b(un-?claim|releasing this)\b",
    r"\bsomeone else can take (this|it)\b",
]

_CLAIM = [
    r"^\s*/(assign|take|claim|working)\b",
    r"\b(can|could|may|shall) i (please )?(work on|take|pick( up)?|try|tackle|handle|grab|"
    r"have|contribute to|give it a (try|shot)|solve|fix|be assigned)\b",
    r"\b(i'?d|i would|i will|i'?ll|i want to|i wish to|i'?m happy to|i am happy to|"
    r"i'?m interested to|i am interested to)\s+(really\s+)?(like|love|be happy|want)?\s*(to\s+)?"
    r"(work on|take|pick( it| this)? up|try|tackle|handle|give it a (try|shot)|"
    r"contribute|attempt|fix|solve|open a pr|submit a pr|raise a pr)\b",
    r"\b(i'?m|i am|i have been|i'?ve been) (currently )?(working on|looking into|on) "
    r"(this|it|a fix|the fix|a pr)\b",
    r"\b(i'?m|i am) (interested in|keen on) (working on|taking|fixing|solving|this)\b",
    r"\b(please )?assign (this|it|the issue)?\s*(issue )?to me\b",
    r"\bassign me\b",
    r"\b(let me|lemme) (take|try|work on|handle|pick)\b",
    r"\bi('?ll| will) (submit|open|raise|send|create|make) a (pr|pull request)\b",
    r"\bis (this|it) (issue )?(still )?(open|available|free|up for grabs)\b.*\b(i|me)\b",
    r"\bworking on (it|this)\b",
]

_RELEASE_RE = [re.compile(p, re.IGNORECASE) for p in _RELEASE]
_CLAIM_RE = [re.compile(p, re.IGNORECASE | re.MULTILINE) for p in _CLAIM]


def _clean(body: str) -> str:
    """Drop quoted replies and code so we only read what this person actually said."""
    text = _QUOTE_OR_CODE.sub(" ", body)
    return text.replace("\u2019", "'")


class KeywordClassifier:
    name = "keyword"

    def classify_one(self, comment: Comment) -> CommentIntent:
        if comment.is_bot:
            return CommentIntent.NONE
        text = _clean(comment.body)
        if any(r.search(text) for r in _RELEASE_RE):
            return CommentIntent.RELEASE
        if any(r.search(text) for r in _CLAIM_RE):
            return CommentIntent.CLAIM
        return CommentIntent.NONE

    def classify(self, comments: Sequence[Comment]) -> list[CommentIntent]:
        return [self.classify_one(c) for c in comments]


LLM_PROMPT = """You label GitHub issue comments. For each comment decide whether the author is
claiming the issue for themselves (asking to be assigned, saying they will work on it or are
working on it, announcing a PR), releasing a previous claim (no longer working on it), or
neither (questions, discussion, maintainer review, thanks, etc.).

A maintainer granting someone else the issue is "none". Quoted text from others is not a claim.

Return only JSON: {"labels": ["claim" | "release" | "none", ...]} with one label per comment, in
order.

Comments:
"""


class LLMClassifier:
    """Batches all comments of one issue into a single LLM call.

    Falls back to the keyword baseline for any issue where the call or the parse fails, so a scan
    never dies because of the LLM.
    """

    def __init__(self, provider: str, api_key: str, model: str | None = None) -> None:
        self.provider = provider
        self.api_key = api_key
        self.model = model or ("gpt-4o-mini" if provider == "openai" else "claude-3-5-haiku-latest")
        self.name = f"llm:{provider}:{self.model}"
        self._fallback = KeywordClassifier()
        self._http = httpx.Client(timeout=60)

    def _prompt(self, comments: Sequence[Comment]) -> str:
        lines = []
        for i, c in enumerate(comments):
            body = _clean(c.body).strip()[:1500]
            lines.append(f"[{i}] @{c.author}: {body}")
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
                "max_tokens": 1024,
                "temperature": 0,
                "messages": [{"role": "user", "content": prompt}],
            },
        )
        r.raise_for_status()
        return "".join(b.get("text", "") for b in r.json()["content"])

    @staticmethod
    def parse(raw: str, n: int) -> list[CommentIntent]:
        start, end = raw.find("{"), raw.rfind("}")
        labels = json.loads(raw[start : end + 1])["labels"]
        if len(labels) != n:
            raise ValueError(f"expected {n} labels, got {len(labels)}")
        return [CommentIntent(str(x).lower()) for x in labels]

    def classify(self, comments: Sequence[Comment]) -> list[CommentIntent]:
        human = [c for c in comments if not c.is_bot]
        if not human:
            return [CommentIntent.NONE] * len(comments)
        try:
            labels = iter(self.parse(self._call(self._prompt(human)), len(human)))
        except Exception:  # network, quota, bad JSON: never fail the scan
            return self._fallback.classify(comments)
        return [CommentIntent.NONE if c.is_bot else next(labels) for c in comments]


def get_classifier(prefer: str = "auto") -> ClaimClassifier:
    """`prefer` is "auto" (LLM if a key exists), "keyword", or "llm" (error if no key)."""
    if prefer == "keyword":
        return KeywordClassifier()
    if os.environ.get("OPENAI_API_KEY"):
        return LLMClassifier(
            "openai", os.environ["OPENAI_API_KEY"], os.environ.get("DIBS_LLM_MODEL")
        )
    if os.environ.get("ANTHROPIC_API_KEY"):
        return LLMClassifier(
            "anthropic", os.environ["ANTHROPIC_API_KEY"], os.environ.get("DIBS_LLM_MODEL")
        )
    if prefer == "llm":
        raise RuntimeError("--classifier llm needs OPENAI_API_KEY or ANTHROPIC_API_KEY")
    return KeywordClassifier()
