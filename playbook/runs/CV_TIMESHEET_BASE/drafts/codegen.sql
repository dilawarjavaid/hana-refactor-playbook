CREATE OR REPLACE TABLE dev_finance.fdp.timesheet_entry AS
SELECT
    entry_id,
    engagement_id,
    employee_id,
    work_date,
    currency,
    hours,
    -- Business rule: Default NULL bill_rate to 0 via COALESCE, resulting in 0.00 billed_amount
    -- Business rule: Preserve legacy precision as DECIMAL(18, 2)
    CAST(hours * COALESCE(bill_rate, 0) AS DECIMAL(18, 2)) AS billed_amount
FROM dev_finance.silver.timesheet_entry
WHERE
    -- Business rule: Filter to positive hours only (HOURS > 0); excludes zero-hour entries and negative adjustments
    hours > 0
    -- Parameter handling: P_FROM_DATE and P_TO_DATE are omitted to persist complete history in the lakehouse;
    -- date filtering is deferred to the query/consumption layer
;