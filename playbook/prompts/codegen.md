Write Databricks SQL that builds the target EIM entity for the legacy view `{view_id}`.

## Approved source-to-target mapping
```json
{stm_output}
```

## Approved analysis
{analyze_output}

## Conventions
- Catalog `{catalog}`. Source tables are in schema `silver`, named after EIM
  entities (silver.client, silver.engagement, silver.timesheet_entry, silver.fx_rate).
- Write one `CREATE OR REPLACE TABLE {catalog}.fdp.<entity> AS SELECT ...` statement
  per target entity.
- Use snake_case column names exactly as in the STM target attributes.
- Input parameters are NOT available. Do not use $$...$$ placeholders.
  Follow the STM's parameter_handling instead.
- Keep business rules explicit and add a short SQL comment for each one.

Return ONLY the SQL, no Markdown fences and no explanation.
