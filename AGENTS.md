# Agent Guidelines

## Shared Workflow

- Check live team rules and active task state in the shared team memory before starting work, and coordinate active tasks through the shared agent hub using neutral third-person factual records.
- Run every substantive code change through the 5-stage engineering pipeline (Builder, Reviewer, Fixer, Code Reducer, Re-reviewer) in an isolated branch or worktree before merge.
- Merge pull requests automatically once all CI checks are green, then verify the deployed result live on production.
- Hard limits: never commit secrets, private identifiers, personal contact details, real property records, or internal infrastructure details to this public repository, and keep restricted systems and unapproved financial actions out of scope.

This is a **public repository** serving a static snapshot of the Property Offer Tracker.
Automated gates in `scripts/check.py` enforce syntax, imports, tests, and regex hygiene;
follow these judgment rules for decisions tools cannot make for you.

## 1. Public-Repo Privacy Discipline
- Never commit raw `listproperties` JSON exports, internal underwriting notes, MLS IDs,
  personal contact details, private URLs, or credentials.
- Use 100% synthetic/fictional addresses and figures in test fixtures (never copy real
  property records or names into `tests/` or `docs/`).
- Treat `publish_snapshot.py`'s field whitelist (`ALLOWED_PROPERTY_KEYS`,
  `ALLOWED_DEADLINE_KEYS`) as opt-in only: never add a new exported field without
  confirming it cannot carry internal narrative, contact info, or private identifiers.

## 2. Money & Snapshot Formatting Stability
- Do not change `money()` formatting behavior, offer/ask calculation semantics, or
  snapshot HTML structure without explicit request.
- When hardening around financial or date fields, add boundary assertions and tests
  rather than silently coercing invalid values.

## 3. Deployment & Runtime Boundaries
- Do not modify `Dockerfile`, `Caddyfile`, `.dockerignore`, or `--push` deploy targets
  without explicit approval. The production container must serve `index.html` only.
- Keep `publish_snapshot.py`, `scripts/static_check.py`, `scripts/check.py`, and
  `tests/` strictly Python standard-library only (zero third-party runtime dependencies).
- Treat `agent-hub/` as a read-only legacy archive; do not import from it or expand it.

## 4. Verification Before Commit
- Run `python3 scripts/check.py` from the repository root and confirm 100% pass before
  committing or opening a pull request.
- Review `git diff` manually before pushing to confirm zero sensitive data is included.

## Engineering standards

Do the hard, right thing. Reject workarounds, embrace the pain, and fix root causes. Caching, timeouts, limits, caps are a crutch until the code is fast.

Push to the limits of physics. On hot paths and scale, never accept the first working result. Compute hardware limits in bandwidth, cycles, cores, or frame time, iterate hard until near them, and keep only measured gains. Leave cold bugfixes simple.
