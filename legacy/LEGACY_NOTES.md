# Legacy EDW notes

This folder simulates the legacy SAP HANA Enterprise Data Warehouse that is
being migrated. Everything here is **synthetic**: the calculation views are
simplified files modelled on the `.hdbcalculationview` XML structure, and the
data is generated with a fixed seed.

## View stack

```
EDW_RAW tables                     Layer 1                 Layer 2                  Layer 3 (report)
──────────────                     ───────                 ───────                  ────────────────
ENGAGEMENTS ─┐
             ├──────────────► CV_ENGAGEMENT_DIM ──────────────────────────────┐
CLIENTS ─────┘                                                                ├──► CV_ENGAGEMENT_REVENUE_RPT
TIMESHEETS ────────────────► CV_TIMESHEET_BASE ──► CV_REVENUE_CONVERTED ──────┘        (+ AP_SERVICE_LINE)
FX_RATES ────────────────────────────────────────┘
```

## Input parameters

| Parameter | Default | Used in | Type |
|---|---|---|---|
| `P_FROM_DATE` | `2025-06-01` | CV_TIMESHEET_BASE (passed down from the top) | Filter |
| `P_TO_DATE` | `2026-05-31` | CV_TIMESHEET_BASE (passed down from the top) | Filter |
| `P_SERVICE_LINE` | `ALL` | CV_ENGAGEMENT_REVENUE_RPT | Filter |
| `P_TARGET_CCY` | `CAD` | CV_REVENUE_CONVERTED | **Calculation** (changes amounts) |

## Business rules and quirks a migration must preserve or explicitly decide on

1. **Cancelled engagements are excluded.** CV_ENGAGEMENT_DIM filters
   `STATUS != 'CANCELLED'`, and the report's inner join silently drops their
   timesheets too.
2. **Missing bill rates count as zero.** `IFNULL("BILL_RATE", 0)`: hours still
   count, revenue doesn't.
3. **Correction entries are dropped.** Timesheets with `HOURS <= 0` are filtered
   out, rather than netted off.
4. **FX uses the rate valid on the work date** (temporal join on
   `VALID_FROM`/`VALID_TO`), not a month-end or report-date rate.
5. **Missing FX rates silently become 1.0.** The join is left outer and the
   formula is `IFNULL("RATE", 1)`. That's right for same-currency rows
   (CAD→CAD), but **wrong** when a rate is missing: GBP→USD for September 2025
   is absent from FX_RATES, so GBP amounts that month are reported unconverted
   in the USD report. A refactor must decide: reproduce, fix, or flag.
6. **Fiscal year starts 1 June.** June = P01 … May = P12; FY2026 runs
   June 2025 to May 2026.
7. **Row-level security.** AP_SERVICE_LINE restricts rows by the user's
   assigned service lines.
8. **PII.** `CLIENTS.TAX_ID` is sensitive. It is not used by the report, but it
   lives in the raw layer and must be masked for non-engineering roles.

## Report baseline

`build_legacy_report.py` emulates the views in pandas and writes what "HANA"
returns for two parameter sets to `report_output/`. These files are the
baseline the new lakehouse must reconcile to.
