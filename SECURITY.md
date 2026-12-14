# Security policy

## Supported versions

Only the latest version gets fixes.

## Reporting a problem

Do not open a public issue. Report it privately with
[Report a vulnerability](https://github.com/ilusCode/ilusia-auth-api/security/advisories/new),
with the steps to reproduce it and the version or commit.

You will get an answer within 7 days. Once it is fixed, it is published in the CHANGELOG and,
if you want, with credit to you.

## How the sign-in API is meant to run

- Only the Ilusia service, on the same computer, should reach it. It listens on `127.0.0.1` only,
  never on the network or the open internet. It believes `X-Forwarded-For` and
  `X-Forwarded-Proto` only from `TRUSTED_PROXIES`, the Ilusia service's address.
- It only answers to the host names in `ALLOWED_HOSTS`, the API docs are off by default, and it
  does not log the request lines.
- Passwords are stored only as scrypt hashes with a random salt, and sessions only as the SHA-256
  of their token, so a copy of the database signs nobody in. The session cookie is `HttpOnly`,
  `SameSite=Strict` and, over HTTPS, `Secure`.
- Wrong passwords are limited per user and device, per device and per user, counted before each
  password is checked; at most four hashes run at once.
- Managing users needs an administrator's session, checked here too, not only by the Ilusia
  service. There is always an active administrator.
- `MONGODB_URI` is read from Infisical when the API starts. The Infisical keys reach the container
  as Docker secrets, never in the image or in the repository.
- The container runs as a user without privileges, with all capabilities dropped.

See [Rules](README.md#rules) and [Settings](README.md#settings) for the details.
