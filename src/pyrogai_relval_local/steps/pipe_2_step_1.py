"""Pipe2Step1."""

import json
import tempfile
from pathlib import Path
from time import sleep

from aif.pyrogai.common.utils import str_to_bool
from aif.pyrogai.const import Platform
from aif.pyrogai.steps.step import Step
from aif.pyrogai.tools.log import add_secret_to_sensitivity_formatter


class Pipe2Step1(Step):
    """Pipe2Step1."""

    def run(self) -> None:
        """Runs step."""
        if str_to_bool(self.runtime_parameters.get("raise_exception", "")):
            raise Exception("raising exception because `raise_exception` runtime param set to True")
        self.logger.info(f"hello! I am 1st step of pipeline_2b, and my name is {__name__}")
        add_secret_to_sensitivity_formatter(logger=self.logger, secret="secret_test")  # ex to redact secret in logger.
        self.logger.info("Secret: secret_test")  # log will show msg: [Secret: ***]

        expected_scope = self.runtime_parameters.get("check_if_scope_is_identical_to")
        if expected_scope and self.scope != expected_scope:
            raise RuntimeError(f"passed scope `{self.scope}` has not expected value `{expected_scope}`")

        self.logger.warning(f"writing run id to output, platform: {self.platform}")
        self.logger.info("turning off `textfile_notification_handler_turned_off` notification handler")
        self.custom_notifications_to_trigger = {
            "textfile_custom_handler_turned_off": False,
            "textfile_custom_handler_turned_on": True,
        }
        if self.runtime_parameters.get("deprecated_custom_notifications_func", False):
            depracated_custom_notif_enabled = str_to_bool(
                self.runtime_parameters.get("deprecated_custom_notification_return_val", False)
            )
            self.logger.info(
                "adding deprecated `trigger_custom_notifications` method with return "
                f"value `{depracated_custom_notif_enabled}`"
            )
            self.add_trigger_custom_notifications(custom_notif_enabled=depracated_custom_notif_enabled)

        data = {"run_id": self.run_id}
        self.outputs["run_id"] = data

        if self.platform == Platform.AML:
            tmp_folder = Path(tempfile.gettempdir())
            with open(tmp_folder / "run_id.json", "w") as file:
                json.dump(data, file)

            self.outputs["aml_asset_file"] = tmp_folder / "run_id.json"
            for workspace in self.ml_client.workspaces.list():
                self.logger.info(workspace)
        try:
            import mlflow  # noqa: F401

            self.logger.warning("mlflow package has been imported")
        except ImportError:
            self.logger.warning("could not import mlflow package")

        self.outputs["api_output"] = {
            "message": "this is the output of the 1st step of pipeline_2b",
            "number": 1234,
        }
        self.outputs["hot_reload"] = "HOT_RELOAD_PLACEHOLDER"
        self.outputs["param_check"] = self.runtime_parameters["init_param"]
        for i in range(10):
            self.outputs["my_stream"] = {"test": f" this is streaming from" f" run_id `{self.run_id}`,number: {i}"}
            sleep(0.5)

        self.hello_dino()

        # Log error message to test how IPA/Rhea presents errors to a user
        self.logger.error("Test error")

    def add_trigger_custom_notifications(self, custom_notif_enabled):
        """Add deprecated `trigger_custom_notifications` to turn on or off all notifications."""

        def trigger_custom_notifications(self):
            return custom_notif_enabled

        setattr(self, "trigger_custom_notifications", trigger_custom_notifications.__get__(self))

    def hello_dino(self):
        """Imports and run dinosay to verify all reqs install in IPA Docker using IPA0%."""
        from dinosay import DINO_TYPE, dinoprint

        msg = "Hi, I'm dinosay!"
        dinoprint(msg, DINO_TYPE["tyrannosaurus"])
