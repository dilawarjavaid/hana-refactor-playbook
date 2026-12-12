"""
Automated evidence checks that run on every agent draft BEFORE the human gate.

The reviewer approves evidence, not just text: each check compares the draft
against facts we extracted deterministically (lineage, EIM, SQL parser).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

import sqlglot
from sqlglot import exp

from playbook.context import eim_entities, load_eim, load_lineage


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str


def _view(view_id: str) -> dict:
    return load_lineage()["views"][view_id]


def _strip_fences(text: str) -> str:
    return re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text.strip())


# ---------- analyze ----------

def mentions_parameters(view_id: str, draft: str, ctx: dict) -> CheckResult:
    params = _view(view_id)["parameters"]
    missing = [p for p, meta in params.items()
               if p not in draft or (meta["default"] and meta["default"] not in draft)]
    return CheckResult("mentions_parameters", not missing,
                       f"missing parameter or default: {missing}" if missing
                       else f"all {len(params)} parameters and defaults named")


def mentions_filters(view_id: str, draft: str, ctx: dict) -> CheckResult:
    cols = set()
    for node in _view(view_id)["nodes"]:
        cols.update(re.findall(r'"([A-Z_][A-Z0-9_]*)"', node["filter"] or ""))
    missing = sorted(c for c in cols if c not in draft)
    return CheckResult("mentions_filters", not missing,
                       f"filter columns not discussed: {missing}" if missing
                       else f"all filter columns discussed ({sorted(cols) or 'none'})")


def mentions_null_defaults(view_id: str, draft: str, ctx: dict) -> CheckResult:
    defaults = []
    for node in _view(view_id)["nodes"]:
        for formula in node["calculated"].values():
            defaults += re.findall(r'IFNULL\("([A-Z_]+)"', formula)
    missing = [c for c in defaults if c not in draft or "IFNULL" not in draft.upper()]
    return CheckResult("mentions_null_defaults", not missing,
                       f"IFNULL defaults not called out: {missing}" if missing
                       else f"IFNULL defaults called out ({defaults or 'none'})")


# ---------- stm ----------

def valid_stm_json(view_id: str, draft: str, ctx: dict) -> CheckResult:
    try:
        stm = json.loads(_strip_fences(draft))
        assert isinstance(stm.get("mappings"), list) and stm["mappings"]
        ctx["stm"] = stm
        return CheckResult("valid_stm_json", True, f"{len(stm['mappings'])} mappings")
    except Exception as e:  # noqa: BLE001
        return CheckResult("valid_stm_json", False, f"not valid STM JSON: {e}")


def covers_output_columns(view_id: str, draft: str, ctx: dict) -> CheckResult:
    stm = ctx.get("stm")
    if not stm:
        return CheckResult("covers_output_columns", False, "skipped: STM JSON invalid")
    mapped = {m.get("legacy_column") for m in stm["mappings"]}
    missing = [c for c in _view(view_id)["output_columns"] if c not in mapped]
    return CheckResult("covers_output_columns", not missing,
                       f"output columns not mapped: {missing}" if missing
                       else "every legacy output column is mapped or explicitly dropped")


def targets_exist_in_eim(view_id: str, draft: str, ctx: dict) -> CheckResult:
    stm = ctx.get("stm")
    if not stm:
        return CheckResult("targets_exist_in_eim", False, "skipped: STM JSON invalid")
    entities = eim_entities(load_eim())
    bad = []
    for m in stm["mappings"]:
        if not m.get("carried_forward", True):
            continue
        ent, attr = m.get("target_entity"), m.get("target_attribute")
        if ent not in entities or attr not in entities[ent]["attributes"]:
            bad.append(f"{m.get('legacy_column')} -> {ent}.{attr}")
    return CheckResult("targets_exist_in_eim", not bad,
                       f"targets not in EIM: {bad}" if bad else "all targets exist in the EIM")


# ---------- codegen ----------

def sql_parses(view_id: str, draft: str, ctx: dict) -> CheckResult:
    try:
        statements = [s for s in sqlglot.parse(_strip_fences(draft), read="databricks") if s]
        ctx["sql"] = statements
        return CheckResult("sql_parses", bool(statements),
                           f"{len(statements)} statement(s) parse as Databricks SQL")
    except sqlglot.errors.ParseError as e:
        return CheckResult("sql_parses", False, f"parse error: {str(e)[:200]}")


def no_pii_columns(view_id: str, draft: str, ctx: dict) -> CheckResult:
    pii = {p for e in eim_entities(load_eim()).values() for p in e.get("pii", [])}
    found = sorted({c.name.lower() for s in ctx.get("sql", []) for c in s.find_all(exp.Column)}
                   & pii)
    return CheckResult("no_pii_columns", not found,
                       f"PII columns used: {found}" if found else "no PII columns selected")


def uses_stm_targets(view_id: str, draft: str, ctx: dict) -> CheckResult:
    stm_text = ctx.get("approved_stm")
    if not stm_text:
        return CheckResult("uses_stm_targets", False, "skipped: no approved STM")
    stm = json.loads(_strip_fences(stm_text))
    targets = {m["target_attribute"] for m in stm["mappings"]
               if m.get("carried_forward", True) and m.get("target_attribute")}
    sql_lower = draft.lower()
    missing = sorted(t for t in targets if t.lower() not in sql_lower)
    return CheckResult("uses_stm_targets", not missing,
                       f"STM targets missing from SQL: {missing}" if missing
                       else f"all {len(targets)} STM target attributes present")


CHECKS = {f.__name__: f for f in [
    mentions_parameters, mentions_filters, mentions_null_defaults,
    valid_stm_json, covers_output_columns, targets_exist_in_eim,
    sql_parses, no_pii_columns, uses_stm_targets,
]}


def run_checks(step: dict, view_id: str, draft: str, ctx: dict) -> list[CheckResult]:
    return [CHECKS[name](view_id, draft, ctx) for name in step.get("checks", [])]
