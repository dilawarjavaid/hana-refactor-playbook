"""
Produce the "legacy report output": what CV_ENGAGEMENT_REVENUE_RPT returns
in HANA for a given set of input parameters.

We have no real HANA system, so this script is a faithful pandas emulation
of the four calculation views in legacy/calcviews/, quirks included.
Its output is the baseline the new Databricks pipeline must reconcile to.

Run from the repo root (after generate_data.py):
    python legacy/build_legacy_report.py
"""

import json
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).parent / "data"
OUT_DIR = Path(__file__).parent / "report_output"

# Parameter sets we capture from "HANA" (like exporting the report twice).
PARAMETER_SETS = [
    {"P_TARGET_CCY": "CAD", "P_FROM_DATE": "2025-06-01", "P_TO_DATE": "2026-05-31", "P_SERVICE_LINE": "ALL"},
    {"P_TARGET_CCY": "USD", "P_FROM_DATE": "2025-06-01", "P_TO_DATE": "2026-05-31", "P_SERVICE_LINE": "ALL"},
    {"P_TARGET_CCY": "CAD", "P_FROM_DATE": "2025-09-01", "P_TO_DATE": "2025-12-31", "P_SERVICE_LINE": "AUDIT"},
]


def load(name: str) -> pd.DataFrame:
    return pd.read_csv(DATA_DIR / f"{name}.csv")


def cv_engagement_dim() -> pd.DataFrame:
    eng = load("ENGAGEMENTS")
    eng = eng[eng["STATUS"] != "CANCELLED"]
    clients = load("CLIENTS")[["CLIENT_ID", "CLIENT_NAME", "INDUSTRY", "COUNTRY"]]
    return eng.merge(clients, on="CLIENT_ID", how="inner")


def cv_timesheet_base(p: dict) -> pd.DataFrame:
    ts = load("TIMESHEETS")
    ts = ts[(ts["HOURS"] > 0)
            & (ts["WORK_DATE"] >= p["P_FROM_DATE"])
            & (ts["WORK_DATE"] <= p["P_TO_DATE"])].copy()
    ts["BILLED_AMOUNT"] = ts["HOURS"] * ts["BILL_RATE"].fillna(0)
    return ts


def cv_revenue_converted(p: dict) -> pd.DataFrame:
    ts = cv_timesheet_base(p)
    fx = load("FX_RATES")
    fx = fx[fx["TO_CCY"] == p["P_TARGET_CCY"]]

    # Temporal left outer join: rate whose validity interval contains WORK_DATE.
    joined = ts.merge(fx, left_on="CURRENCY", right_on="FROM_CCY", how="left")
    in_range = (joined["WORK_DATE"] >= joined["VALID_FROM"]) & (joined["WORK_DATE"] <= joined["VALID_TO"])
    matched = joined[in_range]
    out = ts.merge(matched[["ENTRY_ID", "RATE"]], on="ENTRY_ID", how="left")

    # Quirk: no rate found (same currency OR missing FX row) -> rate 1.
    out["AMOUNT_TARGET"] = out["BILLED_AMOUNT"] * out["RATE"].fillna(1)
    out["TARGET_CCY"] = p["P_TARGET_CCY"]
    return out


def cv_engagement_revenue_rpt(p: dict) -> pd.DataFrame:
    rev = cv_revenue_converted(p)
    dim = cv_engagement_dim()[["ENGAGEMENT_ID", "SERVICE_LINE", "CLIENT_ID", "CLIENT_NAME", "INDUSTRY"]]
    df = rev.merge(dim, on="ENGAGEMENT_ID", how="inner")

    month = pd.to_datetime(df["WORK_DATE"]).dt.month
    year = pd.to_datetime(df["WORK_DATE"]).dt.year
    df["FISCAL_YEAR"] = year.where(month < 6, year + 1)
    df["FISCAL_PERIOD"] = (month + 7).where(month < 6, month - 5)

    if p["P_SERVICE_LINE"] != "ALL":
        df = df[df["SERVICE_LINE"] == p["P_SERVICE_LINE"]]

    keys = ["FISCAL_YEAR", "FISCAL_PERIOD", "SERVICE_LINE", "CLIENT_ID", "CLIENT_NAME", "INDUSTRY", "TARGET_CCY"]
    report = (df.groupby(keys, as_index=False)
                .agg(TOTAL_HOURS=("HOURS", "sum"), REVENUE_TARGET=("AMOUNT_TARGET", "sum")))
    report["REVENUE_TARGET"] = report["REVENUE_TARGET"].round(2)
    return report.sort_values(keys).reset_index(drop=True)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest = []
    for p in PARAMETER_SETS:
        report = cv_engagement_revenue_rpt(p)
        name = f"REVENUE_RPT_{p['P_TARGET_CCY']}_{p['P_SERVICE_LINE']}.csv"
        report.to_csv(OUT_DIR / name, index=False)
        manifest.append({"file": name, "view": "CV_ENGAGEMENT_REVENUE_RPT", "parameters": p})
        print(f"wrote {OUT_DIR / name} ({len(report):,} rows, "
              f"revenue {report['REVENUE_TARGET'].sum():,.2f} {p['P_TARGET_CCY']})")
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
