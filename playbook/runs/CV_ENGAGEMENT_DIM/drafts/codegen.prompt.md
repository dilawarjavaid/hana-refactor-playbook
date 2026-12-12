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

Write Databricks SQL that builds the target EIM entity for the legacy view `CV_ENGAGEMENT_DIM`.

## Approved source-to-target mapping
```json
{
  "view": "CV_ENGAGEMENT_DIM",
  "target_entities": [
    "engagement",
    "client"
  ],
  "mappings": [
    {
      "legacy_column": "ENGAGEMENT_ID",
      "target_entity": "engagement",
      "target_attribute": "engagement_id",
      "rule": "Direct mapping from EDW_RAW.ENGAGEMENTS.ENGAGEMENT_ID where STATUS != 'CANCELLED'. Primary key.",
      "carried_forward": true
    },
    {
      "legacy_column": "CLIENT_ID",
      "target_entity": "engagement",
      "target_attribute": "client_id",
      "rule": "Direct mapping from EDW_RAW.ENGAGEMENTS.CLIENT_ID; serves as foreign key linking engagement to client.",
      "carried_forward": true
    },
    {
      "legacy_column": "SERVICE_LINE",
      "target_entity": "engagement",
      "target_attribute": "service_line",
      "rule": "Direct mapping from EDW_RAW.ENGAGEMENTS.SERVICE_LINE.",
      "carried_forward": true
    },
    {
      "legacy_column": "PARTNER_ID",
      "target_entity": "engagement",
      "target_attribute": "partner_id",
      "rule": "Direct mapping from EDW_RAW.ENGAGEMENTS.PARTNER_ID.",
      "carried_forward": true
    },
    {
      "legacy_column": "CURRENCY",
      "target_entity": "engagement",
      "target_attribute": "currency",
      "rule": "Direct mapping from EDW_RAW.ENGAGEMENTS.CURRENCY.",
      "carried_forward": true
    },
    {
      "legacy_column": "CLIENT_NAME",
      "target_entity": "client",
      "target_attribute": "client_name",
      "rule": "Direct mapping from EDW_RAW.CLIENTS.CLIENT_NAME joined on CLIENT_ID.",
      "carried_forward": true
    },
    {
      "legacy_column": "INDUSTRY",
      "target_entity": "client",
      "target_attribute": "industry",
      "rule": "Direct mapping from EDW_RAW.CLIENTS.INDUSTRY joined on CLIENT_ID.",
      "carried_forward": true
    },
    {
      "legacy_column": "COUNTRY",
      "target_entity": "client",
      "target_attribute": "country",
      "rule": "Direct mapping from EDW_RAW.CLIENTS.COUNTRY joined on CLIENT_ID.",
      "carried_forward": true
    }
  ],
  "parameter_handling": [],
  "decisions_needed": [
    "Confirm whether CANCELLED and NULL status engagements should continue to be filtered out at ingestion/dimension modeling, or retained in the target lakehouse engagement entity with status attribute preserved.",
    "Confirm whether orphan engagements without a corresponding client record in EDW_RAW.CLIENTS should be dropped via INNER JOIN or retained using a LEFT JOIN with a default 'Unknown' client dimension row to prevent fact table data loss.",
    "Decide whether to populate start_date and status from EDW_RAW.ENGAGEMENTS into the target engagement entity (both exist in EIM target entity definition but were omitted from the legacy view output).",
    "Confirm primary key uniqueness rules on EDW_RAW.CLIENTS to guarantee 1:N cardinality with engagements and avoid fan-out."
  ]
}
```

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
