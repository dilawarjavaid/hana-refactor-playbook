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

Analyse the legacy calculation view `CV_ENGAGEMENT_DIM`.

## Calculation view XML
```xml
<?xml version="1.0" encoding="UTF-8"?>
<!--
  Synthetic, simplified calculation view modelled on the SAP HANA
  .hdbcalculationview structure. Layer 1 (dimension).
  Engagements enriched with client attributes. Cancelled engagements are dropped.
-->
<Calculation:scenario xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
    xmlns:Calculation="http://www.sap.com/ndb/BiModelCalculation.ecore"
    id="CV_ENGAGEMENT_DIM" dataCategory="DIMENSION" outputViewType="Projection">
  <descriptions defaultDescription="Engagement dimension with client attributes"/>
  <localVariables/>

  <dataSources>
    <DataSource id="ENGAGEMENTS" type="DATA_BASE_TABLE">
      <columnObject schemaName="EDW_RAW" columnObjectName="ENGAGEMENTS"/>
    </DataSource>
    <DataSource id="CLIENTS" type="DATA_BASE_TABLE">
      <columnObject schemaName="EDW_RAW" columnObjectName="CLIENTS"/>
    </DataSource>
  </dataSources>

  <calculationViews>
    <calculationView xsi:type="Calculation:ProjectionView" id="Proj_Engagements">
      <viewAttributes>
        <viewAttribute id="ENGAGEMENT_ID"/>
        <viewAttribute id="CLIENT_ID"/>
        <viewAttribute id="SERVICE_LINE"/>
        <viewAttribute id="PARTNER_ID"/>
        <viewAttribute id="STATUS"/>
        <viewAttribute id="CURRENCY"/>
      </viewAttributes>
      <input node="#ENGAGEMENTS">
        <mapping source="ENGAGEMENT_ID" target="ENGAGEMENT_ID"/>
        <mapping source="CLIENT_ID" target="CLIENT_ID"/>
        <mapping source="SERVICE_LINE" target="SERVICE_LINE"/>
        <mapping source="PARTNER_ID" target="PARTNER_ID"/>
        <mapping source="STATUS" target="STATUS"/>
        <mapping source="CURRENCY" target="CURRENCY"/>
      </input>
      <filter>"STATUS" != 'CANCELLED'</filter>
    </calculationView>

    <calculationView xsi:type="Calculation:ProjectionView" id="Proj_Clients">
      <viewAttributes>
        <viewAttribute id="CLIENT_ID"/>
        <viewAttribute id="CLIENT_NAME"/>
        <viewAttribute id="INDUSTRY"/>
        <viewAttribute id="COUNTRY"/>
      </viewAttributes>
      <input node="#CLIENTS">
        <mapping source="CLIENT_ID" target="CLIENT_ID"/>
        <mapping source="CLIENT_NAME" target="CLIENT_NAME"/>
        <mapping source="INDUSTRY" target="INDUSTRY"/>
        <mapping source="COUNTRY" target="COUNTRY"/>
      </input>
    </calculationView>

    <calculationView xsi:type="Calculation:JoinView" id="Join_Eng_Client" joinType="inner">
      <viewAttributes>
        <viewAttribute id="ENGAGEMENT_ID"/>
        <viewAttribute id="CLIENT_ID"/>
        <viewAttribute id="SERVICE_LINE"/>
        <viewAttribute id="PARTNER_ID"/>
        <viewAttribute id="CURRENCY"/>
        <viewAttribute id="CLIENT_NAME"/>
        <viewAttribute id="INDUSTRY"/>
        <viewAttribute id="COUNTRY"/>
      </viewAttributes>
      <input node="#Proj_Engagements">
        <mapping source="ENGAGEMENT_ID" target="ENGAGEMENT_ID"/>
        <mapping source="CLIENT_ID" target="CLIENT_ID"/>
        <mapping source="SERVICE_LINE" target="SERVICE_LINE"/>
        <mapping source="PARTNER_ID" target="PARTNER_ID"/>
        <mapping source="CURRENCY" target="CURRENCY"/>
      </input>
      <input node="#Proj_Clients">
        <mapping source="CLIENT_NAME" target="CLIENT_NAME"/>
        <mapping source="INDUSTRY" target="INDUSTRY"/>
        <mapping source="COUNTRY" target="COUNTRY"/>
        <mapping source="CLIENT_ID" target="CLIENT_ID"/>
      </input>
      <joinAttribute name="CLIENT_ID"/>
    </calculationView>
  </calculationViews>

  <logicalModel id="Join_Eng_Client">
    <attributes>
      <attribute id="ENGAGEMENT_ID" key="true"/>
      <attribute id="CLIENT_ID"/>
      <attribute id="SERVICE_LINE"/>
      <attribute id="PARTNER_ID"/>
      <attribute id="CURRENCY"/>
      <attribute id="CLIENT_NAME"/>
      <attribute id="INDUSTRY"/>
      <attribute id="COUNTRY"/>
    </attributes>
  </logicalModel>
</Calculation:scenario>

```

## Extracted lineage for this view
```json
{
  "category": "DIMENSION",
  "file": "legacy/calcviews/CV_ENGAGEMENT_DIM.hdbcalculationview",
  "depends_on": [
    "EDW_RAW.ENGAGEMENTS",
    "EDW_RAW.CLIENTS"
  ],
  "parameters": {},
  "output_columns": [
    "ENGAGEMENT_ID",
    "CLIENT_ID",
    "SERVICE_LINE",
    "PARTNER_ID",
    "CURRENCY",
    "CLIENT_NAME",
    "INDUSTRY",
    "COUNTRY"
  ],
  "nodes": [
    {
      "id": "Proj_Engagements",
      "type": "ProjectionView",
      "join_type": null,
      "join_on": [],
      "temporal": null,
      "filter": "\"STATUS\" != 'CANCELLED'",
      "calculated": {}
    },
    {
      "id": "Proj_Clients",
      "type": "ProjectionView",
      "join_type": null,
      "join_on": [],
      "temporal": null,
      "filter": null,
      "calculated": {}
    },
    {
      "id": "Join_Eng_Client",
      "type": "JoinView",
      "join_type": "inner",
      "join_on": [
        "CLIENT_ID"
      ],
      "temporal": null,
      "filter": null,
      "calculated": {}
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
