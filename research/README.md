# Claim-detection research

How dibs learned what "I'm taking this issue" looks like in real GitHub threads, and how well it
works. Everything here is reproducible with read-only GitHub API calls.

## Corpus

`build_corpus.py` downloads up to 200 beginner-labelled issues per repo, open **and** closed (most
recently updated first). For each issue it keeps every comment (author, author association, time,
body) and the timeline events used as weak labels: assignments and PRs that link to or mention the
issue. Snapshot: 1 Dec 2026.

| Repo | Labels | Issues | Comments | Split |
|---|---|---:|---:|---|
| sympy/sympy | good first issue, Easy to Fix | 200 | 1,984 | dev |
| matplotlib/matplotlib | 🌱 Good first issue, Difficulty: Easy | 200 | 1,966 | dev |
| huggingface/transformers | Good First Issue, Good First Documentation Issue | 200 | 2,722 | dev |
| huggingface/datasets | good first issue | 53 | 304 | dev |
| langchain-ai/langchain | help wanted | 94 | 601 | dev |
| pytorch/pytorch | good first issue, newcomer, easy | 200 | 1,310 | dev |
| scikit-learn/scikit-learn | good first issue, Easy | 200 | 2,873 | **held out** |
| numpy/numpy | sprintable | 103 | 526 | **held out** |
| fastapi/fastapi | good first issue | 25 | 255 | **held out** |
| microsoft/vscode (TypeScript) | good first issue | 200 | 1,814 | **held out** |
| facebook/react (JavaScript; now `react/react`) | good first issue, good first issue (taken) | 131 | 1,558 | **held out** |
| **Total** | | **1,606** | **15,913** | |

pandas and numpy don't use a "good first issue" label (numpy's closest is `sprintable`), so pandas
was left out. `flatten.py` turns the corpus into one row per comment with the weak-label signals
(`pr_after_days`, `assigned_after_days`, `had_pr_before`). The raw files (~27 MB) are gitignored.

## Method

1. **Split by repo.** Patterns were written only from the 6 dev repos. The 5 held-out repos,
   including two non-Python projects, are used only for evaluation.
2. **Weak labels.** A non-maintainer's first comment on an issue, when that same person opens a
   PR linked to the issue within 60 days, is very likely a claim. (In the hand-labelled sample,
   52 of 60 such comments were claims.) These comments drove n-gram mining (log-odds vs. all
   other comments) and a miss list: what the old keyword list didn't catch.
3. **Hand labels.** 200 held-out comments, labelled by reading them before the new patterns
   were finished: 60 weak positives, 80 random non-maintainer comments, 40 random maintainer
   comments, 20 short comments. Labels are `claim`, `release`, `grant`, `question`, `none`
   (`data/eval/test_labeled.jsonl`). A claim means the author says they want to, will, or are
   working on it, including "is this open? I'd like to work on it".
4. **Evaluate** (`evaluate.py`), then measure behaviour (`analyze.py`).

## Results

See `evaluation_output.md` and `analysis_output.txt` for the full output.

| Classifier | Precision | Recall | F1 |
|---|---:|---:|---:|
<!-- "v0.1" / "v0.2" below are internal prototype names; the pattern classifier ships in release 0.1.0. -->
| keyword v0.1 (old) | 0.94 | 0.33 | 0.49 |
| **patterns v0.2 (new)** | **0.97** | **0.87** | **0.92** |

On the 120 randomly drawn comments only (closer to what a real scan sees): old P 0.92 / R 0.32,
new P 0.97 / R 0.84. Weak-label recall on held-out repos (660 comments): **0.30 → 0.77**.

## Honesty notes

- I labelled the held-out sample, and I also wrote the patterns. I read those 200 comments
  before finishing the patterns, so some leakage is possible. Two later fixes came from
  dev-repo examples but also removed held-out false positives: dropping "should we…" / "can we…"
  from the "ask" rules, and anchoring start-of-comment rules. The first full run scored
  P 0.95 / R 0.87, so these fixes added +0.02 precision. The weak-label recall on all 660
  held-out comments involves no hand labels and moved the same way.
- One labeller and no second annotator, so there's no agreement score. Borderline calls:
  "I'll try that tonight" (trying a suggestion) = none; "Is this still open? I want to work on it" = claim.
- Weak labels only see PRs that link or mention the issue. "Converted" rates are lower bounds.
- Only 4 grants and 2 releases ended up in the hand-labelled sample, which is too few to measure
  those classes. The pattern counts in `analysis_output.txt` show how often they fire, nothing more.
