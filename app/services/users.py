"""
The people who use Ilusia and their sessions, with the same rules as the Ilusia service
(ilusia_sales_manager/server/users.mjs):

- An administrator can do everything, including managing the users and restoring backups.
- An employee can do what their permissions allow in each section (see permissions.py); without
  permissions saved, everything else.
- Nobody can turn themselves off or change their own role, and there is always one active
  administrator.
- Turning a user off, or changing their role or password, signs them out everywhere.
"""

import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.js import js_length, js_trim
from app.core.passwords import (
    NO_PASSWORD,
    hash_password,
    new_token,
    token_hash,
    valid_password,
    verify_password,
)
from app.repositories.store import Store, TakenError, User, as_utc
from app.services.permissions import checked_permissions, permissions_of

ROLES = ("admin", "employee")
USERNAME = re.compile(r"[a-z0-9._-]{3,32}")
MAX_NAME = 60
SESSION_DAYS = 30


class UserError(Exception):
    """Something asked of the users is not valid; `code` says what, for the screens."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class SignedIn:
    """Who is signed in with a session, and its token."""

    user: dict[str, Any]
    token: str


def normalize_username(username: object) -> str:
    """The user name as it is stored: without spaces and in lower case."""
    return js_trim(username).lower() if isinstance(username, str) else ""


def public_user(user: User) -> dict[str, Any]:
    """What the screens get of a user: never the password hash."""
    return {
        "id": user["_id"],
        "username": user["username"],
        "name": user["name"],
        "role": user["role"],
        "active": user["active"],
        "permissions": permissions_of(user),
    }


def _check_name(name: object) -> str:
    trimmed = js_trim(name) if isinstance(name, str) else ""
    if not trimmed or js_length(trimmed) > MAX_NAME:
        raise UserError("invalid-name", "The name must have between 1 and 60 characters.")
    return trimmed


def _check_role(role: object) -> str:
    if role not in ROLES:
        raise UserError("invalid-role", "The role is not valid.")
    return str(role)


def _check_permissions(permissions: object, current: object = None) -> dict[str, str]:
    checked = checked_permissions(permissions, current)
    if checked is None:
        raise UserError("invalid-permissions", "The permissions are not valid.")
    return checked


async def _checked_hash(password: object) -> str:
    if not valid_password(password):
        raise UserError("invalid-password", "The password must have at least 8 characters.")
    return await hash_password(str(password))


def leaves_no_admin(users: list[User], user_id: str, changes: dict[str, Any]) -> bool:
    """Whether a change leaves the store without any active administrator."""
    after = [{**u, **changes} if u["_id"] == user_id else u for u in users]
    return not any(u.get("role") == "admin" and u.get("active") for u in after)


class UserService:
    def __init__(self, store: Store, now: Callable[[], datetime] | None = None) -> None:
        self._store = store
        self._now = now or (lambda: datetime.now(UTC))

    async def prepare(self) -> None:
        await self._store.prepare()

    async def exist(self) -> bool:
        """Whether anyone can sign in; until then the first administrator must be created."""
        return await self._store.any_active()

    async def list(self) -> list[dict[str, Any]]:
        return [public_user(u) for u in await self._store.users()]

    async def create(self, values: dict[str, Any]) -> dict[str, Any]:
        user: User = {
            "_id": str(uuid.uuid4()),
            "username": normalize_username(values.get("username")),
            "name": _check_name(values.get("name")),
            "role": _check_role(values.get("role")),
            "active": True,
            "permissions": _check_permissions(
                {} if values.get("permissions") is None else values.get("permissions")
            ),
            "passwordHash": None,
            "createdAt": self._now(),
        }
        if not USERNAME.fullmatch(user["username"]):
            raise UserError(
                "invalid-username",
                "The user name must have 3 to 32 letters, digits, dots, hyphens or underscores.",
            )
        user["passwordHash"] = await _checked_hash(values.get("password"))
        try:
            await self._store.add_user(user)
        except TakenError:
            raise UserError("taken", "There is already a user with that name.") from None
        return public_user(user)

    async def update(
        self, user_id: str, changes: dict[str, Any], actor: dict[str, Any]
    ) -> dict[str, Any]:
        """
        Changes the name, role, permissions, whether it is active, or the password of a user.
        Administrators
        cannot change their own role or deactivate themselves.
        """
        current = await self._store.user(user_id)
        if current is None:
            raise UserError("not-found", "The user does not exist.")
        update: dict[str, Any] = {}
        # A field sent, even as null, is checked; one left out is not changed.
        if "name" in changes:
            update["name"] = _check_name(changes["name"])
        if "role" in changes and changes["role"] != current["role"]:
            update["role"] = _check_role(changes["role"])
        if "active" in changes:
            # Compared as JavaScript's `!==` does: 1 is not `true`.
            if not isinstance(changes["active"], bool):
                raise UserError("invalid-active", "The state is not valid.")
            if changes["active"] != current["active"]:
                update["active"] = changes["active"]
        if "permissions" in changes:
            update["permissions"] = _check_permissions(
                changes["permissions"], current.get("permissions")
            )
        if "password" in changes:
            update["passwordHash"] = await _checked_hash(changes["password"])
        role_or_state = "role" in update or "active" in update
        if user_id == actor.get("id") and role_or_state:
            raise UserError("self", "You cannot change your own role or deactivate yourself.")
        if role_or_state and leaves_no_admin(await self._store.users(), user_id, update):
            raise UserError("last-admin", "There must be at least one active administrator.")
        if not update:
            return public_user(current)
        update["updatedAt"] = self._now()
        await self._store.set_user(user_id, update)
        # Checked again after saving: two administrators turning each other off at the same time
        # both pass the check above. Then both changes are undone.
        if role_or_state and not await self._store.active_admins():
            await self._store.set_user(
                user_id, {"role": current["role"], "active": current["active"]}
            )
            raise UserError("last-admin", "There must be at least one active administrator.")
        if role_or_state or "passwordHash" in update:
            await self._store.remove_sessions(user_id)
        return public_user({**current, **update})

    async def check(self, username: object, password: object) -> dict[str, Any] | None:
        """The user with that name and password, if it is active; `None` otherwise."""
        user = await self._store.user_named(normalize_username(username))
        # The same work whether the user exists or not, so the time does not tell.
        right = await verify_password(password, user["passwordHash"] if user else NO_PASSWORD)
        return public_user(user) if right and user and user["active"] else None

    async def sign_in(self, user_id: str) -> str:
        """Starts a session and returns its token."""
        token = new_token()
        created = self._now()
        await self._store.add_session(
            {
                "_id": token_hash(token),
                "userId": user_id,
                "createdAt": created,
                "expiresAt": created + timedelta(days=SESSION_DAYS),
            }
        )
        return token

    async def sign_out(self, token: str | None) -> None:
        if token:
            await self._store.remove_session(token_hash(token))

    async def session(self, token: str | None) -> SignedIn | None:
        """Who uses a session, if it has not expired and the user is still active."""
        if not token:
            return None
        session = await self._store.session(token_hash(token))
        if session is None or as_utc(session["expiresAt"]) <= self._now():
            return None
        user = await self._store.user(session["userId"])
        if user is None or user.get("active") is not True:
            return None
        return SignedIn(public_user(user), token)

    async def change_password(
        self, user: dict[str, Any], current: object, password: object, token: str
    ) -> None:
        """Changes one's own password; the other sessions of that user end."""
        stored = await self._store.user(user["id"])
        if stored is None or not await verify_password(current, stored["passwordHash"]):
            raise UserError("wrong-password", "The current password is not right.")
        password_hash = await _checked_hash(password)
        await self._store.set_user(
            user["id"], {"passwordHash": password_hash, "updatedAt": self._now()}
        )
        await self._store.remove_sessions(user["id"], keep=token_hash(token))

    async def ping(self) -> None:
        await self._store.ping()
