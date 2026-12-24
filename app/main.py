"""The sign-in API of Ilusia: users, passwords and sessions."""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pymongo import AsyncMongoClient
from pymongo.errors import PyMongoError
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api import auth, health, users
from app.api.dependencies import NotAllowedError, SignedOutError
from app.api.http import InvalidRequestError, error
from app.core.config import Settings, get_settings
from app.core.infisical import InfisicalError, mongodb_uri
from app.core.limits import SignInLimits
from app.repositories.store import MongoStore, Store
from app.services.users import UserError, UserService

VERSION = "1.1.4"
logger = logging.getLogger("ilusia_auth_api")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def create_app(settings: Settings | None = None, store: Store | None = None) -> FastAPI:
    """With `store`, it uses that one instead of connecting to MongoDB, as the tests do."""
    settings = settings or get_settings()

    async def start(app: FastAPI, chosen: Store) -> None:
        app.state.users = UserService(chosen)
        app.state.limits = SignInLimits()
        try:
            await app.state.users.prepare()
        except PyMongoError as problem:
            # It keeps running; `/health` tells, and the indexes are made on the next start.
            logger.error("Cannot prepare the collections: %s", type(problem).__name__)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if store is not None:
            await start(app, store)
            yield
            return
        try:
            uri = await mongodb_uri(settings)
        except InfisicalError as problem:
            logger.error("Cannot start: %s", problem)
            await asyncio.sleep(settings.startup_retry_seconds)
            raise
        client: AsyncMongoClient = AsyncMongoClient(
            uri, serverSelectionTimeoutMS=5000, appname="ilusia-auth-api", tz_aware=True
        )
        try:
            await start(app, MongoStore(client.get_default_database()))
            logger.info("Ready.")
            yield
        finally:
            await client.close()

    app = FastAPI(
        title="Ilusia sign-in API",
        version=VERSION,
        lifespan=lifespan,
        docs_url="/docs" if settings.enable_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.enable_docs else None,
    )
    app.state.trusted_proxies = settings.trusted_proxies
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)

    @app.middleware("http")
    async def security_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        return response

    @app.exception_handler(InvalidRequestError)
    async def not_valid_request(_: Request, problem: InvalidRequestError) -> JSONResponse:
        return error(400, str(problem))

    @app.exception_handler(UserError)
    async def user_error(_: Request, problem: UserError) -> JSONResponse:
        return error(400, str(problem), code=problem.code)

    @app.exception_handler(SignedOutError)
    async def signed_out(_: Request, __: SignedOutError) -> JSONResponse:
        return error(401, "Sign in first.")

    @app.exception_handler(NotAllowedError)
    async def not_allowed(_: Request, __: NotAllowedError) -> JSONResponse:
        return error(403, "Only an administrator can do this.")

    @app.exception_handler(RequestValidationError)
    async def not_valid(_: Request, __: RequestValidationError) -> JSONResponse:
        return error(400, "The request is not valid.")

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, problem: HTTPException) -> JSONResponse:
        message = "Not found." if problem.status_code in (404, 405) else str(problem.detail)
        return error(404 if problem.status_code == 405 else problem.status_code, message)

    @app.exception_handler(PyMongoError)
    async def database_error(_: Request, problem: PyMongoError) -> JSONResponse:
        logger.error("Database error: %s", type(problem).__name__)
        return error(503, "The database could not be used.")

    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(health.router)
    return app


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
# Its request lines carry the project's id; only its problems are of interest.
logging.getLogger("httpx").setLevel(logging.WARNING)
app = create_app()
