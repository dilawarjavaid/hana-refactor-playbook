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