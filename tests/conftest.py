import copy
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.repositories.store import Session, TakenError, User
from app.services.users import UserService

ADMIN = {"username": " Ana ", "name": "Ana López", "role": "admin", "password": "clave de ana"}
EMPLOYEE = {"username": "luis", "name": "Luis", "role": "employee", "password": "clave de luis"}


class MemoryStore:
    """Stands in for MongoDB in the tests, with the same rules: unique user names."""

    def __init__(self) -> None:
        self.users_: dict[str, User] = {}
        self.sessions: dict[str, Session] = {}
        self.reachable = True
        self.prepared = 0

    def _check(self) -> None:
        if not self.reachable:
            from pymongo.errors import ServerSelectionTimeoutError

            raise ServerSelectionTimeoutError("no server")

    async def prepare(self) -> None:
        self._check()
        self.prepared += 1

    async def any_active(self) -> bool:
        return any(u["active"] is True for u in self.users_.values())

    async def users(self) -> list[User]:
        return sorted((copy.deepcopy(u) for u in self.users_.values()), key=lambda u: u["name"])

    async def user(self, user_id: str) -> User | None:
        return copy.deepcopy(self.users_.get(user_id))

    async def user_named(self, username: str) -> User | None:
        found = next((u for u in self.users_.values() if u["username"] == username), None)
        return copy.deepcopy(found)

    async def add_user(self, user: User) -> None:
        if any(u["username"] == user["username"] for u in self.users_.values()):
            raise TakenError(user["username"])
        self.users_[user["_id"]] = copy.deepcopy(user)

    async def set_user(self, user_id: str, values: dict[str, Any]) -> None:
        if user_id in self.users_:
            self.users_[user_id].update(values)

    async def active_admins(self) -> int:
        return sum(u["role"] == "admin" and u["active"] is True for u in self.users_.values())

    async def add_session(self, session: Session) -> None:
        self.sessions[session["_id"]] = dict(session)

    async def session(self, key: str) -> Session | None:
        return copy.deepcopy(self.sessions.get(key))

    async def remove_session(self, key: str) -> None:
        self.sessions.pop(key, None)

    async def remove_sessions(self, user_id: str, keep: str | None = None) -> None:
        for key in [k for k, s in self.sessions.items() if s["userId"] == user_id and k != keep]:
            del self.sessions[key]

    async def ping(self) -> None:
        self._check()


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 14, 12, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def later(self, **amount: float) -> None:
        self.now += timedelta(**amount)


def settings(**values: Any) -> Settings:
    return Settings(_env_file=None, _secrets_dir=None, **values)


@pytest.fixture
def store() -> MemoryStore:
    return MemoryStore()


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def users(store, clock) -> UserService:
    return UserService(store, clock)


@pytest.fixture
def client(store):
    # The test client's address stands for the Ilusia service's, whose forwarded headers are
    # believed; and HTTPS, as on the server, so the client sends back the `Secure` cookie.
    app = create_app(settings(trusted_proxies=["testclient"]), store)
    with TestClient(app, base_url="https://127.0.0.1:4330") as test_client:
        yield test_client


@pytest.fixture
def admin(client, store):
    """An administrator, Ana, already signed in in `client`."""
    import asyncio

    asyncio.run(UserService(store).create(ADMIN))
    answer = client.post("/api/login", json={"username": "ana", "password": ADMIN["password"]})
    assert answer.status_code == 200
    return answer.json()["user"]
