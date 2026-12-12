"""
Pure PySpark transformations for the lakehouse layers.

Every function takes and returns DataFrames, so the same code runs in the
Databricks notebooks and in local unit tests. Business rules carried over
from the legacy calculation views are marked with "LEGACY RULE".
"""

from __future__ import annotations

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F

TARGET_CURRENCIES = ["CAD", "USD"]   # P_TARGET_CCY variants we materialise


def _latest_per_key(df: DataFrame, keys: list[str]) -> DataFrame:
    """Deduplicate bronze rows, keeping the most recently ingested version of each key."""
    if "_ingested_at" not in df.columns:
        return df.dropDuplicates(keys)
    w = Window.partitionBy(*keys).orderBy(F.col("_ingested_at").desc())
    return df.withColumn("_rn", F.row_number().over(w)).filter("_rn = 1").drop("_rn")


# ---------------------------------------------------------------- silver
# Cleansed and typed, one table per EIM entity. Nothing is filtered out:
# business rules belong in FDP, not silver.

def silver_client(bronze: DataFrame) -> DataFrame:
    return _latest_per_key(bronze, ["CLIENT_ID"]).select(
        F.trim("CLIENT_ID").alias("client_id"),
        F.trim("CLIENT_NAME").alias("client_name"),
        F.upper(F.trim("INDUSTRY")).alias("industry"),
        F.upper(F.trim("COUNTRY")).alias("country"),
        F.col("TAX_ID").alias("tax_id"),                       # PII: masked by governance (Day 6)
    )


def silver_engagement(bronze: DataFrame) -> DataFrame:
    return _latest_per_key(bronze, ["ENGAGEMENT_ID"]).select(
        F.col("ENGAGEMENT_ID").alias("engagement_id"),
        F.col("CLIENT_ID").alias("client_id"),
        F.upper("SERVICE_LINE").alias("service_line"),
        F.col("PARTNER_ID").alias("partner_id"),
        F.to_date("START_DATE").alias("start_date"),
        F.upper("STATUS").alias("status"),
        F.upper("CURRENCY").alias("currency"),
    )


def silver_timesheet_entry(bronze: DataFrame) -> DataFrame:
    return _latest_per_key(bronze, ["ENTRY_ID"]).select(
        F.col("ENTRY_ID").alias("entry_id"),
        F.col("ENGAGEMENT_ID").alias("engagement_id"),
        F.col("EMPLOYEE_ID").alias("employee_id"),
        F.to_date("WORK_DATE").alias("work_date"),
        F.col("HOURS").cast("decimal(9,2)").alias("hours"),
        F.col("BILL_RATE").cast("decimal(12,2)").alias("bill_rate"),
        F.upper("CURRENCY").alias("currency"),
    )


def silver_fx_rate(bronze: DataFrame) -> DataFrame:
    return _latest_per_key(bronze, ["FROM_CCY", "TO_CCY", "VALID_FROM"]).select(
        F.upper("FROM_CCY").alias("from_ccy"),
        F.upper("TO_CCY").alias("to_ccy"),
        F.to_date("VALID_FROM").alias("valid_from"),
        F.to_date("VALID_TO").alias("valid_to"),
        F.col("RATE").cast("decimal(18,6)").alias("rate"),
    )


# ---------------------------------------------------------------- FDP
# Foundational data products, aligned to the EIM (eim/model.yaml).

def fdp_client(client: DataFrame) -> DataFrame:
    return client.drop("tax_id")          # PII stays in silver


def fdp_engagement(engagement: DataFrame) -> DataFrame:
    return engagement                     # all statuses kept; reports decide what to exclude


def fdp_timesheet_entry(ts: DataFrame) -> DataFrame:
    return (
        ts
        # LEGACY RULE: entries with HOURS <= 0 (corrections) are excluded.
        .filter(F.col("hours") > 0)
        # LEGACY RULE: missing BILL_RATE counts as 0. Now visible as a flag.
        .withColumn("bill_rate_missing", F.col("bill_rate").isNull())
        .withColumn("billed_amount",
                    (F.col("hours") * F.coalesce("bill_rate", F.lit(0))).cast("decimal(18,2)"))
    )


def fdp_fx_rate(fx: DataFrame) -> DataFrame:
    return fx


def fiscal_columns(df: DataFrame, date_col: str = "work_date") -> DataFrame:
    """LEGACY RULE: fiscal year starts 1 June (June = P01 ... May = P12)."""
    m, y = F.month(date_col), F.year(date_col)
    return (df.withColumn("fiscal_year", F.when(m >= 6, y + 1).otherwise(y))
              .withColumn("fiscal_period", F.when(m >= 6, m - 5).otherwise(m + 7)))


def fdp_engagement_revenue(ts: DataFrame, fx: DataFrame,
                           target_currencies: list[str] = TARGET_CURRENCIES) -> DataFrame:
    """
    One row per valid timesheet entry per target currency.

    P_TARGET_CCY was a *calculation* parameter in HANA (it changes amounts), so
    it cannot become a simple filter column on one set of numbers. We
    materialise one variant per supported currency instead.
    """
    targets = ts.sparkSession.createDataFrame([(c,) for c in target_currencies], ["target_ccy"])
    rows = ts.crossJoin(targets)

    # LEGACY RULE: rate valid on the work date (temporal join on validity interval).
    joined = rows.alias("t").join(
        fx.alias("f"),
        (F.col("t.currency") == F.col("f.from_ccy"))
        & (F.col("t.target_ccy") == F.col("f.to_ccy"))
        & F.col("t.work_date").between(F.col("f.valid_from"), F.col("f.valid_to")),
        "left",
    )

    same_ccy = F.col("t.currency") == F.col("t.target_ccy")
    fx_rate = F.when(same_ccy, F.lit(1).cast("decimal(18,6)")).otherwise(F.col("f.rate"))

    out = joined.select(
        "t.entry_id", "t.engagement_id", "t.work_date", "t.hours", "t.billed_amount",
        F.col("t.currency").alias("document_ccy"), "t.target_ccy",
        fx_rate.alias("fx_rate"),
        # Legacy silently used 1.0 when a rate was missing. We flag it (see ADR-001).
        (~same_ccy & F.col("f.rate").isNull()).alias("fx_rate_missing"),
    ).withColumn(
        # LEGACY RULE reproduced for report compatibility: missing rate -> 1.0.
        "revenue_target",
        (F.col("billed_amount") * F.coalesce("fx_rate", F.lit(1))).cast("decimal(24,6)"),
    )
    return fiscal_columns(out)


# ---------------------------------------------------------------- BDP / CDP (SQL views)

def bdp_sql(catalog_prefix: str) -> str:
    """Business data product: client revenue summary (owned by a business unit)."""
    p = catalog_prefix
    return f"""
CREATE OR REPLACE VIEW {p}bdp.client_revenue_summary
COMMENT 'BDP: revenue by client and fiscal year in CAD, built from FDPs.'
AS
SELECT c.client_id, c.client_name, c.industry, r.fiscal_year,
       COUNT(DISTINCT r.engagement_id)  AS engagements,
       SUM(r.hours)                     AS total_hours,
       SUM(r.revenue_target)            AS revenue_cad
FROM {p}fdp.engagement_revenue r
JOIN {p}fdp.engagement e ON e.engagement_id = r.engagement_id
JOIN {p}fdp.client     c ON c.client_id     = e.client_id
WHERE r.target_ccy = 'CAD' AND e.status <> 'CANCELLED'
GROUP BY c.client_id, c.client_name, c.industry, r.fiscal_year
"""


def cdp_sql(catalog_prefix: str) -> str:
    """
    Consumption data product: recreates the shape of CV_ENGAGEMENT_REVENUE_RPT
    so the existing dashboard keeps working. HANA input parameters become
    filter columns: TARGET_CCY, WORK_DATE (P_FROM_DATE/P_TO_DATE), SERVICE_LINE.
    Temporary: retired when reporting is rebuilt on FDP/BDP.
    """
    p = catalog_prefix
    return f"""
CREATE OR REPLACE VIEW {p}cdp.engagement_revenue_rpt
COMMENT 'CDP (temporary): legacy CV_ENGAGEMENT_REVENUE_RPT shape. Filter on TARGET_CCY, WORK_DATE, SERVICE_LINE, then SUM.'
AS
SELECT r.fiscal_year      AS FISCAL_YEAR,
       r.fiscal_period    AS FISCAL_PERIOD,
       e.service_line     AS SERVICE_LINE,
       c.client_id        AS CLIENT_ID,
       c.client_name      AS CLIENT_NAME,
       c.industry         AS INDUSTRY,
       r.target_ccy       AS TARGET_CCY,
       r.work_date        AS WORK_DATE,
       SUM(r.hours)          AS TOTAL_HOURS,
       SUM(r.revenue_target) AS REVENUE_TARGET,
       BOOL_OR(r.fx_rate_missing) AS FX_RATE_MISSING
FROM {p}fdp.engagement_revenue r
JOIN {p}fdp.engagement e ON e.engagement_id = r.engagement_id
JOIN {p}fdp.client     c ON c.client_id     = e.client_id
-- LEGACY RULE: cancelled engagements are excluded from the report.
WHERE e.status <> 'CANCELLED'
GROUP BY ALL
"""


def report_query(catalog_prefix: str, target_ccy: str = "CAD", from_date: str = "2025-06-01",
                 to_date: str = "2026-05-31", service_line: str = "ALL") -> str:
    """How the repointed dashboard queries the CDP view (parameters as filters)."""
    p = catalog_prefix
    sl = "" if service_line == "ALL" else f"AND SERVICE_LINE = '{service_line}'"
    return f"""
SELECT FISCAL_YEAR, FISCAL_PERIOD, SERVICE_LINE, CLIENT_ID, CLIENT_NAME, INDUSTRY, TARGET_CCY,
       SUM(TOTAL_HOURS) AS TOTAL_HOURS, ROUND(SUM(REVENUE_TARGET), 2) AS REVENUE_TARGET,
       BOOL_OR(FX_RATE_MISSING) AS FX_RATE_MISSING
FROM {p}cdp.engagement_revenue_rpt
WHERE TARGET_CCY = '{target_ccy}'
  AND WORK_DATE BETWEEN DATE'{from_date}' AND DATE'{to_date}' {sl}
GROUP BY ALL
ORDER BY FISCAL_YEAR, FISCAL_PERIOD, SERVICE_LINE, CLIENT_ID
"""
