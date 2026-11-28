"""Generate MADE-UP sample data for the budget-vs-actual explainer.

Fictional citrus & grape farm, Jul-Oct 2026. Not real company data.
Each driver-based account is quantity x rate, so variances can be split
into price and volume. Stories are built in on purpose so the agent has
something real to find:

  * Diesel price spike in Sep-Oct (price variance, gallons on plan)
  * Early mandarin harvest: volume pulled from Oct into Sep (timing)
  * Mandarin price lower but volume higher in Oct; navels short (mix)
  * Harvest wage rate above plan all period
  * Packing materials surcharge (price) on top of more cartons (volume)
  * Fertilizer application slipped to November (timing, volume)
  * One-time $18,400 well pump rebuild in Sep (non-recurring)
  * July heat wave: extra irrigation water

Run:  python scripts/make_sample_data.py
"""
from pathlib import Path
import random

import pandas as pd

random.seed(42)
MONTHS = ["2026-07", "2026-08", "2026-09", "2026-10"]
OUT = Path(__file__).resolve().parent.parent / "data"

# account -> (name, category, unit)
ACCOUNTS = {
    "4000": ("Mandarin sales", "Revenue", "cartons"),
    "4010": ("Navel orange sales", "Revenue", "cartons"),
    "4020": ("Table grape sales", "Revenue", "boxes"),
    "5000": ("Harvest labor", "Cost", "hours"),
    "5010": ("Field labor", "Cost", "hours"),
    "5100": ("Diesel fuel", "Cost", "gallons"),
    "5200": ("Fertilizer", "Cost", "tons"),
    "5210": ("Crop protection chemicals", "Cost", "gallons"),
    "5300": ("Packing materials", "Cost", "cartons"),
    "5400": ("Irrigation water", "Cost", "acre-feet"),
    "6000": ("Equipment repairs", "Cost", None),
    "6100": ("Insurance", "Cost", None),
}

# Budget: {account: {month: (qty, rate)}} or {month: amount} for non-driver
B = {
    "4000": {"2026-07": (0, 22.00), "2026-08": (0, 22.00), "2026-09": (5000, 22.00), "2026-10": (60000, 22.00)},
    "4010": {"2026-07": (0, 18.00), "2026-08": (0, 18.00), "2026-09": (0, 18.00), "2026-10": (20000, 18.00)},
    "4020": {"2026-07": (30000, 24.00), "2026-08": (42000, 24.00), "2026-09": (25000, 24.00), "2026-10": (6000, 24.00)},
    "5000": {"2026-07": (9000, 19.75), "2026-08": (12500, 19.75), "2026-09": (9500, 19.75), "2026-10": (26000, 19.75)},
    "5010": {m: (6000, 18.50) for m in MONTHS},
    "5100": {m: (18000, 4.10) for m in MONTHS},
    "5200": {"2026-07": (40, 620.0), "2026-08": (25, 620.0), "2026-09": (30, 620.0), "2026-10": (55, 620.0)},
    "5210": {m: (1400, 38.00) for m in MONTHS},
    "5300": {"2026-07": (30000, 1.15), "2026-08": (42000, 1.15), "2026-09": (30000, 1.15), "2026-10": (86000, 1.15)},
    "5400": {"2026-07": (600, 85.0), "2026-08": (560, 85.0), "2026-09": (420, 85.0), "2026-10": (300, 85.0)},
    "6000": {m: 9000.0 for m in MONTHS},
    "6100": {m: 14500.0 for m in MONTHS},
}

# Actuals
A = {
    "4000": {"2026-07": (0, 0), "2026-08": (0, 0), "2026-09": (12000, 23.10), "2026-10": (68000, 20.50)},
    "4010": {"2026-07": (0, 0), "2026-08": (0, 0), "2026-09": (0, 0), "2026-10": (14000, 18.60)},
    "4020": {"2026-07": (31200, 23.80), "2026-08": (40100, 24.30), "2026-09": (26400, 23.60), "2026-10": (5100, 24.10)},
    "5000": {"2026-07": (9150, 20.40), "2026-08": (12300, 20.40), "2026-09": (14800, 20.40), "2026-10": (24100, 20.40)},
    "5010": {"2026-07": (5900, 18.50), "2026-08": (5750, 18.55), "2026-09": (5800, 18.50), "2026-10": (5650, 18.60)},
    "5100": {"2026-07": (17800, 4.12), "2026-08": (18150, 4.18), "2026-09": (18300, 4.58), "2026-10": (17900, 4.65)},
    "5200": {"2026-07": (41, 615.0), "2026-08": (24, 625.0), "2026-09": (29, 630.0), "2026-10": (22, 640.0)},
    "5210": {"2026-07": (1380, 38.50), "2026-08": (1290, 39.40), "2026-09": (1250, 39.80), "2026-10": (1220, 40.10)},
    "5300": {"2026-07": (31200, 1.15), "2026-08": (40100, 1.16), "2026-09": (38400, 1.27), "2026-10": (87100, 1.28)},
    "5400": {"2026-07": (735, 85.0), "2026-08": (585, 85.0), "2026-09": (415, 85.0), "2026-10": (290, 85.0)},
    "6000": {"2026-07": 8650.0, "2026-08": 9420.0, "2026-09": 27880.0, "2026-10": 8910.0},
    "6100": {m: 14500.0 for m in MONTHS},
}


def to_frame(src):
    rows = []
    for acct, by_month in src.items():
        name, cat, unit = ACCOUNTS[acct]
        for m in MONTHS:
            v = by_month[m]
            if isinstance(v, tuple):
                qty, rate = v
                amt = round(qty * rate, 2)
                rows.append(dict(month=m, account=acct, account_name=name, category=cat,
                                 driver_unit=unit, qty=qty, rate=rate if rate else None, amount=amt))
            else:
                rows.append(dict(month=m, account=acct, account_name=name, category=cat,
                                 driver_unit=None, qty=None, rate=None, amount=round(v, 2)))
    return pd.DataFrame(rows)


VENDORS = {
    "4000": ["Sunbelt Produce Co", "Valley Fresh Markets", "Pacific Retail Group"],
    "4010": ["Valley Fresh Markets", "Pacific Retail Group"],
    "4020": ["Sunbelt Produce Co", "Northwest Grocers", "Export - Harbor Trading"],
    "5000": ["Payroll - harvest crew A", "Payroll - harvest crew B", "Contract labor - Rivera FLC"],
    "5010": ["Payroll - field crew"],
    "5100": ["Central Valley Fuel", "Kings River Petroleum"],
    "5200": ["Westside Ag Supply"],
    "5210": ["Westside Ag Supply", "Tulare Crop Care"],
    "5300": ["Golden State Corrugated"],
    "5400": ["Alta Irrigation District"],
    "6000": ["Visalia Tractor & Implement", "Ramos Welding"],
    "6100": ["Farm Mutual Insurance"],
}

MEMOS = {
    "5300": "Cartons incl. fuel/fiber surcharge",
    "5100": "Bulk diesel delivery",
    "5400": "Water delivery",
}


def gl_detail(actuals: pd.DataFrame) -> pd.DataFrame:
    """Split each actual into journal lines that sum exactly to the total."""
    rows, n = [], 1
    for r in actuals.itertuples():
        if r.amount == 0:
            continue
        acct, m = r.account, r.month
        if acct == "6000" and m == "2026-09":
            parts = [("Pump & Well Services Inc", 18400.00, "Well #3 pump rebuild - emergency, non-recurring"),
                     ("Visalia Tractor & Implement", 5230.00, "Tractor service"),
                     ("Ramos Welding", 4250.00, "Trailer frame repair")]
        elif acct == "5300" and m == "2026-09":
            base = round(r.qty * 1.15, 2)  # list price
            parts = [("Golden State Corrugated", base, "Cartons at contract price $1.15"),
                     ("Golden State Corrugated", round(r.amount - base, 2), "Fiber surcharge effective Sep 1 (~10%)")]
        elif acct == "5000" and m == "2026-09":
            parts = [("Payroll - harvest crew A", 152000.00, "Grape harvest"),
                     ("Contract labor - Rivera FLC", round(r.amount - 152000.00, 2), "Early mandarin pick - Blocks 7,9 (pulled from Oct)")]
        else:
            vendors = VENDORS[acct]
            k = min(len(vendors), 3)
            weights = [random.uniform(0.6, 1.4) for _ in range(k)]
            tot = sum(weights)
            amts = [round(r.amount * w / tot, 2) for w in weights]
            amts[-1] = round(r.amount - sum(amts[:-1]), 2)
            parts = [(vendors[i], amts[i], MEMOS.get(acct, "")) for i in range(k)]
        for vendor, amt, memo in parts:
            day = random.randint(3, 27)
            rows.append(dict(entry_id=f"JE-{m.replace('-', '')}-{n:04d}", date=f"{m}-{day:02d}",
                             month=m, account=acct, account_name=r.account_name,
                             vendor_customer=vendor, amount=amt, memo=memo))
            n += 1
    return pd.DataFrame(rows).sort_values(["month", "account", "date"]).reset_index(drop=True)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    budget, actuals = to_frame(B), to_frame(A)
    gl = gl_detail(actuals)
    budget.to_csv(OUT / "budget.csv", index=False)
    actuals.to_csv(OUT / "actuals.csv", index=False)
    gl.to_csv(OUT / "gl_detail.csv", index=False)
    # sanity: GL ties to actuals
    tie = gl.groupby(["month", "account"]).amount.sum().round(2)
    act = actuals[actuals.amount != 0].set_index(["month", "account"]).amount.round(2)
    assert (tie - act).abs().max() < 0.01, "GL does not tie to actuals"
    print(f"budget {len(budget)} rows | actuals {len(actuals)} rows | GL {len(gl)} lines | GL ties to actuals")
