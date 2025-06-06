"""Example of sweep step trials and subsequent step which consumes best trial.

Example from based on
https://github.com/Azure/azureml-examples/blob/dd15e3f7d6a512fedfdfbdb4be19e065e8c1d224/
 sdk/python/jobs/single-step/lightgbm/iris/lightgbm-iris-sweep.ipynb
"""

import json
import os
from itertools import product
from tempfile import NamedTemporaryFile

import lightgbm as lgbm
import pandas as pd
from aif.pyrogai.steps import AmlSweepStep
from aif.pyrogai.steps.step import Step
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder


def mocked_data() -> pd.DataFrame:
    """Generate test data for simplicity."""
    cols_names = ["sepal_length", "sepal_width", "petal_length", "petal_width", "species"]
    sepal_length_vals = [3.9 + 0.1 * x for x in range(3)]
    sepal_width = [4.9 + 0.1 * x for x in range(3)]
    petal_length = [5.9 + 0.1 * x for x in range(3)]
    petal_width = [6.9 + 0.1 * x for x in range(3)]
    species = ["Iris-setosa", "Iris-versicolor"]
    data_iterator = product(sepal_length_vals, sepal_width, petal_length, petal_width, species)
    return pd.DataFrame(data_iterator, columns=cols_names)


class PipeSweepStep1AmlSweepStep(AmlSweepStep):
    """Sweep step, run method defines trail content.

    Trial parameters are taken from pipeline params,
    updated with search space params from and config section under sweep_step.
    """

    def run(self) -> None:
        """Trial logic goes here."""

        def process_data(df):
            # split dataframe into X and y
            X = df.drop(["species"], axis=1)
            y = df["species"]
            enc = LabelEncoder()
            y = enc.fit_transform(y)
            x_train, x_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
            return x_train, x_test, y_train, y_test, enc

        def train_model(params, num_boost_round, x_train, x_test, y_train, y_test):
            train_data = lgbm.Dataset(x_train, label=y_train)
            test_data = lgbm.Dataset(x_test, label=y_test)

            model = lgbm.train(
                params,
                train_data,
                num_boost_round=num_boost_round,
                valid_sets=[test_data],
                valid_names=["test"],
            )
            return model

        def main():
            num_boost_round = int(self.runtime_parameters["num_boost_round"])
            params = {
                "objective": "multiclass",
                "num_class": 3,
                "boosting": self.runtime_parameters["boosting"],
                "num_iterations": int(self.runtime_parameters["num_iterations"]),
                "num_leaves": int(self.runtime_parameters["num_leaves"]),
                "num_threads": int(self.runtime_parameters["num_threads"]),
                "learning_rate": float(self.runtime_parameters["learning_rate"]),
                "metric": self.runtime_parameters["metric_rate"],
                "seed": int(self.runtime_parameters["seed"]),
                "verbose": int(self.runtime_parameters["verbose"]),
            }

            df = mocked_data()

            # process data
            x_train, x_test, y_train, y_test, enc = process_data(df)

            # train model
            train_model(params, num_boost_round, x_train, x_test, y_train, y_test)

            with NamedTemporaryFile() as tf:
                # Produce some data to a temporary file
                env = {}
                for k, v in os.environ.items():
                    env[k] = v
                step_envs = json.dumps(env, indent=2, sort_keys=True)
                self.logger.info("#### trial vars")
                self.logger.info(step_envs)
                with open(tf.name, "w") as fp:
                    fp.writelines(step_envs)
                self.logger.info(
                    "saving output of trial to slot, there will be multiple trials with own outputs,"
                    "only successful trial outputs will be exposed by main sweep step"
                )
                self.outputs["model_artifact"] = tf.name

        # run main function
        main()


class SweepConsumer(Step):
    """Example step to fetch model out of sweep step execution."""

    def run(self) -> None:
        """Sample run to fetch successful trial."""
        with open(self.inputs["model_artifact"]) as fh:
            self.logger.info("### successful trial model_artifact slot content")
            step_info = json.load(fh)
        self.logger.info(step_info)
