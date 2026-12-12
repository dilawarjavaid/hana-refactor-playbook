# hana-refactor-playbook

[![CI](https://github.com/dilawarjavaid/hana-refactor-playbook/actions/workflows/ci.yml/badge.svg)](https://github.com/dilawarjavaid/hana-refactor-playbook/actions/workflows/ci.yml)

An **AI-assisted, human-gated refactor** of a SAP HANA–style calculation-view
warehouse into a **Databricks lakehouse**, with column-level lineage, an agent
migration playbook, medallion data products, report-level reconciliation and
Unity Catalog governance, all deployed as code.

> **Scope note:** a learning and reference project on **synthetic data**. The
> legacy calculation views are simplified files modelled on the HANA
> `.hdbcalculationview` XML structure, not exports from a real system. The
> lakehouse runs on Databricks Free Edition (serverless, Unity Catalog).

## The problem it models

Stacked calculation views carry years of hidden business logic: input
parameters, temporal joins, `IFNULL` defaults, row-level privileges. A
lift-and-shift copies that debt into the new platform. This project instead
**refactors** the views onto a domain model (domain → subdomain → entity) and
proves the result is still correct.

```
 legacy/          lineage/           playbook/               lakehouse/                 reconcile/
 ───────          ────────           ─────────               ──────────                 ──────────
 4 stacked   ──►  column-level  ──►  AI drafts each step ──► bronze ► silver ► FDP  ──► same params,
 calc views       lineage,           evidence checks         (Auto Loader)    │          report grain,
 + privilege      hop counts,        HUMAN GATE              BDP ◄────────────┤          known-differences
 + report         build order        guardrails              CDP (legacy shape)          register ► evidence
                                                                   │                     report + sign-off
                                     governance/ ─────────► UC masks, row filters, grants, tags
                                     databricks.yml ──────► one job, dev / prod catalogs
```

## Results

| Parameter set | Rows matched | Verdict |
|---|---|---|
| CAD, FY2026, all service lines | 1,691 / 1,691 | PASS: 1 row differs by 0.01 (rounding, KD-001) |
| USD, FY2026, all service lines | 1,691 / 1,691 | PASS: 2 rows differ by 0.01; 38 rows flagged `FX_RATE_MISSING` (KD-002) |
| CAD, Sep–Dec 2025, AUDIT only | 140 / 140 | PASS: exact |

**Evidence report (live):** [view the reconciliation report](https://dilawarjavaid.github.io/hana-refactor-playbook/reconciliation_report.html)
![Reconciliation evidence report](docs/images/reconciliation_report.png)
The legacy bug it surfaced (missing FX rates silently converted at 1.0) is
documented in [ADR-001](docs/adr/ADR-001-missing-fx-rates.md).

## 1 · Legacy EDW (synthetic)

[legacy/](legacy/): four stacked calculation views with input parameters, a
temporal FX join, `IFNULL` defaults and a fiscal calendar, plus an analytic
privilege, generated source data and the "HANA report output" baseline.
The business rules a migration must preserve are listed in
[LEGACY_NOTES.md](legacy/LEGACY_NOTES.md).

## 2 · Column-level lineage

`python -m lineage.build_lineage` parses the XML into a column graph. It gives
the migration build order (topological sort), the source columns and hop count
for every report column, and the formulas, joins, filters and parameters on
each path. Output: [LINEAGE_REPORT.md](lineage/output/LINEAGE_REPORT.md) and
`lineage.json`, which is the context the agents get.

## 3 · Agent playbook with human gates

[playbook/playbook.yaml](playbook/playbook.yaml) defines the repeatable steps
for one view: **analyze → source-to-target mapping → code → promote**. Each step
has an owner and says whether an agent drafts it.

- An agent (Gemini) drafts the step from the XML, lineage, EIM and approved upstream work.
- **Evidence checks** test the draft against facts extracted deterministically:
  every parameter and default named, every `IFNULL` called out, every column
  mapped to a real EIM attribute, SQL that parses, no PII selected.
- A **human approves or rejects**. Nothing advances without approval, and
  `promote` has no agent at all.
- Every rejection is logged by category and can add a rule to
  [guardrails.md](playbook/guardrails.md) for all future prompts.
- `python -m playbook.status` reports first-pass approval rate, reviewer edits
  and rejection categories.

The full audit trail (prompts, drafts, approved outputs, gate logs) is in `playbook/runs/`.

## 4 · Lakehouse on Databricks

| Layer | Objects | Notes |
|---|---|---|
| Bronze | `bronze.*` | Auto Loader, incremental with checkpoints, raw strings plus lineage metadata |
| Silver | `client`, `engagement`, `timesheet_entry`, `fx_rate` | Typed, deduplicated, no business filtering |
| FDP | the same entities plus `engagement_revenue` | Legacy rules applied explicitly (`LEGACY RULE` in code); CAD and USD materialised; liquid clustering |
| BDP | `client_revenue_summary` | Business-owned, built from FDPs |
| CDP | `engagement_revenue_rpt` | Temporary, in the legacy report's shape; input parameters → filter columns |

All logic is in [lakehouse/transforms.py](lakehouse/transforms.py) as pure
PySpark, so the notebooks and the CI tests run the same code.
Parameter handling: [ADR-002](docs/adr/ADR-002-input-parameters.md).

![Unity Catalog lineage](docs/images/uc_lineage.png)

## 5 · Reconciliation

Tables don't line up one to one after a refactor, so the comparison happens at
the **report** level with the **same parameters** on both sides. A difference
passes only if it is in the
[known-differences register](reconcile/known_differences.yaml). Notebook
`05_reconcile` writes the HTML evidence report (with sign-off) to a volume and
appends every run to `audit.reconciliation_runs`.

## 6 · Governance as code

[governance/grants.sql](governance/grants.sql) and notebook `06_governance`:

| Legacy (HANA) | Lakehouse (Unity Catalog) |
|---|---|
| Analytic privilege `AP_SERVICE_LINE` | Row filter on `fdp.engagement`, driven by an entitlements table |
| Raw `TAX_ID`, no masking | Column mask: only `finance_pii_readers` see full values |
| Schema-level roles | Least-privilege grants per role group and layer |
| none | Tags for domain, layer, EIM entity and PII |
| One system for all environments | Catalog per environment: `dev_finance`, `prod_finance` |

The notebook proves the row filter works by restricting itself to two service
lines and querying the CDP view.

![Row filter and PII mask in action](docs/images/uc_governance.png)

## 7 · Deployment and CI

- [databricks.yml](databricks.yml): a Declarative Automation Bundle that deploys the
  whole pipeline as one serverless job (setup → bronze → silver → FDP → BDP/CDP →
  governance → reconcile). Targets `dev` and `prod` differ only by catalog, so
  promotion means deploying the same reviewed code, never editing by hand.
- [CI](.github/workflows/ci.yml): lint, rebuild lineage, and run every test on each
  push. That includes the Spark tests, which build all layers from the raw files and
  reconcile them to the legacy reports.

## Run it

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

python legacy/generate_data.py
python legacy/build_legacy_report.py
python -m lineage.build_lineage
pytest

# Agent playbook (needs GEMINI_API_KEY and GEMINI_MODEL in .env, or use --provider mock)
python -m playbook.run CV_TIMESHEET_BASE analyze

# Databricks
databricks bundle deploy -t dev
databricks bundle run -t dev hana_refactor_pipeline
```

## Repository map

```
legacy/       synthetic HANA views, privilege, data, report baseline
lineage/      XML parser, column graph, lineage report
eim/          enterprise information model (target)
playbook/     agent steps, prompts, evidence checks, human gate, guardrails, run logs
lakehouse/    PySpark transforms + Databricks notebooks 00–06
reconcile/    reconciliation engine, known differences, HTML evidence report
governance/   Unity Catalog grants as code
docs/         ADRs, reconciliation evidence, screenshots
tests/        lineage, playbook gates, Spark lakehouse, reconciliation
```
