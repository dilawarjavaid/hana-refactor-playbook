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

Write Databricks SQL that builds the target EIM entity for the legacy view `CV_TIMESHEET_BASE`.

## Approved source-to-target mapping
```json
{
  "view": "CV_TIMESHEET_BASE",
  "target_entities": [
    "timesheet_entry"
  ],
  "mappings": [
    {
      "legacy_column": "ENTRY_ID",
      "target_entity": "timesheet_entry",
      "target_attribute": "entry_id",
      "rule": "Direct pass-through from EDW_RAW.TIMESHEETS.ENTRY_ID",
      "carried_forward": true
    },
    {
      "legacy_column": "ENGAGEMENT_ID",
      "target_entity": "timesheet_entry",
      "target_attribute": "engagement_id",
      "rule": "Direct pass-through from EDW_RAW.TIMESHEETS.ENGAGEMENT_ID",
      "carried_forward": true
    },
    {
      "legacy_column": "EMPLOYEE_ID",
      "target_entity": "timesheet_entry",
      "target_attribute": "employee_id",
      "rule": "Direct pass-through from EDW_RAW.TIMESHEETS.EMPLOYEE_ID",
      "carried_forward": true
    },
    {
      "legacy_column": "WORK_DATE",
      "target_entity": "timesheet_entry",
      "target_attribute": "work_date",
      "rule": "Direct pass-through from EDW_RAW.TIMESHEETS.WORK_DATE",
      "carried_forward": true
    },
    {
      "legacy_column": "CURRENCY",
      "target_entity": "timesheet_entry",
      "target_attribute": "currency",
      "rule": "Direct pass-through from EDW_RAW.TIMESHEETS.CURRENCY",
      "carried_forward": true
    },
    {
      "legacy_column": "HOURS",
      "target_entity": "timesheet_entry",
      "target_attribute": "hours",
      "rule": "Direct pass-through from EDW_RAW.TIMESHEETS.HOURS where HOURS > 0",
      "carried_forward": true
    },
    {
      "legacy_column": "BILLED_AMOUNT",
      "target_entity": "timesheet_entry",
      "target_attribute": "billed_amount",
      "rule": "Calculated as HOURS * COALESCE(BILL_RATE, 0) with DECIMAL(18, 2) precision",
      "carried_forward": true
    }
  ],
  "parameter_handling": [
    {
      "parameter": "P_FROM_DATE",
      "approach": "filter column",
      "reason": "Default '2025-06-01' is a legacy reporting filter. The lakehouse entity timesheet_entry should persist all historical records partitioned or indexed on work_date, allowing downstream consumers to query by date range."
    },
    {
      "parameter": "P_TO_DATE",
      "approach": "filter column",
      "reason": "Default '2026-05-31' is a legacy reporting filter. Persist all historical records in the target lakehouse entity and apply date boundary filters at the query or consumption layer."
    }
  ],
  "decisions_needed": [
    "Confirm whether negative hours (e.g., timesheet cancellations, credit adjustments) should remain excluded via HOURS > 0 or retained in the lakehouse timesheet_entry entity.",
    "Decide whether bill_rate from the raw timesheets source should be populated on the timesheet_entry target entity, as the target entity schema defines bill_rate but the legacy view omitted it.",
    "Confirm removal of parameter-based date bounds (P_FROM_DATE / P_TO_DATE) from the storage layer in favor of full historical persistence partitioned on work_date."
  ]
}
```

## Approved analysis
### Purpose
Provides recorded timesheet entries along with calculated billing amounts in the engagement's document currency. Serves as a foundational cube layer for timesheet reporting within a configurable date window.

### Logic, node by node
* **`Proj_Timesheets` (Projection)**: Reads from `EDW_RAW.TIMESHEETS`, filters rows to include only positive hours (`HOURS > 0`) and dates within the parameter boundaries (`WORK_DATE >= '$$P_FROM_DATE$$'` and `WORK_DATE <= '$$P_TO_DATE$$'`), calculates `BILLED_AMOUNT` as `HOURS * IFNULL(BILL_RATE, 0)`, and exposes `ENTRY_ID`, `ENGAGEMENT_ID`, `EMPLOYEE_ID`, `WORK_DATE`, `CURRENCY`, `HOURS`, and `BILLED_AMOUNT`.

### Input parameters
* **`P_FROM_DATE`**: Data type `DATE`, default value `2025-06-01`. Sets the inclusive lower boundary for filtering `WORK_DATE`.
* **`P_TO_DATE`**: Data type `DATE`, default value `2026-05-31`. Sets the inclusive upper boundary for filtering `WORK_DATE`.

### Business rules and quirks
1. **Positive hours filter**: Only timesheet records with `HOURS > 0` are retained. Any zero-hour records, corrections, cancellations, or negative hour adjustments are discarded.
2. **Date window filter**: Restricts records to entries where `WORK_DATE >= '$$P_FROM_DATE$$'` and `WORK_DATE <= '$$P_TO_DATE$$'`.
3. **Null bill rate default**: If `BILL_RATE` is `NULL`, it defaults to `0` via `IFNULL("BILL_RATE", 0)`, causing `BILLED_AMOUNT` to evaluate to `0.00`.
4. **Calculated amount scale**: `BILLED_AMOUNT` is defined with a precision of 18 and a scale of 2 (`DECIMAL(18, 2)`).
5. **Multi-currency measure aggregation quirk**: `BILLED_AMOUNT` is defined as an additive sum measure (`aggregationType="sum"`), but values are in the raw `CURRENCY` of the timesheet entry without currency conversion. Aggregating across multiple currencies will produce meaningless totals unless filtered or grouped by `CURRENCY`.
6. **Omission of bill rate**: While `BILL_RATE` is projected from the base table to calculate `BILLED_AMOUNT`, it is omitted from the logical model output attributes and measures.

### Open questions
1. Should negative hours (e.g., timesheet corrections, cancellations, or credit adjustments) be excluded, or is this filter inadvertently suppressing legitimate negative adjustments?
2. Are the hardcoded parameter defaults (`2025-06-01` to `2026-05-31`) tied to a specific fiscal year or temporary project window, and should the Databricks lakehouse implementation replace this parameter-driven filter with partition-pruned historical tables or dynamic rolling windows?
3. Should `BILL_RATE` be preserved in the Silver/Gold lakehouse model for auditing or downstream rate analysis, despite being excluded from the legacy view output?
4. Is currency conversion required at this layer, or should standard currency translation be handled in a downstream reporting model before aggregating `BILLED_AMOUNT`?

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
