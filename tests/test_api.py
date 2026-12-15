from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import ADMIN, EMPLOYEE, MemoryStore, settings


def test_signs_in_sets_the_cookie_and_signs_out(client, store):
    assert client.get("/api/session").json() == {"error": "Sign in first.", "setup": True}
    import asyncio

    from app.services.users import UserService

    asyncio.run(UserService(store).create(ADMIN))
    assert client.get("/api/session").json()["setup"] is False

    answer = client.post("/api/login", json={"username": "ana", "password": ADMIN["password"]})
    assert answer.status_code == 200
    assert answer.json()["user"]["username"] == "ana"
    cookie = answer.headers["set-cookie"]
    assert cookie.startswith("ilusia_session=")
    assert "HttpOnly" in cookie
    assert "Secure" in cookie
    assert "SameSite=Strict" in cookie
    assert "Max-Age=2592000" in cookie
    assert answer.headers["cache-control"] == "no-store"

    assert client.get("/api/session").json()["user"]["name"] == "Ana López"
    out = client.post("/api/logout", json={})
    assert out.json() == {"user": None}
    assert "Max-Age=0" in out.headers["set-cookie"]
    assert client.get("/api/session").status_code == 401


def test_wrong_passwords_and_the_limit(client, admin):
    client.cookies.clear()
    wrong = {"username": "ana", "password": "mala clave"}
    for _ in range(5):
        answer = client.post("/api/login", json=wrong)
        assert answer.json() == {"error": "Wrong user name or password."}
        assert answer.status_code == 401
    blocked = client.post("/api/login", json={"username": "ana", "password": ADMIN["password"]})
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0
    # Another device is not affected.
    other = client.post(
        "/api/login",
        json={"username": "ana", "password": ADMIN["password"]},
        headers={"X-Forwarded-For": "100.64.0.7"},
    )
    assert other.status_code == 200


def test_plain_http_on_the_mac_gets_a_cookie_without_secure(client, admin):
    answer = client.post(
        "/api/login",
        json={"username": "ana", "password": ADMIN["password"]},
        headers={"X-Forwarded-Proto": "http"},
    )
    assert "Secure" not in answer.headers["set-cookie"]


def test_forwarded_headers_are_only_believed_from_the_ilusia_service(store):
    app = create_app(settings(trusted_proxies=["10.9.9.9"]), store)
    with TestClient(app, base_url="http://127.0.0.1:4330") as client:
        import asyncio

        from app.services.users import UserService

        asyncio.run(UserService(store).create(ADMIN))
        login = {"username": "ana", "password": ADMIN["password"]}
        answer = client.post("/api/login", json=login, headers={"X-Forwarded-Proto": "http"})
        assert "Secure" in answer.headers["set-cookie"]
        client.cookies.clear()
        bad = {"username": "ana", "password": "mala clave"}
        for i in range(5):
            client.post("/api/login", json=bad, headers={"X-Forwarded-For": f"10.0.0.{i}"})
        # The made-up addresses were not believed: all were the same device.
        assert client.post("/api/login", json=login).status_code == 429


def test_manages_users_only_as_administrator(client, admin, store):
    listed = client.get("/api/users").json()["users"]
    assert [u["username"] for u in listed] == ["ana"]
    created = client.post("/api/users", json=EMPLOYEE)
    assert created.status_code == 201
    luis = created.json()["user"]
    assert "passwordHash" not in luis
    taken = client.post("/api/users", json=EMPLOYEE)
    assert taken.status_code == 400
    assert taken.json()["code"] == "taken"
    changed = client.patch(f"/api/users/{luis['id']}", json={"name": "Luis P."})
    assert changed.json()["user"]["name"] == "Luis P."
    limited = client.patch(f"/api/users/{luis['id']}", json={"permissions": {"cash": "view"}})
    assert limited.json()["user"]["permissions"]["cash"] == "view"
    refused = client.patch(f"/api/users/{luis['id']}", json={"permissions": {"cash": "all"}})
    assert refused.status_code == 400
    assert refused.json()["code"] == "invalid-permissions"
    assert client.patch(f"/api/users/{admin['id']}", json={"active": False}).json()["code"] == (
        "self"
    )
    assert client.patch("/api/users/nadie", json={}).json()["code"] == "not-found"
    assert client.patch("/api/users", json={}).status_code == 404

    client.cookies.clear()
    client.post("/api/login", json={"username": "luis", "password": EMPLOYEE["password"]})
    assert client.get("/api/session").json()["user"]["permissions"]["cash"] == "view"
    forbidden = client.get("/api/users")
    assert forbidden.status_code == 403
    assert forbidden.json() == {"error": "Only an administrator can do this."}
    assert client.post("/api/users", json=EMPLOYEE).status_code == 403

    client.cookies.clear()
    assert client.get("/api/users").json() == {"error": "Sign in first."}


def test_changes_one_own_password(client, admin):
    assert (
        client.post("/api/password", json={"current": "mala", "password": "x" * 9}).json()["code"]
        == "wrong-password"
    )
    answer = client.post(
        "/api/password", json={"current": ADMIN["password"], "password": "nueva clave larga"}
    )
    assert answer.json() == {"changed": True}
    assert client.get("/api/session").status_code == 200
    client.cookies.clear()
    assert client.post("/api/password", json={}).status_code == 401


def test_answers_errors_as_the_node_service_does(client, admin):
    assert client.post("/api/login", content=b"{}").json() == {
        "error": "The content type is not valid."
    }
    not_json = client.post(
        "/api/login", content=b"nope", headers={"Content-Type": "application/json"}
    )
    assert not_json.json() == {"error": "The content is not JSON."}
    too_large = client.post(
        "/api/login",
        content=b'{"username": "' + b"a" * 5000 + b'"}',
        headers={"Content-Type": "application/json"},
    )
    assert too_large.json() == {"error": "The content is too large."}
    assert client.post("/api/login", json=[1, 2]).status_code == 401
    empty = client.post("/api/login", content=b"", headers={"Content-Type": "application/json"})
    assert empty.json() == {"error": "The content is not JSON."}
    # `null` reads as no fields, as `JSON.parse(...) ?? {}` does.
    null = client.post("/api/login", content=b"null", headers={"Content-Type": "application/json"})
    assert null.status_code == 401
    # Signing out does not read the body, only its type.
    out = client.post(
        "/api/logout", content=b"nope" * 2000, headers={"Content-Type": "application/json"}
    )
    assert out.json() == {"user": None}
    assert client.post("/api/logout", content=b"").status_code == 400
    assert client.get("/api/other").json() == {"error": "Not found."}
    assert client.get("/api/login").json() == {"error": "Not found."}


def test_answers_only_to_this_computer(client):
    assert client.get("/api/session", headers={"Host": "evil.example"}).status_code == 400


def test_health_and_a_database_that_fails(client, store):
    assert client.get("/health").json() == {"status": "ok"}
    store.reachable = False
    answer = client.get("/health")
    assert answer.status_code == 503
    assert answer.json() == {"error": "The database could not be used."}


def test_starts_even_if_the_database_is_not_ready():
    store = MemoryStore()
    store.reachable = False
    with TestClient(create_app(settings(), store), base_url="http://127.0.0.1:4330") as client:
        assert client.get("/health").status_code == 503


def test_no_docs_unless_asked(client, store):
    assert client.get("/docs").status_code == 404
    app = create_app(settings(enable_docs=True), store)
    with TestClient(app, base_url="http://127.0.0.1:4330") as docs:
        assert docs.get("/openapi.json").status_code == 200
