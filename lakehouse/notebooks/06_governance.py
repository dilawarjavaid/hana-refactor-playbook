# Databricks notebook source
# MAGIC %md
# MAGIC # 06 · Governance (Unity Catalog)
# MAGIC The legacy security model, rebuilt in Unity Catalog:
# MAGIC * **PII column mask** on `silver.client.tax_id` (legacy: raw table, no masking)
# MAGIC * **Row filter** by service line on `fdp.engagement` (legacy: analytic privilege `AP_SERVICE_LINE`)
# MAGIC * **Role-group grants** from `governance/grants.sql`
# MAGIC * **Tags** for domain, layer and PII, so data can be discovered and audited
# MAGIC
# MAGIC Safe to re-run.

# COMMAND ----------

import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd().resolve().parents[1]))
from lakehouse.config import get_catalog, repo_root

catalog = get_catalog(spark, dbutils)
sec = f"{catalog}.security"
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {sec}")

# COMMAND ----------

# MAGIC %md
# MAGIC ### 1 · Entitlements: who may see which service lines
# MAGIC Replaces `EDW_SEC.USER_SERVICE_LINES` from the legacy analytic privilege.
# MAGIC `ALL` grants every service line. The user running this notebook gets `ALL`.

# COMMAND ----------

spark.sql(f"""
  CREATE TABLE IF NOT EXISTS {sec}.user_service_lines (user_name STRING, service_line STRING)
  COMMENT 'Row-level entitlements by service line (replaces HANA AP_SERVICE_LINE mapping)'
""")
me = spark.sql("SELECT current_user()").first()[0]
spark.sql(f"DELETE FROM {sec}.user_service_lines WHERE user_name = '{me}'")
spark.sql(f"INSERT INTO {sec}.user_service_lines VALUES ('{me}', 'ALL')")

# COMMAND ----------

# MAGIC %md
# MAGIC ### 2 · Row filter and column mask

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE FUNCTION {sec}.service_line_filter(sl STRING)
RETURNS BOOLEAN
COMMENT 'Row filter: engineers see everything; others see their entitled service lines.'
RETURN is_account_group_member('finance_engineers')
    OR EXISTS (SELECT 1 FROM {sec}.user_service_lines u
               WHERE u.user_name = current_user()
                 AND (u.service_line = 'ALL' OR u.service_line = sl))
""")
spark.sql(f"ALTER TABLE {catalog}.fdp.engagement SET ROW FILTER {sec}.service_line_filter ON (service_line)")

spark.sql(f"""
CREATE OR REPLACE FUNCTION {sec}.mask_tax_id(tax_id STRING)
RETURNS STRING
COMMENT 'Column mask: only finance_pii_readers see the full tax ID.'
RETURN CASE WHEN is_account_group_member('finance_pii_readers') THEN tax_id
            ELSE concat('***-***-', right(tax_id, 3)) END
""")
spark.sql(f"ALTER TABLE {catalog}.silver.client ALTER COLUMN tax_id SET MASK {sec}.mask_tax_id")
print("row filter on fdp.engagement, mask on silver.client.tax_id")

# COMMAND ----------

# MAGIC %md
# MAGIC ### 3 · Tags

# COMMAND ----------

tags = {
    "silver.client": "('domain' = 'finance', 'layer' = 'silver', 'contains_pii' = 'true')",
    "fdp.client": "('domain' = 'finance', 'layer' = 'fdp', 'eim_entity' = 'client')",
    "fdp.engagement": "('domain' = 'finance', 'layer' = 'fdp', 'eim_entity' = 'engagement')",
    "fdp.engagement_revenue": "('domain' = 'finance', 'layer' = 'fdp', 'eim_entity' = 'engagement_revenue')",
}
for table, t in tags.items():
    try:
        spark.sql(f"ALTER TABLE {catalog}.{table} SET TAGS {t}")
    except Exception as e:  # noqa: BLE001
        print(f"tags skipped on {table}: {type(e).__name__}")
try:
    spark.sql(f"ALTER TABLE {catalog}.silver.client ALTER COLUMN tax_id SET TAGS ('pii' = 'tax_id')")
except Exception as e:  # noqa: BLE001
    print(f"column tag skipped: {type(e).__name__}")

# COMMAND ----------

# MAGIC %md
# MAGIC ### 4 · Grants as code
# MAGIC Statements for groups that don't exist in this workspace are reported and skipped.
# MAGIC (Free Edition has no account-level groups; in a real workspace they come from Entra ID / SCIM.)

# COMMAND ----------

sql_text = (repo_root() / "governance" / "grants.sql").read_text().replace("${catalog}", catalog)
statements = [s.strip() for s in sql_text.split(";")
              if s.strip() and not all(line.strip().startswith("--") for line in s.strip().splitlines())]
applied = skipped = 0
for stmt in statements:
    stmt = "\n".join(line for line in stmt.splitlines() if not line.strip().startswith("--"))
    try:
        spark.sql(stmt)
        applied += 1
    except Exception as e:  # noqa: BLE001
        skipped += 1
        if skipped <= 3:
            print(f"SKIPPED ({type(e).__name__}): {stmt.splitlines()[0][:90]}")
print(f"grants applied: {applied}, skipped: {skipped}")

# COMMAND ----------

# MAGIC %md
# MAGIC ### 5 · Prove it works
# MAGIC Restrict yourself to two service lines, query the CDP view, then restore `ALL`.

# COMMAND ----------

def service_lines_visible():
    return [r[0] for r in spark.sql(
        f"SELECT DISTINCT SERVICE_LINE FROM {catalog}.cdp.engagement_revenue_rpt ORDER BY 1").collect()]

print("as ALL:        ", service_lines_visible())
spark.sql(f"DELETE FROM {sec}.user_service_lines WHERE user_name = '{me}'")
spark.sql(f"INSERT INTO {sec}.user_service_lines VALUES ('{me}', 'AUDIT'), ('{me}', 'TAX')")
print("as AUDIT, TAX: ", service_lines_visible())
spark.sql(f"DELETE FROM {sec}.user_service_lines WHERE user_name = '{me}'")
spark.sql(f"INSERT INTO {sec}.user_service_lines VALUES ('{me}', 'ALL')")
print("restored:      ", service_lines_visible())

display(spark.sql(f"SELECT client_id, client_name, tax_id FROM {catalog}.silver.client LIMIT 5"))
