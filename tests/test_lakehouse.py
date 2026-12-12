"""
Runs the full lakehouse logic locally on the synthetic CSVs and checks that
the CDP view reproduces the legacy HANA report exactly.

Needs PySpark and Java. Skipped automatically if they aren't available
(for example on a Windows laptop); runs in GitHub Actions.
"""

import json
import shutil
import sys
from pathlib import Path

import pandas as pd
import pytest

pyspark = pytest.importorskip("pyspark")
if shutil.which("java") is None or sys.platform.startswith("win"):
    pytest.skip("Spark tests run on Linux CI (needs Java + Hadoop libs)",
                allow_module_level=True)

from pyspark.sql import SparkSession  # noqa: E402

from lakehouse import transforms as T  # noqa: E402
from reconcile.engine import reconcile  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "legacy" / "data"
LEGACY = ROOT / "legacy" / "report_output"


@pytest.fixture(scope="module")
def spark(tmp_path_factory):
    wh = tmp_path_factory.mktemp("warehouse")
    s = (SparkSession.builder.master("local[2]").appName("tests")
         .config("spark.sql.warehouse.dir", str(wh))
         .config("spark.sql.shuffle.partitions", "4")
         .config("spark.ui.enabled", "false")
         .getOrCreate())
    yield s
    s.stop()


@pytest.fixture(scope="module")
def built(spark):
    def bronze(name):
        # Bronze reads everything as strings, like Auto Loader without type inference.
        return spark.read.option("header", True).csv(str(DATA / f"{name}.csv"))

    client = T.silver_client(bronze("CLIENTS"))
    engagement = T.silver_engagement(bronze("ENGAGEMENTS"))
    ts = T.silver_timesheet_entry(bronze("TIMESHEETS"))
    fx = T.silver_fx_rate(bronze("FX_RATES"))

    fdp_ts = T.fdp_timesheet_entry(ts)
    revenue = T.fdp_engagement_revenue(fdp_ts, T.fdp_fx_rate(fx))

    for schema in ["fdp", "bdp", "cdp"]:
        spark.sql(f"CREATE DATABASE IF NOT EXISTS {schema}")
    T.fdp_client(client).write.mode("overwrite").saveAsTable("fdp.client")
    T.fdp_engagement(engagement).write.mode("overwrite").saveAsTable("fdp.engagement")
    revenue.write.mode("overwrite").saveAsTable("fdp.engagement_revenue")
    spark.sql(T.bdp_sql(""))
    spark.sql(T.cdp_sql(""))
    return spark


def test_pii_not_in_fdp(built):
    assert "tax_id" not in built.table("fdp.client").columns


def test_missing_fx_rate_is_flagged(built):
    flagged = built.sql("""
        SELECT COUNT(*) AS n FROM fdp.engagement_revenue
        WHERE fx_rate_missing AND document_ccy = 'GBP' AND target_ccy = 'USD'
    """).first()["n"]
    assert flagged > 0


MANIFEST = json.loads((LEGACY / "manifest.json").read_text())


@pytest.mark.parametrize("entry", MANIFEST, ids=[e["file"] for e in MANIFEST])
def test_cdp_reconciles_to_legacy_report(built, entry):
    p = entry["parameters"]
    new = built.sql(T.report_query("", target_ccy=p["P_TARGET_CCY"], from_date=p["P_FROM_DATE"],
                                   to_date=p["P_TO_DATE"], service_line=p["P_SERVICE_LINE"])).toPandas()
    old = pd.read_csv(LEGACY / entry["file"])
    result = reconcile(entry["file"], p, old, new)
    assert result.verdict != "FAIL", result.unexplained.head()
