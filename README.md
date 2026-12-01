# dibs

[![CI](https://github.com/sujairibrahim/dibs/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/sujairibrahim/dibs/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10 | 3.11 | 3.12 | 3.13](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-blue.svg)](pyproject.toml)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

**Find "good first issues" that nobody has called dibs on yet.**

`dibs` scans a GitHub repo's beginner-friendly issues and tells you which ones are **actually free**,
which are **claimed**, and which were claimed but went quiet (**stale**). Every verdict comes with a
reason you can check, like `open PR #35582 by @someone, 2 days ago` or
`claimed by @someone 17 days ago: "can I work on this?"`.

## The problem

You find an issue labelled `good first issue`, spend an evening understanding the code, and then
find out that three people asked for it last week and one already opened a PR.

The label doesn't tell you any of that. On 1 Dec 2026, `dibs` found that **only 5 of the 55**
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

Requires Python 3.10 or newer. `dibs` isn't on PyPI yet, so install it from GitHub:

```bash
pipx install git+https://github.com/sujairibrahim/dibs
# or, inside a virtual environment:
pip install git+https://github.com/sujairibrahim/dibs
```

To pin a release, add a tag: `pip install git+https://github.com/sujairibrahim/dibs@v0.1.0`.

`dibs` needs a GitHub token for the GraphQL API. It uses `GITHUB_TOKEN` or `GH_TOKEN` if set, and
otherwise runs `gh auth token`, so if you're logged in with the GitHub CLI, there's nothing to do.

## Usage

```bash
dibs scan sympy/sympy                      # auto-detects beginner labels
dibs scan sympy/sympy --only free          # just the free ones
dibs scan scikit-learn/scikit-learn --label "good first issue" --label Easy
dibs scan matplotlib/matplotlib --limit 20 --json > out.json
dibs scan owner/repo --classifier patterns # never call an LLM, even if a key is set
dibs clear-cache
```

| Option | Default | Meaning |
|---|---|---|
| `--label/-l` | auto | Label to search; repeat it to OR several. Without it, `dibs` reads the repo's labels and picks beginner ones (`good first issue`, `Good First Issue`, `good-first-issue`, `🌱 Good first issue`, `Easy`, `Easy to Fix`, `Difficulty: Easy`, `beginner`…). |
| `--limit/-n` | 50 | Max issues to check (newest first). |
| `--json` | off | Machine-readable output. |
| `--only` | all | `free`, `stale` or `claimed`. |
| `--classifier` | `auto` | `auto` uses an LLM if an API key is set, else the pattern classifier. `patterns` or `llm` to force one. |
| `--stale-days` | 14 | A claim comment older than this, with no open PR, is stale ([why 14](#why-14-days)). |
| `--assign-stale-days` | 30 | An assignment older than this, with no open PR, is stale. |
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
│       │         │                              │ 1 'is this still open?'     │
│       │         │                              │ question(s)                 │
│  5899 │ FREE    │ Flesh out the SymPy Papers   │ no assignee, open PR or     │
│       │         │ wiki page                    │ claim comment               │
└───────┴─────────┴──────────────────────────────┴─────────────────────────────┘
5 free  ·  24 stale  ·  15 claimed  (of 44 open labelled issues)
```

Full outputs from real scans (1 Dec 2026) are in [`examples/`](examples/).

| Repo | Labels auto-detected | Free | Stale | Claimed |
|---|---|---:|---:|---:|
| scikit-learn/scikit-learn | `Easy`, `good first issue` | 0 | 0 | 1 |
| sympy/sympy | `Easy to Fix`, `good first issue` | 5 | 24 | 15 |
| matplotlib/matplotlib | `Difficulty: Easy`, `🌱 Good first issue` | 0 | 9 | 1 |
| fastapi/fastapi | `good first issue` | 0 open issues | | |

## How verdicts are decided

For each issue, one GraphQL request per page of 25 issues pulls the assignees, the
`closedByPullRequestsReferences` (the "Development" sidebar), the timeline's cross-reference,
connected and assigned events, and the last 30 comments. Then the checks run strongest first:

1. **Claimed: open PR.** A PR in the same repo that links or mentions the issue, is open, and had
   activity in the last 90 days.
2. **Claimed: assignee.** Someone assigned in the last 30 days (or with no assignment date).
3. **Claimed: claim comment.** In the last 14 days, someone claimed it ("can I work on this?",
   `/assigntome`, "Working on `X`", "PR incoming", "I'd like to give it a try"), or a maintainer
   gave it to someone ("@x it's all yours", "go ahead"). If that person later says "no time
   anymore, feel free to take over", their claim is dropped. See
   [how claims are detected](#how-claims-are-detected).
4. **Stale.** There's an open PR that's been quiet for 90+ days, a claim comment older than 14 days,
   or an assignment older than 30 days, with no open PR. Probably free again, but say hi on the
   issue first.
5. **Free.** None of the above. "Is this still open?" questions don't count as claims, but they
   show up as a note.

Bots are ignored. Quoted replies and code blocks in comments are not read as claims. PRs in other
repos that mention the issue don't count as claims. Closed PRs, merged PRs (the issue may be partly
fixed) and "N people asked to work on it" show up as notes under the reason.

## How claims are detected

The first version used a dozen hand-written keywords. To find out what people really write, I
downloaded **15,913 comments from 1,606 beginner-labelled issues** (open and closed) in 11 repos:
scikit-learn, SymPy, Matplotlib, Transformers, Datasets, LangChain, NumPy, PyTorch, FastAPI, VS Code
and React. Then I mined the phrasing of people who went on to open a PR for the issue. Method,
data and caveats are in [`research/`](research/README.md).

`PatternClassifier` (`src/dibs/patterns.py`) labels each comment as one of these:

| Category | What it catches | Real examples |
|---|---|---|
| **command** | Bot/slash commands | [`/assigntome`](https://github.com/pytorch/pytorch/issues/182512#issuecomment-4381405240) (PyTorch), [`#self-assign`](https://github.com/huggingface/datasets/issues/5132#issuecomment-1284766004) (Datasets), [`.take`](https://github.com/huggingface/transformers/issues/33290#issuecomment-2463314697), [`take`](https://github.com/scikit-learn/scikit-learn/issues/19010#issuecomment-745413534) (scikit-learn sprints) |
| **ask** | Asking permission | ["Can I work on api/animation?"](https://github.com/matplotlib/matplotlib/issues/26862#issuecomment-1818001301), ["I'd like to submit a PR… Could you assign it to me?"](https://github.com/langchain-ai/langchain/issues/34786#issuecomment-3762472671), "Mind if I fix this one?" |
| **declaration** | Saying they're on it | ["Working on \`feature_extraction.image.grid_to_graph\`"](https://github.com/scikit-learn/scikit-learn/issues/24862#issuecomment-1310336360), ["I'm working on it."](https://github.com/microsoft/vscode/issues/186682#issuecomment-1641399184), "claiming \`funnel\` 🙋", "I working on this issue first." |
| **progress** | A PR or fix announced | ["Created a PR fixing it"](https://github.com/microsoft/vscode/issues/163864#issuecomment-1285030695), ["Opened a pull request on this issue"](https://github.com/matplotlib/matplotlib/issues/23817#issuecomment-1255316343), "Should be opening a PR on this soon." |
| **soft intent** | Wanting to help | ["I would like to work on this issue. @asmeurer pls let me know…"](https://github.com/sympy/sympy/issues/14718#issuecomment-399011272), "I'd like to try my hand at this", "happy to give this a stab" |
| **question + intent** | Availability question with a stated wish | ["Hey, is this issue open? I would like to contribute :)"](https://github.com/pytorch/pytorch/issues/61210#issuecomment-1212792669) |
| question only | Not a claim | ["@zou3519 Is this open to work?"](https://github.com/pytorch/pytorch/issues/115992#issuecomment-2716112958), "any update?" |
| grant | A maintainer handing it over (the claim goes to the @mentioned person, or else to the latest asker) | ["Go for it, @adam2392. :+1:"](https://github.com/scikit-learn/scikit-learn/issues/24875#issuecomment-1410566194), ["No not yet, you can take it up!"](https://github.com/huggingface/transformers/issues/27205#issuecomment-1825676844) |
| release | Giving it back | ["I'm a bit busy recently, so I'll leave this chance to someone else."](https://github.com/matplotlib/matplotlib/issues/21959#issuecomment-994834926), [`/unassign @PyDevC`](https://github.com/pytorch/pytorch/issues/182479#issuecomment-4408662122) |

Releases are checked first, then grants, then claims, then questions. Grants need a maintainer
(`OWNER`/`MEMBER`/`COLLABORATOR`), except for unmistakable wording like "it's all yours". A
maintainer's "happy to help" is an offer of guidance, not a claim.

### Evaluation

Patterns were written from 6 repos only. The other 5 (scikit-learn, NumPy, FastAPI, VS Code, React)
were held out. I hand-labelled 200 of their comments; 103 of them are claims.

| Classifier | Precision | Recall | F1 |
|---|---:|---:|---:|
| keyword baseline (first prototype) | 0.94 | 0.33 | 0.49 |
| **patterns (shipped in 0.1.0)** | **0.97** | **0.87** | **0.92** |

On the 120 randomly drawn comments in that set, the old classifier scored P 0.92 / R 0.32 and the
new one P 0.97 / R 0.84. There's also a check with no hand labels: among the 660 held-out comments
whose authors went on to open a linked PR, the new classifier recognises **77%** as claims, against
**30%** for the old one. The old keywords missed about two-thirds of real claims. Reproduce with
`python research/evaluate.py`. The [research notes](research/README.md#honesty-notes) cover
the caveats, including that I labelled the data myself.

### What the data says

- **"Is this still open?" is not a claim.** Only **4%** of people who only asked opened a PR.
  Add "…I'd like to work on it" and it rises to **16%**.
- **Claims are cheap.** Only **39%** of claimants ever open a linked PR. Saying it converts
  better (declarations 62%, `/assign`-style commands 64%) than asking (30%) or offering (34%).
- **Collisions are common.** In **38%** of claimed issues, a second person claimed within 30 days
  of the first.
- **Maintainer grants** ("go ahead @x") led to a PR **37%** of the time. Assignments: 27%.

#### Why 14 days

When a claim turns into a PR, it happens fast: median 0.3 days, p90 9 days, **p95 14 days**.
After 14 quiet days, only **3.3%** of claimants still open a PR; after 30 days, 1.2%. So dibs calls
a claim comment stale after 14 days (`--stale-days`). Assignments have a longer tail (p90 19 days),
so they keep 30.

### Pluggable classifiers

- **`PatternClassifier`**: offline and always available. It's the default.
- **`LLMClassifier`**: sends all of an issue's comments in one call to OpenAI (`OPENAI_API_KEY`,
  default `gpt-4o-mini`) or Anthropic (`ANTHROPIC_API_KEY`, default `claude-3-5-haiku-latest`), and
  gets back the same five labels plus a grant target. Users bring their own key; override the
  model with `DIBS_LLM_MODEL`. If the call fails, that issue falls back to the patterns. It hasn't
  been run against a real API yet.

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
git clone https://github.com/sujairibrahim/dibs && cd dibs
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pre-commit install   # ruff, ruff-format and file hygiene on every commit

pytest --cov         # offline: fixtures + one recorded GraphQL response, no network
ruff check . && ruff format --check .
mypy
```

CI runs the same checks on Python 3.10–3.13 for every push and pull request. See
[CONTRIBUTING.md](CONTRIBUTING.md) for the workflow, commit style and how to add claim patterns.

```
src/dibs/
  cli.py       typer CLI and rich table
  github.py    GraphQL query, label auto-detection, response parsing
  patterns.py  claim / release / grant / question patterns
  classify.py  pattern and LLM claim classifiers
  verdict.py   Free / Claimed / Stale rules and reasons
  scan.py      fetch + decide + sort
  cache.py     SQLite TTL cache
  models.py    dataclasses
research/     corpus builder, hand-labelled eval set, evaluation and analysis scripts
```

## Roadmap

- **LLM vs. patterns:** run `LLMClassifier` on the same held-out set and add it to the table.
  Add a second labeller for an agreement score.
- **Umbrella issues:** many "good first issues" are checklists ("I'll take `bart`"). A claim
  there covers one item, not the whole issue.
- **v2: skill matching.** Read a user's GitHub profile (languages, repos) and rank free issues
  by fit, with a one-line "why this suits you".
- **Multi-repo / org / language search**, e.g. `dibs scan --lang python`.
- **Small web UI** on top of the JSON output.
- Read more than the last 30 comments on very long threads, and spot "not actionable" maintainer
  comments.

## Contributing

Contributions are welcome: bug reports, wrong verdicts (there's an issue template for those),
new claim patterns with evidence, and code. Start with [CONTRIBUTING.md](CONTRIBUTING.md). This
project follows the [Contributor Covenant](CODE_OF_CONDUCT.md). For security problems, see
[SECURITY.md](SECURITY.md); for questions, see [SUPPORT.md](SUPPORT.md).

## License

[MIT](LICENSE)
