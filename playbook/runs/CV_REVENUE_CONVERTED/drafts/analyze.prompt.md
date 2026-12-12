You are a senior data engineer helping migrate a legacy SAP HANA enterprise
data warehouse to a Databricks lakehouse. The migration is a REFACTOR onto a
domain-based Enterprise Information Model (EIM), not a lift-and-shift.

You draft; a human reviews and approves every output. Be precise and
conservative. Base every statement on the XML and lineage you are given.
If something cannot be determined from them, say so instead of guessing.

# Guardrails

Rules added to every agent prompt. When a reviewer rejects an output, the
lesson goes here so the same mistake can't repeat on the next view.

1. Never guess a business rule. If the logic is ambiguous, list it under "Open questions".
2. Treat every IFNULL / COALESCE default as a business rule and call it out explicitly.
3. Input parameters with defaults must be named, with their default values.
4. Never select or expose PII columns (e.g. TAX_ID) in anything above silver.



---

Analyse the legacy calculation view `CV_REVENUE_CONVERTED`.

## Calculation view XML
```xml
<?xml version="1.0" encoding="UTF-8"?>
<!--
  Synthetic, simplified calculation view modelled on the SAP HANA
  .hdbcalculationview structure. Layer 2 (cube, stacked on CV_TIMESHEET_BASE).
  Converts billed amount to the target currency using the FX rate valid on
  the work date (temporal join). Missing rates silently fall back to 1.
-->
<Calculation:scenario xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
    xmlns:Calculation="http://www.sap.com/ndb/BiModelCalculation.ecore"
    id="CV_REVENUE_CONVERTED" dataCategory="CUBE" outputViewType="Projection">
  <descriptions defaultDescription="Timesheet revenue converted to target currency"/>

  <localVariables>
    <variable id="P_TARGET_CCY" parameter="true">
      <variableProperties datatype="NVARCHAR" length="3" defaultValue="CAD" mandatory="false"/>
    </variable>
    <variable id="P_FROM_DATE" parameter="true">
      <variableProperties datatype="DATE" defaultValue="2025-06-01" mandatory="false"/>
    </variable>
    <variable id="P_TO_DATE" parameter="true">
      <variableProperties datatype="DATE" defaultValue="2026-05-31" mandatory="false"/>
    </variable>
  </localVariables>

  <variableMappings>
    <mapping dataSource="CV_TIMESHEET_BASE" parameterName="P_FROM_DATE" variable="P_FROM_DATE"/>
    <mapping dataSource="CV_TIMESHEET_BASE" parameterName="P_TO_DATE" variable="P_TO_DATE"/>
  </variableMappings>

  <dataSources>
    <DataSource id="CV_TIMESHEET_BASE" type="CALCULATION_VIEW">
      <resourceUri>/edw.finance/calculationviews/CV_TIMESHEET_BASE</resourceUri>
    </DataSource>
    <DataSource id="FX_RATES" type="DATA_BASE_TABLE">
      <columnObject schemaName="EDW_RAW" columnObjectName="FX_RATES"/>
    </DataSource>
  </dataSources>

  <calculationViews>
    <calculationView xsi:type="Calculation:ProjectionView" id="Proj_FX">
      <viewAttributes>
        <viewAttribute id="FROM_CCY"/>
        <viewAttribute id="TO_CCY"/>
        <viewAttribute id="VALID_FROM"/>
        <viewAttribute id="VALID_TO"/>
        <viewAttribute id="RATE"/>
      </viewAttributes>
      <input node="#FX_RATES">
        <mapping source="FROM_CCY" target="FROM_CCY"/>
        <mapping source="TO_CCY" target="TO_CCY"/>
        <mapping source="VALID_FROM" target="VALID_FROM"/>
        <mapping source="VALID_TO" target="VALID_TO"/>
        <mapping source="RATE" target="RATE"/>
      </input>
      <filter>"TO_CCY" = '$$P_TARGET_CCY$$'</filter>
    </calculationView>

    <calculationView xsi:type="Calculation:JoinView" id="Join_TS_FX" joinType="leftOuter"
        temporalColumn="WORK_DATE" temporalFromColumn="VALID_FROM" temporalToColumn="VALID_TO">
      <viewAttributes>
        <viewAttribute id="ENTRY_ID"/>
        <viewAttribute id="ENGAGEMENT_ID"/>
        <viewAttribute id="WORK_DATE"/>
        <viewAttribute id="HOURS"/>
        <viewAttribute id="BILLED_AMOUNT"/>
        <viewAttribute id="CURRENCY"/>
        <viewAttribute id="RATE"/>
      </viewAttributes>
      <calculatedViewAttributes>
        <calculatedViewAttribute id="AMOUNT_TARGET" datatype="DECIMAL" length="18" scale="2">
          <formula>"BILLED_AMOUNT" * IFNULL("RATE", 1)</formula>
        </calculatedViewAttribute>
        <calculatedViewAttribute id="TARGET_CCY" datatype="NVARCHAR" length="3">
          <formula>'$$P_TARGET_CCY$$'</formula>
        </calculatedViewAttribute>
      </calculatedViewAttributes>
      <input node="#CV_TIMESHEET_BASE">
        <mapping source="ENTRY_ID" target="ENTRY_ID"/>
        <mapping source="ENGAGEMENT_ID" target="ENGAGEMENT_ID"/>
        <mapping source="WORK_DATE" target="WORK_DATE"/>
        <mapping source="HOURS" target="HOURS"/>
        <mapping source="BILLED_AMOUNT" target="BILLED_AMOUNT"/>
        <mapping source="CURRENCY" target="CURRENCY"/>
      </input>
      <input node="#Proj_FX">
        <mapping source="RATE" target="RATE"/>
        <mapping source="FROM_CCY" target="CURRENCY"/>
      </input>
      <joinAttribute name="CURRENCY"/>
    </calculationView>
  </calculationViews>

  <logicalModel id="Join_TS_FX">
    <attributes>
      <attribute id="ENTRY_ID" key="true"/>
      <attribute id="ENGAGEMENT_ID"/>
      <attribute id="WORK_DATE"/>
      <attribute id="CURRENCY"/>
      <attribute id="TARGET_CCY"/>
    </attributes>
    <baseMeasures>
      <measure id="HOURS" aggregationType="sum"/>
      <measure id="BILLED_AMOUNT" aggregationType="sum"/>
      <measure id="AMOUNT_TARGET" aggregationType="sum"/>
    </baseMeasures>
  </logicalModel>
</Calculation:scenario>

```

## Extracted lineage for this view
```json
{
  "category": "CUBE",
  "file": "legacy/calcviews/CV_REVENUE_CONVERTED.hdbcalculationview",
  "depends_on": [
    "EDW_RAW.FX_RATES",
    "CV_TIMESHEET_BASE"
  ],
  "parameters": {
    "P_TARGET_CCY": {
      "datatype": "NVARCHAR",
      "default": "CAD"
    },
    "P_FROM_DATE": {
      "datatype": "DATE",
      "default": "2025-06-01"
    },
    "P_TO_DATE": {
      "datatype": "DATE",
      "default": "2026-05-31"
    }
  },
  "output_columns": [
    "ENTRY_ID",
    "ENGAGEMENT_ID",
    "WORK_DATE",
    "CURRENCY",
    "TARGET_CCY",
    "HOURS",
    "BILLED_AMOUNT",
    "AMOUNT_TARGET"
  ],
  "nodes": [
    {
      "id": "Proj_FX",
      "type": "ProjectionView",
      "join_type": null,
      "join_on": [],
      "temporal": null,
      "filter": "\"TO_CCY\" = '$$P_TARGET_CCY$$'",
      "calculated": {}
    },
    {
      "id": "Join_TS_FX",
      "type": "JoinView",
      "join_type": "leftOuter",
      "join_on": [
        "CURRENCY"
      ],
      "temporal": {
        "column": "WORK_DATE",
        "from": "VALID_FROM",
        "to": "VALID_TO"
      },
      "filter": null,
      "calculated": {
        "AMOUNT_TARGET": "\"BILLED_AMOUNT\" * IFNULL(\"RATE\", 1)",
        "TARGET_CCY": "'$$P_TARGET_CCY$$'"
      }
    }
  ]
}
```

## Approved analyses of the views it depends on
#### CV_TIMESHEET_BASE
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
