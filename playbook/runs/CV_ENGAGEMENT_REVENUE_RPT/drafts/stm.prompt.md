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

Draft the source-to-target mapping (STM) for the legacy view `CV_ENGAGEMENT_REVENUE_RPT`.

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

## Enterprise Information Model (target)
```yaml
# Enterprise Information Model (EIM) for the target lakehouse.
# Domain -> subdomain -> entity. Every refactored data product must map to
# an entity here. Synthetic, for this reference project.

domains:
  finance:
    description: Financial performance of client engagements
    subdomains:
      engagement_management:
        entities:
          client:
            grain: one row per client
            key: [client_id]
            attributes: [client_id, client_name, industry, country, tax_id]
            pii: [tax_id]
          engagement:
            grain: one row per engagement
            key: [engagement_id]
            attributes: [engagement_id, client_id, service_line, partner_id, start_date, status, currency]
      revenue:
        entities:
          timesheet_entry:
            grain: one row per valid timesheet entry
            key: [entry_id]
            attributes: [entry_id, engagement_id, employee_id, work_date, hours, bill_rate, billed_amount, currency]
          fx_rate:
            grain: one row per currency pair per validity period
            key: [from_ccy, to_ccy, valid_from]
            attributes: [from_ccy, to_ccy, valid_from, valid_to, rate]
          engagement_revenue:
            grain: one row per timesheet entry per target currency
            key: [entry_id, target_ccy]
            attributes: [entry_id, engagement_id, work_date, fiscal_year, fiscal_period, hours, billed_amount, target_ccy, fx_rate, revenue_target, fx_rate_missing]

```

## Output columns of the legacy view
FISCAL_YEAR, FISCAL_PERIOD, SERVICE_LINE, CLIENT_ID, CLIENT_NAME, INDUSTRY, TARGET_CCY, TOTAL_HOURS, REVENUE_TARGET

Map every output column of the legacy view to an attribute of an EIM entity,
or mark it as not carried forward with a reason. Return ONLY JSON in this shape:

{
  "view": "CV_ENGAGEMENT_REVENUE_RPT",
  "target_entities": ["<entity name from the EIM>"],
  "mappings": [
    {
      "legacy_column": "<output column>",
      "target_entity": "<entity name from the EIM, or null>",
      "target_attribute": "<attribute name, or null>",
      "rule": "<transformation in plain words>",
      "carried_forward": true
    }
  ],
  "parameter_handling": [
    {"parameter": "<name>", "approach": "<filter column | materialised variants | reference data>", "reason": "<why>"}
  ],
  "decisions_needed": ["<anything a data steward must decide>"]
}
