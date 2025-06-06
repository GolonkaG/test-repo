"""A demo step.

It looks simplistic but it"s actually... simple!
"""

from aif.pyrogai.const import Platform
from aif.pyrogai.steps.xpress_step import XpressStep


class Pipe1StepXpress(XpressStep):
    """Example step."""

    def run(self) -> None:
        """Run a sample step.

        This step serves the purpose of showcasing what features are available within each step.
        """
        self.logger.info("init xpress resource")

        self.xp.init()
        self.xp.free()

        self.logger.info("free xpress resource")
        # ===[ Logging ]===
        # - We get a pre-configured logger
        # - Depending on the running platform (local, cloud), logging will automatically end up
        #   to the proper places (saved as a file, printed on screen, BigQuery...)
        self.logger.info("hello, this is step 1")

        # ===[ Runtime Parameters ]===
        # - Parameters provided the moment a pipeline/step is triggered
        # - Regardless of the runtime platform, they are simply available as a dictionary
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

        # ===[ Secrets ]===
        # - Secrets are loaded from the correct secret provider according to the
        #   platform (Azure KeyVault, Google Secret Manager, or locally from `secrets.json`,
        #   which is .gitignored)
        # - Secrets can be environment-aware: if you have different secrets providing access
        #   to different resources according to your environment, the correct secret will be
        #   transparently loaded
        # - Secrets can exist in pools: a single "secret manager" secret can contain
        #   multiple secrets
        try:
            self.logger.warning(f"do not tell this secret to anyone! value: {self.secrets['metasecret']}")
        except Exception as e:
            self.logger.error(f"we cannot access secrets: {e.__class__.__name__} - {str(e)}")
        try:
            self.logger.warning(f"do not tell this secret (from pool) to anyone! value: {self.secrets['from-pool']}")
        except Exception as e:
            self.logger.error(f"we cannot access pooled secrets: {e.__class__.__name__} - {str(e)}")

        # ===[ Pipeline and Provider Configuration ]===
        if self.pipeline is None:
            self.logger.warning("running as a standalone: cannot read pipeline configuration")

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

        # ===[ Some generic Runtime Information ] ===
        self.logger.info(
            f"run timestamp - you can use it as your reference date (same in all steps): {self.run_timestamp}"
        )
        self.logger.info(f"platform-specific Run ID: {self.run_id}")

        # ===[ IoContext ]===
        # - Reading and writing on files occurs the same way you would do locally
        # - There is a special "working directory" that is shared across steps: every file you write
        #   there will be accessible to all the other steps
        # - Synchronization of files between the steps happens transparently, regardless of
        #   the running platform
        # - You don"t need to know where the work directory is; just use relative files and:
        #  * self.ioctx.get_output_fn("relative/path.txt") --> get full path of file to write
        #  * self.ioctx.get_fn("relative/path.txt") --> get full path of file to read
        # - I/O operations are smart and files are downloaded lazily
        fn = self.ioctx.get_output_fn("somefile.txt")
        self.logger.info(f"note that the file name is {fn}")
        with open(fn, "w") as fp:
            fp.write("hello AIF\n")
