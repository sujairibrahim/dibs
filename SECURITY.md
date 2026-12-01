# Security Policy

## Supported versions

`dibs` is young; only the latest release gets security fixes.

| Version | Supported |
|---|---|
| 0.1.x (latest) | ✅ |
| older | ❌ |

## Reporting a vulnerability

**Please don't open a public issue for security problems.**

Report them privately through GitHub's private vulnerability reporting:
go to the [Security tab](https://github.com/sujairibrahim/dibs/security) and click
**Report a vulnerability** (or use [this link](https://github.com/sujairibrahim/dibs/security/advisories/new)).
Only the maintainer can see the report.

Please include what you found, how to reproduce it, and what an attacker could do with it.
You can expect an acknowledgement within 7 days. Once a fix is ready we'll publish a security
advisory and credit you, unless you'd rather stay anonymous.

## What's in scope

`dibs` reads a GitHub token (`GITHUB_TOKEN`, `GH_TOKEN` or `gh auth token`) and, if you set one,
an LLM API key (`OPENAI_API_KEY` or `ANTHROPIC_API_KEY`). It sends issue comments to the LLM
provider you chose and caches API responses in a local SQLite file. Things we especially want to
hear about:

- a token or API key being logged, cached, printed or sent anywhere it shouldn't go;
- issue content (comments, titles) being able to inject terminal escape sequences or otherwise
  affect your machine;
- problems with the dependencies we ship.

Prompt injection in issue comments that only changes a verdict is a correctness bug, not a
security issue; please report it as a [false verdict](https://github.com/sujairibrahim/dibs/issues/new?template=false_verdict.yml).
