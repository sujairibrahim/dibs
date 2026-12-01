# dibs

**Find "good first issues" that nobody has called dibs on yet.**

`dibs` scans a GitHub repo's beginner-friendly issues and tells you which ones are **actually free**,
which are **claimed**, and which were claimed but went quiet (**stale**). Every verdict comes with a
reason you can check, like `open PR #35582 by @someone, 2 days ago` or
`claimed by @someone 17 days ago: "can I work on this?"`.

## The problem

You find an issue labelled `good first issue`, spend an evening understanding the code, and then
find out that three people asked for it last week and one already opened a PR.

The label doesn't tell you any of that. On 1 Dec 2026, `dibs` found that **only 6 of the 55**
beginner-labelled open issues in scikit-learn, SymPy and Matplotlib had no claim on them at all,
and even some of those needed a closer look (see [spot checks](#spot-checks)).

## How it differs from existing tools

| Tool | What it does |
|---|---|
| [DeepSourceCorp/good-first-issue](https://github.com/DeepSourceCorp/good-first-issue) | Curated site listing issues by label |
| [cutenode/good-first-issue](https://github.com/cutenode/good-first-issue) | CLI that lists labelled issues for a project |
| [EddieHubCommunity/good-first-issue-finder](https://github.com/EddieHubCommunity/good-first-issue-finder) | Web app that searches labelled issues |
| **dibs** | Lists labelled issues **and checks if each one is really free**: assignees, linked and cross-referenced PRs (and whether they're still alive), and claim comments, with a reason for every verdict |

The other tools answer "what's labelled?". `dibs` answers "what can I actually start on today?".

## Install

```bash
git clone <this repo> && cd dibs
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

`dibs` needs a GitHub token for the GraphQL API. It uses `GITHUB_TOKEN` or `GH_TOKEN` if set, and
otherwise runs `gh auth token`, so if you're logged in with the GitHub CLI, there's nothing to do.

## Usage

```bash
dibs scan sympy/sympy                      # auto-detects beginner labels
dibs scan sympy/sympy --only free          # just the free ones
dibs scan scikit-learn/scikit-learn --label "good first issue" --label Easy
dibs scan matplotlib/matplotlib --limit 20 --json > out.json
dibs scan owner/repo --classifier keyword  # force the regex baseline
dibs clear-cache
```

| Option | Default | Meaning |
|---|---|---|
| `--label/-l` | auto | Label to search; repeat it to OR several. Without it, `dibs` reads the repo's labels and picks beginner ones (`good first issue`, `Good First Issue`, `good-first-issue`, `🌱 Good first issue`, `Easy`, `Easy to Fix`, `Difficulty: Easy`, `beginner`…). |
| `--limit/-n` | 50 | Max issues to check (newest first). |
| `--json` | off | Machine-readable output. |
| `--only` | all | `free`, `stale` or `claimed`. |
| `--classifier` | `auto` | `auto` uses an LLM if an API key is set, else keywords. `keyword` or `llm` to force one. |
| `--stale-days` | 30 | A claim or assignment older than this, with no open PR, is stale. |
| `--pr-stale-days` | 90 | An open PR with no activity for this long counts as abandoned. |
| `--ttl` / `--no-cache` | 3600 s | SQLite cache lifetime, or skip the cache. |

## Example output

```
$ dibs scan sympy/sympy --only free
             sympy/sympy  ·  labels: Easy to Fix, good first issue
┏━━━━━━━┳━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃     # ┃ Status  ┃ Title                        ┃ Why                         ┃
┡━━━━━━━╇━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│  6271 │ FREE    │ KroneckerDelta contains      │ no assignee, open PR or     │
│       │         │ secondquant-specific stuff   │ claim comment               │
│       │         │                              │ 1 earlier attempt(s)        │
│       │         │                              │ closed: #29931              │
│  5899 │ FREE    │ Flesh out the SymPy Papers   │ no assignee, open PR or     │
│       │         │ wiki page                    │ claim comment               │
└───────┴─────────┴──────────────────────────────┴─────────────────────────────┘
6 free  ·  20 stale  ·  18 claimed  (of 44 open labelled issues)
```

Full outputs from real scans (1 Dec 2026) are in [`examples/`](examples/).

| Repo | Labels auto-detected | Free | Stale | Claimed |
|---|---|---:|---:|---:|
| scikit-learn/scikit-learn | `Easy`, `good first issue` | 0 | 0 | 1 |
| sympy/sympy | `Easy to Fix`, `good first issue` | 6 | 20 | 18 |
| matplotlib/matplotlib | `Difficulty: Easy`, `🌱 Good first issue` | 0 | 9 | 1 |
| fastapi/fastapi | `good first issue` | 0 open issues | | |

## How verdicts are decided

For each issue, one GraphQL request per page of 25 issues pulls the assignees, the
`closedByPullRequestsReferences` (the "Development" sidebar), the timeline's cross-reference,
connected and assigned events, and the last 30 comments. Then the checks run strongest first:

1. **Claimed: open PR.** A PR in the same repo that links or mentions the issue, is open, and had
   activity in the last 90 days.
2. **Claimed: assignee.** Someone assigned in the last 30 days (or with no assignment date).
3. **Claimed: claim comment.** The most recent comment from someone asking for or announcing the work
   ("can I work on this?", "I'd like to take this", `/assign`, "I'm working on it") in the last
   30 days. If the same person later says "I'm no longer working on this", their claim is dropped.
4. **Stale.** There's an open PR that's been quiet for 90+ days, or an assignment or claim
   older than 30 days with no open PR. Probably free again, but say hi on the issue first.
5. **Free.** None of the above.

Bots are ignored. Quoted replies and code blocks in comments are not read as claims. PRs in other
repos that mention the issue don't count as claims. Closed PRs, merged PRs (the issue may be partly
fixed) and "N people asked to work on it" show up as notes under the reason.

### Claim detection is pluggable

`ClaimClassifier` has two implementations:

- **`KeywordClassifier`** — regex baseline, offline, always available.
- **`LLMClassifier`** — sends all of an issue's comments in one call to OpenAI (`OPENAI_API_KEY`,
  default `gpt-4o-mini`) or Anthropic (`ANTHROPIC_API_KEY`, default `claude-3-5-haiku-latest`) and
  gets back `claim` / `release` / `none` per comment. Override the model with `DIBS_LLM_MODEL`.
  If the call or the JSON fails, that issue falls back to the keyword classifier, so a scan never
  dies because of the LLM.

## Spot checks

Verdicts checked by hand against the issue pages on 1 Dec 2026:

- [matplotlib#22803](https://github.com/matplotlib/matplotlib/issues/22803) → **Stale**: open PR
  [#31361](https://github.com/matplotlib/matplotlib/pull/31361) has had no activity since 29 Mar
  2026, after six earlier attempts were closed. Correct. (This issue is also a recorded test fixture.)
- [sympy#12623](https://github.com/sympy/sympy/issues/12623) → **Claimed** by a commenter on
  13 Nov 2026 ("Could you please assign it to me?"). Correct. The same person posted nearly the
  same comment on two other SymPy issues the same day, which `dibs` also flagged.
- [scikit-learn#35497](https://github.com/scikit-learn/scikit-learn/issues/35497) → **Claimed**:
  six open PRs, including one opened today. Correct.
- [sympy#23161](https://github.com/sympy/sympy/issues/23161) → **Free**, but a maintainer's last
  comment says there's nothing left to do and they meant to close it. The verdict is right by the
  rules and wrong for a newcomer. Catching "this isn't actionable" is a job for the LLM classifier.

## Development

```bash
pytest          # offline: fixtures + one recorded GraphQL response, no network
ruff check . && ruff format --check .
```

```
src/dibs/
  cli.py       typer CLI and rich table
  github.py    GraphQL query, label auto-detection, response parsing
  classify.py  keyword and LLM claim classifiers
  verdict.py   Free / Claimed / Stale rules and reasons
  scan.py      fetch + decide + sort
  cache.py     SQLite TTL cache
  models.py    dataclasses
```

## Roadmap

- **Eval set:** hand-label ~200 real issue threads (claimed / free) and report
  precision and recall for the keyword baseline vs. the LLM classifier in this README.
- **v2: skill matching.** Read a user's GitHub profile (languages, repos) and rank free issues
  by fit, with a one-line "why this suits you".
- **Multi-repo / org / language search**, e.g. `dibs scan --lang python`.
- **Small web UI** on top of the JSON output.
- Read more than the last 30 comments on very long threads, and spot "not actionable" maintainer
  comments.

## License

[MIT](LICENSE)
