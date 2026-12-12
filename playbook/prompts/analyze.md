Analyse the legacy calculation view `{view_id}`.

## Calculation view XML
```xml
{view_xml}
```

## Extracted lineage for this view
```json
{view_lineage}
```

## Approved analyses of the views it depends on
{upstream_context}

Write Markdown with exactly these sections:

### Purpose
Two or three sentences in business language.

### Logic, node by node
One bullet per node, in data-flow order: what it reads, joins, filters or calculates.

### Input parameters
Every input parameter, its default value and what it changes. Write "None" if there are none.

### Business rules and quirks
Numbered list. Include every filter, every IFNULL/COALESCE default, join types
that drop or keep rows, and date or currency semantics. Flag anything that looks
like a bug.

### Open questions
Things a data steward must confirm before the refactor.
