# Changelog

All notable changes to this project are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-12-01

First public release.

### Added

- `dibs scan owner/repo`: lists a repo's beginner-labelled open issues and gives each one a
  **Free**, **Claimed** or **Stale** verdict with a checkable reason.
- Beginner label auto-detection (`good first issue`, `Easy`, `beginner` and common variants), or
  pick labels with `--label`.
- Verdict rules based on assignees, linked and cross-referenced pull requests (open, merged,
  closed and abandoned) and claim comments.
- Pattern claim classifier mined from about 8,900 comments in beginner issues across six repos:
  commands (`/assign`, `.take`), asks, declarations, progress reports, soft intent, releases
  ("I no longer have time") and maintainer grants. On a hand-labelled held-out set it scores
  precision 0.97 / recall 0.87 / F1 0.92, against 0.94 / 0.33 / 0.49 for the first keyword
  prototype.
- Optional LLM classifier (`--classifier llm`) using your own OpenAI or Anthropic key, with
  fallback to patterns. Not yet tested against a real API.
- Evidence-based stale thresholds: claim comments 14 days (`--stale-days`), assignments 30 days
  (`--assign-stale-days`), open PRs with no activity for 90 days (`--pr-stale-days`).
- `--only free|stale|claimed`, `--limit`, `--json` output and a SQLite response cache
  (`--ttl`, `--no-cache`, `dibs clear-cache`).
- Research scripts, corpus builder and evaluation in `research/`.
- Project infrastructure: CI on Python 3.10–3.13 (ruff, mypy, pytest with a coverage gate,
  package build), pre-commit hooks, Dependabot, issue and PR templates, contributing guide,
  Code of Conduct, security policy.

[Unreleased]: https://github.com/sujairibrahim/dibs/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/sujairibrahim/dibs/releases/tag/v0.1.0
