CREATE OR REPLACE TABLE dev_finance.fdp.engagement_revenue AS
SELECT
    -- Business rule: Fiscal year starts June 1; if month >= 6, fiscal year is calendar year + 1
    CASE 
        WHEN month(er.work_date) >= 6 THEN year(er.work_date) + 1 
        ELSE year(er.work_date) 
    END AS fiscal_year,
    -- Business rule: Fiscal period starts June 1 (June = period 1, May = period 12)
    CASE 
        WHEN month(er.work_date) >= 6 THEN month(er.work_date) - 5 
        ELSE month(er.work_date) + 7 
    END AS fiscal_period,
    -- Grouping dimension from engagement entity
    e.service_line,
    -- Grouping dimensions from client entity
    c.client_id,
    c.client_name,
    c.industry,
    -- Parameter handling: P_TARGET_CCY pre-materialized across reporting currencies
    er.target_ccy,
    -- Aggregated billable hours across dimensions
    SUM(er.hours) AS hours,
    -- Aggregated converted revenue across dimensions
    SUM(er.revenue_target) AS revenue_target
FROM dev_finance.silver.engagement_revenue er
-- Business rule: Inner join excludes revenue for cancelled engagements or unmapped client records
INNER JOIN dev_finance.silver.engagement e
    ON er.engagement_id = e.engagement_id
INNER JOIN dev_finance.silver.client c
    ON e.client_id = c.client_id
GROUP BY
    CASE 
        WHEN month(er.work_date) >= 6 THEN year(er.work_date) + 1 
        ELSE year(er.work_date) 
    END,
    CASE 
        WHEN month(er.work_date) >= 6 THEN month(er.work_date) - 5 
        ELSE month(er.work_date) + 7 
    END,
    e.service_line,
    c.client_id,
    c.client_name,
    c.industry,
    er.target_ccy;