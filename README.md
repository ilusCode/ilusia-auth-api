# Ilusia sign-in API

Signs people in to the Ilusia sales manager and manages its users, with FastAPI and MongoDB.

The Ilusia service (Node) forwards `/api/login`, `/api/logout`, `/api/session`, `/api/password`
and `/api/users` here when its `AUTH_API_URL` is set; the sign-in screen and the «Usuarios» (users)
screen keep calling the same routes. This API keeps the `users` and `sessions` collections in the
same format as the Node service (`server/auth.mjs` and `server/users.mjs` in Ilusia), so the users
and sessions made there keep working here, and the other way round. The Node service still checks
the session of every other request by reading `sessions` itself, so the data does not wait for
this API.

```mermaid
flowchart LR
  B["Browser"] --> N["Ilusia service (Node)<br/>127.0.0.1:4300"]
  N -- "/api/login, /api/logout, /api/session,<br/>/api/password, /api/users" --> A["Sign-in API (this)<br/>127.0.0.1:4330, in Kiri"]
  N -- "checks each session" --> M[("MongoDB<br/>users, sessions")]
  A --> M
  A -. "MONGODB_URI" .-> I["Infisical"]
```

## Routes

| Route                   | Who            | Answer                                                                                                         |
| ----------------------- | -------------- | -------------------------------------------------------------------------------------------------------------- |
| `POST /api/login`       | anyone         | `{username, password}` → `{user}` and the session cookie; `401` if wrong; `429` with `Retry-After` past the limit. |
| `POST /api/logout`      | anyone         | Ends this session and removes the cookie: `{user: null}`.                                                      |
| `GET /api/session`      | anyone         | `{user}`, or `401` with `setup: true` when there are no users yet.                                             |
| `POST /api/password`    | signed in      | `{current, password}` → `{changed: true}`. Ends the other sessions of that user.                               |
| `GET /api/users`        | administrators | `{users}`, by name, without password hashes.                                                                   |
| `POST /api/users`       | administrators | `{username, name, role, password, permissions?}` → `201 {user}`.                                               |
| `PATCH /api/users/{id}` | administrators | `{name?, role?, permissions?, active?, password?}` → `{user}`.                                                 |
| `GET /health`           | this computer  | `{status: "ok"}` when MongoDB can be used; the container's health check.                                       |

A user is `{id, username, name, role, active, permissions}`, with `role` `admin` or `employee`.
Errors answer `{"error": "..."}`, like the Node service, and the user rules add a `code` the
screens translate: `invalid-username`, `invalid-name`, `invalid-role`, `invalid-permissions`,
`invalid-password`, `taken`, `not-found`, `invalid-active`, `self`, `last-admin` and
`wrong-password`. `401` means signed out, `403` not an
administrator, and `503` that MongoDB cannot be used.

## Requests and responses

The API answers only on this computer; in normal use the browser calls the Ilusia service, which
forwards these routes here with the request's cookie. In the examples the user names, names and
passwords are made up, and `<token>` stands for the session token the cookie carries. Every `POST`
and `PATCH` sends `Content-Type: application/json`, even signing out, which has no body.

**Sign in:**

```http
POST /api/login HTTP/1.1
Host: 127.0.0.1:4330
Content-Type: application/json

{"username": "maria", "password": "example-password"}
```

```http
HTTP/1.1 200 OK
Content-Type: application/json
Set-Cookie: ilusia_session=<token>; Path=/; Max-Age=2592000; HttpOnly; Secure; SameSite=Strict

{
  "user": {
    "id": "0b7d5a8e-3c41-4a52-9f0e-2d6b1c9e7a14",
    "username": "maria",
    "name": "María López",
    "role": "employee",
    "active": true,
    "permissions": {
      "sales": "edit", "orders": "edit", "inventory": "view", "customers": "edit",
      "discounts": "view", "cash": "none", "reports": "none", "history": "view", "backups": "none"
    }
  }
}
```

A wrong user name or password is `401 {"error": "Wrong user name or password."}`, and too many of
them `429 {"error": "Too many attempts."}` with `Retry-After` in seconds.

**Who is signed in:**

```http
GET /api/session HTTP/1.1
Host: 127.0.0.1:4330
Cookie: ilusia_session=<token>
```

```http
HTTP/1.1 200 OK
Content-Type: application/json

{"user": {"id": "0b7d5a8e-3c41-4a52-9f0e-2d6b1c9e7a14", "username": "maria", ...}}
```

Without a valid session it is `401 {"error": "Sign in first.", "setup": false}`; `setup` is `true`
when there are no active users yet.

**Sign out:**

```http
POST /api/logout HTTP/1.1
Host: 127.0.0.1:4330
Content-Type: application/json
Cookie: ilusia_session=<token>
```

```http
HTTP/1.1 200 OK
Content-Type: application/json
Set-Cookie: ilusia_session=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Strict

{"user": null}
```

**Change one's own password:**

```http
POST /api/password HTTP/1.1
Host: 127.0.0.1:4330
Content-Type: application/json
Cookie: ilusia_session=<token>

{"current": "example-password", "password": "another-example-password"}
```

```http
HTTP/1.1 200 OK
Content-Type: application/json

{"changed": true}
```

A wrong current password is
`400 {"error": "The current password is not right.", "code": "wrong-password"}`.

**List the users** (administrators):

```http
GET /api/users HTTP/1.1
Host: 127.0.0.1:4330
Cookie: ilusia_session=<token>
```

```http
HTTP/1.1 200 OK
Content-Type: application/json

{"users": [{"id": "...", "username": "admin", "name": "Administrador", "role": "admin", ...}, ...]}
```

**Add a user** (administrators). `permissions` is optional; the sections left out get their highest
level:

```http
POST /api/users HTTP/1.1
Host: 127.0.0.1:4330
Content-Type: application/json
Cookie: ilusia_session=<token>

{
  "username": "pedro",
  "name": "Pedro Ruiz",
  "role": "employee",
  "password": "example-password",
  "permissions": {"cash": "none", "backups": "none", "reports": "none"}
}
```

```http
HTTP/1.1 201 Created
Content-Type: application/json

{
  "user": {
    "id": "9a3e1f60-5b2d-4c87-8e19-7f4d2a6c0b35",
    "username": "pedro",
    "name": "Pedro Ruiz",
    "role": "employee",
    "active": true,
    "permissions": {
      "sales": "edit", "orders": "edit", "inventory": "edit", "customers": "edit",
      "discounts": "edit", "cash": "none", "reports": "none", "history": "view", "backups": "none"
    }
  }
}
```

A user name already in use is
`400 {"error": "There is already a user with that name.", "code": "taken"}`.

**Change a user** (administrators), with only what changes; here, turning them off:

```http
PATCH /api/users/9a3e1f60-5b2d-4c87-8e19-7f4d2a6c0b35 HTTP/1.1
Host: 127.0.0.1:4330
Content-Type: application/json
Cookie: ilusia_session=<token>

{"active": false}
```

```http
HTTP/1.1 200 OK
Content-Type: application/json

{"user": {"id": "9a3e1f60-5b2d-4c87-8e19-7f4d2a6c0b35", "username": "pedro", "active": false, ...}}
```

An employee calling a users route gets `403 {"error": "Only an administrator can do this."}`.

**Health:**

```http
GET /health HTTP/1.1
Host: 127.0.0.1:4330
```

```http
HTTP/1.1 200 OK
Content-Type: application/json

{"status": "ok"}
```

In the examples, `...` marks fields left out to keep them short.

## Rules

- **Passwords:** 8 to 200 characters, counted as JavaScript counts them. Stored only as
  `scrypt$32768$8$1$<salt>$<hash>`, with a random salt, in base64url. A user name that does not
  exist takes as long as a wrong password.
- **Sessions:** a random 32-byte token in the `ilusia_session` cookie (`HttpOnly`,
  `SameSite=Strict`, and `Secure` unless the Ilusia service says the page uses plain HTTP). Only
  its SHA-256 is stored. They last 30 days; MongoDB deletes them once expired.
- **Wrong passwords:** each attempt counts before its password is checked, so attempts sent at once
  cannot slip past the limit; a right password takes it back. Within 15 minutes, it answers `429`
  after 5 failures for one user from one device, 20 from one device with any user names, or 50 for
  one user from all devices. The device is the last address in `X-Forwarded-For`, believed only
  from `TRUSTED_PROXIES`. The limits live in memory and restart with the API.
- **Users:** user names are 3 to 32 lower-case letters, digits, dots, hyphens or underscores, and
  never change; names have 1 to 60 characters. Nobody can turn themselves off or change their own
  role, and there is always an active administrator, checked again after saving so two
  administrators turning each other off at once undo both changes.
- **Permissions:** what an employee may do in each section of Ilusia, from least to most `none`,
  `view` or `edit`: `sales`, `orders`, `inventory`, `customers`, `discounts`, `cash` and `backups`
  have the three, `reports` and `history` only `none` and `view`. They are stored complete in the
  user's `permissions`; sections left out of a change keep their level, or the highest one, and an
  unknown section or level is `invalid-permissions`. A user always has them complete: an
  administrator, or a user without them saved, gets every section at its highest level, and a user
  whose saved ones are not valid gets every section at `none`. This API
  only keeps them; the Ilusia service refuses what they do not allow. Changing them does not end
  any session.
- **Ending sessions:** turning a user off, or changing their role or password, ends all of theirs;
  changing one's own password ends the others.
- **Requests** are read as the Node service reads them: only `application/json`, at most 4096
  bytes, and an empty or broken body is `400` «The content is not JSON.»; user names, names and
  passwords are trimmed, counted and cut as JavaScript does. Signing out does not read the body.
- Only requests addressed to `localhost` or `127.0.0.1` are served (`ALLOWED_HOSTS`), the API docs
  are off (`ENABLE_DOCS`) and the request lines are not logged.

## Settings

Environment variables, or Docker secrets in `/run/secrets` for the keys.

| Variable                  | Default                                  | Purpose                                                 |
| ------------------------- | ---------------------------------------- | ------------------------------------------------------- |
| `MONGODB_URI`             | (from Infisical)                         | The database, if given directly.                        |
| `INFISICAL_DOMAIN`        |                                          | The Infisical server where `MONGODB_URI` lives.         |
| `INFISICAL_PROJECT_ID`    |                                          | Ilusia's project, as in its `.infisical.yaml`.          |
| `INFISICAL_ENV`           | `dev`                                    | The environment.                                        |
| `INFISICAL_CLIENT_ID`     |                                          | Machine identity (secret).                              |
| `INFISICAL_CLIENT_SECRET` |                                          | Machine identity (secret).                              |
| `ALLOWED_HOSTS`           | `["localhost","127.0.0.1"]`              | Names it answers to.                                    |
| `TRUSTED_PROXIES`         | `["127.0.0.1","::1","::ffff:127.0.0.1"]` | Whose `X-Forwarded-For` and `-Proto` are believed; `*` for any. |
| `STARTUP_RETRY_SECONDS`   | `60`                                     | Wait before stopping when Infisical fails.              |
| `ENABLE_DOCS`             | `false`                                  | Interactive docs at `/docs`.                            |
| `UVICORN_HOST`            | `0.0.0.0` in the image                   | Where it listens; `127.0.0.1` on the server.            |
| `UVICORN_PORT`            | `4330` in the image                      | The port.                                               |

## Running it in Kiri, on the Mac

1. Copy `.env.example` to `.env` and set `INFISICAL_PROJECT_ID`.
2. Run `./scripts/up.sh`. It reads the Infisical keys from the Keychain entries the Ilusia app
   uses (`ilusia-infisical`) and passes them as compose secrets.
3. `docker ps` shows `ilusia-auth-api` as `(healthy)`, listening on `127.0.0.1:4330`.
4. In Ilusia, add `AUTH_API_URL=http://127.0.0.1:4330` to `local.env` and restart `npm start`.

Through the published port the requests reach the container from Kiri's network, so
`compose.yaml` sets `TRUSTED_PROXIES` to `*`: only this computer reaches that port.

## Running it on the server

Next to the Ilusia container, in `~/ilusia/auth-api`:

```sh
git clone -b main https://github.com/ilusCode/ilusia-auth-api.git ~/ilusia/auth-api
cd ~/ilusia/auth-api
printf 'INFISICAL_PROJECT_ID=...\nINFISICAL_ENV=dev\n' > .env
./scripts/up-server.sh
```

`scripts/up-server.sh` takes the keys from `~/ilusia/infisical.env`, the file of the Ilusia
container. `compose.server.yaml` uses the server's network, listens only on `127.0.0.1:4330` and
believes the forwarded headers only from `127.0.0.1` and `::1`. Then set `AUTH_API_URL:
http://127.0.0.1:4330` in Ilusia's `compose.yaml`.

The first administrator is still created with Ilusia's command (`npm run users -- add`, or inside
its container), which writes the same collections.

The four APIs share the Compose project `apis`, so Kiri shows them as one group; this one is the
`auth` service. The start scripts ignore the other three as orphans. Never run
`compose up` or `compose down` with `--remove-orphans`: it would remove the other APIs.

## Development

```sh
python3.14 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
.venv/bin/ruff check . && .venv/bin/ruff format --check .
MONGODB_URI=... .venv/bin/uvicorn app.main:app --port 4330 --reload
```

`requirements.txt` names the packages the API uses; `requirements.lock`, which the container
installs, pins them and every package they need, with their hashes. After changing
`requirements.txt`, run `scripts/lock.sh` and commit both. CI audits the lock with `pip-audit` on
every change and every Monday.

The tests use a store in memory and a fake Infisical, so they need neither MongoDB nor keys. They
also check hashes and tokens made by the Node service.

## Layout

```
app/
  main.py                 app factory, startup, error answers
  api/auth.py             /api/login, /api/logout, /api/session, /api/password
  api/users.py            /api/users
  api/health.py           /health
  api/http.py             JSON bodies, cookies and forwarded headers, as the Node service reads them
  api/dependencies.py     who is signed in, and administrators
  core/config.py          settings (environment and Docker secrets)
  core/infisical.py       reads MONGODB_URI from Infisical
  core/passwords.py       scrypt hashes and session tokens, in the Node service's format
  core/limits.py          limits on wrong passwords
  services/users.py       rules: users, roles, sessions
  services/permissions.py what each employee may do, as the Node service checks it
  repositories/store.py   MongoDB: users and sessions
tests/
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and the [CHANGELOG](CHANGELOG.md). Report security problems
privately, as [SECURITY.md](SECURITY.md) explains. Everyone follows the
[Code of Conduct](CODE_OF_CONDUCT.md).

## License

[GPL-3.0](LICENSE), the same as Ilusia.
