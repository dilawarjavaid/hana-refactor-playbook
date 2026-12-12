-- Unity Catalog access model, as code. Applied by lakehouse/notebooks/06_governance.
-- ${catalog} is replaced with the target catalog (dev_finance, prod_finance, ...).
-- Principle: least privilege per role group, layered by schema.
--
--   Group                     bronze  silver  fdp  bdp  cdp  security
--   finance_engineers           RW      RW    RW   RW   RW     R
--   finance_stewards             -      R     R    R    R      R
--   finance_analysts             -      -     R    R    R      -
--   finance_business_users       -      -     -    R    R      -

GRANT USE CATALOG ON CATALOG ${catalog} TO `finance_engineers`;
GRANT USE CATALOG ON CATALOG ${catalog} TO `finance_stewards`;
GRANT USE CATALOG ON CATALOG ${catalog} TO `finance_analysts`;
GRANT USE CATALOG ON CATALOG ${catalog} TO `finance_business_users`;

-- Engineers: build every layer.
GRANT USE SCHEMA, SELECT, MODIFY, CREATE TABLE ON SCHEMA ${catalog}.bronze TO `finance_engineers`;
GRANT USE SCHEMA, SELECT, MODIFY, CREATE TABLE ON SCHEMA ${catalog}.silver TO `finance_engineers`;
GRANT USE SCHEMA, SELECT, MODIFY, CREATE TABLE ON SCHEMA ${catalog}.fdp    TO `finance_engineers`;
GRANT USE SCHEMA, SELECT, MODIFY, CREATE TABLE ON SCHEMA ${catalog}.bdp    TO `finance_engineers`;
GRANT USE SCHEMA, SELECT, MODIFY, CREATE TABLE ON SCHEMA ${catalog}.cdp    TO `finance_engineers`;
GRANT USE SCHEMA, SELECT ON SCHEMA ${catalog}.security TO `finance_engineers`;

-- Data stewards: read everything from silver up, plus the entitlement table.
GRANT USE SCHEMA, SELECT ON SCHEMA ${catalog}.silver   TO `finance_stewards`;
GRANT USE SCHEMA, SELECT ON SCHEMA ${catalog}.fdp      TO `finance_stewards`;
GRANT USE SCHEMA, SELECT ON SCHEMA ${catalog}.bdp      TO `finance_stewards`;
GRANT USE SCHEMA, SELECT ON SCHEMA ${catalog}.cdp      TO `finance_stewards`;
GRANT USE SCHEMA, SELECT ON SCHEMA ${catalog}.security TO `finance_stewards`;

-- Analysts: governed data products only.
GRANT USE SCHEMA, SELECT ON SCHEMA ${catalog}.fdp TO `finance_analysts`;
GRANT USE SCHEMA, SELECT ON SCHEMA ${catalog}.bdp TO `finance_analysts`;
GRANT USE SCHEMA, SELECT ON SCHEMA ${catalog}.cdp TO `finance_analysts`;

-- Business users: business and consumption products (what dashboards read).
GRANT USE SCHEMA, SELECT ON SCHEMA ${catalog}.bdp TO `finance_business_users`;
GRANT USE SCHEMA, SELECT ON SCHEMA ${catalog}.cdp TO `finance_business_users`;
