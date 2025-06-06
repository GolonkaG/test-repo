"""Pipe1Step2."""

from aif.pyrogai.const import Platform
from aif.pyrogai.steps.step import Step
from aif.pyrogai.tools.log import add_secret_to_sensitivity_formatter


class Pipe1Step2(Step):
    """Pipe1Step2."""

    def run(self) -> None:
        """Runs step."""
        self.logger.info(f"hello! I am 2nd step of pipeline_1, and y name is {__name__}")
        self.logger.info(f"run id: {self.run_id}")
        self.logger.info(f"experiment: {self.experiment_name}")
        self.logger.info(f"run timestamp: {self.run_timestamp}")

        # ===[ Sensitivity formatter ] ===
        add_secret_to_sensitivity_formatter(
            logger=self.logger, secret_list=["test_secret"]
        )  # ex to redact list of secret
        self.logger.info("My secret is test_secret.")

        # ===[ AML Client ] ===
        if self.platform in [Platform.AML, Platform.DBR, Platform.LOCAL] and self.provider.details.client_info:
            self.logger.debug(
                f"Provider client info details: \n"
                f"Default datastore: {self.ml_client.datastores.get_default()}\n"
                f"Storage account name: {self.provider.details.client_info.storage_account}\n"
                f"Container name: {self.provider.details.client_info.container_name}\n"
            )

        # ===[ Loading model from mlflow ] ===
        self.logger.info(f"Loading a trained model from path: {self.inputs['model_uri']}")

        some_model = self.mlflow.sklearn.load_model(self.inputs["model_uri"])
        self.logger.info(f"Model: {some_model} loaded.")

        # ===[ IoContext ]===
        # Read back what we"ve written on Step 1.
        # We will remove the `if` once all platforms are supported.
        if self.platform in (
            Platform.AML,
            Platform.LOCAL,
            Platform.DBR,
            Platform.VERTEX,
        ):
            fn = self.ioctx.get_fn("somefile.txt")
            with open(fn) as fp:
                content = fp.read()
            self.logger.info(f"file content: {content.strip()}")

            # test get_fns
            paths = [self.ioctx.get_output_fn(fp) for fp in self.inputs["nested_directories_test"]]
            for file in self.ioctx.get_fns("test_files/**/*.txt"):
                assert file in paths, f"File {file} not found in ioctx.get_fns"
                self.logger.debug(f"Found file {file}")
        else:
            self.logger.warning(f"IoContext not yet supported for platform {self.platform.value}")

        # ===[ Input and Output of Basic Data Types ]===
        # We read from input slot `i_love_popcorns`, defined as output in another step
        slot_name = "i_love_popcorns"
        data = self.inputs[slot_name]
        self.logger.info(f"reading information from slot `{slot_name}`: {data}")

        # ===[ Input of pandas-on-Spark DataFrame using Delta Lake table ]===
        if self.platform == Platform.DBR:
            self.logger.info(f"loading dataframe from step1_output.delta")
            df = self.inputs["dbr_delta_table"]
            self.logger.info(f"df of type {type(df).__name__} - content: {df}")

        # ===[ Input as AML file/folder ]===
        if self.platform == Platform.AML:
            with open(self.inputs["aml_asset_file"], "r") as f:
                data = f.read()
            self.logger.info(data)

            with open(self.inputs["aml_asset_folder"] / "tmp.txt", "r") as f:
                data = f.read()
            self.logger.info(data)

        # ===[ Input as a Kubeflow Artifact (Vertex only) ]===
        if self.platform == Platform.VERTEX:
            slot_name = "kfp_md_report"
            md = self.inputs[slot_name]
            self.logger.info(f"re-stored Vertex artifact from input slot {slot_name}: {md}")

            slot_name = "vertex_csv_table"
            table = self.inputs[slot_name]
            self.logger.info(f"re-stored Vertex artifact from input slot {slot_name}: {table}")

            slot_name = "vertex_md_plot"
            md_and_fig = self.inputs[slot_name]
            self.logger.info(f"re-stored Vertex artifact from input slot {slot_name}: {md_and_fig}")

        # ===[ Read files from a cloud input slot ]===
        if self.platform != Platform.LOCAL:
            self.logger.info("reading files from a cloudfile directory")
            cfd = self.inputs["cloud_directory_slot"]
            self.logger.info(f"returned path is: {cfd}, contents:")
            for i, p in enumerate(cfd.glob("**/*"), start=1):
                self.logger.info(f"#{i}: {p}")
            self.logger.info("end of listing")
