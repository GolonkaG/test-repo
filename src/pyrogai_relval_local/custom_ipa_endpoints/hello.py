"""Add endpoints to IPA using FastAPI."""

from typing import Any

from aif.ipa import NoAuth, Request, Response, Security, ipa, NoAuth, Security
from pydantic import BaseModel, Field


class HelloMessage(BaseModel):
    """Model class for hello message."""

    hello: str = Field(description="Hello message")


@ipa.app.get("/hello", response_model=HelloMessage)
async def hello(request: Request, response: Response, user: Security = Security(NoAuth())) -> Any:
    """Be greeted."""
    return HelloMessage(hello="world")
