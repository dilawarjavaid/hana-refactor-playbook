# hana-refactor-playbook

A reference implementation of an **AI-assisted, human-gated refactor** of a
SAP HANA–style calculation-view data warehouse into a **Databricks lakehouse**
(bronze → silver → gold, with foundational and consumption data products).

> **Note:** this is a learning and reference project built on **synthetic
> data**. The legacy calculation views are simplified files modelled on the
> HANA `.hdbcalculationview` structure, not exports from a real system.

## What it demonstrates

- Parsing legacy calculation views into **column-level lineage**
- A **migration playbook** where AI agents draft each step and a human
  approves it at a gate
- **Refactoring** stacked views into domain entities rather than copying them
- **Reconciliation** against legacy report output when the structure no longer
  matches
- **Unity Catalog governance as code**: environment catalogs, role groups,
  PII masks and row filters

## Progress

- [x] Day 1: synthetic legacy EDW (calculation views, source data, report baseline)
- [x] Day 2: column-level lineage extractor
- [x] Day 3: agent playbook with evidence checks and human gates
- [x] Day 4: lakehouse on Databricks (Auto Loader bronze, silver, FDP, BDP, CDP)
- [x] Day 5: report-level reconciliation with an HTML evidence report
- [ ] Day 6: governance, deployment and CI

## Quick start

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

python legacy/generate_data.py
python legacy/build_legacy_report.py
python -m lineage.build_lineage
pytest
```

## The agent playbook (Day 3)

Each calculation view goes through the steps in
[playbook/playbook.yaml](playbook/playbook.yaml). An agent (Gemini) drafts each
step, automated **evidence checks** compare the draft to the extracted lineage,
the EIM and a SQL parser, and a **human approves or rejects** it. Nothing moves
to the next step without approval, and the promote step has no agent at all.
Every rejection is logged by category and can add a new rule to
[playbook/guardrails.md](playbook/guardrails.md), so the same mistake can't
repeat on the next view.

```bash
python -m playbook.run CV_TIMESHEET_BASE analyze   # draft -> checks -> human gate
python -m playbook.run CV_TIMESHEET_BASE stm
python -m playbook.run CV_TIMESHEET_BASE codegen
python -m playbook.run CV_TIMESHEET_BASE promote   # manual, no agent
python -m playbook.status                          # progress + AI delivery metrics
```

Add `--provider mock` to try it without an API key.

## The lakehouse (Day 4)

```
landing volume ─► bronze (Auto Loader) ─► silver (typed, deduplicated)
                                           │
                                           ▼
                  FDP: client · engagement · timesheet_entry · fx_rate · engagement_revenue
                                           │
                       ┌───────────────────┴───────────────────┐
                       ▼                                       ▼
          BDP: client_revenue_summary          CDP: engagement_revenue_rpt (temporary,
          (owned by the business unit)         legacy report shape, parameters → filter columns)
```

All transformation logic is in [lakehouse/transforms.py](lakehouse/transforms.py) as
pure PySpark functions, so the same code runs in the Databricks notebooks
(`lakehouse/notebooks/00_setup` … `04_bdp_cdp`) and in local tests.
`tests/test_lakehouse.py` builds every layer from the raw CSVs and checks that the
CDP view reproduces the legacy HANA report for both currencies.

## Reconciliation (Day 5)

After a refactor the tables no longer match one to one, so reconciliation happens
at the **report** level: the legacy output and the CDP view are queried with the
**same input parameters** and compared at report grain
(`FISCAL_YEAR, FISCAL_PERIOD, SERVICE_LINE, CLIENT_ID`). A difference passes only if
it is covered by an approved entry in the
[known-differences register](reconcile/known_differences.yaml).

| Parameter set | Rows matched | Verdict |
|---|---|---|
| CAD, FY2026, all service lines | 1,691 / 1,691 | PASS: 1 row differs by 0.01 (rounding, KD-001) |
| USD, FY2026, all service lines | 1,691 / 1,691 | PASS: 2 rows differ by 0.01; 38 rows flagged `FX_RATE_MISSING` (KD-002) |
| CAD, Sep–Dec 2025, AUDIT only | 140 / 140 | PASS: exact |

Notebook `05_reconcile` runs this on Databricks, writes an HTML evidence report
(with a sign-off table) to the `audit.reports` volume, and appends every run to
`audit.reconciliation_runs`. Sample: [docs/reconciliation_report.html](docs/reconciliation_report.html).

Key decisions: [ADR-001 missing FX rates](docs/adr/ADR-001-missing-fx-rates.md) ·
[ADR-002 input parameters](docs/adr/ADR-002-input-parameters.md)

The lineage output is in [lineage/output/LINEAGE_REPORT.md](lineage/output/LINEAGE_REPORT.md).

See [legacy/LEGACY_NOTES.md](legacy/LEGACY_NOTES.md) for the view stack,
input parameters and the legacy business rules the migration must handle.
