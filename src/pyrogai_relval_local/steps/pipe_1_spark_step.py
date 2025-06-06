"""A demo step with spark code."""

import re

from aif.pyrogai.const import Platform
from aif.pyrogai.steps.step import Step


class Pipe1StepSpark(Step):
    """Example step with spark code for Databricks."""

    def run(self) -> None:
        """Run step with spark code."""
        self.logger.info("Hello, this is spark step")

        if self.platform != Platform.DBR:
            self.logger.warning("This step is only for Databricks platform")
            return

        if re.search(r"(\d+\.\d+)", self.provider.computes[self.pipeline.compute].new_cluster.spark_version).group(
            1
        ) not in ["12.2", "14.3"]:
            self.logger.warning("This step works only on Databricks Runtime 12.2 and 14.3")
            return

        from pyspark.sql.functions import when

        # Initialize Spark session
        spark = self.spark_session

        # Print Spark session information
        self.logger.info("Spark session initialized successfully!")
        self.logger.info(f"Spark version: {spark.version}")

        # Create DataFrame
        data = [("Alice", 34), ("Bob", 45), ("Cathy", 9), ("David", 16), ("Eva", 65)]
        columns = ["Name", "Age"]
        df = spark.createDataFrame(data, columns)
        self.logger.info("DataFrame created successfully")
        self.logger.info(f"Dataframe:\n{self.get_dataframe_contents(df)}")

        # Test basic Spark functionality
        df = df.withColumn(
            "AgeGroup",
            when(df["Age"] < 18, "Young").when((df["Age"] >= 20) & (df["Age"] < 60), "Adult").otherwise("Senior"),
        )
        self.logger.info("Successfully added column AgeGroup")
        self.logger.info(f"Dataframe schema:\n{df._jdf.schema().treeString()}")
        self.logger.info(f"Dataframe with added column:\n{self.get_dataframe_contents(df)}")

        # Test SQL query functionality
        df.createOrReplaceTempView("people")
        sqldf = spark.sql("SELECT * FROM people WHERE AgeGroup = 'Adult'")
        self.logger.info(f"Result of SQL query selecting adults:\n{self.get_dataframe_contents(sqldf)}")

        df = spark.table("samples.nyctaxi.trips")
        self.logger.info(f"Sample nyc dataset:\n{self.get_dataframe_contents(df)}")

    def get_dataframe_contents(self, df):
        """Get contents of the DataFrame in a formatted string."""
        rows = df.collect()
        if not rows:
            return ""

        rows_dicts = [row.asDict() for row in rows]
        columns = rows_dicts[0].keys()
        col_widths = [max(len(str(row[col])) for row in rows_dicts + [{col: col}]) for col in columns]
        row_format = "|" + " | ".join(f"{{:<{width}}}" for width in col_widths) + "|"
        separator = "+" + "-+-".join("-" * width for width in col_widths) + "+"

        df_content = separator
        df_content = f"{df_content}\n{row_format.format(*columns)}"
        df_content = f"{df_content}\n{separator}"

        for row in rows:
            df_content = f"{df_content}\n{row_format.format(*[str(row[col]) for col in columns])}"

        df_content = f"{df_content}\n{separator}"
        return df_content
