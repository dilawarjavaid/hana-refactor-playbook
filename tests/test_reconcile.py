import pandas as pd

from reconcile.engine import reconcile
from reconcile.report import render

KNOWN = [{"id": "KD-001", "title": "Rounding", "applies_to": "REVENUE_TARGET",
          "max_abs_diff": 0.01, "explanation": "float vs decimal", "approved_by": "test"}]


def frame(rows):
    return pd.DataFrame(rows, columns=["FISCAL_YEAR", "FISCAL_PERIOD", "SERVICE_LINE", "CLIENT_ID",
                                       "TOTAL_HOURS", "REVENUE_TARGET"])


LEGACY = frame([(2026, 1, "TAX", "C0001", 10.0, 1000.00),
                (2026, 2, "TAX", "C0001", 5.0, 500.00)])


def test_identical_outputs_pass():
    r = reconcile("t", {}, LEGACY, LEGACY.copy(), KNOWN)
    assert r.verdict == "PASS"


def test_one_cent_is_an_explained_difference():
    new = LEGACY.copy()
    new.loc[0, "REVENUE_TARGET"] = 1000.01
    r = reconcile("t", {}, LEGACY, new, KNOWN)
    assert r.verdict == "PASS (explained differences)"


def test_larger_difference_fails():
    new = LEGACY.copy()
    new.loc[1, "REVENUE_TARGET"] = 512.00
    r = reconcile("t", {}, LEGACY, new, KNOWN)
    assert r.verdict == "FAIL" and len(r.unexplained) == 1


def test_missing_row_fails():
    r = reconcile("t", {}, LEGACY, LEGACY.iloc[:1], KNOWN)
    assert r.verdict == "FAIL" and len(r.missing_in_new) == 1


def test_key_types_are_normalised():
    new = LEGACY.astype({"FISCAL_YEAR": str, "FISCAL_PERIOD": str})
    assert reconcile("t", {}, LEGACY, new, KNOWN).verdict == "PASS"


def test_report_renders():
    r = reconcile("t", {"P_TARGET_CCY": "CAD"}, LEGACY, LEGACY.copy(), KNOWN)
    page = render([r], KNOWN, {"Catalog": "dev_finance"})
    assert "Reconciliation evidence report" in page and "KD-001" in page
