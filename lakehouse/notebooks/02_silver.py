# Databricks notebook source
# MAGIC %md
# MAGIC # 02 · Silver
# MAGIC Cleansed, typed and deduplicated: one table per EIM entity.
# MAGIC No business filtering here; that belongs in FDP.

# COMMAND ----------

import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd().resolve().parents[1]))
from lakehouse import transforms as T
from lakehouse.config import get_catalog, release_policies

catalog = get_catalog(spark, dbutils)
release_policies(spark, catalog)   # re-applied by 06_governance

# COMMAND ----------

builds = {
    "client": T.silver_client(spark.table(f"{catalog}.bronze.clients")),
    "engagement": T.silver_engagement(spark.table(f"{catalog}.bronze.engagements")),
    "timesheet_entry": T.silver_timesheet_entry(spark.table(f"{catalog}.bronze.timesheets")),
    "fx_rate": T.silver_fx_rate(spark.table(f"{catalog}.bronze.fx_rates")),
}

for name, df in builds.items():
    target = f"{catalog}.silver.{name}"
    df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(target)
    print(f"{target}: {spark.table(target).count():,} rows")
