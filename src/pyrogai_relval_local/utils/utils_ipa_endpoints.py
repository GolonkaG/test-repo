"""Utils for IPA endpoints tests."""

import abc
import json
import os
import subprocess
import time
from datetime import datetime, timedelta
from functools import cached_property
from typing import Annotated, Any, Literal, Optional, Union

import httpx
import pytest
import requests
from aif.pyrogai.common.git_utils import git_root, git_sha
from aif.rhea.run import Run, RunStatus
from aif.rhea.utils.naming import get_published_pipeline_display_name
from pydantic import BaseModel, Field, PrivateAttr, RootModel, field_validator, model_validator
from typing_extensions import Self

TIMEOUT_WAIT_PIPELINE = 1 * 60 * 60
GITHUB_RUN_ATTEMPT = os.environ.get("GITHUB_RUN_ATTEMPT", "0")


def better_raise_for_status(resp: requests.Response) -> None:
    """Invoke raise_for_status and print the content in case of a failure."""
    try:
        resp.raise_for_status()
    except requests.HTTPError:
        try:
            output_text = json.dumps(resp.json(), indent=4)
            output_format = "parsed from JSON"
        except ValueError:
            output_text = resp.text
            output_format = "raw"
        headers_str = "\n".join(f"{k}: {v}" for k, v in resp.headers.items())
        output_text = (
            f"HTTP operation {resp.request.method} {resp.request.url} returned {resp.status_code} - "
            f"\n===[Begin Response Headers]===\n{headers_str}\n===[End Response Headers]===\n"
            f"\n===[Begin Response Body ({output_format})]===\n{output_text}"
            f"\n===[End Response Body ({output_format})]===\n"
        )
        pytest.fail(output_text, pytrace=False)


def get_gcp_auth_headers() -> Optional[dict[str, str]]:
    """Retrieve authentication headers for gcp."""
    cmd = [
        "gcloud",
        "auth",
        "print-identity-token",
        "--impersonate-service-account",
        os.environ["GCP_SERVICE_ACCOUNT"],
        "--audiences",
        os.environ["IPA_URL_PREFIX"],
    ]

    token = subprocess.check_output(cmd, stderr=subprocess.DEVNULL)
    token = token.decode("utf-8").rstrip()

    if not token:
        raise ValueError("missing or empty GCP access token")

    return {"Authorization": f"Bearer {token}"}


def is_ipazero_enabled() -> bool:
    """Return True if IPA is enabled by checking the /list_backends endpoint."""
    ipa_url_prefix = os.environ.get("IPA_URL_PREFIX")
    if not ipa_url_prefix:
        return False
    if os.environ.get("GCP_PROJECT"):
        headers = get_gcp_auth_headers()
        response = requests.get(f"{ipa_url_prefix}/list_backends/ipazero", headers=headers)
    else:
        response = requests.get(f"{os.environ['IPA_URL_PREFIX']}/list_backends/ipazero")
    better_raise_for_status(response)
    data = response.json()
    return "ipazero" in data.get("backends", [])


def is_job_successful(run: Run, artifact_name: Optional[str] = None) -> bool:
    """Retry mechanism to check if job finished with success."""
    start_time = time.time()

    while time.time() - start_time < TIMEOUT_WAIT_PIPELINE:
        status = run.status
        if status == RunStatus.SUCCEEDED:
            if not artifact_name:
                return True

            with run.get_data(artifact_name) as artifact:
                try:
                    data = json.load(artifact)
                except Exception as e:
                    raise AssertionError(str(e))

                if run.run_id != data["run_id"]:
                    raise AssertionError("run_id does not match")

                return True
        elif status == RunStatus.FAILED:
            return False

        time.sleep(5)  # Wait for 5 seconds before the next check

    raise TimeoutError(f"Job did not finish in {TIMEOUT_WAIT_PIPELINE} seconds")


class CommonIpaConfig(BaseModel):
    """IPA common variables."""

    ipa_url: str
    pipeline_name: str
    scopes: list[str]
    published_pipeline_names: Optional[list[str]] = None

    @field_validator("ipa_url")
    @classmethod
    def validate_ipa_url(cls, ipa_url: str) -> str:
        """Remove trailing '/' if present."""
        return ipa_url.removesuffix("/")

    @property
    @abc.abstractmethod
    def token(self) -> str:
        """Authentication token."""

    @property
    def auth_header(self) -> Optional[dict[str, str]]:
        """Authentication header."""
        return {"Authorization": f"Bearer {self.token}"} if self.token else None

    @model_validator(mode="after")
    def set_published_pipeline_names(self) -> Self:
        """Assign pipeline name to published pipeline name."""
        self.published_pipeline_names = [self.pipeline_name]
        return self


class AzureIpaConfig(CommonIpaConfig):
    """IPA AML/DBR specific adjustments."""

    ipa_backend_type: Literal["aml", "dbr"]
    ipa_backend: str
    pipeline_version: str = Field(default_factory=lambda: f"v{git_sha()[:10]}-att{GITHUB_RUN_ATTEMPT}")

    @cached_property
    def token(self) -> str:
        """Get token from ipa.json file."""
        config_file = git_root() / "test" / "ipa.json"
        token = subprocess.run(
            f"ipa create-jwt --secret-from-keyvault {config_file}", shell=True, capture_output=True, text=True
        ).stdout.strip()
        return token

    @model_validator(mode="after")
    def set_published_pipeline_names(self) -> "AzureIpaConfig":
        """Get real published pipeline names."""
        is_last = False
        page = 0
        published_pipeline_names = []
        uuid_tag = None
        while not is_last:
            uuid_tag_param = f"&uuid_tag={uuid_tag}" if uuid_tag else ""
            resp = requests.get(
                f"{self.ipa_url}/pipelines/{self.ipa_backend}/published?" f"page={page}{uuid_tag_param}",
                headers=self.auth_header,
            )
            better_raise_for_status(resp)
            is_last = resp.json()["is_last"]
            page += 1

            uuid_tag = resp.json().get("uuid_tag", None)
            data = resp.json()["data"]
            for entry in data:
                if (
                    self.pipeline_name.replace("_", "-") in entry["name"]
                    and self.pipeline_version in entry["versions"]
                ):
                    published_pipeline_names.append(entry["name"])

        if published_pipeline_names != []:
            self.published_pipeline_names = published_pipeline_names
            return self
        else:
            raise RuntimeError("Pipeline not found")


class VertexIpaConfig(CommonIpaConfig):
    """Vertex IPA adjustments."""

    ipa_backend_type: Literal["vertex"]
    ipa_backend: Literal["vertex"]
    pipeline_version: str = Field(default_factory=lambda: f"v{git_sha()[:10]}-att{GITHUB_RUN_ATTEMPT}")
    _token: Optional[str] = PrivateAttr(default=None)
    _token_dt: Optional[datetime] = PrivateAttr(default=None)

    @property
    def token(self) -> str:
        """GCP ID token."""
        if not self._token_dt:
            self._token_dt = datetime.now()

        if not self._token or (datetime.now() - self._token_dt) > timedelta(minutes=58):
            cmd = [
                "gcloud",
                "auth",
                "print-identity-token",
                "--impersonate-service-account",
                os.environ["GCP_SERVICE_ACCOUNT"],
                "--audiences",
                os.environ["IPA_URL_PREFIX"],
            ]
            self._token_dt = datetime.now()
            token = subprocess.check_output(cmd, stderr=subprocess.DEVNULL)
            self._token = token.decode("utf-8").rstrip()

        if not self._token:
            raise ValueError("missing or empty GCP access token")

        return self._token

    @model_validator(mode="after")
    def set_published_pipeline_names(self) -> "VertexIpaConfig":
        """Get real published pipeline name."""
        from aif.rhea.vertex.utils_shared import sanitize_vertex_name

        env_name = os.environ.get("ENVIRONMENT_NAME", "dev")
        pub_name = get_published_pipeline_display_name(
            environment_name=env_name,
            name=self.pipeline_name,
            sanitize=False,
            name_limit=128,
            workspace_name=os.environ["GCP_PROJECT_ID"],
        )
        pub_name = sanitize_vertex_name(pub_name)
        self.published_pipeline_names = [pub_name]

        return self


class LLICRIpaConfig(CommonIpaConfig):
    """LLICR IPA adjustments."""

    ipa_backend_type: Literal["llicrservice", "llicrjob"]
    ipa_backend: Literal["llicrservice", "llicrjob"]
    pipeline_version: str = "latest"
    _token: Optional[str] = PrivateAttr(default=None)
    _token_dt: Optional[datetime] = PrivateAttr(default=None)

    @property
    def token(self) -> str:
        """GCP ID token."""
        if not self._token_dt:
            self._token_dt = datetime.now()

        if not self._token or (datetime.now() - self._token_dt) > timedelta(minutes=58):
            cmd = [
                "gcloud",
                "auth",
                "print-identity-token",
                "--impersonate-service-account",
                os.environ["GCP_SERVICE_ACCOUNT"],
                "--audiences",
                os.environ["IPA_URL_PREFIX"],
            ]
            self._token_dt = datetime.now()
            token = subprocess.check_output(cmd, stderr=subprocess.DEVNULL)
            self._token = token.decode("utf-8").rstrip()

        if not self._token:
            raise ValueError("missing or empty GCP access token")

        return self._token


class LocalIpaConfig(CommonIpaConfig):
    """Local IPA adjustments."""

    ipa_backend_type: Literal["local"]
    ipa_backend: Literal["local"]
    pipeline_version: str = "latest"
    token: str = ""


class IpaZeroIpaConfig(CommonIpaConfig):
    """IPAZERO adjustments."""

    ipa_backend_type: Literal["ipazero"]
    ipa_backend: Literal["ipazero"]
    pipeline_version: str = "latest"
    _using_kac: bool = PrivateAttr(default=False)
    _shared_kac_id: Optional[str] = None

    @cached_property
    def token(self) -> str:
        """Get token from ipa.json file."""
        if os.environ.get("IPA_JWT"):  # for local testing
            return os.environ.get("IPA_JWT")
        config_file = git_root() / "test" / "ipa.json"
        token = subprocess.run(
            f"ipa create-jwt --secret-from-keyvault {config_file}", shell=True, capture_output=True, text=True
        ).stdout.strip()

        return token

    def get_kac_headers(self) -> dict:
        """Return headers for KAC."""
        headers = {
            "x-ipa-ipazero-kac-instance-id": self.shared_kac_id,
            "x-ipa-ipazero-use-kac": "True" if self.using_kac else "False",
        }
        return headers

    @property
    def using_kac(self) -> bool:
        """Return True if KAC is used."""
        return self._using_kac

    @using_kac.setter
    def using_kac(self, value: bool) -> None:
        """Set KAC usage."""
        self._using_kac = value

    @property
    def shared_kac_id(self):
        """Return the SIP prefix based on cached shared_kac_id."""
        if not self.using_kac:
            return ""
        if not self._shared_kac_id:
            return ""
        with httpx.Client():

            resp = requests.get(
                f"{self.ipa_url}/pipelines/{self.ipa_backend}/runs/{self._shared_kac_id}", headers=self.auth_header
            )
        if resp.status_code == 200:
            run = resp.json()
            if run.get("status") == RunStatus.RUNNING.value:
                return self._shared_kac_id
            else:
                return ""
        return ""

    def update_kac_id_from_headers(self, resp_headers: dict) -> None:
        """Set KAC ID from headers response."""
        if resp_headers.get("x-ipa-ipazero-use-kac", "").lower() != "true":
            return
        self._shared_kac_id = resp_headers.get("x-ipa-ipazero-kac-instance-id", "")


class IpaConfig(RootModel):
    """IPA config."""

    root: Annotated[
        Union[AzureIpaConfig, VertexIpaConfig, LocalIpaConfig, IpaZeroIpaConfig, LLICRIpaConfig],
        Field(discriminator="ipa_backend_type"),
    ]

    def __getattr__(self, item: str) -> Any:
        """Custom getter."""
        return getattr(self.root, item)

    def __setattr__(self, key, value):
        """Custom setter."""
        if hasattr(self.root, key):
            setattr(self.root, key, value)
        else:
            super().__setattr__(key, value)


def check_job_status_using_ipa_endpoint(
    ipa_config: IpaConfig,
    run_id: str,
    pipeline_output_name: Optional[str] = "api_output",
    expected_pipeline_output_val: Optional[Any] = None,
) -> bool:
    """Retry mechanism to check the status of the job."""
    expected_pipeline_output_val = (
        {
            "message": "this is the output of the 1st step of pipeline_2b",
            "number": 1234,
        }
        if not expected_pipeline_output_val
        else expected_pipeline_output_val
    )
    start_time = time.time()

    while time.time() - start_time < TIMEOUT_WAIT_PIPELINE:
        resp = requests.get(
            f"{ipa_config.ipa_url}/pipelines/{ipa_config.ipa_backend}/runs/{run_id}", headers=ipa_config.auth_header
        )
        better_raise_for_status(resp)
        resp_data = resp.json()

        if "status" in resp_data and resp_data["status"] == RunStatus.SUCCEEDED.value:
            # testing pipeline_output in response
            assert resp_data["outputs"][pipeline_output_name] == expected_pipeline_output_val
            return True  # Job succeeded
        elif "status" in resp_data and resp_data["status"] == RunStatus.FAILED.value:
            return False  # Job failed

        time.sleep(5)  # Wait for 5 seconds before the next check

    raise TimeoutError(f"Job did not finish in {TIMEOUT_WAIT_PIPELINE} seconds")
