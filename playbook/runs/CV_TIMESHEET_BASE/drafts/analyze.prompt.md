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

Analyse the legacy calculation view `CV_TIMESHEET_BASE`.

## Calculation view XML
```xml
<?xml version="1.0" encoding="UTF-8"?>
<!--
  Synthetic, simplified calculation view modelled on the SAP HANA
  .hdbcalculationview structure. Layer 1 (cube).
  Valid timesheet entries in a date window, with billed amount in the
  engagement's own currency.
-->
<Calculation:scenario xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
    xmlns:Calculation="http://www.sap.com/ndb/BiModelCalculation.ecore"
    id="CV_TIMESHEET_BASE" dataCategory="CUBE" outputViewType="Projection">
  <descriptions defaultDescription="Timesheet entries with billed amount (document currency)"/>

  <localVariables>
    <variable id="P_FROM_DATE" parameter="true">
      <variableProperties datatype="DATE" defaultValue="2025-06-01" mandatory="false"/>
    </variable>
    <variable id="P_TO_DATE" parameter="true">
      <variableProperties datatype="DATE" defaultValue="2026-05-31" mandatory="false"/>
    </variable>
  </localVariables>

  <dataSources>
    <DataSource id="TIMESHEETS" type="DATA_BASE_TABLE">
      <columnObject schemaName="EDW_RAW" columnObjectName="TIMESHEETS"/>
    </DataSource>
  </dataSources>

  <calculationViews>
    <calculationView xsi:type="Calculation:ProjectionView" id="Proj_Timesheets">
      <viewAttributes>
        <viewAttribute id="ENTRY_ID"/>
        <viewAttribute id="ENGAGEMENT_ID"/>
        <viewAttribute id="EMPLOYEE_ID"/>
        <viewAttribute id="WORK_DATE"/>
        <viewAttribute id="HOURS"/>
        <viewAttribute id="BILL_RATE"/>
        <viewAttribute id="CURRENCY"/>
      </viewAttributes>
      <calculatedViewAttributes>
        <calculatedViewAttribute id="BILLED_AMOUNT" datatype="DECIMAL" length="18" scale="2">
          <formula>"HOURS" * IFNULL("BILL_RATE", 0)</formula>
        </calculatedViewAttribute>
      </calculatedViewAttributes>
      <input node="#TIMESHEETS">
        <mapping source="ENTRY_ID" target="ENTRY_ID"/>
        <mapping source="ENGAGEMENT_ID" target="ENGAGEMENT_ID"/>
        <mapping source="EMPLOYEE_ID" target="EMPLOYEE_ID"/>
        <mapping source="WORK_DATE" target="WORK_DATE"/>
        <mapping source="HOURS" target="HOURS"/>
        <mapping source="BILL_RATE" target="BILL_RATE"/>
        <mapping source="CURRENCY" target="CURRENCY"/>
      </input>
      <filter>"HOURS" &gt; 0 and "WORK_DATE" &gt;= '$$P_FROM_DATE$$' and "WORK_DATE" &lt;= '$$P_TO_DATE$$'</filter>
    </calculationView>
  </calculationViews>

  <logicalModel id="Proj_Timesheets">
    <attributes>
      <attribute id="ENTRY_ID" key="true"/>
      <attribute id="ENGAGEMENT_ID"/>
      <attribute id="EMPLOYEE_ID"/>
      <attribute id="WORK_DATE"/>
      <attribute id="CURRENCY"/>
    </attributes>
    <baseMeasures>
      <measure id="HOURS" aggregationType="sum"/>
      <measure id="BILLED_AMOUNT" aggregationType="sum"/>
    </baseMeasures>
  </logicalModel>
</Calculation:scenario>

```

## Extracted lineage for this view
```json
{
  "category": "CUBE",
  "file": "legacy/calcviews/CV_TIMESHEET_BASE.hdbcalculationview",
  "depends_on": [
    "EDW_RAW.TIMESHEETS"
  ],
  "parameters": {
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
    "EMPLOYEE_ID",
    "WORK_DATE",
    "CURRENCY",
    "HOURS",
    "BILLED_AMOUNT"
  ],
  "nodes": [
    {
      "id": "Proj_Timesheets",
      "type": "ProjectionView",
      "join_type": null,
      "join_on": [],
      "temporal": null,
      "filter": "\"HOURS\" > 0 and \"WORK_DATE\" >= '$$P_FROM_DATE$$' and \"WORK_DATE\" <= '$$P_TO_DATE$$'",
      "calculated": {
        "BILLED_AMOUNT": "\"HOURS\" * IFNULL(\"BILL_RATE\", 0)"
      }
    }
  ]
}
```

## Approved analyses of the views it depends on
None. This view reads only source tables.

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
