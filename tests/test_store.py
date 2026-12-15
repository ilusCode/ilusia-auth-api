"""Keeping the users and sessions with the code that talks to MongoDB, on one in memory."""

import asyncio
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest

from app.repositories.store import MongoStore, TakenError, as_utc
from tests.mongo import MemoryMongo

NOW = datetime(2026, 12, 14, 12, tzinfo=UTC)

run = asyncio.run


def user(user_id: str, **values: Any) -> dict[str, Any]:
    return {
        "_id": user_id,
        "username": user_id,
        "name": user_id.title(),
        "role": "employee",
        "active": True,
        "createdAt": NOW,
    } | values


def session(key: str, user_id: str) -> dict[str, Any]:
    return {"_id": key, "userId": user_id, "createdAt": NOW, "expiresAt": NOW + timedelta(days=1)}


@pytest.fixture
def mongo() -> MemoryMongo:
    return MemoryMongo()


@pytest.fixture
def store(mongo) -> MongoStore:
    store = MongoStore(mongo)
    run(store.prepare())
    return store


def test_prepares_the_indexes_of_the_node_service(mongo, store):
    assert mongo["users"].indexes == {(("username", 1),): {"unique": True}}
    # MongoDB deletes each session when its `expiresAt` comes.
    assert mongo["sessions"].indexes == {
        (("expiresAt", 1),): {"expireAfterSeconds": 0},
        (("userId", 1),): {},
    }


def test_finds_users_by_id_and_by_user_name(store):
    ana = user("u1", username="ana")
    run(store.add_user(ana))
    assert run(store.user("u1")) == ana
    assert run(store.user_named("ana")) == ana
    assert run(store.user("ana")) is None
    assert run(store.user_named("u1")) is None


def test_lists_the_users_by_name(store):
    for user_id, name in (("u1", "Luis"), ("u2", "Ana"), ("u3", "Marta")):
        run(store.add_user(user(user_id, name=name)))
    assert [u["name"] for u in run(store.users())] == ["Ana", "Luis", "Marta"]


def test_refuses_a_user_name_already_taken(store):
    ana = user("u1", username="ana")
    run(store.add_user(ana))
    with pytest.raises(TakenError, match="ana"):
        run(store.add_user(user("u2", username="ana")))
    assert run(store.users()) == [ana]


def test_changes_only_the_values_given_of_one_user(store):
    ana, luis = user("ana"), user("luis")
    run(store.add_user(ana))
    run(store.add_user(luis))
    run(store.set_user("luis", {"name": "Luis Gil", "updatedAt": NOW}))
    assert run(store.user("luis")) == luis | {"name": "Luis Gil", "updatedAt": NOW}
    assert run(store.user("ana")) == ana


def test_changing_a_missing_user_does_not_create_it(store):
    ana = user("ana")
    run(store.add_user(ana))
    run(store.set_user("nobody", {"name": "Nobody"}))
    assert run(store.users()) == [ana]


def test_knows_whether_anyone_can_sign_in(store):
    assert run(store.any_active()) is False
    run(store.add_user(user("ana", active=False)))
    assert run(store.any_active()) is False
    run(store.add_user(user("luis")))
    assert run(store.any_active()) is True


def test_counts_only_the_active_administrators(store):
    run(store.add_user(user("ana", role="admin")))
    run(store.add_user(user("marta", role="admin", active=False)))
    run(store.add_user(user("luis")))
    assert run(store.active_admins()) == 1


def test_keeps_and_removes_one_session(store):
    first, second = session("s1", "ana"), session("s2", "ana")
    run(store.add_session(first))
    run(store.add_session(second))
    assert run(store.session("s1")) == first
    run(store.remove_session("s1"))
    assert run(store.session("s1")) is None
    assert run(store.session("s2")) == second


@pytest.mark.parametrize(("keep", "left"), [(None, {"s3"}), ("s1", {"s1", "s3"})])
def test_removes_the_sessions_of_one_user_except_the_one_kept(store, mongo, keep, left):
    for key, user_id in (("s1", "ana"), ("s2", "ana"), ("s3", "luis")):
        run(store.add_session(session(key, user_id)))
    run(store.remove_sessions("ana", keep))
    assert {s["_id"] for s in mongo["sessions"].documents} == left


def test_asks_mongodb_whether_it_answers(store, mongo):
    run(store.ping())
    assert mongo.commands == ["ping"]


def test_reads_dates_without_a_zone_as_utc():
    assert as_utc(datetime(2026, 12, 14, 12)) == NOW
    in_mexico = datetime(2026, 12, 14, 6, tzinfo=timezone(timedelta(hours=-6)))
    assert as_utc(in_mexico) is in_mexico
