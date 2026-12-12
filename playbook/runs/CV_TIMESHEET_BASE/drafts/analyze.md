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