# ADR-002: Handling HANA input parameters

**Status:** Accepted

## Context
`CV_ENGAGEMENT_REVENUE_RPT` takes four input parameters. Reports pass them at
query time. Databricks views have no equivalent of HANA's `$$PARAM$$`
placeholders.

## Decision
Split parameters by what they do:

| Parameter | Kind | Lakehouse approach |
|---|---|---|
| `P_FROM_DATE`, `P_TO_DATE` | Filter | `WORK_DATE` column in the CDP view; the report filters a date range |
| `P_SERVICE_LINE` | Filter | `SERVICE_LINE` column; `ALL` means no filter |
| `P_TARGET_CCY` | **Calculation** (changes amounts) | Materialised variants: one row per entry per supported currency (CAD, USD) in `fdp.engagement_revenue`; `TARGET_CCY` becomes a filter column |

Because the date filter applies to rows *before* aggregation, the CDP view keeps
`WORK_DATE` in its grain and the report sums after filtering
(`lakehouse.transforms.report_query`).

## Consequences
- Reports need small changes only: a new connection, new names and WHERE filters
  instead of parameters.
- Adding a target currency means adding it to `TARGET_CURRENCIES` and to `FX_RATES`.
- Filter-type defaults (`2025-06-01` … `2026-05-31`, `ALL`) move into the report
  definition, so they must be checked with each report owner.
