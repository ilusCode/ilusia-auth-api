# Changelog

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions
follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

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
