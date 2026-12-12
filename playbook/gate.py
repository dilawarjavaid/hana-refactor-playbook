"""
The human gate. Shows the draft and its evidence checks, records the
reviewer's decision, and turns every rejection into a logged failure and,
optionally, a new guardrail.
"""

from __future__ import annotations

import getpass
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from playbook.checks import CheckResult
from playbook.context import PLAYBOOK_DIR, RUNS_DIR

FAILURE_CATEGORIES = ["hallucination", "missed_rule", "wrong_mapping", "pii", "invalid_output", "other"]


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def append_jsonl(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")


def add_guardrail(text: str) -> None:
    path = PLAYBOOK_DIR / "guardrails.md"
    lines = path.read_text(encoding="utf-8").rstrip().splitlines()
    n = sum(1 for line in lines if line[:1].isdigit()) + 1
    path.write_text("\n".join(lines) + f"\n{n}. {text.strip()}\n", encoding="utf-8")


def interactive_decision(draft_path: Path, results: list[CheckResult]) -> dict:
    """Ask the reviewer in the terminal."""
    print(f"\n  Draft: {draft_path}")
    print("  Open it in VS Code. You may edit it before approving.\n")
    while True:
        choice = input("  [a]pprove  [r]eject  [q]uit (decide later) > ").strip().lower()
        if choice == "q":
            return {"decision": "pending"}
        if choice == "a":
            override = None
            if any(not r.passed for r in results):
                override = input("  Some checks failed. Reason for approving anyway "
                                 "(leave empty to cancel): ").strip()
                if not override:
                    continue
            return {"decision": "approved", "override": override}
        if choice == "r":
            print("  Categories: " + ", ".join(FAILURE_CATEGORIES))
            category = input("  Category > ").strip() or "other"
            reason = input("  What was wrong? > ").strip()
            guardrail = input("  New guardrail for future prompts (optional) > ").strip()
            return {"decision": "rejected", "category": category,
                    "reason": reason, "guardrail": guardrail or None}


def record_decision(view_id: str, step: dict, draft_path: Path, original_text: str,
                    results: list[CheckResult], decision: dict, model: str,
                    reviewer: str | None = None) -> dict:
    final_text = draft_path.read_text(encoding="utf-8")
    record = {
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "view": view_id,
        "step": step["id"],
        "model": model,
        "reviewer": reviewer or getpass.getuser(),
        "decision": decision["decision"],
        "checks": {r.name: r.passed for r in results},
        "draft_sha": sha(original_text),
        "edited_by_reviewer": sha(final_text) != sha(original_text),
        **{k: v for k, v in decision.items() if k != "decision" and v},
    }
    if decision["decision"] == "pending":
        return record

    append_jsonl(RUNS_DIR / view_id / "gate_log.jsonl", record)

    if decision["decision"] == "approved":
        (RUNS_DIR / view_id / step["output"]).write_text(final_text, encoding="utf-8")
    else:
        append_jsonl(RUNS_DIR / "failure_log.jsonl", record)
        if decision.get("guardrail"):
            add_guardrail(decision["guardrail"])
    return record
