# Databricks notebook source
# MAGIC %md
# MAGIC # 00 · Setup
# MAGIC Creates the catalog, the medallion schemas and a landing volume, then copies
# MAGIC the synthetic legacy source files from this Git folder into the volume.
# MAGIC Safe to re-run.

# COMMAND ----------

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd().resolve().parents[1]))
from lakehouse.config import (
    FALLBACK_CATALOG,
    PREFERRED_CATALOG,
    SCHEMAS,
    TABLES,
    catalog_param,
    landing_path,
    repo_root,
)

# COMMAND ----------

# Environments are separated at the catalog level (<env>_<domain>).
# Free Edition may not allow creating catalogs; fall back to the default one.
wanted = catalog_param(dbutils) or PREFERRED_CATALOG   # bundle target sets e.g. prod_finance
try:
    spark.sql(f"CREATE CATALOG IF NOT EXISTS {wanted}")
    catalog = wanted
except Exception as e:  # noqa: BLE001
    print(f"Could not create {wanted} ({type(e).__name__}); using {FALLBACK_CATALOG}.")
    catalog = FALLBACK_CATALOG

for schema in SCHEMAS:
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {catalog}.{schema}")
spark.sql(f"CREATE VOLUME IF NOT EXISTS {catalog}.bronze.landing")
print(f"Catalog: {catalog}  Schemas: {', '.join(SCHEMAS)}")

# COMMAND ----------

# Land each source table in its own folder, the layout Auto Loader expects.
src_dir = repo_root() / "legacy" / "data"
for table in TABLES:
    dest = Path(landing_path(catalog)) / table.lower()
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy(src_dir / f"{table}.csv", dest / f"{table.lower()}.csv")
    print(f"landed {table} -> {dest}")
