"""Test IPA pipeline endpoints."""

import asyncio
import json
import os
import subprocess
import time
import warnings
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import pytest
import requests
import ruamel.yaml
from aif.pyrogai.common.git_utils import git_root
from aif.rhea.pipeline_provider import PipelineProvider
from aif.rhea.run import RunStatus
from aif.rhea.utils.streaming import StreamingData
from pytest import FixtureRequest

from pyrogai_relval_local.utils.utils_ipa_endpoints import (
    TIMEOUT_WAIT_PIPELINE,
    IpaConfig,
    IpaZeroIpaConfig,
    better_raise_for_status,
    check_job_status_using_ipa_endpoint,
    get_gcp_auth_headers,
    is_ipazero_enabled,
    is_job_successful,
)

BACKENDS: list[str] = []
PIPELINE = "pipeline_2b"
PLATFORMS = ["ipazero", "azureml2", "databricks", "vertex", "llicrservice", "llicrjob", "local"]

if os.environ.get("IPA_URL_PREFIX"):
    for platform in PLATFORMS:
        if os.environ.get("GCP_PROJECT"):
            headers = get_gcp_auth_headers()
            response = requests.get(f"{os.environ['IPA_URL_PREFIX']}/list_backends/{platform}", headers=headers)
        else:
            response = requests.get(f"{os.environ['IPA_URL_PREFIX']}/list_backends/{platform}")
        better_raise_for_status(response)
        data = response.json()
        backend_list = data.get("backends", [])
        if backend_list:
            # add only the first backend to avoid relval timeouts
            BACKENDS.append(sorted(backend_list)[0])
            # add short-name aliases if they exist
            if "aml" in backend_list:
                BACKENDS.append("aml")
            if "dbr" in backend_list:
                BACKENDS.append("dbr")
else:
    BACKENDS = ["local"]


def test_backends() -> None:
    """Test if there is any backend to test."""
    assert any(BACKENDS)


@pytest.fixture(scope="session", params=BACKENDS)
def backend(request: FixtureRequest) -> str:
    """Feed backend from a list of backends to other fixtures and tests."""
    return request.param


@pytest.fixture(scope="session")
def pipeline_provider(backend: str) -> PipelineProvider:
    """Get rhea pipeline provider."""
    warnings.filterwarnings(action="ignore", category=DeprecationWarning, module=r".*pydantic")
    config_file = git_root() / "test" / "ipa.json"
    config = json.loads(config_file.read_text())
    ipa_backends = config["backends"]
    backend = backend.lower().replace(" ", "_")

    if backend == "local":
        from aif.rhea.local.pipeline_provider import LocalPipelineProvider

        return LocalPipelineProvider(ipa_backends["local"]["local"])
    elif backend == "ipazero":
        from aif.rhea.ipazero.pipeline_provider import IpazeroPipelineProvider

        return IpazeroPipelineProvider(ipa_backends["ipazero"]["ipazero"])
    elif "aml" in backend:
        from aif.rhea.azureml2.pipeline_provider import AzureMLPipelineProvider

        if backend == "aml":
            backend = next(iter(ipa_backends["azureml2"]))
            return AzureMLPipelineProvider(ipa_backends["azureml2"][backend])
        return AzureMLPipelineProvider(ipa_backends["azureml2"][backend])
    elif "dbr" in backend:
        from aif.rhea.dbr.pipeline_provider import DbrPipelineProvider

        if backend == "dbr":
            backend = next(iter(ipa_backends["databricks"]))
            return DbrPipelineProvider(ipa_backends["databricks"][backend])
        return DbrPipelineProvider(ipa_backends["databricks"][backend])
    elif backend == "vertex":
        from aif.rhea.vertex.pipeline_provider import VertexPipelineProvider

        return VertexPipelineProvider(ipa_backends["vertex"]["vertex"])
    elif backend == "llicrservice":
        from aif.rhea.llicr.pipeline_provider import LLICRServicePipelineProvider

        return LLICRServicePipelineProvider(ipa_backends["llicrservice"]["llicrservice"])
    elif backend == "llicrjob":
        from aif.rhea.llicr.pipeline_provider import LLICRJobPipelineProvider

        return LLICRJobPipelineProvider(ipa_backends["llicrjob"]["llicrjob"])
    else:
        raise ValueError(f"Unsupported backend: {backend}")


@pytest.fixture(scope="module")
def ipa_config(backend: str) -> IpaConfig:
    """Returns required variables to use ipa api."""
    if "aml" in backend.lower():
        backend_type = "aml"
    elif "dbr" in backend.lower():
        backend_type = "dbr"
    else:
        backend_type = backend
    return IpaConfig(
        ipa_url=os.environ["IPA_URL_PREFIX"],
        ipa_backend_type=backend_type,
        ipa_backend=backend,
        pipeline_name=PIPELINE,
        scopes=[""],
    )


@pytest.mark.ipa
def test_ipa_list_endpoints(ipa_config: IpaConfig) -> None:
    """Test list."""
    resp = requests.get(
        f"{ipa_config.ipa_url}/pipelines/{ipa_config.ipa_backend}/published", headers=ipa_config.auth_header
    )
    better_raise_for_status(resp)

    resp_data = resp.json()
    assert "data" in resp_data
    assert "total" in resp_data
    assert "is_last" in resp_data
    assert "uuid_tag" in resp_data
    element = resp_data["data"][0]
    assert "id" in element
    assert "name" in element
    assert "versions" in element


@pytest.mark.ipa
def test_ipa_list_versions(ipa_config: IpaConfig) -> None:
    """Test list."""
    for pipe_name in ipa_config.published_pipeline_names:
        resp = requests.get(
            f"{ipa_config.ipa_url}/pipelines/{ipa_config.ipa_backend}/published/versions/name/{pipe_name}",
            headers=ipa_config.auth_header,
        )
        better_raise_for_status(resp)

        resp_data = resp.json()
        assert "message" in resp_data
        assert resp_data["name"] == pipe_name
        assert "id" in resp_data
        assert ipa_config.pipeline_version in resp_data["versions"]


@pytest.mark.ipa
def test_ipa_submit(ipa_config: IpaConfig, pipeline_provider: PipelineProvider) -> None:
    """Test submitting a pipeline.

    The test waits for the job to finish and checks if it succeeded.
    """
    if ipa_config.ipa_backend == "llicrservice":
        # Not implemented for LLICR Service
        return
    runtime_param_val = "this should be in the output"
    for pipe_name in ipa_config.published_pipeline_names:
        resp = requests.post(
            f"{ipa_config.ipa_url}/pipelines/{ipa_config.ipa_backend}/published/submit/name/{pipe_name}"
            f"/{ipa_config.pipeline_version}?experiment=ipa-test",
            headers=ipa_config.auth_header,
            json={"check_if_scope_is_identical_to": "pl", "scope": "pl", "init_param": runtime_param_val},
        )
        better_raise_for_status(resp)

        resp_data = resp.json()
        assert "message" in resp_data
        assert resp_data["pipeline_name"] == pipe_name
        assert "pipeline_id" in resp_data
        assert "run_id" in resp_data

        run_id = resp_data["run_id"]
        assert_message = f"assertion failed: {ipa_config.ipa_backend}, pipeline {pipe_name}, run ID is {run_id}"

        resp = requests.get(
            f"{ipa_config.ipa_url}/pipelines/{ipa_config.ipa_backend}/runs/{run_id}", headers=ipa_config.auth_header
        )
        better_raise_for_status(resp)
        assert "message" in resp.json(), assert_message
        assert resp.json()["backend"] == ipa_config.ipa_backend, assert_message
        assert str(resp.json()["run_id"]) == str(run_id), assert_message
        assert "status" in resp.json(), assert_message

        if ipa_config.ipa_backend not in ["local"]:  # not implemented on local and ipazero
            if ipa_config.ipa_backend == "aml":
                artifact_name = "type:stepasset/step:pipe_2_step_1/path:aml_asset_file/aml_asset_file"
            elif ipa_config.ipa_backend == "vertex":
                artifact_name = "type:artifact/artifact_name:run_id"
            else:
                artifact_name = None

            try:
                if ipa_config.ipa_backend != "ipazero":
                    run = pipeline_provider.get_run(run_id)
                    job_succeeded = is_job_successful(run, artifact_name)
                else:
                    job_succeeded = check_job_status_using_ipa_endpoint(
                        ipa_config,
                        run_id,
                        pipeline_output_name="param_check",
                        expected_pipeline_output_val=runtime_param_val,
                    )
            except Exception as e:
                pytest.fail(
                    f"failure on platform {ipa_config.ipa_backend}, pipeline {pipe_name}, run ID {run_id}: "
                    f"exception was {e.__class__.__name__}, exception message: {str(e)}"
                )
                # pytest.fail will stop the execution
            assert job_succeeded, assert_message


@pytest.mark.ipa
def test_ipa_submit_with_malformed_body(ipa_config: IpaConfig) -> None:
    """Test submit with malformed body."""
    for pipe_name in ipa_config.published_pipeline_names:
        resp = requests.post(
            f"{ipa_config.ipa_url}/pipelines/{ipa_config.ipa_backend}/published/"
            f"submit/name/{pipe_name}"
            f"/{ipa_config.pipeline_version}?experiment=ipa-test",
            headers=ipa_config.auth_header,
            json="'pipe_param': 'pipe_param_value'",
        )

        resp_data = resp.json()
        assert resp.status_code == 422
        assert resp_data["status_code"] == 422
        assert resp_data["message"] == "body : Input should be a valid dictionary"


@pytest.mark.ipa
def test_ipa_submit_with_path(ipa_config: IpaConfig) -> None:
    """Test submit with wrong path params."""
    # backend non existent
    for pipe_name in ipa_config.published_pipeline_names:
        resp = requests.post(
            f"{ipa_config.ipa_url}/pipelines/NON_EXISTENT/published/"
            f"submit/name/{pipe_name}"
            f"/{ipa_config.pipeline_version}?experiment=ipa-test",
            headers=ipa_config.auth_header,
            json={},
        )

        resp_data = resp.json()
        assert resp.status_code == 404
        assert resp_data["message"] == "unknown backend `NON_EXISTENT`"

        # method is not name or id
        resp = requests.post(
            f"{ipa_config.ipa_url}/pipelines/{ipa_config.ipa_backend}/published/"
            f"submit/something_else/{pipe_name}"
            f"/{ipa_config.pipeline_version}?experiment=ipa-test",
            headers=ipa_config.auth_header,
            json={},
        )

        resp_data = resp.json()
        assert resp.status_code == 422
        assert resp_data["message"] == "path method : the `method` can only be `name` or `id`"

        # missing required experiment
        resp = requests.post(
            f"{ipa_config.ipa_url}/pipelines/{ipa_config.ipa_backend}/published/submit/name/{pipe_name}"
            f"/{ipa_config.pipeline_version}",
            headers=ipa_config.auth_header,
            json={},
        )

        resp_data = resp.json()
        assert resp.status_code == 422
        assert resp_data["message"] == "query experiment : Field required"


@pytest.mark.ipa
def test_non_blocking_endpoints(ipa_config: IpaConfig) -> None:
    """Test non-blocking endpoints - livez runs while querying for pipelines."""

    async def life_z() -> list[datetime]:
        """Run short queries and note when results returned to see if endpoint is not blocked."""
        live_z_resp_times = []
        for _ in range(10):
            try:
                async with httpx.AsyncClient() as client:
                    resp = await client.get(
                        f"{ipa_config.ipa_url}/livez",
                        headers=ipa_config.auth_header,
                    )
                if resp.status_code == 200:
                    live_z_resp_times.append(datetime.now())
            except httpx.HTTPError:
                pass  # we care only about HTTP200 resp times
            await asyncio.sleep(0.5)
        return live_z_resp_times

    async def get_pipes(pipe_name: str) -> list[datetime]:
        """Query list of pipelines which takes long time and might block other endpoints."""
        get_pipes_times = []
        get_pipes_times.append(datetime.now())
        try:
            async with httpx.AsyncClient(timeout=20) as client:  # timeout to 20s to wait for returned query
                resp = await client.get(
                    f"{ipa_config.ipa_url}/pipelines/{ipa_config.ipa_backend}/published/versions/name/{pipe_name}",
                    headers=ipa_config.auth_header,
                )
            if resp.status_code == 202:
                get_pipes_times.append(datetime.now())
        except httpx.TimeoutException:
            # request did not complete before the timeout but could block other endpoints anyway
            get_pipes_times.append(datetime.now())

        return get_pipes_times

    async def main() -> None:
        """Main test logic - check if livez responded while list pipelines was queried."""
        for pipe_name in ipa_config.published_pipeline_names:
            result = await asyncio.gather(life_z(), get_pipes(pipe_name))
            livez_times = result[0]
            get_pipe_times = result[1]
            assert livez_times
            assert get_pipe_times
            assert len(get_pipe_times) == 2
            start = get_pipe_times[0]
            stop = get_pipe_times[1]
            live_z_while_get_pipes = False
            # at least one livez should be returned while published pipelines running
            for i in livez_times:
                if start < i < stop:
                    live_z_while_get_pipes = True
            if not live_z_while_get_pipes and stop - start < timedelta(seconds=2):
                pytest.skip(msg=f"test inconclusive as publish query last less than 2 seconds")
            assert live_z_while_get_pipes

    asyncio.run(main())


@pytest.mark.ipa
@pytest.mark.parametrize("use_kac", (False, True), ids=["no_kac", "kac"])
def test_submit_and_get_stream_on_separate_endpoint(use_kac, ipa_config: IpaZeroIpaConfig) -> None:
    """Test to submit pipeline and get streaming from dedicated endpoint."""
    if ipa_config.ipa_backend not in ["ipazero", "local"]:
        return
    if ipa_config.ipa_backend != "ipazero" and use_kac:
        return

    if ipa_config.ipa_backend == "ipazero":
        ipa_config.using_kac = use_kac

    run_ids = []
    for pipe_name in ipa_config.published_pipeline_names:
        headers = ipa_config.auth_header
        if ipa_config.ipa_backend == "ipazero":
            headers.update(ipa_config.get_kac_headers())
        resp = requests.post(
            f"{ipa_config.ipa_url}/pipelines/{ipa_config.ipa_backend}/"
            f"published/submit/name/{pipe_name}"
            f"/{ipa_config.pipeline_version}?experiment=ipa-test",
            headers=headers,
        )
        better_raise_for_status(resp)
        resp_data = resp.json()
        if ipa_config.ipa_backend == "ipazero" and use_kac:
            kac_mode = resp.headers.get("x-ipa-ipazero-use-kac", "")
            kac_id = resp.headers.get("x-ipa-ipazero-kac-instance-id", "")
            assert kac_mode.lower() == "true", (
                f"expected x-ipa-ipazero-use-kac header to be true but got {kac_mode}, details: {resp}"
                f"resp content: {resp.status_code=} {resp.text=} {resp.headers=}"
            )
            assert kac_id, (
                f"expected x-ipa-ipazero-kac-instance-id header but got {kac_id}, details: {resp}"
                f"resp content: {resp.status_code=} {resp.text=} {resp.headers=}"
            )

        run_ids.append(resp_data["run_id"])
        # this will cache kac_id for next uses
        if ipa_config.ipa_backend == "ipazero":
            ipa_config.update_kac_id_from_headers(resp.headers)

    for run_id in run_ids:
        resp = requests.get(
            f"{ipa_config.ipa_url}/pipelines/{ipa_config.ipa_backend}/stream/{run_id}",
            headers=ipa_config.auth_header,
            stream=True,
        )
        # amount of stream data is synchronized with pipeline_2b

        streaming_data = []
        for idx, i in enumerate(resp.iter_lines(decode_unicode=True)):
            streaming_data.append(i)
        assert len(streaming_data) == 11, (
            f"expected 11 elements but got {len(streaming_data)}, "
            f"content of `streaming_data` list is "
            f"{json.dumps(streaming_data, indent = 2)}, details: {resp}"
        )
        for i in streaming_data:
            my_data = StreamingData.model_validate_json(i)
            if my_data.end_of_streaming:
                assert my_data == StreamingData.emit_eos()
            else:
                assert my_data.name == "my_stream"
                assert isinstance(my_data.data, dict)
                assert my_data.data.keys() == {"test"}
                assert f"this is streaming from run_id `{run_id}`" in my_data.data["test"]

        # as stream is already consumed, we should get EoS whenever we try to get stream again
        resp = requests.get(
            f"{ipa_config.ipa_url}/pipelines/{ipa_config.ipa_backend}/stream/{run_id}",
            headers=ipa_config.auth_header,
            stream=True,
        )
        assert (
            StreamingData.model_validate_json(resp.text) == StreamingData.emit_eos()
        ), f"expected eos, got {resp.text}, details: {resp}"


@pytest.mark.ipa
@pytest.mark.parametrize("use_kac", (False, True), ids=["no_kac", "kac"])
def test_submit_and_get_stream_on_separate_endpoint_with_pipeline_finishing_in_the_middle(
    use_kac,
    ipa_config: IpaZeroIpaConfig,
) -> None:
    """Test to submit pipeline and get streaming while pipeline is running and finishing."""
    if ipa_config.ipa_backend not in ["ipazero", "local"]:
        return
    if ipa_config.ipa_backend != "ipazero" and use_kac:
        return

    if ipa_config.ipa_backend == "ipazero":
        ipa_config.using_kac = use_kac
    headers = ipa_config.auth_header
    run_ids = []
    for pipe_name in ipa_config.published_pipeline_names:
        if ipa_config.ipa_backend == "ipazero":
            headers.update(ipa_config.get_kac_headers())
        resp = requests.post(
            f"{ipa_config.ipa_url}/pipelines/{ipa_config.ipa_backend}/"
            f"published/submit/name/{pipe_name}"
            f"/{ipa_config.pipeline_version}?experiment=ipa-test",
            headers=headers,
        )
        better_raise_for_status(resp)
        resp_data = resp.json()
        run_ids.append(resp_data["run_id"])
        # this will cache kac_id for next uses
        if ipa_config.ipa_backend == "ipazero":
            ipa_config.update_kac_id_from_headers(resp.headers)
    for run_id in run_ids:
        resp = requests.get(
            f"{ipa_config.ipa_url}/pipelines/{ipa_config.ipa_backend}/stream/{run_id}",
            headers=ipa_config.auth_header,
            stream=True,
        )
        # amount of stream data is synchronized with pipeline_2b

        streaming_data = []
        for idx, i in enumerate(resp.iter_lines(decode_unicode=True)):
            if idx == 5:
                # lets wait for pipeline to be finish while iterating over stream
                result = check_job_status_using_ipa_endpoint(ipa_config, run_id)
                assert result, (
                    f"waited for run_id {run_id} to be finished with success but it failed, "
                    f"details {resp} {resp.text}"
                )

            streaming_data.append(i)

        for i in streaming_data:
            my_data = StreamingData.model_validate_json(i)
            if my_data.end_of_streaming:
                assert my_data == StreamingData.emit_eos()
            else:
                assert my_data.name == "my_stream"
                assert isinstance(my_data.data, dict)
                assert my_data.data.keys() == {"test"}
                assert f"this is streaming from run_id `{run_id}`" in my_data.data["test"]

        # as stream is already consumed, we should get EoS whenever we try to get stream again
        resp = requests.get(
            f"{ipa_config.ipa_url}/pipelines/{ipa_config.ipa_backend}/stream/{run_id}",
            headers=ipa_config.auth_header,
            stream=True,
        )
        assert StreamingData.model_validate_json(resp.text) == StreamingData.emit_eos()


@pytest.mark.ipa
@pytest.mark.parametrize(
    ("use_kac", "run_or_submit"),
    [(False, "run"), (False, "submit"), (True, "run"), (True, "submit")],
    ids=["no_kac-run", "no_kac-submit", "kac_run", "kac_submit"],
)
def test_run_or_submit_pipe_redirect_and_get_streaming(run_or_submit, use_kac, ipa_config: IpaZeroIpaConfig) -> None:
    """Test run pipeline and be redirected to receive streaming."""
    if ipa_config.ipa_backend not in ["ipazero", "local"]:
        return

    if ipa_config.ipa_backend != "ipazero" and use_kac:
        return

    if ipa_config.ipa_backend == "ipazero":
        ipa_config.using_kac = use_kac
    redirect_header = {"x-ipa-redirect-to-streaming": "true"}
    my_headers = ipa_config.auth_header or {}
    my_headers.update(redirect_header)
    if ipa_config.ipa_backend == "ipazero":
        my_headers.update(ipa_config.get_kac_headers())
    for pipe_name in ipa_config.published_pipeline_names:
        resp = requests.post(
            f"{ipa_config.ipa_url}/pipelines/{ipa_config.ipa_backend}/"
            f"published/{run_or_submit}/name/{pipe_name}/{ipa_config.pipeline_version}?experiment=ipa-test",
            headers=my_headers,
            stream=True,
        )
        if ipa_config.ipa_backend == "ipazero" and use_kac:
            kac_mode = resp.headers.get("x-ipa-ipazero-use-kac", "")
            kac_id = resp.headers.get("x-ipa-ipazero-kac-instance-id", "")
            assert (
                kac_mode.lower() == "true"
            ), f"expected x-ipa-ipazero-use-kac header to be true but got {kac_mode}, details {resp} {resp.text}"
            assert (
                kac_id
            ), f"expected x-ipa-ipazero-kac-instance-id header but got {kac_id}, details {resp} {resp.text}"

        # this will cache kac_id for next uses
        if ipa_config.ipa_backend == "ipazero":
            ipa_config.update_kac_id_from_headers(resp.headers)
        streaming_data = []
        for i in resp.iter_lines(decode_unicode=True):
            streaming_data.append(i)
        assert len(streaming_data) == 11, (
            f"expected 11 elements but got {len(streaming_data)}, "
            f"content of `streaming_data` list is "
            f"{json.dumps(streaming_data, indent = 2)}, details {resp} {resp.text}"
        )
        for i in streaming_data:
            my_data = StreamingData.model_validate_json(i)
            if my_data.end_of_streaming:
                assert my_data == StreamingData.emit_eos()
            else:
                assert my_data.name == "my_stream"
                assert isinstance(my_data.data, dict)
                assert my_data.data.keys() == {"test"}
                assert f"this is streaming from run_id" in my_data.data["test"]


@pytest.mark.ipa
def test_get_stream_when_run_not_exists(ipa_config: IpaConfig) -> None:
    """Test try to get stream from non-existent run_id."""
    if ipa_config.ipa_backend not in ["ipazero", "local"]:
        return

    run_id = "some_non_existent_run_id"
    resp = requests.get(
        f"{ipa_config.ipa_url}/pipelines/{ipa_config.ipa_backend}/stream/{run_id}",
        headers=ipa_config.auth_header,
        stream=True,
    )
    resp_data = resp.json()
    assert resp_data["status_code"] == 404
    assert f"run `{run_id}` does not exists" in resp_data["message"]


@pytest.mark.ipa
@pytest.mark.parametrize("use_kac", (False, True), ids=["no_kac", "kac"])
def test_hot_reload_on_ipazero(use_kac, ipa_config: IpaZeroIpaConfig) -> None:
    """Update hot_reload tracking branch and check if hot reload pick it up on ipazero."""
    if ipa_config.ipa_backend != "ipazero":
        return

    ipa_config.using_kac = use_kac
    yml = ruamel.yaml.YAML()
    yml.width = 999999

    ipa_workflows = [
        Path(x) for x in Path().glob(".github/workflows/ipa_aks*") if not Path(x).name.startswith("ipa_aks_undeploy")
    ]
    hot_reload_branch_to_track = None
    for wkf_ipa in ipa_workflows:
        ipa_workflow_content = yml.load(wkf_ipa)
        for idx, step in enumerate(ipa_workflow_content["jobs"]["ipa_build_deploy"]["steps"]):
            if step.get("name", "") == "Build and push final IPA image":
                if step.get("env", {}).get("HOT_RELOAD_USER_BRANCH", ""):
                    hot_reload_branch_to_track = ipa_workflow_content["jobs"]["ipa_build_deploy"]["steps"][idx]["env"][
                        "HOT_RELOAD_USER_BRANCH"
                    ]
                    break
    if not hot_reload_branch_to_track:
        assert False, "Hot reload branch not found after globbing  `.github/workflows/ipa_aks*`"

    pipe_2b = [Path(x) for x in Path().glob("src/**/*pipeline_2b.yml")]
    pipe_2_step_1 = [Path(x) for x in Path().glob("src/**/pipe_2_step_1.py")]

    assert len(pipe_2b) == 1, f"there should be only one pipeline_2b.py found for hot_reload test but found {pipe_2b}"
    assert (
        len(pipe_2_step_1) == 1
    ), f"there should be only one pipe_2_step_1.py found for hot_reload test but found {pipe_2_step_1}"

    pipe_2b_path = pipe_2b[0]
    pipe_2_step_1_path = pipe_2_step_1[0]
    assert pipe_2b_path.is_file()
    assert pipe_2_step_1_path.is_file()

    # create script to git update hot-reload branch
    update_script_path = Path("test/update_hot_reload_branch.sh")
    update_script_content = """#!/bin/bash
set -xe
# Assign arguments to variables
hot_remote_branch=$1

git config --global credential.https://github.com/procter-gamble/.helper "! f() \
{ echo username=pgcw; echo password=$GITHUB_TOKEN; }; f"
git config --global user.email "pgcw@pg.com"
git config --global user.name "pgcw"
rm -rf hot_reload_repo/
mkdir hot_reload_repo/
hot_remote_repo="$(git remote get-url origin)"
git -C hot_reload_repo/ clone $hot_remote_repo --branch $hot_remote_branch --depth 1 .
cp -r src/* hot_reload_repo/src/
git -C hot_reload_repo/ add --all
git -C hot_reload_repo/ commit -m  'update hot reload branch with local changes for relval testing'
git -C hot_reload_repo/ push -f origin HEAD:$hot_remote_branch
git config --global --unset credential.https://github.com/procter-gamble/.helper"""
    with open(update_script_path, "w") as f:
        f.write(update_script_content)
    os.chmod(update_script_path, 0o755)

    # update pipeline_name in pipeline_2b
    pipeline_content = yml.load(pipe_2b_path)

    new_pipeline_name = f"pipeline_2b_hot_reload_{str(int(time.time()))}"
    new_pipeline_path = pipe_2b_path.parent / f"{new_pipeline_name}.yml"
    pipeline_content["name"] = new_pipeline_name
    yml.dump(pipeline_content, new_pipeline_path)

    # update pipe2_step1 hot-reload placeholder
    new_pipeline_output_val = f"HOT_RELOAD_PLACEHOLDER_UPDATED at {datetime.now().isoformat()}"
    with open(pipe_2_step_1_path, "r") as f:
        content_lines = f.readlines()
    for idx, line in enumerate(content_lines):
        if "HOT_RELOAD_PLACEHOLDER" in line:
            content_lines[idx] = f'        self.outputs["hot_reload"] = "{new_pipeline_output_val}"\n'

    with open(pipe_2_step_1_path, "w") as f:
        f.writelines(content_lines)
    # commit to hot-reload branch
    output = subprocess.run([str(update_script_path), hot_reload_branch_to_track], capture_output=True)
    script_output = output.stdout.decode("utf-8") + "\n #### STDERR below ####" + output.stderr.decode("utf-8")
    assert output.returncode == 0, f"error while updating hot-reload branch, script output: {script_output}"

    # check if hot-reload is working on pulling pipelines in provider
    resp = requests.get(
        f"{ipa_config.ipa_url}/pipelines/{ipa_config.ipa_backend}/published/versions/name/{new_pipeline_name}",
        headers=ipa_config.auth_header,
    )
    assert resp.status_code == 202, f"expected 202 but got {resp.status_code}, details: {resp.status_code} {resp.text}"

    # submit pipeline and check if resp has changes
    kac_headers = ipa_config.get_kac_headers()
    my_headers = ipa_config.auth_header
    my_headers.update(kac_headers)

    resp = requests.post(
        f"{ipa_config.ipa_url}/pipelines/{ipa_config.ipa_backend}"
        f"/published/submit/name/{new_pipeline_name}/{ipa_config.pipeline_version}?experiment=ipa-test",
        headers=my_headers,
        json={"check_if_scope_is_identical_to": "pl", "scope": "pl"},
    )
    better_raise_for_status(resp)
    ipa_config.update_kac_id_from_headers(resp.headers)
    resp_data = resp.json()
    assert "message" in resp_data
    assert resp_data["pipeline_name"] == new_pipeline_name
    assert "pipeline_id" in resp_data
    assert "run_id" in resp_data

    run_id = resp_data["run_id"]

    resp_data = None
    start_time = time.time()
    while time.time() - start_time < TIMEOUT_WAIT_PIPELINE:
        resp = requests.get(
            f"{ipa_config.ipa_url}/pipelines/{ipa_config.ipa_backend}/runs/{run_id}", headers=ipa_config.auth_header
        )
        better_raise_for_status(resp)
        resp_data = resp.json()
        if "status" in resp_data and resp_data["status"] in (RunStatus.SUCCEEDED.value, RunStatus.FAILED.value):
            break
    if not resp_data:
        assert False, (
            f"pipeline {new_pipeline_name} did not finish in {TIMEOUT_WAIT_PIPELINE} seconds, "
            f"details {resp} {resp.text}"
        )

    assert (
        resp_data["status"] == RunStatus.SUCCEEDED.value
    ), f"pipeline {new_pipeline_name} did not finish with success"
    assert resp_data.get("outputs", {}).get("hot_reload") == new_pipeline_output_val


@pytest.mark.ipa
def test_ipazero_enabled_with_aml_dbr(ipa_config: IpaConfig) -> None:
    """Test when aml or dbr backends are available if ipazero is enabled."""
    if ipa_config.ipa_backend_type in ["aml", "dbr"]:
        assert is_ipazero_enabled() is True
    else:
        assert True


@pytest.mark.ipa
@pytest.mark.parametrize("method", ("run", "submit"), ids=["using_run", "using_submit"])
def test_ipazero_run_or_submit_2_pipes_on_kac_instance(method, ipa_config: IpaConfig) -> None:
    """Run or submit 2 pipes on the same kac instance to reuse it.

    Run 2 pipes on sip, get the resp, when pipes finishes get pipe status and compare.
    """
    if ipa_config.ipa_backend != "ipazero":
        return
    if method == "run":
        return
    runs = []
    if ipa_config.ipa_backend == "ipazero":
        ipa_config.using_kac = True
    runtime_param_val = "this should be in the output"
    pipe_params = {"init_param": runtime_param_val}

    for pipe_name in ipa_config.published_pipeline_names:
        my_headers = ipa_config.auth_header
        if ipa_config.ipa_backend == "ipazero":
            my_headers.update(ipa_config.get_kac_headers())

        resp = requests.post(
            f"{ipa_config.ipa_url}/pipelines/"
            f"{ipa_config.ipa_backend}/published/{method}/name/{pipe_name}"
            f"/{ipa_config.pipeline_version}?experiment=ipa-test",
            headers=my_headers,
            json=pipe_params,
        )
        better_raise_for_status(resp)
        resp_data = resp.json()
        runs.append(resp_data)
        my_headers = ipa_config.auth_header
        if ipa_config.ipa_backend == "ipazero":
            ipa_config.update_kac_id_from_headers(resp.headers)
            my_headers.update(ipa_config.get_kac_headers())
        resp = requests.post(
            f"{ipa_config.ipa_url}/pipelines/"
            f"{ipa_config.ipa_backend}/published/{method}/name/{pipe_name}"
            f"/{ipa_config.pipeline_version}?experiment=ipa-test",
            headers=my_headers,
            json=pipe_params,
        )
        better_raise_for_status(resp)
        resp_data = resp.json()
        runs.append(resp_data)

    for run in runs:
        run_id = run["run_id"]
        job_succeeded = check_job_status_using_ipa_endpoint(ipa_config, run_id)
        resp = requests.get(
            f"{ipa_config.ipa_url}/pipelines/{ipa_config.ipa_backend}/runs/{run_id}", headers=ipa_config.auth_header
        )
        better_raise_for_status(resp)
        resp_data = resp.json()
        assert resp_data.get("outputs")
        assert resp_data.get("status") == RunStatus.SUCCEEDED.value
        if method == "run":  # compare what was returned exactly after run against from `get run` endpoint
            assert run.get("status") == resp_data.get(
                "status"
            ), f"status mismatch {run.get('status')} != {resp_data('status')}, full response: {resp_data}"
            assert run.get("outputs") == resp_data.get(
                "outputs"
            ), f"outputs mismatch {run.get('outputs')} != {resp_data('outputs')}. "
        assert (
            resp_data.get("outputs", {}).get("param_check") == runtime_param_val
        ), f"pipeline did not returned updated value within param_check, full response :{resp_data}"
        assert job_succeeded, f"executing pipeline {run['pipeline']['name']} with run_id {run_id} failed"
