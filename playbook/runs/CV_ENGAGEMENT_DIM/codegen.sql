-- Target entity: engagement
-- Business rule: Filter out CANCELLED status; three-valued logic also excludes NULL status records (STATUS != 'CANCELLED')
-- Business rule: Inner join with silver.client drops orphan engagements lacking a matching client record per legacy Join_Eng_Client
CREATE OR REPLACE TABLE dev_finance.fdp.engagement AS
SELECT
    e.engagement_id,
    e.client_id,
    e.service_line,
    e.partner_id,
    e.currency
FROM dev_finance.silver.engagement AS e
INNER JOIN dev_finance.silver.client AS c
    ON e.client_id = c.client_id
WHERE e.status != 'CANCELLED';

-- Target entity: client
-- Business rule: Direct mapping from silver.client joined on client_id with silver.engagement
-- Business rule: Distinct client attributes filtered by non-cancelled engagement association per legacy join
CREATE OR REPLACE TABLE dev_finance.fdp.client AS
SELECT DISTINCT
    c.client_name,
    c.industry,
    c.country
FROM dev_finance.silver.client AS c
INNER JOIN dev_finance.silver.engagement AS e
    ON c.client_id = e.client_id
WHERE e.status != 'CANCELLED';