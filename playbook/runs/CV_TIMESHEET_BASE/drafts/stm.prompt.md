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

Draft the source-to-target mapping (STM) for the legacy view `CV_TIMESHEET_BASE`.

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
ENTRY_ID, ENGAGEMENT_ID, EMPLOYEE_ID, WORK_DATE, CURRENCY, HOURS, BILLED_AMOUNT

Map every output column of the legacy view to an attribute of an EIM entity,
or mark it as not carried forward with a reason. Return ONLY JSON in this shape:

{
  "view": "CV_TIMESHEET_BASE",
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
