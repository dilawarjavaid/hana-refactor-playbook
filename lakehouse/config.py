"""Shared settings for the Databricks notebooks."""

from __future__ import annotations

import sys
from pathlib import Path

PREFERRED_CATALOG = "dev_finance"     # <env>_<domain>, the convention from Round 1
FALLBACK_CATALOG = "workspace"        # default catalog in Databricks Free Edition
SCHEMAS = ["bronze", "silver", "fdp", "bdp", "cdp", "audit", "security"]
TABLES = ["CLIENTS", "ENGAGEMENTS", "TIMESHEETS", "FX_RATES"]


def repo_root() -> Path:
    """Notebooks live in <repo>/lakehouse/notebooks; make the repo importable."""
    root = Path.cwd().resolve().parents[1]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    return root


def resolve_catalog(spark) -> str:
    names = {r[0] for r in spark.sql("SHOW CATALOGS").collect()}
    return PREFERRED_CATALOG if PREFERRED_CATALOG in names else FALLBACK_CATALOG


def catalog_param(dbutils) -> str:
    """The 'catalog' job parameter, set per bundle target (dev / prod). Empty if not set."""
    try:
        dbutils.widgets.text("catalog", "")
        return dbutils.widgets.get("catalog").strip()
    except Exception:  # noqa: BLE001  (not running as a job / no widgets)
        return ""


def get_catalog(spark, dbutils) -> str:
    return catalog_param(dbutils) or resolve_catalog(spark)


def release_policies(spark, catalog: str) -> None:
    """
    Drop the row filter and column mask before a full table overwrite.
    06_governance re-applies them at the end of every pipeline run.
    """
    for stmt in (f"ALTER TABLE {catalog}.fdp.engagement DROP ROW FILTER",
                 f"ALTER TABLE {catalog}.silver.client ALTER COLUMN tax_id DROP MASK"):
        try:
            spark.sql(stmt)
        except Exception:  # noqa: BLE001  (table or policy doesn't exist yet)
            pass


def landing_path(catalog: str) -> str:
    return f"/Volumes/{catalog}/bronze/landing"
