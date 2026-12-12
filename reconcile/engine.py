"""
Report-level reconciliation: legacy output vs lakehouse output for the same
input parameters.

After a refactor, tables no longer line up one to one, so we compare what the
business actually sees: the report, at its grain, with the same parameters.
Plain pandas, so it runs anywhere (laptop, CI, Databricks).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
import yaml

KNOWN_DIFFERENCES = Path(__file__).parent / "known_differences.yaml"

KEYS = ["FISCAL_YEAR", "FISCAL_PERIOD", "SERVICE_LINE", "CLIENT_ID"]
MEASURES = ["TOTAL_HOURS", "REVENUE_TARGET"]


def load_known_differences() -> list[dict]:
    return yaml.safe_load(KNOWN_DIFFERENCES.read_text(encoding="utf-8"))


def tolerance_for(measure: str, known: list[dict]) -> float:
    return max((k.get("max_abs_diff", 0) for k in known if k["applies_to"] == measure), default=0.0)


@dataclass
class MeasureResult:
    measure: str
    legacy_total: float
    new_total: float
    exact_rows: int
    explained_rows: int            # 0 < |diff| <= tolerance, covered by a known difference
    unexplained_rows: int          # |diff| > tolerance
    max_abs_diff: float
    tolerance: float


@dataclass
class ReconResult:
    name: str
    parameters: dict
    legacy_rows: int
    new_rows: int
    matched_rows: int
    missing_in_new: pd.DataFrame
    extra_in_new: pd.DataFrame
    measures: list[MeasureResult]
    unexplained: pd.DataFrame
    flagged_rows: int = 0          # rows flagged FX_RATE_MISSING in the new output
    notes: list[str] = field(default_factory=list)

    @property
    def verdict(self) -> str:
        if len(self.missing_in_new) or len(self.extra_in_new) or len(self.unexplained):
            return "FAIL"
        if any(m.explained_rows for m in self.measures):
            return "PASS (explained differences)"
        return "PASS"


def _normalise(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for k in KEYS:
        out[k] = out[k].astype(str)
    for m in MEASURES:
        out[m] = pd.to_numeric(out[m]).astype(float)
    return out


def reconcile(name: str, parameters: dict, legacy: pd.DataFrame, new: pd.DataFrame,
              known: list[dict] | None = None) -> ReconResult:
    known = known if known is not None else load_known_differences()
    legacy, new = _normalise(legacy), _normalise(new)

    merged = legacy.merge(new, on=KEYS, how="outer", suffixes=("_legacy", "_new"), indicator=True)
    missing = merged[merged["_merge"] == "left_only"][KEYS]
    extra = merged[merged["_merge"] == "right_only"][KEYS]
    both = merged[merged["_merge"] == "both"].copy()

    measure_results, unexplained_mask = [], pd.Series(False, index=both.index)
    for m in MEASURES:
        tol = tolerance_for(m, known)
        diff = (both[f"{m}_new"] - both[f"{m}_legacy"]).round(6)
        both[f"{m}_diff"] = diff
        absd = diff.abs()
        unexplained_mask |= absd > tol + 1e-9
        measure_results.append(MeasureResult(
            measure=m,
            legacy_total=float(legacy[m].sum()),
            new_total=float(new[m].sum()),
            exact_rows=int((absd == 0).sum()),
            explained_rows=int(((absd > 0) & (absd <= tol + 1e-9)).sum()),
            unexplained_rows=int((absd > tol + 1e-9).sum()),
            max_abs_diff=float(absd.max()) if len(absd) else 0.0,
            tolerance=tol,
        ))

    flagged = int(new["FX_RATE_MISSING"].astype(bool).sum()) if "FX_RATE_MISSING" in new else 0
    cols = KEYS + [c for m in MEASURES for c in (f"{m}_legacy", f"{m}_new", f"{m}_diff")]

    return ReconResult(
        name=name, parameters=parameters,
        legacy_rows=len(legacy), new_rows=len(new), matched_rows=len(both),
        missing_in_new=missing, extra_in_new=extra,
        measures=measure_results,
        unexplained=both.loc[unexplained_mask, cols],
        flagged_rows=flagged,
    )
