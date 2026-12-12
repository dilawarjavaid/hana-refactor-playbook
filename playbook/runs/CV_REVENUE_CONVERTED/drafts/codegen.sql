-- Legacy View: CV_REVENUE_CONVERTED
-- Target Entity: dev_finance.fdp.engagement_revenue
-- Input parameter handling:
--   - P_TARGET_CCY: Default 'CAD'; materialized as reporting currency dimension/variant
--   - P_FROM_DATE: Default '2025-06-01'; replaced by lakehouse partitioning and downstream filters on work_date
--   - P_TO_DATE: Default '2026-05-31'; replaced by lakehouse partitioning and downstream filters on work_date

CREATE OR REPLACE TABLE dev_finance.fdp.engagement_revenue AS
WITH target_currencies AS (
    -- Input parameter: P_TARGET_CCY with default value 'CAD'
    SELECT 'CAD' AS target_ccy
)
SELECT
    ts.entry_id,
    ts.engagement_id,
    ts.work_date,
    tc.target_ccy,
    ts.hours,
    ts.billed_amount,
    -- Business rule: Fallback exchange rate default (legacy IFNULL(RATE, 1) defaults missing FX rate to 1 for silent 1:1 conversion)
    CAST(ts.billed_amount * COALESCE(fx.rate, 1.0) AS DECIMAL(18, 2)) AS revenue_target
FROM dev_finance.silver.timesheet_entry AS ts
CROSS JOIN target_currencies AS tc
-- Business rule: Left outer temporal join matching timesheet work_date to FX rate validity window [valid_from, valid_to]
LEFT JOIN dev_finance.silver.fx_rate AS fx
    ON ts.currency = fx.from_ccy
    AND tc.target_ccy = fx.to_ccy
    AND ts.work_date BETWEEN fx.valid_from AND fx.valid_to;