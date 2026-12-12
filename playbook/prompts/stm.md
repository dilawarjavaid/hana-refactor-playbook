Draft the source-to-target mapping (STM) for the legacy view `{view_id}`.

## Approved analysis
{analyze_output}

## Enterprise Information Model (target)
```yaml
{eim_model}
```

## Output columns of the legacy view
{output_columns}

Map every output column of the legacy view to an attribute of an EIM entity,
or mark it as not carried forward with a reason. Return ONLY JSON in this shape:

{{
  "view": "{view_id}",
  "target_entities": ["<entity name from the EIM>"],
  "mappings": [
    {{
      "legacy_column": "<output column>",
      "target_entity": "<entity name from the EIM, or null>",
      "target_attribute": "<attribute name, or null>",
      "rule": "<transformation in plain words>",
      "carried_forward": true
    }}
  ],
  "parameter_handling": [
    {{"parameter": "<name>", "approach": "<filter column | materialised variants | reference data>", "reason": "<why>"}}
  ],
  "decisions_needed": ["<anything a data steward must decide>"]
}}
