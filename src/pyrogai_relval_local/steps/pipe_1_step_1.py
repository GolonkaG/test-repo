"""A demo step.

It looks simplistic but it's actually... simple!
"""

import json
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from uuid import uuid4

import pandas as pd
from aif.pyrogai.const import Platform
from aif.pyrogai.ioutils import write_any
from aif.pyrogai.steps.step import Step
from sklearn import datasets, svm


class Pipe1Step1(Step):
    """Example step."""

    def run(self) -> None:
        """Run a sample step.

        This step serves the purpose of showcasing what features are available within each step.
        """
        # ===[ Logging ]===
        # - We get a pre-configured logger
        # - Depending on the running platform (local, cloud),
        #   logging will automatically end up to the proper places
        #   (saved as a file, printed on screen, BigQuery...)
        self.logger.info("hello, this is step 1")
        py_ver = " ".join(str(sys.version).split("\n"))
        self.logger.info(f"Python runtime version information: {py_ver}")
        self.logger.debug("Debug message")

        if self.platform in (Platform.VERTEX, Platform.LLICRJOB, Platform.LLICRSERVICE):
            # Make sure that on GCP we have structured logging enabled
            from google.cloud.logging_v2.handlers import CloudLoggingHandler

            if not any(isinstance(handler, CloudLoggingHandler) for handler in self.logger.handlers):
                raise RuntimeError("CloudLoggingHandler has been lost during the process.")

        # ===[ Runtime Parameters ]===
        # - Parameters provided the moment a pipeline/step is triggered
        # - Regardless of the runtime platform, they are simply available as a dictionary
        empty_param = self.runtime_parameters.get("empty_param", False)
        if empty_param != "" and empty_param is not False:
            raise RuntimeError(f"`empty_param` set to: `{empty_param}`. Should be empty string.")

        empty_cli_param = self.runtime_parameters.get("empty_cli", False)
        if empty_cli_param != "" and empty_cli_param is not False:
            raise RuntimeError(f"`empty_cli` set to: `{empty_cli_param}`. Should be empty string.")

        for param_name, param_value in self.runtime_parameters.items():
            self.logger.info(f"runtime parameter `{param_name}` has value `{param_value}`")

            # - Check if a runtime parameter from CLI has overridden the default value
            if self.experiment_name == "OVERRIDETEST":
                if self.platform in (Platform.AML, Platform.VERTEX):
                    if param_name == "random_state" and param_value not in (
                        "'1234'",
                        '"1234"',
                        "1234",
                    ):
                        raise RuntimeError(
                            "Pipeline parameter `random_state` has not been overridden by a runtime CLI param."
                        )

        # Check a runtime parameter that is a string encoded to JSON with a sequence of three quotes
        if "some_json_encoded_parameter" in self.runtime_parameters:
            self.logger.info(
                f"test string runtime parameter parsing to JSON with problematic quotes "
                f"- raw value: {self.runtime_parameters['some_json_encoded_parameter']}"
            )
            dict_param = json.loads(self.runtime_parameters["some_json_encoded_parameter"])
            assert dict_param["single_quotes"] == "aaa'''bbb"
            assert dict_param["double_quotes"] == 'aaa"""bbb'
            self.logger.info(f"single/double quotes in JSON are escaped correctly :)")
        else:
            self.logger.warning("skipping test for JSON encoded parameter as `some_json_encoded_parameter` is missing")

        # Make sure we only have the runtime parameters we want, and nothing else,
        # but only if we are on a release validation context
        # (heuristically identified by the presence of `some_json_encoded_parameter`)
        # and only if this is not a parallel step
        from aif.pyrogai.pipelines.models.pipeline import PipelineModel

        is_parallel = any(PipelineModel.is_param_parallel(p) for p in self.runtime_parameters.keys())
        if "some_json_encoded_parameter" in self.runtime_parameters and not is_parallel:
            expected_params = {
                "empty_cli",
                "empty_param",
                "some_json_encoded_parameter",
                "random_state",
                "test_int",
                "description",
                "dqstep_unittests",
                "boosting",
                "learning_rate",
                "metric_rate",
                "num_boost_round",
                "num_iterations",
                "num_leaves",
                "num_threads",
                "seed",
                "verbose",
                "a",
                "b",
            }
            # We exclude parallel steps params from here
            actual_params = {p for p in self.runtime_parameters.keys() if not PipelineModel.is_param_parallel(p)}
            missing_params = expected_params - actual_params
            extra_params = actual_params - expected_params
            if actual_params or extra_params:
                raise KeyError(
                    f"Mismatch between expected and actual runtime parameters - "
                    f"missing: {', '.join(missing_params)}; extra: {', '.join(extra_params)}"
                )

        # ===[ Secrets ]===
        # - Secrets are loaded from the correct secret provider according to the platform
        #   (Azure KeyVault, Google Secret Manager, or locally from `secrets.json`, which is
        #   .gitignored)
        # - Secrets can be environment-aware: if you have different secrets providing access to
        #   different resources according to your environment, the correct secret will be
        #   transparently loaded
        # - Secrets can exist in pools: a single "secret manager" secret can contain
        # multiple secrets
        try:
            self.logger.warning(f"do not tell this secret to anyone! value: {self.secrets['metasecret']}")
        except Exception as e:
            self.logger.error(f"we cannot access secrets: {e.__class__.__name__} - {str(e)}")
        try:
            self.logger.warning(f"do not tell this secret (from pool) to anyone! value: {self.secrets['from-pool']}")
        except Exception as e:
            self.logger.error(f"we cannot access pooled secrets: {e.__class__.__name__} - {str(e)}")

        # ===[ Configuration Module ]===
        self.logger.info(f"configuration module `{self.config_module}`")

        # ===[ Nested Configuration ]===
        # - Configuration is split into multiple JSON or YAML files
        # - Files have a naming convention, representing the "scope"
        # - Scope is represented by strings separated by underscores, and a scope of `pl_baby-care`
        #   for instance inherits and extends the main configuration and the `pl` configuration,
        #   so if you specify such scope the system will load the following three files in order:
        #   * config.json
        #   * config_pl.json
        #   # config_pl_baby-care.json
        # - Those files have a special syntax for _replacing_ values and for _appending_ to them
        country = self.config["general"].get("country", "<no country>")
        list_of_values = self.config["general"].get("list_of_values", [])
        category = self.config["general"].get("product_category", "<undefined>")
        self.logger.info(f"processing data for country {country}, category {category}")
        self.logger.info(f"list of values: {', '.join([str(x) for x in list_of_values])}")

        # ===[ Configuration Scope ]===
        self.logger.info(f"running on scope `{self.scope}`")

        # ===[ Some generic Runtime Information ] ===
        self.logger.info(
            f"run timestamp - you can use it as your reference date (same in all steps): {self.run_timestamp}"
        )
        self.logger.info(f"platform-specific Run ID: {self.run_id}")

        # ===[ GCP pipeline-root ]===
        if self.platform == Platform.VERTEX and self.provider:
            self.logger.info(f"pipeline root: {self.provider.details.pipeline_root}")

        if self.platform == Platform.AML:
            self.logger.info(f"container name: {self.provider.details.client_info.container_name}")
            self.logger.info(f"storage account: {self.provider.details.client_info.storage_account}")

        # ===[ IoContext ]===
        # - Reading and writing on files occurs the same way you would do locally
        # - There is a special "working directory" that is shared across steps: every file you
        #   write there will be
        #   accessible to all the other steps
        # - Synchronization of files between the steps happens transparently, regardless of the
        #   running platform
        # - You don"t need to know where the work directory is; just use relative files and:
        #  * self.ioctx.get_output_fn("relative/path.txt") --> get full path of file to write
        #  * self.ioctx.get_fn("relative/path.txt") --> get full path of file to read
        # - I/O operations are smart and files are downloaded lazily
        fn = self.ioctx.get_output_fn("somefile.txt")
        self.logger.info(f"note that the file name is {fn}")
        with open(fn, "w") as fp:
            fp.write("hello AIF\n")

        # test get_fns pattern matching
        raw_list = [
            "test_files/dummy_data.txt",
            "test_files/sub0/dummy_data.txt",
            "test_files/sub0/sub1/dummy_data.txt",
            "test_files/sub01/sub11/sub21/dummy_data.txt",
        ]
        self.outputs["nested_directories_test"] = raw_list

        paths = [self.ioctx.get_output_fn(fp) for fp in raw_list]
        for fn in paths:
            with open(fn, "w") as fp:
                fp.write("hello AIF\n")

        # ===[ Input and Output of Basic Data Types ]===
        # We have an input slot called `i_love_fettuccini`, as defined in `pipeline_1.yml`.
        # We output it here
        slot_name = "i_love_fettuccini"
        data = self.inputs[slot_name]
        self.logger.info(f"input slot `{slot_name}` value is {data} (type: {type(data).__name__})")

        # And we also have an output slot called `i_love_popcorns`, we use it for storing
        # information for other steps
        slot_name = "i_love_popcorns"
        self.outputs[slot_name] = {
            "this": "is a dictionary",
            "a list": [1, 2, 3],
            "a tuple": (1, 2, 3),
        }

        # Here, we produce a file that we will use later for data quality,
        # and we showcase `write_any()`
        fn = self.ioctx.get_output_fn("data/sample_data_file.parquet")
        items = [100001, 100002, 100003, 100004, 100005, 100006, 100007]
        descs = ["a", "b", "c", "d", "e", "f", "g"]
        values = [1, 2, 3, 4, 5, 6, 7]
        df = pd.DataFrame(
            {
                "Item Number": items,
                "Item Desc": descs,
                "Order Value": values,
            }
        )
        write_any(df, fn)

        # ===[ Input and Output of Spark DataFrame using Delta Lake table ]===
        if self.platform == Platform.DBR:
            df = pd.DataFrame({"feature1": [1, 2, 3, 4], "feature2": ["a", "b", "c", "d"], "label": [1, 1, 0, 2]})
            self.outputs["dbr_delta_table"] = df
            self.logger.info(f"saving dataframe in step 1")

        # ===[ Output as AML Asset (AML only) ]===
        if self.platform == Platform.AML:
            with open("tmp.txt", "w") as f:
                f.write("Hello from AML Asset - uri_file!")
            self.outputs["aml_asset_file"] = "tmp.txt"

            filepath = Path("somedir/tmp.txt")
            filepath.parent.mkdir(exist_ok=True, parents=True)
            with open(filepath, "w") as f:
                f.write("Hello from AML Asset - uri_folder!")
            self.outputs["aml_asset_folder"] = filepath.parent

        html = """<!DOCTYPE html>
        <html lang="en">
        <head>
            <title>Artifact</title>
        </head>
        <body>
            HTML artifact.
        </body>
        </html>"""

        # ===[ Output as MLflow Artifact (AML, DBR only) ]===
        if self.platform in (Platform.AML, Platform.DBR):
            with NamedTemporaryFile(mode="w") as tf:
                tf.write(html)
                tf.flush()
                self.outputs["html_artifact"] = tf.name  # will read content from temporary file

        # ===[ Output as a KFP Artifact (Vertex only) ]===
        if self.platform == Platform.VERTEX:
            self.outputs["vertex_html_report"] = html
            self.outputs["kfp_md_report"] = "# Some Markdown\n\n* yay1\n* yay2\n\n_Bye!_\n"

            table = pd.DataFrame({"feature1": [1, 2, 3, 4], "feature2": ["a", "b", "c", "d"], "label": [1, 1, 0, 2]})
            slot_name = "vertex_csv_table"
            self.outputs[slot_name] = table
            self.logger.info(f"{self.run_id} stored KFP artifact as output slot {slot_name}")

            table_mc = pd.DataFrame({"x": [0, 1], "y": [1, 0]})
            slot_name = "vertex_csv_mc_table"
            self.outputs[slot_name] = table_mc
            self.logger.info(f"{self.run_id} stored Vertex AI artifact as output slot {slot_name}")

            import matplotlib.pyplot as plt
            import numpy as np

            fig, ax = plt.subplots()
            fig.suptitle("sin(x)")
            ax.set_title("Axes", loc="left")
            x = np.arange(0, 5, 0.1)
            y = np.sin(x)
            plt.plot(x, y)

            slot_name = "vertex_md_plot"
            self.outputs[slot_name] = fig
            self.logger.info(f"{self.run_id} stored Vertex AI artifact as output slot {slot_name}")

        # ===[ MLflow: track something ]===
        if self.mlflow:
            self.mlflow.log_metric("everything_works", 123)
            self.mlflow.log_param("test me", "something")

        # ===[ BigQuery: test on temporary_table ]===
        if self.platform == Platform.VERTEX:
            bq_input = self.inputs["bigquery_slot"]
            table_name = (
                f"{self.provider.details.gcp_project_id}.{self.provider.details.bq_dataset}"
                f".temp_table_{str(uuid4().hex)}"
            )
            temp_table = bq_input.create_temp_table(table_name, [("col_1", "string", "")])
            bq_input.insert_rows(temp_table, [{"col_1": "test"}])
            result = bq_input.to_pandas(f"SELECT * FROM `{temp_table}`")
            self.logger.info(f"BigQuery temporary table {temp_table} rows: {result}")

        # ===[ Write an output file using cloud:// ]===
        # Note: works in local mode too but we skip the test locally
        if "cloud_output_slot" in self.outputs and self.platform != Platform.LOCAL:
            self.logger.info("attempting to use a cloud:// file for slot `cloud_output_slot`")
            with NamedTemporaryFile() as f:
                f.write(b"some content\\nsome more content\\n")
                f.flush()
                self.outputs["cloud_output_slot"] = f.name  # this is where upload occurs
        elif self.platform != Platform.LOCAL:
            self.logger.warning("we will not use output slot `cloud_output_slot`: not found")

        # ===[ Write an output directory using cloud:// ]===
        # Note: works in local mode too but we skip the test locally
        if self.platform != Platform.LOCAL:
            with TemporaryDirectory() as tmpd:
                prefix = Path(tmpd)
                for count in range(1, 11):
                    p = prefix / f"subdir_{count}" / f"file_{count}.txt"
                    p.parent.mkdir(parents=True, exist_ok=True)
                    with open(p, "w") as fp:
                        fp.write(f"content of file number {count}")
                # Now that we"ve produced the files, we write everything to the output slots
                self.logger.info(f"local temporary directory {prefix} will be staged as a cloud output slot")
                self.outputs["cloud_directory_slot"] = tmpd
                self.logger.info(f"end of staging files on a dir-like output slot")
                del prefix

        # Write files to ADLS: assigning the path to self.outputs will instantly dump them to ADLS
        if self.platform in (Platform.AML, Platform.DBR):
            self.logger.info("writing files to subfolders")
            with TemporaryDirectory() as tmpd:
                tmp_path = Path(tmpd)
                for count in range(1, 11):
                    p = tmp_path / f"runid_{self.run_id}" / f"subdir_{count}" / f"file_{count}.txt"
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_text(f"content of file number {count}")
                self.outputs["adls_folder_with_subfolders_output"] = tmp_path

        # Since files were written automatically,
        # we are going to read them back here and check their content
        if self.platform in (Platform.AML, Platform.DBR):
            self.logger.info("reading files from subfolders")
            tmp_path = self.inputs["adls_folder_with_subfolders_input"]
            for count in range(1, 11):
                p = tmp_path / f"subdir_{count}" / f"file_{count}.txt"
                if p.read_text() != f"content of file number {count}":
                    raise ValueError(f"content of {p} is not as expected")

        if self.runtime_parameters["dqstep_unittests"].lower() != "true":
            clf = svm.SVC()
            X, y = datasets.load_iris(return_X_y=True)
            clf.fit(X, y)

            # Example how to log/register model with tags
            mlinfo = self.mlflow.log_model_with_tags(
                classifier=clf,
                model_name="some_modelname",
                flavor="sklearn",
                tags={"tag1": "val1"},
            )

            self.outputs["model_uri"] = mlinfo.model_uri
            self.logger.info(f"The model has been trained and saved to: {mlinfo.model_uri}")
