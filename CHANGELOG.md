# Changelog

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions
follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.1.5] - 2026-12-31

### Changed

- **The four APIs form one group in Kiri.** They share the Compose project `apis`; this one is its
  `auth` service, with its own network on the Mac. The container keeps the name `ilusia-auth-api`.
  The start scripts build the image, remove the container of the old project once, and start it
  ignoring the other APIs as orphans. Never use `--remove-orphans`: it would remove the others.

## [1.1.4] - 2026-12-24

### Changed

- **Dependencies:** FastAPI 0.168.4 and Uvicorn 0.58.0; for development, httpx2 2.18.2 and Ruff
  0.17.8. `requirements.lock` is written again with `scripts/lock.sh`.
- **CI actions updated.** `actions/checkout` v5 → v7 and `actions/setup-python` v6 → v7.

## [1.1.3] - 2026-12-22

### Fixed

- **Dependabot proposes updates again.** Its proposals went to `develop`, a branch this repository
  no longer has, so none arrived; they now go to `main`, and CI runs on pushes to `main` only.
  CONTRIBUTING says `main` is the only long-lived branch, as it is, and explains that
  Dependabot's pip pull requests need `scripts/lock.sh` on their branch before CI passes, since
  Dependabot does not update the lock.

## [1.1.2] - 2026-12-21

### Security

- **Every package is locked and audited.** `requirements.lock` lists every package the API needs,
  the packages they need included, at an exact version and with the hashes of their files; the
  container installs only those, and refuses a file whose hash does not match. CI looks for known
  vulnerabilities in them on every change and every Monday (`pip-audit`). After changing
  `requirements.txt`, `scripts/lock.sh` writes the lock again.

### Added

- **Requests and responses in the README.** An example of what each route receives and answers,
  errors included, so the API can be understood and checked by hand without reading the code.

## [1.1.1] - 2026-12-18

### Security

- **Permissions that are not valid allow nothing.** An employee whose saved permissions could not
  be read, such as an unknown section or level, was given every section, as an administrator. Now
  they are given none, and the app shows them no section. Users without permissions saved, from
  before they existed, still have every section, as before.

### Added

- **Tests of keeping the users and sessions.** They run the code that talks to MongoDB on one in
  memory: the indexes, user names already taken, counting the active administrators, and closing
  a user's sessions except the one in use.

### Changed

- **Two password tests no longer compare a call with itself,** as SonarQube pointed out: different
  session tokens must have different hashes.

## [1.1.0] - 2026-12-14

### Added

- **What each employee may do in each section of Ilusia.** `POST /api/users` and
  `PATCH /api/users/{id}` take `permissions`, with the same sections, levels and checks as the
  Ilusia service (1.6.0): `none`, `view` or `edit` for each section, kept complete in the user's
  document, and refused with `invalid-permissions` when not valid. Every user it returns has them:
  everything for an administrator, and for users from before, until someone chooses for them.

## [1.0.0] - 2026-12-14

### Added

- **Signing in and the users of Ilusia, as a separate service.** `/api/login`, `/api/logout`,
  `/api/session`, `/api/password` and `/api/users`, with the same answers, password hashes,
  session tokens, documents and rules as the Ilusia service (1.4.2), so the users and sessions it
  made keep working. The Ilusia service forwards those routes here when `AUTH_API_URL` is set.
- **Limits on wrong passwords** per user and device, per device and per user, counted before each
  password is checked. The device comes from `X-Forwarded-For`, believed only from
  `TRUSTED_PROXIES`.
- **Health check** at `/health`, a container that runs as a user without privileges, scripts to
  start it in Kiri on the Mac and on the server, and a CI workflow with the checks, the tests and
  the image build.

[Unreleased]: https://github.com/ilusCode/ilusia-auth-api/compare/v1.1.5...HEAD
[1.1.5]: https://github.com/ilusCode/ilusia-auth-api/compare/v1.1.4...v1.1.5
[1.1.4]: https://github.com/ilusCode/ilusia-auth-api/compare/v1.1.3...v1.1.4
[1.1.3]: https://github.com/ilusCode/ilusia-auth-api/compare/v1.1.2...v1.1.3
[1.1.2]: https://github.com/ilusCode/ilusia-auth-api/compare/v1.1.1...v1.1.2
[1.1.1]: https://github.com/ilusCode/ilusia-auth-api/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/ilusCode/ilusia-auth-api/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/ilusCode/ilusia-auth-api/releases/tag/v1.0.0
