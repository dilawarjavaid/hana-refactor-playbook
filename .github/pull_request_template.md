## What changed

<!-- One or two sentences. Which view / data product / rule? -->

## Review checklist

- [ ] Business rules carried over from the legacy view are marked `LEGACY RULE` in code
- [ ] Every agent-drafted step was approved at a gate (`playbook/runs/<view>/gate_log.jsonl`)
- [ ] Reconciliation run attached; any new difference added to `reconcile/known_differences.yaml` with an owner
- [ ] No PII above silver; masks and row filters still apply (`06_governance`)
- [ ] Decisions with trade-offs recorded as an ADR in `docs/adr/`
- [ ] CI is green
