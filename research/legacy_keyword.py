"""Frozen copy of the v0.1 keyword classifier (commit af8f1cc), kept only for the before/after
evaluation in research/evaluate.py. Not used by the dibs package."""

from __future__ import annotations

import re
from collections.abc import Sequence

from dibs.models import Comment, CommentIntent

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


class LegacyKeywordClassifier:
    name = "keyword-v0"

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
