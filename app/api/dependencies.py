from typing import Annotated

from fastapi import Depends, Request

from app.api.http import read_cookie
from app.core.limits import SignInLimits
from app.services.users import SignedIn, UserService


class SignedOutError(Exception):
    """No valid session: answered with 401."""


class NotAllowedError(Exception):
    """Signed in, but not as an administrator: answered with 403."""


def get_users(request: Request) -> UserService:
    """The service created when the API started."""
    return request.app.state.users


def get_limits(request: Request) -> SignInLimits:
    return request.app.state.limits


Users = Annotated[UserService, Depends(get_users)]
Limits = Annotated[SignInLimits, Depends(get_limits)]


async def signed_in(request: Request, users: Users) -> SignedIn:
    """Who is signed in with the request's cookie; the routes for people signed in need one."""
    found = await users.session(read_cookie(request))
    if found is None:
        raise SignedOutError
    return found


async def administrator(who: Annotated[SignedIn, Depends(signed_in)]) -> SignedIn:
    if who.user["role"] != "admin":
        raise NotAllowedError
    return who


Who = Annotated[SignedIn, Depends(signed_in)]
Admin = Annotated[SignedIn, Depends(administrator)]
