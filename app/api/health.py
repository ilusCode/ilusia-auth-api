from fastapi import APIRouter

from app.api.dependencies import Users

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(users: Users) -> dict[str, str]:
    """Whether the API can reach the database; the container's health check."""
    await users.ping()
    return {"status": "ok"}
