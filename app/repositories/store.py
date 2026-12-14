"""
The `users` and `sessions` collections in MongoDB, with the same documents and indexes as the
Ilusia service (ilusia_sales_manager/server/users.mjs), so both can work on them at once.

- users: `{_id, username, name, role, active, passwordHash, createdAt, updatedAt?}`
- sessions: `{_id: sha256(token), userId, createdAt, expiresAt}`; MongoDB deletes them once expired.
"""

from datetime import UTC, datetime
from typing import Any, Protocol

from pymongo import ASCENDING
from pymongo.errors import DuplicateKeyError

type User = dict[str, Any]
type Session = dict[str, Any]


class TakenError(RuntimeError):
    """There is already a user with that name."""


class Store(Protocol):
    async def prepare(self) -> None: ...

    async def any_active(self) -> bool: ...

    async def users(self) -> list[User]: ...

    async def user(self, user_id: str) -> User | None: ...

    async def user_named(self, username: str) -> User | None: ...

    async def add_user(self, user: User) -> None: ...

    async def set_user(self, user_id: str, values: dict[str, Any]) -> None: ...

    async def active_admins(self) -> int: ...

    async def add_session(self, session: Session) -> None: ...

    async def session(self, key: str) -> Session | None: ...

    async def remove_session(self, key: str) -> None: ...

    async def remove_sessions(self, user_id: str, keep: str | None = None) -> None: ...

    async def ping(self) -> None: ...


class MongoStore:
    def __init__(self, database: Any) -> None:
        self._database = database
        self._users = database["users"]
        self._sessions = database["sessions"]

    async def prepare(self) -> None:
        """Unique user names, and sessions that MongoDB deletes on their own once expired."""
        await self._users.create_index([("username", ASCENDING)], unique=True)
        await self._sessions.create_index([("expiresAt", ASCENDING)], expireAfterSeconds=0)
        await self._sessions.create_index([("userId", ASCENDING)])

    async def any_active(self) -> bool:
        return await self._users.count_documents({"active": True}, limit=1) > 0

    async def users(self) -> list[User]:
        return await self._users.find().sort("name", ASCENDING).to_list()

    async def user(self, user_id: str) -> User | None:
        return await self._users.find_one({"_id": user_id})

    async def user_named(self, username: str) -> User | None:
        return await self._users.find_one({"username": username})

    async def add_user(self, user: User) -> None:
        try:
            await self._users.insert_one(user)
        except DuplicateKeyError:
            raise TakenError(user["username"]) from None

    async def set_user(self, user_id: str, values: dict[str, Any]) -> None:
        await self._users.update_one({"_id": user_id}, {"$set": values})

    async def active_admins(self) -> int:
        return await self._users.count_documents({"role": "admin", "active": True})

    async def add_session(self, session: Session) -> None:
        await self._sessions.insert_one(session)

    async def session(self, key: str) -> Session | None:
        return await self._sessions.find_one({"_id": key})

    async def remove_session(self, key: str) -> None:
        await self._sessions.delete_one({"_id": key})

    async def remove_sessions(self, user_id: str, keep: str | None = None) -> None:
        query: dict[str, Any] = {"userId": user_id}
        if keep is not None:
            query["_id"] = {"$ne": keep}
        await self._sessions.delete_many(query)

    async def ping(self) -> None:
        await self._database.client.admin.command("ping")


def as_utc(moment: datetime) -> datetime:
    """MongoDB keeps dates in UTC; read without a zone, they are UTC."""
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)
