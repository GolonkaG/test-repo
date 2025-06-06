"""Pipe1Step3."""

import pandas as pd
from aif.pyrogai.steps.step import Step


class Pipe1Step3(Step):
    """Pipe1Step3."""

    def run(self) -> None:
        """Runs step."""
        self.logger.info(f"hello! I am 3rd step of pipeline_1, and y name is {__name__}")
        self.logger.info(f"run id: {self.run_id}")
        self.logger.info(f"experiment: {self.experiment_name}")
        self.logger.info(f"run timestamp: {self.run_timestamp}")

        # Produce final pipeline outputs
        df = pd.DataFrame({"a": [1, 2, 3], "b": ["jabłko", "ciasteczka", "mleko"]})
        self.outputs["final_output_1"] = df.to_dict()
        self.outputs["final_output_2"] = ["list", 42, 1.1]

        # Print runtime parameters for parallel steps
        self.logger.info(
            "If parallel steps are activated, step name should end with suffix '_parallel_'."
            f"Step name = {self.step_name}"
        )
        self.logger.info(f"Runtime param a: {self.runtime_parameters.get('a')} / default: 1")
        self.logger.info(f"Runtime param b: {self.runtime_parameters.get('b')} / default: 2")
