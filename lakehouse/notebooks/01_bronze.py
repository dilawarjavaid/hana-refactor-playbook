# Databricks notebook source
# MAGIC %md
# MAGIC # 01 · Bronze
# MAGIC Incremental ingestion with **Auto Loader**: only new files are processed on each
# MAGIC run (checkpointed). Raw values are kept as strings, plus lineage metadata.

# COMMAND ----------

import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd().resolve().parents[1]))
from pyspark.sql import functions as F

from lakehouse.config import TABLES, get_catalog, landing_path

catalog = get_catalog(spark, dbutils)
landing = landing_path(catalog)

# COMMAND ----------

for table in TABLES:
    name = table.lower()
    query = (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "csv")
        .option("header", "true")
        .option("cloudFiles.inferColumnTypes", "false")          # bronze = raw strings
        .option("cloudFiles.schemaLocation", f"{landing}/_schemas/{name}")
        .load(f"{landing}/{name}/")
        .withColumn("_source_file", F.col("_metadata.file_path"))
        .withColumn("_ingested_at", F.current_timestamp())
        .writeStream
        .option("checkpointLocation", f"{landing}/_checkpoints/bronze_{name}")
        .trigger(availableNow=True)                                # batch-style run, incremental
        .toTable(f"{catalog}.bronze.{name}")
    )
    query.awaitTermination()
    print(f"{catalog}.bronze.{name}: {spark.table(f'{catalog}.bronze.{name}').count():,} rows")
