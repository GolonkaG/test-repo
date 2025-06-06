"""Tag validation."""

import argparse
import logging
from pathlib import Path

import yaml
from aif.pyrogai.const.platform import Platform
from aif.pyrogai_relval import RelValLoggingFormatter
from aif.rhea.utils.naming import get_published_pipeline_display_name

_logging_formatter = RelValLoggingFormatter()
logging.basicConfig(level=logging.INFO)
for _handler in logging.getLogger().handlers:
    _handler.setFormatter(_logging_formatter)
logger = logging.getLogger("tag validation")


def load_provider_file(provider_file: Path) -> dict:
    """Load provider file and return dictionary with loaded data."""
    with open(provider_file, "r") as prov_file:
        return yaml.safe_load(prov_file)


def check_dbr_tag(provider_data: dict, tag_key, tag_value, name, published):
    """Check if tags are properly set in DBR run."""
    from azure.identity import DefaultAzureCredential
    from azure.keyvault.secrets import SecretClient
    from databricks.sdk import WorkspaceClient

    # connect to AKS and get DBR token
    keyvault = provider_data["details"]["keyvault"]
    host = provider_data["details"]["host"]
    client = SecretClient(vault_url=f"https://{keyvault}.vault.azure.net/", credential=DefaultAzureCredential())

    dbr_client = WorkspaceClient(
        host=host,
        token=client.get_secret("DBR-TOKEN").value,
    )
    pipelines = list(dbr_client.jobs.list())

    if not any(pipeline.settings.tags.get(tag_key) == tag_value for pipeline in pipelines):
        raise Exception(
            f"❌ pipeline {name} with the tag {tag_key}:{tag_value} is not found, "
            "which means the pipeline does not have the tags properly set"
        )
    else:
        logger.info(f"✅ pipeline {name} with the tag {tag_key}:{tag_value} found")


def check_aml_tag(provider_data: dict, tag_key, tag_value, name, published):
    """Check if tags are properly set in AML run."""
    from azure.ai.ml import MLClient
    from azure.identity import DefaultAzureCredential

    subscription_id = provider_data["details"]["client_info"]["subscription_id"]
    resource_group = provider_data["details"]["client_info"]["resource_group"]
    workspace = provider_data["details"]["client_info"]["workspace_name"]

    ml_client = MLClient(DefaultAzureCredential(), subscription_id, resource_group, workspace)
    found = False
    if published:
        for endpoints in ml_client.batch_endpoints.list().by_page():
            for endpoint in endpoints:
                try:
                    deployment = ml_client.batch_deployments.get(name=name, endpoint_name=endpoint.name)
                    if deployment.tags.get(tag_key) == tag_value:
                        found = True
                        break
                except Exception:
                    continue
    else:
        for pipelines in ml_client.jobs.list().by_page():
            if any(pipeline.tags.get(tag_key) == tag_value for pipeline in pipelines):
                found = True
                break

    if not found:
        raise Exception(
            f"❌ pipeline {name} with the tag {tag_key}:{tag_value} is not found, "
            "which means the pipeline does not have the tags properly set"
        )
    else:
        logger.info(f"✅ pipeline {name} with the tag {tag_key}:{tag_value} found!")


def check_vertex_tag(provider_data: dict, tag_key, tag_value, name, published):
    """Check if labels are properly set in Vertex run."""
    from aif.rhea.vertex.utils_shared import sanitize_label_name, sanitize_vertex_name
    from google.cloud.aiplatform import PipelineJob

    gcp_project_id = provider_data["details"]["gcp_project_id"]
    sa_account = provider_data["details"]["service_account"]
    region = provider_data["details"]["region"]
    repository = provider_data["details"].get("artifact_registry_pipelines") or f"pipelines-{sa_account}"

    name = get_published_pipeline_display_name(
        environment_name="dev", name=name, sanitize=False, name_limit=128, workspace_name=gcp_project_id
    )
    name = sanitize_vertex_name(name)
    tag_key = sanitize_label_name(tag_key)
    tag_value = sanitize_label_name(tag_value)

    if published:
        from aif.rhea.vertex.utils import ArtifactRegistry

        ar = ArtifactRegistry(gcp_project_id, region, repository)
        try:
            pipeline = ar.list_pipeline_tags(pipeline_name=name)
        except Exception:
            pipeline = None

    else:
        pipeline = PipelineJob.list(
            project=gcp_project_id,
            location=region,
            filter=f"labels.{tag_key}={tag_value}",
            enable_simple_view=True,
        )
    if not pipeline:
        raise Exception(
            f"❌ pipeline {name} with the label {tag_key}:{tag_value} is not found, "
            "which means the pipeline does not have the tags properly set"
        )
    else:
        logger.info(f"✅ pipeline {name} with the label {tag_key}:{tag_value} is found!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="tag validation")
    parser.add_argument("provider_config", type=Path, help="provider file in yaml format")
    parser.add_argument("tag_key", type=str, help="tag key")
    parser.add_argument("tag_value", type=str, help="tag value")
    parser.add_argument("name", type=str, help="pipeline/deployment name")
    parser.add_argument("--published", dest="published", action="store_true", help="Set published to True")

    args = parser.parse_args()
    provider_data = load_provider_file(args.provider_config)
    provider = provider_data["platform"]

    if provider == Platform.VERTEX:
        check_vertex_tag(provider_data, args.tag_key, args.tag_value, args.name, args.published)
    if provider == Platform.DBR:
        check_dbr_tag(provider_data, args.tag_key, args.tag_value, args.name, args.published)
    if provider == Platform.AML:
        check_aml_tag(provider_data, args.tag_key, args.tag_value, args.name, args.published)
