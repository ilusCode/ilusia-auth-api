# Contributing

Thank you for helping with the sign-in API of Ilusia. This guide explains how the work is
organized.

## Branches

- `main` is the only long-lived branch, and what the server runs.
- Work on a short branch of your own and open the pull request to `main`.

## Getting started

See [Development](README.md#development). The tests use a store in memory and a fake Infisical, so
they need neither MongoDB nor keys. Never use the store's database for tests, and never sign in to
it with real users.

## Before opening a pull request

```sh
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/python -m pytest
```

The CI workflow runs the same checks, and builds the container image, on every push and pull
request.

## Conventions

- Code, comments, docs and the CHANGELOG are in English.
- The API must stay compatible with Ilusia's Node service (`server/auth.mjs` and
  `server/users.mjs`): the same routes and answers, the same password hashes and session tokens,
  the same `users` and `sessions` documents, and the same rules for users and wrong passwords. A
  change to those rules is made in both places.
- Errors answer `{"error": "..."}`, and the user rules add `code`.
- Small commits, each with one change and a message that says what it does.
- Each change adds a line to the `Unreleased` section of [CHANGELOG.md](CHANGELOG.md) and
  updates the [README](README.md) if it changes routes, rules or settings.
- Pin the versions in `requirements.txt` and `requirements-dev.txt`. After changing
  `requirements.txt`, run `scripts/lock.sh` and commit `requirements.lock` with it: the container
  installs only the lock, and CI fails if it lacks a version named in `requirements.txt`.
- Dependabot updates `requirements.txt` but not `requirements.lock`, so its pip pull requests fail
  CI until someone checks out their branch, runs `scripts/lock.sh` and pushes the lock to it. After
  that push Dependabot no longer rebases the branch, and `@dependabot recreate` would drop it.

## Labels

Each pull request gets one label, which puts it in a category of the release notes
([.github/release.yml](.github/release.yml)): `breaking-change`, `security`, `enhancement`, `bug`,
`documentation`, `dependencies` (Dependabot adds it), `maintenance` or `release`. Use
`skip-changelog` to leave a pull request out of the notes.

## What never goes in the repository

This repository is public. Do not commit `.env`, Infisical keys, connection strings, passwords,
session cookies, server names or addresses, or customer data.

## Reporting problems

Use the issue templates for bugs and ideas. Report security problems privately, as
[SECURITY.md](SECURITY.md) explains.

By contributing, you agree that your work is published under the [GPL-3.0 license](LICENSE),
and you follow the [Code of Conduct](CODE_OF_CONDUCT.md).
