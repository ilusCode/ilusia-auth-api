"""What the routes share: reading requests and cookies as the Ilusia service does."""

import json
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse

COOKIE = "ilusia_session"
SESSION_SECONDS = 30 * 24 * 60 * 60


class InvalidRequestError(Exception):
    """The request is not valid; answered with 400 and this message."""


def error(status_code: int, message: str, **extra: Any) -> JSONResponse:
    """Errors look like those of the Node service: `{"error": "..."}`."""
    return JSONResponse(status_code=status_code, content={"error": message, **extra})


def require_json(request: Request) -> None:
    """
    Only JSON is accepted. Other web pages cannot send this type without permission, and the
    service does not grant it.
    """
    kind = request.headers.get("content-type", "").split(";")[0].strip()
    if kind != "application/json":
        raise InvalidRequestError("The content type is not valid.")


async def json_body(request: Request, limit: int = 4096) -> dict[str, Any]:
    """The JSON object sent, as the Node service reads it."""
    require_json(request)
    data = b""
    async for part in request.stream():
        data += part
        if len(data) > limit:
            raise InvalidRequestError("The content is too large.")
    try:
        # An empty body is not JSON either, as for `JSON.parse('')`.
        value = json.loads(data)
    except ValueError:
        raise InvalidRequestError("The content is not JSON.") from None
    if value is None:
        return {}
    if not isinstance(value, dict):
        # The Node service reads fields of whatever came, and finds none in a list or a number.
        return {}
    return value


def _from_proxy(request: Request) -> bool:
    """Whether it comes from the Ilusia service, whose forwarded headers are believed."""
    trusted: list[str] = request.app.state.trusted_proxies
    return "*" in trusted or (request.client is not None and request.client.host in trusted)


def _last_forwarded(request: Request, name: str) -> str | None:
    values = [v.strip() for v in request.headers.get(name, "").split(",") if v.strip()]
    return values[-1] if values else None


def device_of(request: Request) -> str:
    """
    Which device a request comes from. Only the Ilusia service, on this computer, reaches the API;
    it passes the device's address last in `X-Forwarded-For`, which is only believed from it.
    """
    address = request.client.host if request.client else ""
    forwarded = _last_forwarded(request, "x-forwarded-for")
    return forwarded if _from_proxy(request) and forwarded else address


def secure_cookie(request: Request) -> bool:
    """
    Whether the cookie may travel only over HTTPS: always, unless the Ilusia service says the page
    was served over plain HTTP, as on the Mac (`X-Forwarded-Proto: http`).
    """
    return not (_from_proxy(request) and _last_forwarded(request, "x-forwarded-proto") == "http")


def session_cookie(token: str | None, *, secure: bool) -> str:
    """The `Set-Cookie` header to sign in, or with no token, to sign out."""
    parts = [
        f"{COOKIE}={token or ''}",
        "Path=/",
        f"Max-Age={SESSION_SECONDS if token else 0}",
        "HttpOnly",
    ]
    if secure:
        parts.append("Secure")
    parts.append("SameSite=Strict")
    return "; ".join(parts)


def read_cookie(request: Request) -> str | None:
    """The session token in a request's cookies, if any; the first one, as the Node service."""
    for part in request.headers.get("cookie", "").split(";"):
        name, _, value = part.strip().partition("=")
        if name == COOKIE:
            return value or None
    return None
