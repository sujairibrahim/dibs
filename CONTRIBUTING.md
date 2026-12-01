# Contributing to dibs

Thanks for helping. `dibs` exists so newcomers stop wasting evenings on issues somebody already
took, so contributions that make its verdicts more accurate are the most valuable kind.

By taking part you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Ways to help

- **Report a wrong verdict.** `dibs` said Free, Claimed or Stale and the issue page says
  otherwise? Open a [false verdict report](https://github.com/sujairibrahim/dibs/issues/new?template=false_verdict.yml)
  with the issue URL. These are the most useful reports we get.
- **Report a bug** or **suggest a feature** with the issue templates.
- **Add or fix claim patterns** (see [below](#adding-or-changing-claim-patterns)).
- **Pick up an issue** labelled `good first issue` or `help wanted`. Yes, check with `dibs` first.
  Comment on the issue before starting so two people don't do the same work.

## Development setup

You need Python 3.10+ and git. A GitHub token is only needed to run real scans, not for tests.

```bash
git clone https://github.com/sujairibrahim/dibs && cd dibs
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pre-commit install
```

`pre-commit install` runs ruff (lint + format), end-of-file and trailing-whitespace fixers and
YAML/TOML checks on every commit. Run them all by hand with `pre-commit run --all-files`.

## Checks

Everything CI runs, you can run locally. A pull request can only merge when all of it passes on
Python 3.10, 3.11, 3.12 and 3.13.

```bash
ruff check .            # lint
ruff format --check .   # formatting (run `ruff format .` to fix)
mypy                    # type check src/dibs
pytest --cov            # tests + coverage; fails below the threshold in pyproject.toml
python -m build         # the package still builds
```

Tests are fully offline: they use fixtures in `tests/fixtures/`, including one recorded GraphQL
response. Don't add tests that hit the network. Warnings are treated as errors.

## Workflow

1. Fork the repo and create a branch from `main`, e.g. `fix/stale-assignee-reason`.
2. Make your change with tests. Bug fixes should come with a test that fails without the fix.
3. Run the checks above.
4. Open a pull request against `main` and fill in the template.

`main` is protected: every change, including the maintainer's, lands through a pull request with
green CI. Pull requests are squash-merged, so the PR title becomes the commit message on `main`.

## Commit messages and PR titles

Use [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/):

```
<type>(optional scope): <short summary in the imperative>
```

Types: `feat`, `fix`, `docs`, `test`, `refactor`, `perf`, `build`, `ci`, `chore`. Examples:

```
feat(patterns): detect "I'd like to give this a shot" as a soft claim
fix(verdict): don't call an assignment stale while a linked PR is open
docs: explain --pr-stale-days in the README
```

Mark breaking changes with `!` (`feat!: ...`) and explain them in the body.

## Pull request checklist

- [ ] The PR does one thing, and the title is a Conventional Commit.
- [ ] Tests cover the change, and `pytest --cov` passes locally.
- [ ] `ruff check .`, `ruff format --check .` and `mypy` pass.
- [ ] User-facing changes are documented in `README.md`.
- [ ] `CHANGELOG.md` has a line under **Unreleased**.
- [ ] Pattern changes include evidence and the before/after evaluation (see below).

## Adding or changing claim patterns

Claim detection lives in [`src/dibs/patterns.py`](src/dibs/patterns.py). Rules are grouped as
`RELEASE` (un-claims, checked first), `GRANT_ANYONE` / `GRANT_MAINTAINER`, `CLAIM` (by category:
`command`, `ask`, `declaration`, `progress`, `soft_intent`, `question_with_intent`) and
`QUESTION`. They run on normalised text: lower case, straight quotes, quoted replies, code blocks
and URLs removed, inline code replaced with `item`, @mentions replaced with `@user`.

Patterns decide whether a newcomer gets told an issue is free, so every change needs evidence:

1. **Link real comments.** Include at least one public GitHub comment URL that the current rules
   get wrong. A phrase you think people write isn't enough; show that they do.
2. **Add a test case** to `tests/test_classify.py` using the real wording (lightly trimmed is
   fine), plus a near-miss that must *not* match, if there's an obvious one.
3. **Re-run the evaluation** and paste the before/after numbers into the PR:

   ```bash
   python research/evaluate.py
   ```

   The hand-labelled held-out set (`data/eval/test_labeled.jsonl`) is in the repo. The
   weak-label check needs the full comment corpus, which is not committed (about 27 MB); rebuild
   it with `research/build_corpus.py` and `research/flatten.py` if you want that number too.
4. **Don't trade precision for recall.** Calling a free issue "claimed" hides it from someone who
   could have taken it; calling a claimed issue "free" wastes their evening. A rule that adds
   recall but drops precision on the held-out set needs a strong argument.
5. **Never tune on the test set.** Don't add or edit rows in `data/eval/test_labeled.jsonl` to
   make a rule pass. If you think a label there is wrong, say so in the PR and we'll fix it
   separately.

Keep patterns readable: reuse the building blocks (`I`, `I_AM`, `I_WILL`, `IT`, `WORK_VERB`,
`SOFT_VERB`, `PR`), anchor with `\b`, and add a short comment when a rule exists for a
non-obvious reason.

## Releasing (maintainer)

1. Move the **Unreleased** entries in `CHANGELOG.md` under a new version heading.
2. Bump `version` in `pyproject.toml` and `__version__` in `src/dibs/__init__.py`.
3. Merge that PR, then tag `vX.Y.Z` on `main` and publish a GitHub release with the changelog
   notes.
