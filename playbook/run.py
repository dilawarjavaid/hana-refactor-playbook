"""
Run one playbook step for one calculation view, then stop at the human gate.

Examples (from the repo root):
    python -m playbook.run CV_TIMESHEET_BASE analyze
    python -m playbook.run CV_TIMESHEET_BASE stm
    python -m playbook.run CV_TIMESHEET_BASE codegen
    python -m playbook.run CV_TIMESHEET_BASE promote
    python -m playbook.run CV_TIMESHEET_BASE analyze --provider mock
"""

from __future__ import annotations

import argparse
from typing import Callable

from playbook.checks import run_checks
from playbook.context import approved_output, build_prompts, load_playbook, run_dir
from playbook.gate import interactive_decision, record_decision
from playbook.llm import get_llm


def check_order(view_id: str, step_id: str, steps: list[dict]) -> dict:
    ids = [s["id"] for s in steps]
    if step_id not in ids:
        raise SystemExit(f"unknown step {step_id}. Steps: {', '.join(ids)}")
    step = steps[ids.index(step_id)]
    for earlier in steps[: ids.index(step_id)]:
        if approved_output(view_id, earlier) is None:
            raise SystemExit(f"gate closed: '{earlier['id']}' is not approved yet for {view_id}")
    return step


def run_manual_step(view_id: str, step: dict, decide: Callable, reviewer: str | None) -> dict:
    """Steps with agent: false. The agent never runs; a human confirms."""
    draft = run_dir(view_id) / "drafts" / step["output"]
    draft.parent.mkdir(exist_ok=True)
    text = (f"# {step['name']}: {view_id}\n\n"
            "Manual step. No agent involved.\n\n"
            "- [ ] All earlier gates approved\n"
            "- [ ] Reconciliation evidence attached (Day 5)\n"
            "- [ ] Deployment via bundle, not by hand (Day 6)\n")
    draft.write_text(text, encoding="utf-8")
    print(f"\n[{view_id}] {step['name']} (owner: {step['owner']}, manual)")
    decision = decide(draft, [])
    return record_decision(view_id, step, draft, text, [], decision, model="none", reviewer=reviewer)


def run_step(view_id: str, step_id: str, llm=None, decide: Callable = interactive_decision,
             reviewer: str | None = None) -> dict:
    steps = load_playbook()
    step = check_order(view_id, step_id, steps)
    if not step["agent"]:
        return run_manual_step(view_id, step, decide, reviewer)

    system, prompt = build_prompts(view_id, step_id, steps)
    drafts = run_dir(view_id) / "drafts"
    drafts.mkdir(exist_ok=True)
    (drafts / f"{step_id}.prompt.md").write_text(f"{system}\n\n---\n\n{prompt}", encoding="utf-8")

    print(f"\n[{view_id}] {step['name']} (owner: {step['owner']})")
    print(f"  calling {getattr(llm, 'model', '?')} ...")
    result = llm.generate(system, prompt, json_output=step.get("json", False))
    draft_path = drafts / step["output"]
    draft_path.write_text(result.text, encoding="utf-8")

    ctx = {"approved_stm": approved_output(view_id, {"output": "stm.json"})}
    results = run_checks(step, view_id, result.text, ctx)
    print("\n  Evidence checks:")
    for r in results:
        print(f"    {'PASS' if r.passed else 'FAIL'}  {r.name}: {r.detail}")

    decision = decide(draft_path, results)
    record = record_decision(view_id, step, draft_path, result.text, results, decision,
                             model=result.model, reviewer=reviewer)
    print(f"\n  Decision: {record['decision']}")
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one gated playbook step.")
    parser.add_argument("view", help="calculation view id, e.g. CV_TIMESHEET_BASE")
    parser.add_argument("step", help="playbook step id: analyze, stm, codegen, promote")
    parser.add_argument("--provider", default="gemini", choices=["gemini", "mock"])
    parser.add_argument("--reviewer", default=None)
    args = parser.parse_args()

    steps = load_playbook()
    step = check_order(args.view, args.step, steps)
    llm = get_llm(args.provider) if step["agent"] else None
    run_step(args.view, args.step, llm=llm, reviewer=args.reviewer)


if __name__ == "__main__":
    main()
