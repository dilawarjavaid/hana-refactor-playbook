# ADR-001: Missing FX rates

**Status:** Accepted for Phase 1 (pending data steward decision)

## Context
`CV_REVENUE_CONVERTED` converts amounts with a left outer temporal join to
`FX_RATES` and the formula `"BILLED_AMOUNT" * IFNULL("RATE", 1)`. That is
correct for same-currency rows, but when a rate is genuinely missing the amount
is silently reported unconverted. In the data, GBP→USD for September 2025 is
missing, so GBP revenue that month appears in the USD report at a rate of 1.0.

The analysis agent was required to flag every `IFNULL` default
(see `playbook/guardrails.md`), which surfaced this rule for review.

## Options
1. **Reproduce** the legacy behaviour exactly.
2. **Fix** it: fail the load, or use the last known rate.
3. **Reproduce and flag**: keep legacy numbers so reports reconcile, and add a
   `fx_rate_missing` column so the issue is visible and measurable.

## Decision
Option 3. `fdp.engagement_revenue` sets `fx_rate = 1` explicitly for
same-currency rows, keeps the legacy fallback only for missing rates, and flags
those rows with `fx_rate_missing = true`. The CDP view exposes `FX_RATE_MISSING`.

## Consequences
- The refactored report reconciles to the legacy report (Day 5).
- The defect is now visible instead of hidden, and the data steward can choose
  option 2 later as a single, reviewed change in `lakehouse/transforms.py`.
