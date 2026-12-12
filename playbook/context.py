"""
Build the context an agent sees for one step: the view XML, its lineage,
the EIM, the guardrails and the approved outputs of earlier steps.
"""

from __future__ import annotations

import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PLAYBOOK_DIR = Path(__file__).parent
PROMPTS = PLAYBOOK_DIR / "prompts"
RUNS_DIR = PLAYBOOK_DIR / "runs"
LINEAGE_JSON = ROOT / "lineage" / "output" / "lineage.json"
EIM_YAML = ROOT / "eim" / "model.yaml"
CATALOG = "dev_finance"


def load_playbook() -> list[dict]:
    return yaml.safe_load((PLAYBOOK_DIR / "playbook.yaml").read_text(encoding="utf-8"))["steps"]


def load_lineage() -> dict:
    if not LINEAGE_JSON.exists():
        raise SystemExit("lineage.json not found. Run `python -m lineage.build_lineage` first.")
    return json.loads(LINEAGE_JSON.read_text(encoding="utf-8"))


def load_eim() -> dict:
    return yaml.safe_load(EIM_YAML.read_text(encoding="utf-8"))


def eim_entities(eim: dict) -> dict[str, dict]:
    out = {}
    for domain in eim["domains"].values():
        for sub in domain["subdomains"].values():
            out.update(sub["entities"])
    return out


def run_dir(view_id: str) -> Path:
    d = RUNS_DIR / view_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def approved_output(view_id: str, step: dict) -> str | None:
    path = RUNS_DIR / view_id / step["output"]
    return path.read_text(encoding="utf-8") if path.exists() else None


def build_prompts(view_id: str, step_id: str, steps: list[dict]) -> tuple[str, str]:
    lineage = load_lineage()
    if view_id not in lineage["views"]:
        raise SystemExit(f"unknown view {view_id}. Known: {', '.join(lineage['views'])}")
    view = lineage["views"][view_id]
    by_id = {s["id"]: s for s in steps}

    guardrails = (PLAYBOOK_DIR / "guardrails.md").read_text(encoding="utf-8")
    system = (PROMPTS / "system.md").read_text(encoding="utf-8").format(guardrails=guardrails)

    upstream = []
    for dep in view["depends_on"]:
        if dep in lineage["views"]:
            text = approved_output(dep, by_id["analyze"])
            upstream.append(f"#### {dep}\n{text or '(not analysed yet)'}")

    values = {
        "view_id": view_id,
        "view_xml": (ROOT / view["file"]).read_text(encoding="utf-8"),
        "view_lineage": json.dumps(view, indent=2),
        "upstream_context": "\n\n".join(upstream) or "None. This view reads only source tables.",
        "eim_model": EIM_YAML.read_text(encoding="utf-8"),
        "output_columns": ", ".join(view["output_columns"]),
        "analyze_output": approved_output(view_id, by_id["analyze"]) or "",
        "stm_output": approved_output(view_id, by_id["stm"]) or "",
        "catalog": CATALOG,
    }
    prompt = (PROMPTS / f"{step_id}.md").read_text(encoding="utf-8").format(**values)
    return system, prompt
