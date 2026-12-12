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

Analyse the legacy calculation view `CV_ENGAGEMENT_REVENUE_RPT`.

## Calculation view XML
```xml
<?xml version="1.0" encoding="UTF-8"?>
<!--
  Synthetic, simplified calculation view modelled on the SAP HANA
  .hdbcalculationview structure. Layer 3 (top-level report cube).
  Revenue by fiscal period, service line and client. Fiscal year starts
  1 June (June = P01, May = P12). Protected by AP_SERVICE_LINE.
-->
<Calculation:scenario xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
    xmlns:Calculation="http://www.sap.com/ndb/BiModelCalculation.ecore"
    id="CV_ENGAGEMENT_REVENUE_RPT" dataCategory="CUBE" outputViewType="Aggregation"
    applyPrivilegeType="SQL_ANALYTIC_PRIVILEGE">
  <descriptions defaultDescription="Engagement revenue report (feeds the Revenue dashboard)"/>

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
    <variable id="P_SERVICE_LINE" parameter="true">
      <variableProperties datatype="NVARCHAR" length="20" defaultValue="ALL" mandatory="false"/>
    </variable>
  </localVariables>

  <variableMappings>
    <mapping dataSource="CV_REVENUE_CONVERTED" parameterName="P_TARGET_CCY" variable="P_TARGET_CCY"/>
    <mapping dataSource="CV_REVENUE_CONVERTED" parameterName="P_FROM_DATE" variable="P_FROM_DATE"/>
    <mapping dataSource="CV_REVENUE_CONVERTED" parameterName="P_TO_DATE" variable="P_TO_DATE"/>
  </variableMappings>

  <dataSources>
    <DataSource id="CV_REVENUE_CONVERTED" type="CALCULATION_VIEW">
      <resourceUri>/edw.finance/calculationviews/CV_REVENUE_CONVERTED</resourceUri>
    </DataSource>
    <DataSource id="CV_ENGAGEMENT_DIM" type="CALCULATION_VIEW">
      <resourceUri>/edw.finance/calculationviews/CV_ENGAGEMENT_DIM</resourceUri>
    </DataSource>
  </dataSources>

  <calculationViews>
    <calculationView xsi:type="Calculation:JoinView" id="Join_Rev_Eng" joinType="inner">
      <viewAttributes>
        <viewAttribute id="ENGAGEMENT_ID"/>
        <viewAttribute id="WORK_DATE"/>
        <viewAttribute id="HOURS"/>
        <viewAttribute id="AMOUNT_TARGET"/>
        <viewAttribute id="TARGET_CCY"/>
        <viewAttribute id="SERVICE_LINE"/>
        <viewAttribute id="CLIENT_ID"/>
        <viewAttribute id="CLIENT_NAME"/>
        <viewAttribute id="INDUSTRY"/>
      </viewAttributes>
      <input node="#CV_REVENUE_CONVERTED">
        <mapping source="ENGAGEMENT_ID" target="ENGAGEMENT_ID"/>
        <mapping source="WORK_DATE" target="WORK_DATE"/>
        <mapping source="HOURS" target="HOURS"/>
        <mapping source="AMOUNT_TARGET" target="AMOUNT_TARGET"/>
        <mapping source="TARGET_CCY" target="TARGET_CCY"/>
      </input>
      <input node="#CV_ENGAGEMENT_DIM">
        <mapping source="SERVICE_LINE" target="SERVICE_LINE"/>
        <mapping source="CLIENT_ID" target="CLIENT_ID"/>
        <mapping source="CLIENT_NAME" target="CLIENT_NAME"/>
        <mapping source="INDUSTRY" target="INDUSTRY"/>
        <mapping source="ENGAGEMENT_ID" target="ENGAGEMENT_ID"/>
      </input>
      <joinAttribute name="ENGAGEMENT_ID"/>
    </calculationView>

    <calculationView xsi:type="Calculation:ProjectionView" id="Proj_Fiscal">
      <viewAttributes>
        <viewAttribute id="SERVICE_LINE"/>
        <viewAttribute id="CLIENT_ID"/>
        <viewAttribute id="CLIENT_NAME"/>
        <viewAttribute id="INDUSTRY"/>
        <viewAttribute id="HOURS"/>
        <viewAttribute id="AMOUNT_TARGET"/>
        <viewAttribute id="TARGET_CCY"/>
      </viewAttributes>
      <calculatedViewAttributes>
        <calculatedViewAttribute id="FISCAL_YEAR" datatype="INTEGER">
          <formula>if(month("WORK_DATE") &gt;= 6, year("WORK_DATE") + 1, year("WORK_DATE"))</formula>
        </calculatedViewAttribute>
        <calculatedViewAttribute id="FISCAL_PERIOD" datatype="INTEGER">
          <formula>if(month("WORK_DATE") &gt;= 6, month("WORK_DATE") - 5, month("WORK_DATE") + 7)</formula>
        </calculatedViewAttribute>
      </calculatedViewAttributes>
      <input node="#Join_Rev_Eng">
        <mapping source="SERVICE_LINE" target="SERVICE_LINE"/>
        <mapping source="CLIENT_ID" target="CLIENT_ID"/>
        <mapping source="CLIENT_NAME" target="CLIENT_NAME"/>
        <mapping source="INDUSTRY" target="INDUSTRY"/>
        <mapping source="HOURS" target="HOURS"/>
        <mapping source="AMOUNT_TARGET" target="AMOUNT_TARGET"/>
        <mapping source="TARGET_CCY" target="TARGET_CCY"/>
        <mapping source="WORK_DATE" target="WORK_DATE"/>
      </input>
      <filter>'$$P_SERVICE_LINE$$' = 'ALL' or "SERVICE_LINE" = '$$P_SERVICE_LINE$$'</filter>
    </calculationView>

    <calculationView xsi:type="Calculation:AggregationView" id="Agg_Report">
      <viewAttributes>
        <viewAttribute id="FISCAL_YEAR"/>
        <viewAttribute id="FISCAL_PERIOD"/>
        <viewAttribute id="SERVICE_LINE"/>
        <viewAttribute id="CLIENT_ID"/>
        <viewAttribute id="CLIENT_NAME"/>
        <viewAttribute id="INDUSTRY"/>
        <viewAttribute id="TARGET_CCY"/>
        <viewAttribute id="TOTAL_HOURS" aggregationType="sum"/>
        <viewAttribute id="REVENUE_TARGET" aggregationType="sum"/>
      </viewAttributes>
      <input node="#Proj_Fiscal">
        <mapping source="FISCAL_YEAR" target="FISCAL_YEAR"/>
        <mapping source="FISCAL_PERIOD" target="FISCAL_PERIOD"/>
        <mapping source="SERVICE_LINE" target="SERVICE_LINE"/>
        <mapping source="CLIENT_ID" target="CLIENT_ID"/>
        <mapping source="CLIENT_NAME" target="CLIENT_NAME"/>
        <mapping source="INDUSTRY" target="INDUSTRY"/>
        <mapping source="TARGET_CCY" target="TARGET_CCY"/>
        <mapping source="HOURS" target="TOTAL_HOURS"/>
        <mapping source="AMOUNT_TARGET" target="REVENUE_TARGET"/>
      </input>
    </calculationView>
  </calculationViews>

  <logicalModel id="Agg_Report">
    <attributes>
      <attribute id="FISCAL_YEAR"/>
      <attribute id="FISCAL_PERIOD"/>
      <attribute id="SERVICE_LINE"/>
      <attribute id="CLIENT_ID"/>
      <attribute id="CLIENT_NAME"/>
      <attribute id="INDUSTRY"/>
      <attribute id="TARGET_CCY"/>
    </attributes>
    <baseMeasures>
      <measure id="TOTAL_HOURS" aggregationType="sum"/>
      <measure id="REVENUE_TARGET" aggregationType="sum"/>
    </baseMeasures>
  </logicalModel>
</Calculation:scenario>

```

## Extracted lineage for this view
```json
{
  "category": "CUBE",
  "file": "legacy/calcviews/CV_ENGAGEMENT_REVENUE_RPT.hdbcalculationview",
  "depends_on": [
    "CV_REVENUE_CONVERTED",
    "CV_ENGAGEMENT_DIM"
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
    },
    "P_SERVICE_LINE": {
      "datatype": "NVARCHAR",
      "default": "ALL"
    }
  },
  "output_columns": [
    "FISCAL_YEAR",
    "FISCAL_PERIOD",
    "SERVICE_LINE",
    "CLIENT_ID",
    "CLIENT_NAME",
    "INDUSTRY",
    "TARGET_CCY",
    "TOTAL_HOURS",
    "REVENUE_TARGET"
  ],
  "nodes": [
    {
      "id": "Join_Rev_Eng",
      "type": "JoinView",
      "join_type": "inner",
      "join_on": [
        "ENGAGEMENT_ID"
      ],
      "temporal": null,
      "filter": null,
      "calculated": {}
    },
    {
      "id": "Proj_Fiscal",
      "type": "ProjectionView",
      "join_type": null,
      "join_on": [],
      "temporal": null,
      "filter": "'$$P_SERVICE_LINE$$' = 'ALL' or \"SERVICE_LINE\" = '$$P_SERVICE_LINE$$'",
      "calculated": {
        "FISCAL_YEAR": "if(month(\"WORK_DATE\") >= 6, year(\"WORK_DATE\") + 1, year(\"WORK_DATE\"))",
        "FISCAL_PERIOD": "if(month(\"WORK_DATE\") >= 6, month(\"WORK_DATE\") - 5, month(\"WORK_DATE\") + 7)"
      }
    },
    {
      "id": "Agg_Report",
      "type": "AggregationView",
      "join_type": null,
      "join_on": [],
      "temporal": null,
      "filter": null,
      "calculated": {}
    }
  ]
}
```

## Approved analyses of the views it depends on
#### CV_REVENUE_CONVERTED
### Purpose
Converts billed timesheet revenue from source transaction currencies into a designated target currency using foreign exchange (FX) rates valid on the date the work was performed. It exposes converted amounts alongside original billed amounts and recorded hours for cross-currency financial reporting.

### Logic, node by node
* **`Proj_FX` (Projection)**: Reads from `EDW_RAW.FX_RATES`, filters rows where `TO_CCY` equals the parameter `'$$P_TARGET_CCY$$'`, and projects `FROM_CCY`, `TO_CCY`, `VALID_FROM`, `VALID_TO`, and `RATE`.
* **`Join_TS_FX` (Join / Logical Model)**: Performs a left outer temporal join from `CV_TIMESHEET_BASE` to `Proj_FX` on `CURRENCY = FROM_CCY`, matching records where `WORK_DATE` falls within the validity window (`VALID_FROM` to `VALID_TO`). Calculates `TARGET_CCY` as `'$$P_TARGET_CCY$$'` and `AMOUNT_TARGET` as `"BILLED_AMOUNT" * IFNULL("RATE", 1)`. Exposes attributes `ENTRY_ID`, `ENGAGEMENT_ID`, `WORK_DATE`, `CURRENCY`, and `TARGET_CCY`, and additive sum measures `HOURS`, `BILLED_AMOUNT`, and `AMOUNT_TARGET`.

### Input parameters
* **`P_TARGET_CCY`**: Data type `NVARCHAR(3)`, default value `'CAD'`. Filters the exchange rate table by target currency (`TO_CCY`) and populates the `TARGET_CCY` output column.
* **`P_FROM_DATE`**: Data type `DATE`, default value `'2025-06-01'`. Passed directly to the underlying `CV_TIMESHEET_BASE` parameter `P_FROM_DATE` to bound timesheet work dates.
* **`P_TO_DATE`**: Data type `DATE`, default value `'2026-05-31'`. Passed directly to the underlying `CV_TIMESHEET_BASE` parameter `P_TO_DATE` to bound timesheet work dates.

### Business rules and quirks
1. **Fallback exchange rate default (silent 1:1 conversion)**: In the calculation of `AMOUNT_TARGET`, `IFNULL("RATE", 1)` defaults missing exchange rates to `1`. If an exchange rate is missing for a foreign currency on a given work date, the billed amount is silently multiplied by 1 without error or warning.
2. **Left outer temporal join semantics**: Timesheet rows are retained even if no matching currency rate exists in `Proj_FX`. The temporal condition checks that `WORK_DATE` falls between `VALID_FROM` and `VALID_TO`.
3. **Target currency parameter handling**: The view filters `Proj_FX` where `TO_CCY = '$$P_TARGET_CCY$$'`. If the source currency in `CV_TIMESHEET_BASE` is already identical to the target currency, conversion relies on either an explicit 1:1 rate record existing in `FX_RATES` (e.g., CAD to CAD) or the `IFNULL("RATE", 1)` fallback triggered by a missing rate.
4. **Calculated amount precision and scale**: `AMOUNT_TARGET` is defined as `DECIMAL(18, 2)`, rounding or truncating the product of `BILLED_AMOUNT` and `RATE`.
5. **Multi-currency measure aggregation quirk**: `BILLED_AMOUNT` is defined with `aggregationType="sum"`, but remains in the original source `CURRENCY`. Summing `BILLED_AMOUNT` across engagements with different currencies produces invalid totals; only `AMOUNT_TARGET` is converted to a uniform target currency (`TARGET_CCY`).
6. **Omission of FX rate**: While `RATE` is mapped in the intermediate join node, it is omitted from the logical model output attributes and measures, preventing consumers from auditing the conversion factor used.

### Open questions
1. Is defaulting missing FX rates to `1` via `IFNULL("RATE", 1)` acceptable business logic, or should missing currency rates trigger an exception, raise a data-quality alert, or result in `NULL` to prevent silently distorted financial totals?
2. Does `EDW_RAW.FX_RATES` store explicit 1.0 records for identical source-to-target currencies (e.g., `CAD` to `CAD`), or does identical-currency conversion intentionally rely on the `IFNULL` fallback?
3. What are the exact boundary semantics of `VALID_FROM` and `VALID_TO` in `EDW_RAW.FX_RATES` (e.g., inclusive on both ends `[VALID_FROM, VALID_TO]` or half-open `[VALID_FROM, VALID_TO)`)?
4. Are `VALID_FROM` and `VALID_TO` guaranteed to be non-overlapping for a given currency pair in `EDW_RAW.FX_RATES`, or could a temporal join produce duplicate timesheet rows?
5. In the Databricks lakehouse refactor, should runtime currency parameterization (`P_TARGET_CCY`) be replaced by precalculated standard reporting currencies (e.g., corporate CAD and USD) in gold fact tables, or handled dynamically via BI semantic layers?
6. Should `RATE` and a conversion status flag (e.g., indicating whether an actual rate or fallback rate was applied) be preserved in the lakehouse model for auditability?

#### CV_ENGAGEMENT_DIM
### Purpose
This dimension view provides enriched master data for customer engagements, combining engagement attributes with client details such as name, industry, and country. It serves as an engagement dimension for downstream reporting while filtering out cancelled engagements.

### Logic, node by node
* **Proj_Engagements** (`ProjectionView`): Reads from `EDW_RAW.ENGAGEMENTS`, selects engagement attributes (`ENGAGEMENT_ID`, `CLIENT_ID`, `SERVICE_LINE`, `PARTNER_ID`, `STATUS`, `CURRENCY`), and filters records to exclude those where `STATUS = 'CANCELLED'`.
* **Proj_Clients** (`ProjectionView`): Reads from `EDW_RAW.CLIENTS` and selects client attributes (`CLIENT_ID`, `CLIENT_NAME`, `INDUSTRY`, `COUNTRY`).
* **Join_Eng_Client** (`JoinView`): Performs an `INNER JOIN` between `Proj_Engagements` and `Proj_Clients` on `CLIENT_ID`. Projects the joined engagement and client attributes, dropping `STATUS` from the final output, and sets `ENGAGEMENT_ID` as the primary key.

### Input parameters
None.

### Business rules and quirks
1. **Exclusion of cancelled engagements:** Records where `STATUS = 'CANCELLED'` are explicitly excluded.
2. **Three-valued logic on status filter:** The filter expression `"STATUS" != 'CANCELLED'` in SAP HANA evaluates to unknown/false for records where `STATUS` is `NULL`. Consequently, engagements with `NULL` status are silently dropped.
3. **Inner join drops orphan engagements:** Because `Join_Eng_Client` is an `inner` join, any engagement with a `CLIENT_ID` that does not exist in `EDW_RAW.CLIENTS` (or has a `NULL` `CLIENT_ID`) is dropped from the dimension.
4. **Omission of status attribute:** `STATUS` is retrieved and filtered on in `Proj_Engagements`, but it is not passed to the output of `Join_Eng_Client` or exposed in the logical model.
5. **Granularity assumption:** The output grain is `ENGAGEMENT_ID` (flagged as `key="true"`). This assumes a 1:1 or N:1 relationship between `ENGAGEMENTS` and `CLIENTS` on `CLIENT_ID`; any duplicate `CLIENT_ID` rows in `CLIENTS` would duplicate engagement rows.

### Open questions
1. Should engagements with a `NULL` status be included or excluded?
2. Should engagements without matching client records in `CLIENTS` be dropped via inner join, or should this be refactored to a `LEFT JOIN` (with standard "Unknown" placeholder attributes) to prevent data loss in fact tables referencing these engagements?
3. Is `STATUS` required downstream in the lakehouse dimension for auditability, lifecycle reporting, or pipeline validation, rather than being discarded after filtering?
4. Is `CLIENT_ID` strictly unique in `EDW_RAW.CLIENTS`, or does `CLIENTS` require deduplication/temporal validity handling to avoid fan-out?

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
