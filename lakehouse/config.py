"""Shared settings for the Databricks notebooks."""

from __future__ import annotations

import sys
from pathlib import Path

PREFERRED_CATALOG = "dev_finance"     # <env>_<domain>, the convention from Round 1
FALLBACK_CATALOG = "workspace"        # default catalog in Databricks Free Edition
SCHEMAS = ["bronze", "silver", "fdp", "bdp", "cdp"]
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


def landing_path(catalog: str) -> str:
    return f"/Volumes/{catalog}/bronze/landing"
