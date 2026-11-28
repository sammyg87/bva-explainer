"""Variance engine: all the math lives here, in code, never in the AI.

Sign convention: variance = actual - budget.
  Revenue: positive variance is Favorable.
  Cost:    positive variance is Unfavorable.

Price / volume split for driver accounts (qty x rate):
  volume effect = (actual qty - budget qty) x budget rate
  price effect  = (actual rate - budget rate) x actual qty
  volume + price = total variance, exactly.

Revenue mix (accounts sharing a unit, e.g. citrus cartons):
  volume effect = (total actual qty - total budget qty) x budget avg price
  mix effect    = sum_i (actual qty_i - total actual qty x budget mix_i) x budget rate_i
  price effect  = sum_i (actual rate_i - budget rate_i) x actual qty_i
  volume + mix + price = total variance, exactly.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"


@dataclass
class Materiality:
    dollars: float = 10_000   # flag if |var| >= this AND |%| >= pct
    pct: float = 5.0
    always: float = 25_000    # always flag at or above this


class BvA:
    def __init__(self, data_dir: Path | str = DATA, materiality: Materiality | None = None):
        d = Path(data_dir)
        self.budget = pd.read_csv(d / "budget.csv", dtype={"account": str})
        self.actuals = pd.read_csv(d / "actuals.csv", dtype={"account": str})
        gl_path = d / "gl_detail.csv"
        self.gl = pd.read_csv(gl_path, dtype={"account": str}) if gl_path.exists() else None
        self.mat = materiality or Materiality()
        self.months = sorted(self.actuals.month.unique())
        self.accounts = (self.budget[["account", "account_name", "category", "driver_unit"]]
                         .drop_duplicates("account").set_index("account"))

    # ---------- periods ----------
    def _period_months(self, period: str) -> list[str]:
        """'2026-10' -> that month; 'YTD-2026-10' -> all months through it."""
        if period.upper().startswith("YTD"):
            end = period[4:] if len(period) > 4 else self.months[-1]
            return [m for m in self.months if m <= end]
        if period not in self.months:
            raise ValueError(f"Unknown period {period!r}. Months available: {self.months}")
        return [period]

    def _agg(self, df: pd.DataFrame, months: list[str]) -> pd.DataFrame:
        g = df[df.month.isin(months)].groupby("account").agg(qty=("qty", "sum"), amount=("amount", "sum"))
        g["rate"] = g.amount / g.qty.where(g.qty != 0)
        return g

    def _rates(self, df: pd.DataFrame, months: list[str]) -> pd.Series:
        """Weighted rate; falls back to the plan rate when volume is zero."""
        agg = self._agg(df, months)
        plain = df[df.month.isin(months)].groupby("account").rate.mean()
        return agg.rate.fillna(plain)

    # ---------- core tables ----------
    def summary(self, period: str) -> pd.DataFrame:
        months = self._period_months(period)
        b, a = self._agg(self.budget, months), self._agg(self.actuals, months)
        t = self.accounts.join(b.amount.rename("budget")).join(a.amount.rename("actual")).fillna({"budget": 0, "actual": 0})
        t["variance"] = t.actual - t.budget
        t["variance_pct"] = (t.variance / t.budget.abs().where(t.budget != 0) * 100).round(1)
        sign = t.category.map({"Revenue": 1, "Cost": -1})
        t["fav_unfav"] = ["F" if v * s > 0 else ("U" if v * s < 0 else "-") for v, s in zip(t.variance, sign)]
        m = self.mat
        t["material"] = (t.variance.abs() >= m.always) | (
            (t.variance.abs() >= m.dollars) & (t.variance_pct.abs().fillna(999) >= m.pct))
        return t.round(2)

    def totals(self, period: str) -> dict:
        s = self.summary(period)
        rev, cost = s[s.category == "Revenue"], s[s.category == "Cost"]
        out = {}
        for label, part in (("revenue", rev), ("costs", cost)):
            out[label] = {k: round(float(part[k].sum()), 2) for k in ("budget", "actual", "variance")}
        noi = {k: round(out["revenue"][k] - out["costs"][k], 2) for k in ("budget", "actual")}
        noi["variance"] = round(noi["actual"] - noi["budget"], 2)
        noi["variance_pct"] = round(noi["variance"] / abs(noi["budget"]) * 100, 1) if noi["budget"] else None
        out["operating_income"] = noi
        return out

    def price_volume(self, account: str, period: str) -> dict:
        months = self._period_months(period)
        info = self.accounts.loc[account]
        if pd.isna(info.driver_unit):
            s = self.summary(period).loc[account]
            return {"account": account, "account_name": info.account_name, "period": period,
                    "has_drivers": False, "budget": s.budget, "actual": s.actual, "variance": s.variance,
                    "note": "No quantity driver for this account; use GL detail to explain it."}
        b, a = self._agg(self.budget, months).loc[account], self._agg(self.actuals, months).loc[account]
        br = self._rates(self.budget, months).loc[account]
        ar = a.rate if a.qty else br
        vol = (a.qty - b.qty) * br
        price = (ar - br) * a.qty
        total = a.amount - b.amount
        assert abs(vol + price - total) < 0.05, "price/volume does not reconcile"
        is_rev = info.category == "Revenue"
        fu = lambda v: "-" if round(v, 2) == 0 else ("F" if (v > 0) == is_rev else "U")
        return {
            "account": account, "account_name": info.account_name, "period": period, "has_drivers": True,
            "unit": info.driver_unit,
            "budget_qty": round(b.qty, 2), "actual_qty": round(a.qty, 2), "qty_change": round(a.qty - b.qty, 2),
            "budget_rate": round(br, 4), "actual_rate": round(ar, 4), "rate_change": round(ar - br, 4),
            "rate_change_pct": round((ar - br) / br * 100, 1) if br else None,
            "volume_effect": round(vol, 2), "volume_fav_unfav": fu(vol),
            "price_effect": round(price, 2), "price_fav_unfav": fu(price),
            "total_variance": round(total, 2),
        }

    def revenue_mix(self, period: str) -> list[dict]:
        months = self._period_months(period)
        rev = self.accounts[self.accounts.category == "Revenue"]
        b, a = self._agg(self.budget, months), self._agg(self.actuals, months)
        br, ar = self._rates(self.budget, months), self._rates(self.actuals, months)
        out = []
        for unit, grp in rev.groupby("driver_unit"):
            accts = list(grp.index)
            if len(accts) < 2:
                continue
            BQ, AQ = b.qty[accts], a.qty[accts]
            if BQ.sum() == 0:
                continue
            bmix = BQ / BQ.sum()
            b_avg = b.amount[accts].sum() / BQ.sum()
            vol = (AQ.sum() - BQ.sum()) * b_avg
            mix = ((AQ - AQ.sum() * bmix) * br[accts]).sum()
            price = ((ar[accts].fillna(br[accts]) - br[accts]) * AQ).sum()
            total = a.amount[accts].sum() - b.amount[accts].sum()
            assert abs(vol + mix + price - total) < 0.05, "mix does not reconcile"
            out.append({
                "period": period, "unit": unit,
                "accounts": {k: rev.account_name[k] for k in accts},
                "budget_mix_pct": {k: round(v * 100, 1) for k, v in bmix.items()},
                "actual_mix_pct": {k: round(v * 100, 1) for k, v in (AQ / AQ.sum()).items()} if AQ.sum() else {},
                "budget_avg_price": round(b_avg, 4),
                "volume_effect": round(vol, 2), "mix_effect": round(mix, 2), "price_effect": round(price, 2),
                "total_variance": round(total, 2),
            })
        return out

    def monthly_trend(self, account: str) -> list[dict]:
        rows = []
        for m in self.months:
            s = self.summary(m).loc[account]
            rows.append({"month": m, "budget": s.budget, "actual": s.actual,
                         "variance": s.variance, "fav_unfav": s.fav_unfav})
        ytd = self.summary(f"YTD-{self.months[-1]}").loc[account]
        rows.append({"month": "YTD", "budget": ytd.budget, "actual": ytd.actual,
                     "variance": ytd.variance, "fav_unfav": ytd.fav_unfav})
        return rows

    def gl_detail(self, account: str, month: str, top: int = 10) -> list[dict]:
        if self.gl is None:
            return []
        g = self.gl[(self.gl.account == account) & (self.gl.month == month)].copy()
        g = g.reindex(g.amount.abs().sort_values(ascending=False).index).head(top)
        return g.fillna("").to_dict("records")


def fmt_money(x: float) -> str:
    return f"-${abs(x):,.0f}" if x < 0 else f"${x:,.0f}"
