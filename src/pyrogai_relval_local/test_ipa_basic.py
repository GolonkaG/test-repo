"""Basic IPA tests.

This file contains basic IPA tests that are marked using the `ipa` marker.

* Tests here are not executed during normal pytest runs, as the `ipa` marker is excluded by default:
  have a look at the `pytest.ini` file at the root of your repository
* Tests here are executed on CI/CD when the IPA deployment appears to be up and running.

All tests on IPA are supposed to be able to access the `IPA_URL_PREFIX` environment variable, that
contains the name of the IPA URL prefix that you can access.
"""
from __future__ import annotations

import os
import re
import time

import pytest
import requests


@pytest.fixture(scope="module")
def ipa_url_prefix() -> str:
    """Read IPA URL from env var and strip trailing '/' if exists."""
    url = os.environ["IPA_URL_PREFIX"]
    return url.removesuffix("/")


@pytest.fixture(scope="module")
def headers() -> dict[str, str] | None:
    """Request headers."""
    if gcp_id_token := os.environ.get("GOOGLE_ID_ACCESS_TOKEN"):
        return {"Authorization": f"Bearer {gcp_id_token}"}
    return None


@pytest.fixture(scope="module")
def ipazero_backends(ipa_url_prefix: str, headers: dict[str, str]) -> list[str]:
    """List avilable IPA backends."""
    try:
        resp = requests.get(f"{ipa_url_prefix}/list_backends/ipazero", headers=headers)
        resp.raise_for_status()
    except Exception as e:
        pytest.fail(msg=str(e), pytrace=False)

    return resp.json()["backends"]


@pytest.mark.ipa
def test_livez(ipa_url_prefix: str, headers: dict[str, str]) -> None:
    """Test the /livez endpoint."""
    try:
        resp = requests.get(f"{ipa_url_prefix}/livez", headers=headers)
        resp.raise_for_status()
    except requests.exceptions.HTTPError as e:
        pytest.fail(str(e), pytrace=False)

    assert "alive" in resp.json()["message"]


@pytest.mark.ipa
def test_livez_ipazero(ipa_url_prefix: str, headers: dict[str, str], ipazero_backends: list[str]) -> None:
    """Test /livez/ipazero/{backend} endpoint and that relevant pods and services are up."""
    # check only non consumer pods
    relevant_pod = ["ipaapi", "queue-manager", "redis"]
    pattern = re.compile(r".*-ipa-(" + "|".join(relevant_pod) + r")-.*")
    test_status = True
    failure_reason: str = ""
    for backend in ipazero_backends:
        max_wait_time_s = 60
        now = time.time()
        stop_at = now + max_wait_time_s
        while time.time() < stop_at:
            try:
                resp = requests.get(f"{ipa_url_prefix}/livez/ipazero/{backend}", headers=headers)
                resp.raise_for_status()
            except Exception:
                continue

            msg = resp.json()
            all_components = all(component["status"] in "Running" for component in msg["services"].values())
            if not all_components:
                test_status = False
                failure_reason = "not all ipazero components are running"
                continue
            filtered_pods = [pod for pod in msg["pods"].keys() if pattern.match(pod)]
            for pod in filtered_pods:
                component = msg["pods"][pod]["status"] in ("Running",)
                if not component:
                    test_status = False
                    failure_reason = f"pod {pod} was not in running state"
            if test_status:
                break  # early return with True
            time.sleep(2)
        assert test_status, f"IPA 0% livez test failed due to: {failure_reason}"


@pytest.mark.ipa
def test_my_sample_endpoint(ipa_url_prefix, headers) -> None:
    """Test the /my_sample_endpoint/{status} endpoint from custom_ipa_endpoints."""
    try:
        resp = requests.get(f"{ipa_url_prefix}/my_sample_endpoint/200", headers=headers)
        resp.raise_for_status()
    except requests.exceptions.HTTPError as e:
        pytest.fail(str(e), pytrace=False)

    assert 200 == resp.json()["my sample endpoint status"]
