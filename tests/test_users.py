import asyncio

import pytest

from app.services.users import UserError, leaves_no_admin, normalize_username
from tests.conftest import ADMIN, EMPLOYEE


def run(coroutine):
    return asyncio.run(coroutine)


def code(coroutine) -> str:
    try:
        run(coroutine)
    except UserError as problem:
        return problem.code
    return "done"


def test_creates_users_without_ever_keeping_their_password(users, store):
    assert not run(users.exist())
    ana = run(users.create(ADMIN))
    assert sorted(ana) == ["active", "id", "name", "role", "username"]
    assert ana["username"] == "ana"
    assert run(users.exist())
    [stored] = store.users_.values()
    assert stored["passwordHash"].startswith("scrypt$")
    assert "clave de ana" not in str(stored)
    assert list(stored) == [
        "_id",
        "username",
        "name",
        "role",
        "active",
        "passwordHash",
        "createdAt",
    ]


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ({**EMPLOYEE, "username": "lu"}, "invalid-username"),
        ({**EMPLOYEE, "username": "luis pérez"}, "invalid-username"),
        ({**EMPLOYEE, "name": "  "}, "invalid-name"),
        ({**EMPLOYEE, "name": "x" * 61}, "invalid-name"),
        ({**EMPLOYEE, "role": "owner"}, "invalid-role"),
        ({**EMPLOYEE, "password": "corta"}, "invalid-password"),
        ({**EMPLOYEE, "username": "ANA"}, "taken"),
    ],
)
def test_refuses_users_that_are_not_valid(users, values, expected):
    run(users.create(ADMIN))
    assert code(users.create(values)) == expected


def test_signs_in_only_with_the_right_password_and_only_active_users(users):
    ana = run(users.create(ADMIN))
    luis = run(users.create(EMPLOYEE))
    assert run(users.check(" ANA ", "clave de ana")) == ana
    assert run(users.check("ana", "otra clave")) is None
    assert run(users.check("nadie", "clave de ana")) is None
    assert run(users.check({"$ne": None}, "clave de ana")) is None
    run(users.update(luis["id"], {"active": False}, ana))
    assert run(users.check("luis", "clave de luis")) is None


def test_sessions_last_30_days_and_end_on_signing_out(users, store, clock):
    ana = run(users.create(ADMIN))
    token = run(users.sign_in(ana["id"]))
    assert token not in store.sessions
    assert run(users.session(token)).user == ana
    clock.later(days=29)
    assert run(users.session(token)) is not None
    clock.later(days=1)
    assert run(users.session(token)) is None
    token = run(users.sign_in(ana["id"]))
    run(users.sign_out(token))
    assert run(users.session(token)) is None
    assert run(users.session(None)) is None
    assert run(users.session("made-up")) is None


def test_turning_off_a_new_role_or_a_new_password_ends_the_sessions_of_that_user(users):
    ana = run(users.create(ADMIN))
    luis = run(users.create(EMPLOYEE))
    for changes in [{"active": False}, {"role": "admin"}, {"password": "otra clave larga"}]:
        run(users.update(luis["id"], {"active": True, "role": "employee"}, ana))
        token = run(users.sign_in(luis["id"]))
        run(users.update(luis["id"], changes, ana))
        assert run(users.session(token)) is None, changes
    # A new name keeps them.
    token = run(users.sign_in(ana["id"]))
    run(users.update(ana["id"], {"name": "Ana L."}, ana))
    assert run(users.session(token)).user["name"] == "Ana L."


def test_there_is_always_an_active_administrator_and_no_one_demotes_themselves(users):
    ana = run(users.create(ADMIN))
    luis = run(users.create(EMPLOYEE))
    assert code(users.update(ana["id"], {"role": "employee"}, ana)) == "self"
    assert code(users.update(ana["id"], {"active": False}, ana)) == "self"
    admin = run(users.update(luis["id"], {"role": "admin"}, ana))
    assert code(users.update(ana["id"], {"active": False}, admin)) == "done"
    assert code(users.update(luis["id"], {"role": "employee"}, {"id": "cli"})) == "last-admin"
    assert code(users.update("nadie", {"name": "X"}, ana)) == "not-found"
    assert code(users.update(luis["id"], {"active": "no"}, ana)) == "invalid-active"
    assert code(users.update(luis["id"], {"active": 1}, ana)) == "invalid-active"
    assert code(users.update(luis["id"], {"name": None}, ana)) == "invalid-name"
    assert code(users.update(luis["id"], {"password": None}, ana)) == "invalid-password"


def test_two_administrators_turning_each_other_off_at_once_leave_one_active(users):
    ana = run(users.create(ADMIN))
    luis = run(users.create({**EMPLOYEE, "role": "admin"}))

    async def both():
        return await asyncio.gather(
            users.update(luis["id"], {"active": False}, ana),
            users.update(ana["id"], {"active": False}, luis),
            return_exceptions=True,
        )

    results = run(both())
    assert any(isinstance(r, UserError) and r.code == "last-admin" for r in results)
    admins = [u for u in run(users.list()) if u["role"] == "admin" and u["active"]]
    assert admins


def test_changing_one_own_password_needs_the_current_one_and_keeps_this_session(users):
    ana = run(users.create(ADMIN))
    here = run(users.sign_in(ana["id"]))
    there = run(users.sign_in(ana["id"]))
    assert code(users.change_password(ana, "mala", "nueva clave larga", here)) == ("wrong-password")
    assert code(users.change_password(ana, "clave de ana", "corta", here)) == "invalid-password"
    run(users.change_password(ana, "clave de ana", "nueva clave larga", here))
    assert run(users.session(here)) is not None
    assert run(users.session(there)) is None
    assert run(users.check("ana", "nueva clave larga")) == ana


def test_stores_user_names_in_lower_case_without_spaces():
    assert normalize_username("  Ana.Lopez ") == "ana.lopez"
    assert normalize_username(None) == ""


def test_knows_when_a_change_would_leave_no_active_administrator():
    listed = [
        {"_id": "a", "role": "admin", "active": True},
        {"_id": "b", "role": "employee", "active": True},
        {"_id": "c", "role": "admin", "active": False},
    ]
    assert leaves_no_admin(listed, "a", {"role": "employee"})
    assert leaves_no_admin(listed, "a", {"active": False})
    assert not leaves_no_admin(listed, "b", {"active": False})
    assert not leaves_no_admin(listed, "c", {"active": True})
