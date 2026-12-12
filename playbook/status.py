"""
Show playbook progress and AI delivery metrics.

Run from the repo root:
    python -m playbook.status
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from playbook.context import RUNS_DIR, load_lineage, load_playbook

STATUS_FILE = RUNS_DIR / "STATUS.md"


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def main() -> None:
    steps = load_playbook()
    order = load_lineage()["build_order"]

    header = "| View | " + " | ".join(s["id"] for s in steps) + " |"
    lines = ["# Playbook status", "", header, "|" + "---|" * (len(steps) + 1)]

    agent_steps = first_pass = edited = overrides = 0
    for view in order:
        log = read_jsonl(RUNS_DIR / view / "gate_log.jsonl")
        cells = []
        for s in steps:
            attempts = [r for r in log if r["step"] == s["id"]]
            if any(r["decision"] == "approved" for r in attempts):
                cells.append(f"approved ({len(attempts)})")
                if s["agent"]:
                    agent_steps += 1
                    first_pass += attempts[0]["decision"] == "approved"
                    edited += any(r.get("edited_by_reviewer") for r in attempts
                                  if r["decision"] == "approved")
                    overrides += any(r.get("override") for r in attempts)
            elif attempts:
                cells.append(f"rejected ({len(attempts)})")
            else:
                cells.append("-")
        lines.append(f"| `{view}` | " + " | ".join(cells) + " |")

    failures = Counter(r.get("category", "other") for r in read_jsonl(RUNS_DIR / "failure_log.jsonl"))
    lines += ["", "Numbers in brackets are attempts.", "", "## AI delivery metrics", ""]
    if agent_steps:
        lines += [f"- Agent steps approved: {agent_steps}",
                  f"- First-pass approval rate: {first_pass / agent_steps:.0%}",
                  f"- Approved after reviewer edits: {edited}",
                  f"- Approved despite a failed check (with reason): {overrides}"]
    else:
        lines.append("- No agent steps approved yet.")
    lines.append("- Rejections by category: "
                 + (", ".join(f"{k} {v}" for k, v in failures.most_common()) or "none"))

    text = "\n".join(lines) + "\n"
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    STATUS_FILE.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
