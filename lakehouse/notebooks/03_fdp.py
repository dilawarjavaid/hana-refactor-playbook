# Databricks notebook source
# MAGIC %md
# MAGIC # 03 · Foundational data products (FDP)
# MAGIC Gold tier aligned to the Enterprise Information Model. Legacy business rules are
# MAGIC applied here, explicitly and in one place (see `lakehouse/transforms.py`).

# COMMAND ----------

import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd().resolve().parents[1]))
from lakehouse import transforms as T
from lakehouse.config import get_catalog, release_policies

catalog = get_catalog(spark, dbutils)
release_policies(spark, catalog)   # re-applied by 06_governance
silver = lambda t: spark.table(f"{catalog}.silver.{t}")  # noqa: E731

# COMMAND ----------

fdp_ts = T.fdp_timesheet_entry(silver("timesheet_entry"))
fdp_fx = T.fdp_fx_rate(silver("fx_rate"))

builds = {
    "client": (T.fdp_client(silver("client")), None),
    "engagement": (T.fdp_engagement(silver("engagement")), None),
    "timesheet_entry": (fdp_ts, None),
    "fx_rate": (fdp_fx, None),
    # Liquid clustering on the columns reports filter by.
    "engagement_revenue": (T.fdp_engagement_revenue(fdp_ts, fdp_fx), ["target_ccy", "work_date"]),
}

for name, (df, cluster_cols) in builds.items():
    target = f"{catalog}.fdp.{name}"
    writer = df.write.mode("overwrite").option("overwriteSchema", "true")
    if cluster_cols:
        writer = writer.clusterBy(*cluster_cols)
    writer.saveAsTable(target)
    print(f"{target}: {spark.table(target).count():,} rows")

# COMMAND ----------

# MAGIC %md
# MAGIC The legacy view silently used an FX rate of 1.0 when a rate was missing.
# MAGIC FDP reproduces that for report compatibility but flags every affected row (ADR-001).

# COMMAND ----------

display(spark.sql(f"""
  SELECT document_ccy, target_ccy, fiscal_year, fiscal_period,
         COUNT(*) AS rows_affected, SUM(revenue_target) AS revenue_at_rate_1
  FROM {catalog}.fdp.engagement_revenue
  WHERE fx_rate_missing
  GROUP BY ALL
"""))
