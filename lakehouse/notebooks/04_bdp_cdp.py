# Databricks notebook source
# MAGIC %md
# MAGIC # 04 · Business and consumption data products
# MAGIC * **BDP**: built from FDPs for a business use case; owned by the business unit.
# MAGIC * **CDP**: temporary view in the legacy report's shape so the existing dashboard
# MAGIC   keeps working. HANA input parameters become **filter columns**.

# COMMAND ----------

import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd().resolve().parents[1]))
from lakehouse import transforms as T
from lakehouse.config import get_catalog

catalog = get_catalog(spark, dbutils)
prefix = f"{catalog}."

spark.sql(T.bdp_sql(prefix))
spark.sql(T.cdp_sql(prefix))
print("created bdp.client_revenue_summary and cdp.engagement_revenue_rpt")

# COMMAND ----------

# MAGIC %md
# MAGIC ### The repointed report query
# MAGIC Same parameters as the legacy defaults: `P_TARGET_CCY = CAD`,
# MAGIC `P_FROM_DATE = 2025-06-01`, `P_TO_DATE = 2026-05-31`, `P_SERVICE_LINE = ALL`.

# COMMAND ----------

report = spark.sql(T.report_query(prefix, target_ccy="CAD"))
print(f"{report.count():,} rows, revenue {report.agg({'REVENUE_TARGET': 'sum'}).first()[0]:,.2f} CAD")
print("Legacy HANA report: 1,691 rows, revenue 18,108,463.39 CAD")
print("A few cents' difference is expected: legacy summed floating-point amounts, "
      "the lakehouse uses exact decimals. Day 5 reconciles row by row.")
display(report)
