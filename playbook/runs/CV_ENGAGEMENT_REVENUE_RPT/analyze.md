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