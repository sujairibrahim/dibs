"""Before/after evaluation of claim detection on held-out repos.

    python research/evaluate.py        # prints markdown tables, writes research/results.json

Two evaluations, both on repos that were NOT used to write the patterns
(scikit-learn, numpy, fastapi, vscode, react):

1. Hand-labelled sample (200 comments, labels in data/eval/test_labeled.jsonl).
   Positive class = "claim" (the author says they want to / will / are working on it).
2. Weak labels: recall on first comments by people who went on to open a linked PR
   within 60 days. No hand labels needed, so it covers every such comment.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from common import LABELED, ROOT, load, to_comment, weak_positives  # noqa: E402
from legacy_keyword import LegacyKeywordClassifier  # noqa: E402

from dibs.classify import PatternClassifier  # noqa: E402
from dibs.models import CommentIntent  # noqa: E402


def prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {
        "precision": round(p, 3),
        "recall": round(r, 3),
        "f1": round(f, 3),
        "tp": tp,
        "fp": fp,
        "fn": fn,
    }


def old_is_claim(clf, r) -> bool:
    return clf.classify_one(to_comment(r)) is CommentIntent.CLAIM


def new_signal(clf, r):
    return clf.classify_one(to_comment(r))


def main() -> None:
    old, new = LegacyKeywordClassifier(), PatternClassifier()
    labeled = load(LABELED)
    for r in labeled:
        r.setdefault("bot", False)
        r["assoc"] = r.get("assoc")
    gold = [r["label"] == "claim" for r in labeled]

    results: dict = {"hand_labeled": {}, "weak_labels": {}}
    preds = {
        "keyword v0.1 (old)": [old_is_claim(old, r) for r in labeled],
        "patterns v0.2 (new)": [new_signal(new, r).intent is CommentIntent.CLAIM for r in labeled],
        "patterns v0.2, strong only": [
            (s := new_signal(new, r)).intent is CommentIntent.CLAIM and s.strength == "strong"
            for r in labeled
        ],
    }
    print(f"## Hand-labelled held-out sample (n={len(labeled)}, claims={sum(gold)})\n")
    print("| Classifier | Precision | Recall | F1 | TP | FP | FN |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for name, pred in preds.items():
        tp = sum(p and g for p, g in zip(pred, gold, strict=True))
        fp = sum(p and not g for p, g in zip(pred, gold, strict=True))
        fn = sum(g and not p for p, g in zip(pred, gold, strict=True))
        m = prf(tp, fp, fn)
        results["hand_labeled"][name] = m
        print(
            f"| {name} | {m['precision']:.2f} | {m['recall']:.2f} | {m['f1']:.2f} | {tp} | "
            f"{fp} | {fn} |"
        )

    # full 5-way confusion for the new classifier
    confusion = Counter((r["label"], new_signal(new, r).intent.value) for r in labeled)
    results["hand_labeled"]["confusion_new"] = {
        f"{g}->{p}": n for (g, p), n in sorted(confusion.items())
    }
    print("\nNew classifier, gold -> predicted:", dict(sorted(confusion.items())))

    # The sample is enriched with likely claims (60 "weak_pos" + 20 short comments). The 120
    # randomly drawn comments approximate what a scan really sees.
    rnd = [i for i, r in enumerate(labeled) if r["stratum"].startswith("random")]
    print(f"\nRandom strata only (n={len(rnd)}, claims={sum(gold[i] for i in rnd)}):")
    results["hand_labeled_random_strata"] = {}
    for name, pred in preds.items():
        tp = sum(pred[i] and gold[i] for i in rnd)
        fp = sum(pred[i] and not gold[i] for i in rnd)
        fn = sum(gold[i] and not pred[i] for i in rnd)
        m = prf(tp, fp, fn)
        results["hand_labeled_random_strata"][name] = m
        print(f"  {name}: P={m['precision']:.2f} R={m['recall']:.2f} F1={m['f1']:.2f}")

    errors = []
    for r, g in zip(labeled, gold, strict=True):
        s = new_signal(new, r)
        p = s.intent is CommentIntent.CLAIM
        if p != g:
            errors.append(
                {
                    "kind": "FP" if p else "FN",
                    "gold": r["label"],
                    "pred": s.intent.value,
                    "category": s.category,
                    "evidence": s.evidence,
                    "url": r["url"],
                    "body": " ".join(r["body"].split())[:200],
                }
            )
    (ROOT / "research" / "errors_test.json").write_text(json.dumps(errors, indent=1))

    rows = load()
    print("\n## Weak labels: recall on 'first comment before opening a linked PR'\n")
    print("| Split | n | keyword v0.1 | patterns v0.2 |")
    print("|---|---:|---:|---:|")
    for split in ("train", "test"):
        wp = weak_positives([r for r in rows if r["split"] == split])
        ro = sum(old_is_claim(old, r) for r in wp) / len(wp)
        rn = sum(new_signal(new, r).intent is CommentIntent.CLAIM for r in wp) / len(wp)
        results["weak_labels"][split] = {
            "n": len(wp),
            "old_recall": round(ro, 3),
            "new_recall": round(rn, 3),
        }
        label = "held-out repos" if split == "test" else "dev repos (patterns written here)"
        print(f"| {label} | {len(wp)} | {ro:.2f} | {rn:.2f} |")

    (ROOT / "research" / "results.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
