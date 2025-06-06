"""Add scoped endpoints to IPA using FastAPI."""
from typing import Any

from aif.ipa import IPARouter, NoAuth, Request, Response, Security, NoAuth, Security
from pydantic import BaseModel, Field

router = IPARouter()


class HiMessage(BaseModel):
    """Model class for hello message."""

    hi: str = Field(description="Hi message")


@router.get("/hi", response_model=HiMessage)
async def hi(request: Request, response: Response, user: Security = Security(NoAuth())) -> Any:
    """Get a useless JSON."""
    return HiMessage(hi="world")
