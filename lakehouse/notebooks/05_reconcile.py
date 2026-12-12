# Databricks notebook source
# MAGIC %md
# MAGIC # 05 · Reconciliation evidence
# MAGIC Runs the repointed report on the CDP view with the **same input parameters** as
# MAGIC each legacy HANA export, compares at report grain, and produces an HTML evidence
# MAGIC report plus an audit table. A difference passes only if it is in the
# MAGIC known-differences register (`reconcile/known_differences.yaml`).

# COMMAND ----------

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path.cwd().resolve().parents[1]))
import pandas as pd

from lakehouse import transforms as T
from lakehouse.config import get_catalog, repo_root
from reconcile.engine import load_known_differences, reconcile
from reconcile.report import render

catalog = get_catalog(spark, dbutils)
legacy_dir = repo_root() / "legacy" / "report_output"
manifest = json.loads((legacy_dir / "manifest.json").read_text())
known = load_known_differences()

# COMMAND ----------

results = []
for entry in manifest:
    p = entry["parameters"]
    legacy = pd.read_csv(legacy_dir / entry["file"])
    new = spark.sql(T.report_query(
        f"{catalog}.", target_ccy=p["P_TARGET_CCY"], from_date=p["P_FROM_DATE"],
        to_date=p["P_TO_DATE"], service_line=p["P_SERVICE_LINE"],
    )).toPandas()
    r = reconcile(entry["file"].removesuffix(".csv"), p, legacy, new, known)
    results.append(r)
    print(f"{r.name}: {r.verdict}  (legacy {r.legacy_rows:,} rows, lakehouse {r.new_rows:,}, "
          f"matched {r.matched_rows:,}, flagged {r.flagged_rows:,})")

# COMMAND ----------

# Evidence report -> volume (download it from Catalog Explorer) and audit table.
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {catalog}.audit")
spark.sql(f"CREATE VOLUME IF NOT EXISTS {catalog}.audit.reports")

run_at = datetime.now(timezone.utc)
html_report = render(results, known, {
    "Catalog": catalog,
    "Lakehouse object": f"{catalog}.cdp.engagement_revenue_rpt",
    "Legacy baseline": "legacy/report_output (exported HANA report, synthetic)",
    "Compute": "Databricks serverless",
})
reports = Path(f"/Volumes/{catalog}/audit/reports")
(reports / f"reconciliation_{run_at:%Y%m%d_%H%M%S}.html").write_text(html_report)
(reports / "reconciliation_latest.html").write_text(html_report)

audit = spark.createDataFrame([{
    "run_at": run_at.isoformat(timespec="seconds"),
    "parameter_set": r.name,
    "parameters": json.dumps(r.parameters),
    "verdict": r.verdict,
    "legacy_rows": r.legacy_rows,
    "lakehouse_rows": r.new_rows,
    "matched_rows": r.matched_rows,
    "unexplained_rows": len(r.unexplained),
    "fx_rate_missing_rows": r.flagged_rows,
} for r in results])
audit.write.mode("append").saveAsTable(f"{catalog}.audit.reconciliation_runs")
print(f"wrote {reports}/reconciliation_latest.html and {catalog}.audit.reconciliation_runs")

# COMMAND ----------

displayHTML(html_report)
