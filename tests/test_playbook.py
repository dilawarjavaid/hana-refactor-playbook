import json
import shutil

import pytest

import playbook.context as context
import playbook.gate as gate
import playbook.status as status
from playbook.checks import run_checks
from playbook.context import load_playbook
from playbook.llm import MockLLM
from playbook.run import run_step

VIEW = "CV_TIMESHEET_BASE"

GOOD_ANALYZE = """### Purpose
Valid timesheet entries with billed amount.
### Input parameters
- P_FROM_DATE (default 2025-06-01), P_TO_DATE (default 2026-05-31): date window on WORK_DATE.
### Business rules and quirks
1. HOURS <= 0 entries are dropped.
2. IFNULL("BILL_RATE", 0): missing BILL_RATE gives zero revenue.
"""

GOOD_STM = json.dumps({
    "view": VIEW,
    "target_entities": ["timesheet_entry"],
    "mappings": [
        {"legacy_column": c, "target_entity": "timesheet_entry",
         "target_attribute": c.lower(), "rule": "direct", "carried_forward": True}
        for c in ["ENTRY_ID", "ENGAGEMENT_ID", "EMPLOYEE_ID", "WORK_DATE",
                  "CURRENCY", "HOURS", "BILLED_AMOUNT"]
    ],
    "parameter_handling": [],
    "decisions_needed": [],
})

GOOD_SQL = """CREATE OR REPLACE TABLE dev_finance.fdp.timesheet_entry AS
SELECT entry_id, engagement_id, employee_id, work_date, currency, hours,
       hours * COALESCE(bill_rate, 0) AS billed_amount  -- missing rate = 0
FROM dev_finance.silver.timesheet_entry
WHERE hours > 0"""


@pytest.fixture
def runs(tmp_path, monkeypatch):
    """Isolate run outputs and guardrails in a temp folder."""
    runs_dir = tmp_path / "runs"
    pb_dir = tmp_path / "pb"
    pb_dir.mkdir()
    shutil.copy(context.PLAYBOOK_DIR / "guardrails.md", pb_dir / "guardrails.md")
    for mod in (context, gate, status):
        monkeypatch.setattr(mod, "RUNS_DIR", runs_dir)
    monkeypatch.setattr(gate, "PLAYBOOK_DIR", pb_dir)
    return runs_dir


def approve(draft_path, results):
    return {"decision": "approved", "override": None if all(r.passed for r in results) else "test"}


def mock_llm():
    return MockLLM({
        "Analyse the legacy": GOOD_ANALYZE,
        "Draft the source-to-target": GOOD_STM,
        "Write Databricks SQL": GOOD_SQL,
    })


def step(step_id):
    return next(s for s in load_playbook() if s["id"] == step_id)


def test_analyze_checks_pass_on_good_draft():
    results = run_checks(step("analyze"), VIEW, GOOD_ANALYZE, {})
    assert all(r.passed for r in results), results


def test_analyze_checks_catch_missing_rules():
    results = {r.name: r.passed for r in run_checks(step("analyze"), VIEW, "It sums hours.", {})}
    assert not results["mentions_parameters"]
    assert not results["mentions_null_defaults"]


def test_codegen_check_blocks_pii():
    sql = "CREATE TABLE x AS SELECT client_id, tax_id FROM dev_finance.silver.client"
    results = {r.name: r for r in run_checks(step("codegen"), VIEW, sql, {})}
    assert not results["no_pii_columns"].passed


def test_gate_is_closed_until_earlier_steps_are_approved(runs):
    with pytest.raises(SystemExit, match="gate closed"):
        run_step(VIEW, "stm", llm=mock_llm(), decide=approve, reviewer="test")


def test_full_playbook_with_mock_agent(runs):
    llm = mock_llm()
    for s in ["analyze", "stm", "codegen", "promote"]:
        record = run_step(VIEW, s, llm=llm, decide=approve, reviewer="test")
        assert record["decision"] == "approved"
        if s != "promote":
            assert all(record["checks"].values()), record["checks"]
    assert (runs / VIEW / "codegen.sql").exists()
    assert len(llm.calls) == 3          # promote never calls the agent


def test_rejection_logs_failure_and_adds_guardrail(runs):
    def reject(draft_path, results):
        return {"decision": "rejected", "category": "missed_rule",
                "reason": "ignored the date window", "guardrail": "Always describe date windows."}

    run_step(VIEW, "analyze", llm=MockLLM({"Analyse": "bad draft"}), decide=reject, reviewer="test")
    failures = (runs / "failure_log.jsonl").read_text().splitlines()
    assert json.loads(failures[0])["category"] == "missed_rule"
    assert "Always describe date windows." in (gate.PLAYBOOK_DIR / "guardrails.md").read_text()
    assert not (runs / VIEW / "analyze.md").exists()   # nothing approved
