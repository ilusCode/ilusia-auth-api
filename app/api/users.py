"""The «Usuarios» (users) screen: only administrators."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.api.dependencies import Admin, Users
from app.api.http import json_body

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("")
async def list_users(users: Users, _: Admin) -> JSONResponse:
    """Every user, by name, without their password hash."""
    return JSONResponse({"users": await users.list()})


@router.post("")
async def create_user(request: Request, users: Users, _: Admin) -> JSONResponse:
    """`{username, name, role, password, permissions?}`: adds a user."""
    created = await users.create(await json_body(request))
    return JSONResponse({"user": created}, status_code=201)


@router.patch("/{user_id}")
async def update_user(request: Request, user_id: str, users: Users, admin: Admin) -> JSONResponse:
    """`{name?, role?, permissions?, active?, password?}`: changes a user."""
    changes = await json_body(request)
    return JSONResponse({"user": await users.update(user_id, changes, admin.user)})
