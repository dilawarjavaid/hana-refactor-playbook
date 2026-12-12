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

Draft the source-to-target mapping (STM) for the legacy view `CV_REVENUE_CONVERTED`.

## Approved analysis
### Purpose
Converts billed timesheet revenue from source transaction currencies into a designated target currency using foreign exchange (FX) rates valid on the date the work was performed. It exposes converted amounts alongside original billed amounts and recorded hours for cross-currency financial reporting.

### Logic, node by node
* **`Proj_FX` (Projection)**: Reads from `EDW_RAW.FX_RATES`, filters rows where `TO_CCY` equals the parameter `'$$P_TARGET_CCY$$'`, and projects `FROM_CCY`, `TO_CCY`, `VALID_FROM`, `VALID_TO`, and `RATE`.
* **`Join_TS_FX` (Join / Logical Model)**: Performs a left outer temporal join from `CV_TIMESHEET_BASE` to `Proj_FX` on `CURRENCY = FROM_CCY`, matching records where `WORK_DATE` falls within the validity window (`VALID_FROM` to `VALID_TO`). Calculates `TARGET_CCY` as `'$$P_TARGET_CCY$$'` and `AMOUNT_TARGET` as `"BILLED_AMOUNT" * IFNULL("RATE", 1)`. Exposes attributes `ENTRY_ID`, `ENGAGEMENT_ID`, `WORK_DATE`, `CURRENCY`, and `TARGET_CCY`, and additive sum measures `HOURS`, `BILLED_AMOUNT`, and `AMOUNT_TARGET`.

### Input parameters
* **`P_TARGET_CCY`**: Data type `NVARCHAR(3)`, default value `'CAD'`. Filters the exchange rate table by target currency (`TO_CCY`) and populates the `TARGET_CCY` output column.
* **`P_FROM_DATE`**: Data type `DATE`, default value `'2025-06-01'`. Passed directly to the underlying `CV_TIMESHEET_BASE` parameter `P_FROM_DATE` to bound timesheet work dates.
* **`P_TO_DATE`**: Data type `DATE`, default value `'2026-05-31'`. Passed directly to the underlying `CV_TIMESHEET_BASE` parameter `P_TO_DATE` to bound timesheet work dates.

### Business rules and quirks
1. **Fallback exchange rate default (silent 1:1 conversion)**: In the calculation of `AMOUNT_TARGET`, `IFNULL("RATE", 1)` defaults missing exchange rates to `1`. If an exchange rate is missing for a foreign currency on a given work date, the billed amount is silently multiplied by 1 without error or warning.
2. **Left outer temporal join semantics**: Timesheet rows are retained even if no matching currency rate exists in `Proj_FX`. The temporal condition checks that `WORK_DATE` falls between `VALID_FROM` and `VALID_TO`.
3. **Target currency parameter handling**: The view filters `Proj_FX` where `TO_CCY = '$$P_TARGET_CCY$$'`. If the source currency in `CV_TIMESHEET_BASE` is already identical to the target currency, conversion relies on either an explicit 1:1 rate record existing in `FX_RATES` (e.g., CAD to CAD) or the `IFNULL("RATE", 1)` fallback triggered by a missing rate.
4. **Calculated amount precision and scale**: `AMOUNT_TARGET` is defined as `DECIMAL(18, 2)`, rounding or truncating the product of `BILLED_AMOUNT` and `RATE`.
5. **Multi-currency measure aggregation quirk**: `BILLED_AMOUNT` is defined with `aggregationType="sum"`, but remains in the original source `CURRENCY`. Summing `BILLED_AMOUNT` across engagements with different currencies produces invalid totals; only `AMOUNT_TARGET` is converted to a uniform target currency (`TARGET_CCY`).
6. **Omission of FX rate**: While `RATE` is mapped in the intermediate join node, it is omitted from the logical model output attributes and measures, preventing consumers from auditing the conversion factor used.

### Open questions
1. Is defaulting missing FX rates to `1` via `IFNULL("RATE", 1)` acceptable business logic, or should missing currency rates trigger an exception, raise a data-quality alert, or result in `NULL` to prevent silently distorted financial totals?
2. Does `EDW_RAW.FX_RATES` store explicit 1.0 records for identical source-to-target currencies (e.g., `CAD` to `CAD`), or does identical-currency conversion intentionally rely on the `IFNULL` fallback?
3. What are the exact boundary semantics of `VALID_FROM` and `VALID_TO` in `EDW_RAW.FX_RATES` (e.g., inclusive on both ends `[VALID_FROM, VALID_TO]` or half-open `[VALID_FROM, VALID_TO)`)?
4. Are `VALID_FROM` and `VALID_TO` guaranteed to be non-overlapping for a given currency pair in `EDW_RAW.FX_RATES`, or could a temporal join produce duplicate timesheet rows?
5. In the Databricks lakehouse refactor, should runtime currency parameterization (`P_TARGET_CCY`) be replaced by precalculated standard reporting currencies (e.g., corporate CAD and USD) in gold fact tables, or handled dynamically via BI semantic layers?
6. Should `RATE` and a conversion status flag (e.g., indicating whether an actual rate or fallback rate was applied) be preserved in the lakehouse model for auditability?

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
ENTRY_ID, ENGAGEMENT_ID, WORK_DATE, CURRENCY, TARGET_CCY, HOURS, BILLED_AMOUNT, AMOUNT_TARGET

Map every output column of the legacy view to an attribute of an EIM entity,
or mark it as not carried forward with a reason. Return ONLY JSON in this shape:

{
  "view": "CV_REVENUE_CONVERTED",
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
