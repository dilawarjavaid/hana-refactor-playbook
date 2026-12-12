You are a senior data engineer helping migrate a legacy SAP HANA enterprise
data warehouse to a Databricks lakehouse. The migration is a REFACTOR onto a
domain-based Enterprise Information Model (EIM), not a lift-and-shift.

You draft; a human reviews and approves every output. Be precise and
conservative. Base every statement on the XML and lineage you are given.
If something cannot be determined from them, say so instead of guessing.

# Guardrails

Rules added to every agent prompt. When a reviewer rejects an output, the
lesson goes here so the same mistake can't repeat on the next view.

1. Never guess a business rule. If the logic is ambiguous, list it under "Open questions".
2. Treat every IFNULL / COALESCE default as a business rule and call it out explicitly.
3. Input parameters with defaults must be named, with their default values.
4. Never select or expose PII columns (e.g. TAX_ID) in anything above silver.



---

Write Databricks SQL that builds the target EIM entity for the legacy view `CV_ENGAGEMENT_REVENUE_RPT`.

## Approved source-to-target mapping
```json
{
  "view": "CV_ENGAGEMENT_REVENUE_RPT",
  "target_entities": [
    "engagement_revenue",
    "engagement",
    "client"
  ],
  "mappings": [
    {
      "legacy_column": "FISCAL_YEAR",
      "target_entity": "engagement_revenue",
      "target_attribute": "fiscal_year",
      "rule": "Derived from work_date based on a June 1 fiscal year start: if month(work_date) >= 6 then year(work_date) + 1 else year(work_date). Used as a grouping attribute in the report aggregation.",
      "carried_forward": true
    },
    {
      "legacy_column": "FISCAL_PERIOD",
      "target_entity": "engagement_revenue",
      "target_attribute": "fiscal_period",
      "rule": "Derived from work_date based on a June 1 fiscal year start: if month(work_date) >= 6 then month(work_date) - 5 else month(work_date) + 7. Used as a grouping attribute in the report aggregation.",
      "carried_forward": true
    },
    {
      "legacy_column": "SERVICE_LINE",
      "target_entity": "engagement",
      "target_attribute": "service_line",
      "rule": "Direct pass-through from engagement entity joined on engagement_id; used as a grouping attribute.",
      "carried_forward": true
    },
    {
      "legacy_column": "CLIENT_ID",
      "target_entity": "client",
      "target_attribute": "client_id",
      "rule": "Direct pass-through from client entity joined via engagement.client_id; used as a grouping attribute.",
      "carried_forward": true
    },
    {
      "legacy_column": "CLIENT_NAME",
      "target_entity": "client",
      "target_attribute": "client_name",
      "rule": "Direct pass-through from client entity; used as a grouping attribute.",
      "carried_forward": true
    },
    {
      "legacy_column": "INDUSTRY",
      "target_entity": "client",
      "target_attribute": "industry",
      "rule": "Direct pass-through from client entity; used as a grouping attribute.",
      "carried_forward": true
    },
    {
      "legacy_column": "TARGET_CCY",
      "target_entity": "engagement_revenue",
      "target_attribute": "target_ccy",
      "rule": "Direct pass-through of the target currency code from the engagement_revenue entity; used as a grouping attribute.",
      "carried_forward": true
    },
    {
      "legacy_column": "TOTAL_HOURS",
      "target_entity": "engagement_revenue",
      "target_attribute": "hours",
      "rule": "SUM(engagement_revenue.hours) aggregated across the grouped dimensions.",
      "carried_forward": true
    },
    {
      "legacy_column": "REVENUE_TARGET",
      "target_entity": "engagement_revenue",
      "target_attribute": "revenue_target",
      "rule": "SUM(engagement_revenue.revenue_target) aggregated across the grouped dimensions.",
      "carried_forward": true
    }
  ],
  "parameter_handling": [
    {
      "parameter": "P_TARGET_CCY (default: 'CAD')",
      "approach": "materialised variants",
      "reason": "Target EIM entity engagement_revenue pre-materializes revenue per target currency grain (entry_id, target_ccy). Downstream queries filter on target_ccy instead of evaluating runtime parameters."
    },
    {
      "parameter": "P_FROM_DATE (default: '2025-06-01')",
      "approach": "filter column",
      "reason": "Date range filtering is replaced by standard SQL partition pruning and range filters on work_date or fiscal attributes in the lakehouse consumption layer."
    },
    {
      "parameter": "P_TO_DATE (default: '2026-05-31')",
      "approach": "filter column",
      "reason": "Date range filtering is replaced by standard SQL partition pruning and range filters on work_date or fiscal attributes in the lakehouse consumption layer."
    },
    {
      "parameter": "P_SERVICE_LINE (default: 'ALL')",
      "approach": "filter column",
      "reason": "Service line filtering is replaced by standard WHERE clause filtering or BI slicing on engagement.service_line. Legacy analytic privileges on service line are replaced by Unity Catalog row filters."
    }
  ],
  "decisions_needed": [
    "Confirm whether timesheet revenue for cancelled engagements or orphan client records should continue to be excluded via inner join, or retained using placeholder dimensions (e.g., 'Unknown' / 'Cancelled') for financial reconciliation.",
    "Decide whether fiscal calendar calculations (June 1 start) should reside dynamically in engagement_revenue or be centralized in a shared enterprise dim_date table.",
    "Determine the implementation mechanism in Databricks for the legacy HANA Analytic Privilege AP_SERVICE_LINE (e.g., Unity Catalog row-level filters vs. BI semantic model permissions).",
    "Confirm the standard reporting currencies to materialize in engagement_revenue (e.g., CAD and USD) to decommission runtime currency conversion parameters."
  ]
}
```

## Approved analysis
### Purpose
Aggregates billable timesheet hours and currency-converted revenue by fiscal year, fiscal period, service line, and client to feed executive and operational revenue dashboards. Revenue is reported in a single target currency across a configurable date range and optional service line filter.

### Logic, node by node
* **`Join_Rev_Eng` (JoinView)**: Executes an `inner` join between `CV_REVENUE_CONVERTED` and `CV_ENGAGEMENT_DIM` on `ENGAGEMENT_ID`. It pairs converted timesheet amounts and work dates with engagement and client dimension attributes (`SERVICE_LINE`, `CLIENT_ID`, `CLIENT_NAME`, `INDUSTRY`), discarding unmapped revenue records.
* **`Proj_Fiscal` (ProjectionView)**: Derives fiscal calendar dimensions from `WORK_DATE` (`FISCAL_YEAR` and `FISCAL_PERIOD` based on a June 1 fiscal year start). It filters data by comparing `SERVICE_LINE` against the input parameter `P_SERVICE_LINE`, passing through records if `P_SERVICE_LINE = 'ALL'` or if `SERVICE_LINE` matches the parameter value.
* **`Agg_Report` (AggregationView / Logical Model)**: Groups by `FISCAL_YEAR`, `FISCAL_PERIOD`, `SERVICE_LINE`, `CLIENT_ID`, `CLIENT_NAME`, `INDUSTRY`, and `TARGET_CCY`. It computes the sum of `HOURS` as `TOTAL_HOURS` and the sum of `AMOUNT_TARGET` as `REVENUE_TARGET`.

### Input parameters
* **`P_TARGET_CCY`**: Data type `NVARCHAR(3)`, default value `'CAD'`. Mapped directly to `CV_REVENUE_CONVERTED` to set the target currency for FX conversion and populate `TARGET_CCY`.
* **`P_FROM_DATE`**: Data type `DATE`, default value `'2025-06-01'`. Mapped directly to `CV_REVENUE_CONVERTED` (and passed to underlying timesheet views) to filter the lower bound of `WORK_DATE`.
* **`P_TO_DATE`**: Data type `DATE`, default value `'2026-05-31'`. Mapped directly to `CV_REVENUE_CONVERTED` (and passed to underlying timesheet views) to filter the upper bound of `WORK_DATE`.
* **`P_SERVICE_LINE`**: Data type `NVARCHAR(20)`, default value `'ALL'`. Used in the `Proj_Fiscal` filter expression to restrict the report to a specific service line or include all service lines when set to `'ALL'`.

### Business rules and quirks
1. **Fiscal Calendar Offsets**: The fiscal year starts June 1. 
   * If the month of `WORK_DATE` is June or later ($\ge 6$), `FISCAL_YEAR` is `year(WORK_DATE) + 1` and `FISCAL_PERIOD` is `month(WORK_DATE) - 5` (e.g., June = Period 1, December = Period 7).
   * If the month of `WORK_DATE` is prior to June ($< 6$), `FISCAL_YEAR` is `year(WORK_DATE)` and `FISCAL_PERIOD` is `month(WORK_DATE) + 7` (e.g., January = Period 8, May = Period 12).
2. **Data Loss on Inner Join**: `Join_Rev_Eng` is an `inner` join. Any revenue or hours recorded against engagements that are missing from `CV_ENGAGEMENT_DIM`—including engagements excluded because their status is `'CANCELLED'` or because they lack a matching client in `EDW_RAW.CLIENTS`—are silently dropped from the report.
3. **Service Line Filter Null Handling**: The filter expression `'$$P_SERVICE_LINE$$' = 'ALL' or "SERVICE_LINE" = '$$P_SERVICE_LINE$$'` passes rows with `NULL` service lines only when `P_SERVICE_LINE` is `'ALL'`. If a specific service line is provided, records with `SERVICE_LINE IS NULL` evaluate to unknown/false and are excluded.
4. **Row-Level Security via Analytic Privilege**: The model specifies `applyPrivilegeType="SQL_ANALYTIC_PRIVILEGE"`, and source comments indicate protection under `AP_SERVICE_LINE`. Row-level authorization on service line was enforced at runtime in HANA.
5. **Drop of Source Currency Audit Trail**: Original transaction currencies (`CURRENCY`) and raw unadjusted amounts (`BILLED_AMOUNT`) present in `CV_REVENUE_CONVERTED` are dropped in `Join_Rev_Eng`. The report exposes only `AMOUNT_TARGET` (as `REVENUE_TARGET`) and `TARGET_CCY`.

### Open questions
1. Should timesheet revenue and hours associated with cancelled engagements or orphan client IDs be dropped via an inner join, or should they be preserved and classified under placeholder "Unknown" / "Cancelled" dimensions to ensure reported financial totals reconcile to the general ledger?
2. In the Databricks lakehouse architecture, should the fiscal calendar derivation (`FISCAL_YEAR`, `FISCAL_PERIOD`) be migrated into a centralized `dim_date` dimension table rather than calculated dynamically in report views?
3. How should the legacy HANA Analytic Privilege (`AP_SERVICE_LINE`) be implemented in Databricks (e.g., Unity Catalog row filters, dynamic views, or delegated to the BI presentation layer)?
4. Should parameterized date ranges (`P_FROM_DATE`, `P_TO_DATE`) and currency selection (`P_TARGET_CCY`) be eliminated in favor of a persistent gold fact table storing full history and standard dual-reporting currencies (e.g., local currency, corporate CAD, and USD)?

## Conventions
- Catalog `dev_finance`. Source tables are in schema `silver`, named after EIM
  entities (silver.client, silver.engagement, silver.timesheet_entry, silver.fx_rate).
- Write one `CREATE OR REPLACE TABLE dev_finance.fdp.<entity> AS SELECT ...` statement
  per target entity.
- Use snake_case column names exactly as in the STM target attributes.
- Input parameters are NOT available. Do not use $$...$$ placeholders.
  Follow the STM's parameter_handling instead.
- Keep business rules explicit and add a short SQL comment for each one.

Return ONLY the SQL, no Markdown fences and no explanation.
