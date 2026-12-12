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

Draft the source-to-target mapping (STM) for the legacy view `CV_ENGAGEMENT_DIM`.

## Approved analysis
### Purpose
This dimension view provides enriched master data for customer engagements, combining engagement attributes with client details such as name, industry, and country. It serves as an engagement dimension for downstream reporting while filtering out cancelled engagements.

### Logic, node by node
* **Proj_Engagements** (`ProjectionView`): Reads from `EDW_RAW.ENGAGEMENTS`, selects engagement attributes (`ENGAGEMENT_ID`, `CLIENT_ID`, `SERVICE_LINE`, `PARTNER_ID`, `STATUS`, `CURRENCY`), and filters records to exclude those where `STATUS = 'CANCELLED'`.
* **Proj_Clients** (`ProjectionView`): Reads from `EDW_RAW.CLIENTS` and selects client attributes (`CLIENT_ID`, `CLIENT_NAME`, `INDUSTRY`, `COUNTRY`).
* **Join_Eng_Client** (`JoinView`): Performs an `INNER JOIN` between `Proj_Engagements` and `Proj_Clients` on `CLIENT_ID`. Projects the joined engagement and client attributes, dropping `STATUS` from the final output, and sets `ENGAGEMENT_ID` as the primary key.

### Input parameters
None.

### Business rules and quirks
1. **Exclusion of cancelled engagements:** Records where `STATUS = 'CANCELLED'` are explicitly excluded.
2. **Three-valued logic on status filter:** The filter expression `"STATUS" != 'CANCELLED'` in SAP HANA evaluates to unknown/false for records where `STATUS` is `NULL`. Consequently, engagements with `NULL` status are silently dropped.
3. **Inner join drops orphan engagements:** Because `Join_Eng_Client` is an `inner` join, any engagement with a `CLIENT_ID` that does not exist in `EDW_RAW.CLIENTS` (or has a `NULL` `CLIENT_ID`) is dropped from the dimension.
4. **Omission of status attribute:** `STATUS` is retrieved and filtered on in `Proj_Engagements`, but it is not passed to the output of `Join_Eng_Client` or exposed in the logical model.
5. **Granularity assumption:** The output grain is `ENGAGEMENT_ID` (flagged as `key="true"`). This assumes a 1:1 or N:1 relationship between `ENGAGEMENTS` and `CLIENTS` on `CLIENT_ID`; any duplicate `CLIENT_ID` rows in `CLIENTS` would duplicate engagement rows.

### Open questions
1. Should engagements with a `NULL` status be included or excluded?
2. Should engagements without matching client records in `CLIENTS` be dropped via inner join, or should this be refactored to a `LEFT JOIN` (with standard "Unknown" placeholder attributes) to prevent data loss in fact tables referencing these engagements?
3. Is `STATUS` required downstream in the lakehouse dimension for auditability, lifecycle reporting, or pipeline validation, rather than being discarded after filtering?
4. Is `CLIENT_ID` strictly unique in `EDW_RAW.CLIENTS`, or does `CLIENTS` require deduplication/temporal validity handling to avoid fan-out?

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
ENGAGEMENT_ID, CLIENT_ID, SERVICE_LINE, PARTNER_ID, CURRENCY, CLIENT_NAME, INDUSTRY, COUNTRY

Map every output column of the legacy view to an attribute of an EIM entity,
or mark it as not carried forward with a reason. Return ONLY JSON in this shape:

{
  "view": "CV_ENGAGEMENT_DIM",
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
