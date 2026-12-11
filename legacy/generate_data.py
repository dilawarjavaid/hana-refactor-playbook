"""
Generate synthetic source data for the legacy "HANA EDW".

These CSVs stand in for the raw tables (schema EDW_RAW) that the legacy
calculation views read from. All data is fake and generated with a fixed
seed, so every run produces exactly the same files.

Run from the repo root:
    python legacy/generate_data.py
"""

import random
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

SEED = 42
OUT_DIR = Path(__file__).parent / "data"

SERVICE_LINES = ["AUDIT", "TAX", "CONSULTING", "RISK"]
INDUSTRIES = ["BANKING", "ENERGY", "HEALTHCARE", "RETAIL", "PUBLIC_SECTOR", "TECH"]
COUNTRIES = {"CA": "CAD", "US": "USD", "DE": "EUR", "GB": "GBP"}
STATUSES = ["ACTIVE", "ACTIVE", "ACTIVE", "CLOSED", "CANCELLED"]

START = date(2025, 1, 1)
END = date(2026, 6, 30)

# Monthly FX rates to the two supported target currencies.
BASE_RATES = {
    ("USD", "CAD"): 1.37, ("EUR", "CAD"): 1.49, ("GBP", "CAD"): 1.74,
    ("CAD", "USD"): 0.73, ("EUR", "USD"): 1.09, ("GBP", "USD"): 1.27,
}
# Legacy quirk: this month is missing from the FX table (see LEGACY_NOTES.md).
MISSING_FX = ("GBP", "USD", date(2025, 9, 1))


def month_starts(start: date, end: date):
    d = date(start.year, start.month, 1)
    while d <= end:
        yield d
        d = date(d.year + (d.month // 12), d.month % 12 + 1, 1)


def month_end(d: date) -> date:
    nxt = date(d.year + (d.month // 12), d.month % 12 + 1, 1)
    return nxt - timedelta(days=1)


def make_clients(rng: random.Random) -> pd.DataFrame:
    rows = []
    for i in range(1, 51):
        country = rng.choice(list(COUNTRIES))
        rows.append({
            "CLIENT_ID": f"C{i:04d}",
            "CLIENT_NAME": f"Client {i:04d} Holdings",
            "INDUSTRY": rng.choice(INDUSTRIES),
            "COUNTRY": country,
            # PII-like field. Must never reach business users unmasked.
            "TAX_ID": f"{rng.randint(100, 999)}-{rng.randint(100, 999)}-{rng.randint(100, 999)}",
        })
    return pd.DataFrame(rows)


def make_engagements(rng: random.Random, clients: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for i in range(1, 301):
        client = clients.sample(1, random_state=rng.randint(0, 10**6)).iloc[0]
        start = START + timedelta(days=rng.randint(0, 300))
        rows.append({
            "ENGAGEMENT_ID": f"E{i:05d}",
            "CLIENT_ID": client["CLIENT_ID"],
            "SERVICE_LINE": rng.choice(SERVICE_LINES),
            "PARTNER_ID": f"P{rng.randint(1, 25):03d}",
            "START_DATE": start.isoformat(),
            "STATUS": rng.choice(STATUSES),
            "CURRENCY": COUNTRIES[client["COUNTRY"]],
        })
    return pd.DataFrame(rows)


def make_timesheets(rng: random.Random, engagements: pd.DataFrame) -> pd.DataFrame:
    rows = []
    entry = 1
    total_days = (END - START).days
    for _, eng in engagements.iterrows():
        base_rate = rng.choice([180, 220, 275, 320, 400, 550])
        for _ in range(rng.randint(30, 110)):
            work_date = START + timedelta(days=rng.randint(0, total_days))
            hours = round(rng.choice([0.5, 1, 2, 3.5, 4, 6, 7.5, 8]), 2)
            if rng.random() < 0.01:          # correction entries
                hours = -hours
            bill_rate = base_rate + rng.choice([-20, 0, 0, 25])
            if rng.random() < 0.02:          # missing rates
                bill_rate = None
            rows.append({
                "ENTRY_ID": f"T{entry:07d}",
                "ENGAGEMENT_ID": eng["ENGAGEMENT_ID"],
                "EMPLOYEE_ID": f"EMP{rng.randint(1, 120):04d}",
                "WORK_DATE": work_date.isoformat(),
                "HOURS": hours,
                "BILL_RATE": bill_rate,
                "CURRENCY": eng["CURRENCY"],
            })
            entry += 1
    return pd.DataFrame(rows)


def make_fx_rates(rng: random.Random) -> pd.DataFrame:
    rows = []
    for (from_ccy, to_ccy), base in BASE_RATES.items():
        for m in month_starts(START, END):
            if (from_ccy, to_ccy, m) == MISSING_FX:
                continue
            rows.append({
                "FROM_CCY": from_ccy,
                "TO_CCY": to_ccy,
                "VALID_FROM": m.isoformat(),
                "VALID_TO": month_end(m).isoformat(),
                "RATE": round(base * (1 + rng.uniform(-0.03, 0.03)), 6),
            })
    return pd.DataFrame(rows)


def main() -> None:
    rng = random.Random(SEED)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    clients = make_clients(rng)
    engagements = make_engagements(rng, clients)
    timesheets = make_timesheets(rng, engagements)
    fx_rates = make_fx_rates(rng)

    for name, df in {
        "CLIENTS": clients,
        "ENGAGEMENTS": engagements,
        "TIMESHEETS": timesheets,
        "FX_RATES": fx_rates,
    }.items():
        path = OUT_DIR / f"{name}.csv"
        df.to_csv(path, index=False)
        print(f"wrote {path} ({len(df):,} rows)")


if __name__ == "__main__":
    main()
