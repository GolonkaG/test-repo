"""Output the environment name."""
import os
from typing import Any

from aif.ipa import NoAuth, Request, Response, Security, ipa, NoAuth, Security
from pydantic import BaseModel, Field


class Deployment(BaseModel):
    """Model class for deployment."""

    deployment_name: str = Field(description="Deployment name")


@ipa.app.get("/environment", response_model=Deployment)
async def environment(request: Request, response: Response, user: Security = Security(NoAuth())) -> Any:
    """Output environment name."""
    return Deployment(deployment_name=os.environ.get("IPA_DEPLOYMENT_NAME", "<unknown>"))
