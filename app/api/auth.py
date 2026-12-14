"""Signing in and out, and one's own session and password: the routes the Ilusia app calls."""

import math

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.api.dependencies import Limits, Users, Who
from app.api.http import (
    device_of,
    error,
    json_body,
    read_cookie,
    require_json,
    secure_cookie,
    session_cookie,
)

router = APIRouter(prefix="/api", tags=["sign-in"])


@router.post("/login")
async def login(request: Request, users: Users, limits: Limits) -> JSONResponse:
    """`{username, password}`: the user and the session cookie, `401`, or `429` to wait."""
    body = await json_body(request)
    username, password = body.get("username"), body.get("password")
    device = device_of(request)
    wait = limits.attempt(device, username)
    if wait > 0:
        answer = error(429, "Too many attempts.")
        answer.headers["Retry-After"] = str(math.ceil(wait))
        return answer
    user = await users.check(username, password)
    if user is None:
        return error(401, "Wrong user name or password.")
    limits.succeeded(device, username)
    token = await users.sign_in(user["id"])
    answer = JSONResponse({"user": user})
    answer.headers["Set-Cookie"] = session_cookie(token, secure=secure_cookie(request))
    return answer


@router.post("/logout")
async def logout(request: Request, users: Users) -> JSONResponse:
    """Ends this session, if there is one, and removes the cookie. The body is not read."""
    require_json(request)
    await users.sign_out(read_cookie(request))
    answer = JSONResponse({"user": None})
    answer.headers["Set-Cookie"] = session_cookie(None, secure=secure_cookie(request))
    return answer


@router.get("/session")
async def session(request: Request, users: Users) -> JSONResponse:
    """Who is signed in, or `401` with `setup: true` when there are no users yet."""
    found = await users.session(read_cookie(request))
    if found is not None:
        return JSONResponse({"user": found.user})
    return error(401, "Sign in first.", setup=not await users.exist())


@router.post("/password")
async def change_password(request: Request, users: Users, who: Who) -> JSONResponse:
    """`{current, password}`: changes one's own password and ends the other sessions."""
    body = await json_body(request)
    await users.change_password(who.user, body.get("current"), body.get("password"), who.token)
    return JSONResponse({"changed": True})
