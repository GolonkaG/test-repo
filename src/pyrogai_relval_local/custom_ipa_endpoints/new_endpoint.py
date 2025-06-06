"""Sample endpoints to IPA using FastAPI."""

from typing import Any

from aif.ipa import NoAuth, Request, Response, Security, ipa
from pydantic import BaseModel, Field


class SampleModel(BaseModel):
    """Model class for sample endpoint."""

    my_status: int = Field(alias="my sample endpoint status")


@ipa.app.get("/my_sample_endpoint/{status}", response_model=SampleModel)
async def sample_endp(request: Request, response: Response, status: int, user: Security = Security(NoAuth())) -> Any:
    """Get status."""
    return SampleModel(**{"my sample endpoint status": status})
