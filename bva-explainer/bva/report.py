"""Report assembly. The variance table is built by code, never by the AI.
`offline_commentary` writes rule-based commentary with no API call, so the
project runs (and can be checked) without an API key.
"""
from __future__ import annotations

from datetime import date

from .engine import BvA, fmt_money


def variance_table(e: BvA, period: str) -> str:
    s = e.summary(period)
    t = e.totals(period)
    lines = ["| Account | Budget | Actual | Variance | % | F/U | Material |",
             "|---|---:|---:|---:|---:|:-:|:-:|"]
    for acct, r in s.iterrows():
        pct = "" if r.variance_pct != r.variance_pct else f"{r.variance_pct:+.1f}%"
        lines.append(f"| {acct} {r.account_name} | {fmt_money(r.budget)} | {fmt_money(r.actual)} | "
                     f"{fmt_money(r.variance)} | {pct} | {r.fav_unfav} | {'●' if r.material else ''} |")
    for label in ("revenue", "costs"):
        x = t[label]
        lines.append(f"| **Total {label}** | {fmt_money(x['budget'])} | {fmt_money(x['actual'])} | "
                     f"{fmt_money(x['variance'])} | | | |")
    oi = t["operating_income"]
    pct = f"{oi['variance_pct']:+.1f}%" if oi["variance_pct"] is not None else ""
    lines.append(f"| **Operating income** | {fmt_money(oi['budget'])} | {fmt_money(oi['actual'])} | "
                 f"{fmt_money(oi['variance'])} | {pct} | {'F' if oi['variance'] > 0 else 'U'} | |")
    return "\n".join(lines)


def _is_timing(trend: list[dict], month: str) -> bool:
    months = [r for r in trend if r["month"] != "YTD"]
    this = next(r["variance"] for r in months if r["month"] == month)
    others = [r["variance"] for r in months if r["month"] != month]
    ytd = trend[-1]["variance"]
    return any(v * this < 0 and abs(v) >= 0.5 * abs(this) for v in others) and abs(ytd) < 0.5 * abs(this)


def offline_commentary(e: BvA, period: str) -> str:
    s = e.summary(period)
    oi = e.totals(period)["operating_income"]
    mat = s[s.material].reindex(s[s.material].variance.abs().sort_values(ascending=False).index)
    word = "favorable" if oi["variance"] > 0 else "unfavorable"
    out = ["## Headline\n\n" +
           f"Operating income was {fmt_money(oi['actual'])} vs budget {fmt_money(oi['budget'])}, "
           f"{fmt_money(abs(oi['variance']))} {word}. {len(mat)} account(s) had material variances.",
           "## Material variances"]
    single_month = not period.upper().startswith("YTD")
    for acct, r in mat.iterrows():
        fu = "favorable" if r.fav_unfav == "F" else "unfavorable"
        line = f"**{r.account_name}** {fmt_money(abs(r.variance))} {fu}."
        pv = e.price_volume(acct, period)
        if pv["has_drivers"]:
            line += (f" Volume effect {fmt_money(abs(pv['volume_effect']))} {pv['volume_fav_unfav']} "
                     f"({pv['actual_qty']:,.0f} vs {pv['budget_qty']:,.0f} {pv['unit']}); "
                     f"price effect {fmt_money(abs(pv['price_effect']))} {pv['price_fav_unfav']} "
                     f"(${pv['actual_rate']:,.2f} vs ${pv['budget_rate']:,.2f} per unit).")
        elif single_month:
            gl = e.gl_detail(acct, period, top=1)
            if gl:
                g = gl[0]
                line += f" Largest entry: {g['entry_id']} {g['vendor_customer']} {fmt_money(g['amount'])}, \"{g['memo']}\"."
        if single_month and _is_timing(e.monthly_trend(acct), period):
            line += " Looks like **timing**: it reverses in another month and nets close to zero YTD."
        out.append(line)
    for mx in e.revenue_mix(period):
        if abs(mx["mix_effect"]) < 1:
            continue
        names = ", ".join(mx["accounts"].values())
        out.append(f"**Revenue mix ({names})**: volume {fmt_money(mx['volume_effect'])}, "
                   f"mix {fmt_money(mx['mix_effect'])}, price {fmt_money(mx['price_effect'])}.")
    return "\n\n".join(out)


def build(e: BvA, period: str, commentary: str, unverified: list[str], mode: str) -> str:
    warn = ""
    if unverified:
        warn = ("\n> ⚠️ **Guardrail:** these figures in the commentary could not be traced to the data: "
                f"{', '.join(unverified)}. Check them before sending.\n")
    return (f"# Budget vs Actual — {period}\n"
            f"_Generated {date.today():%b %d, %Y} · commentary: {mode} · sample data, not real company figures_\n"
            f"{warn}\n{commentary}\n\n---\n## Variance table (computed by code)\n\n{variance_table(e, period)}\n")
