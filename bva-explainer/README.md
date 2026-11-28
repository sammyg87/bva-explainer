# Budget-vs-Actual Explainer

An AI agent that writes month-end variance commentary the way an FP&A analyst does. It explains **why** each line came in over or under budget instead of just restating the table.

**Code does the math. The AI explains it. A guardrail checks every number.**

## What it does

1. **Variance table** (pandas): $ and % variance, favorable/unfavorable, and a materiality flag (≥ $10K and ≥ 5%, or always at ≥ $25K) for every account. Works for a single month or year to date.
2. **Price / volume split**: for every account driven by quantity × rate (gallons × $/gal, hours × $/hr, cartons × $/carton):
   - volume effect = (actual qty − budget qty) × budget rate
   - price effect = (actual rate − budget rate) × actual qty
3. **Revenue mix**: for products sold in the same unit (mandarins vs navels), splits the revenue variance into volume, **mix** and price.
4. **Timing check**: monthly trend per account, so an early harvest that's over in September and under in October is called timing, not overspend.
5. **GL drill-down**: pulls the journal entries behind a variance to find one-time items, citing the entry ID.
6. **Claude agent** decides which variances matter and which tools to call, then writes the commentary.
7. **Guardrail**: every `$` and `%` in the AI's text must match a number a tool returned. If one doesn't, the agent gets one chance to fix it. If it still doesn't match, the report carries a warning listing the figure.

## Run it

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...

python run.py                                   # latest month
python run.py --period 2026-09
python run.py --period YTD-2026-10
python run.py --ask "Why is harvest labor over in September?"
python run.py --offline                         # no API key: rule-based commentary
python tests/test_all.py                        # math reconciles, GL ties, guardrail works
```

Reports are saved to `reports/`. Set `BVA_MODEL` to use a different Claude model.

## Sample data (made up)

This is a fictional citrus and grape farm, July through October 2026. It is **not real company data**. Regenerate it with `python scripts/make_sample_data.py`. These stories are built in for the agent to find:

| Story | Where | What the agent should say |
|---|---|---|
| Diesel price spike | 5100, Sep–Oct | Price variance; gallons on plan |
| Early mandarin harvest | 4000 / 5000, Sep | Volume pulled forward from October |
| Cheaper mandarins, short navels | 4000 / 4010, Oct | Volume up, price down, favorable mix |
| Harvest wage above plan | 5000, all months | Permanent rate variance ($20.40 vs $19.75) |
| Carton fiber surcharge | 5300, Sep–Oct | Price, on top of more cartons |
| Fertilizer slipped to November | 5200, Oct | Timing; should reverse |
| Well pump rebuild | 6000, Sep | One-time, JE-202609-0069 |
| July heat wave | 5400, Jul | Extra irrigation water (volume) |

## Use your own data

Put three CSVs in a folder and run `python run.py --data that_folder`:

- `budget.csv` / `actuals.csv`: `month, account, account_name, category (Revenue|Cost), driver_unit, qty, rate, amount`. Leave `driver_unit`, `qty` and `rate` blank for accounts without a quantity driver.
- `gl_detail.csv` (optional): `entry_id, date, month, account, account_name, vendor_customer, amount, memo`

## Project layout

```
bva/engine.py      variance math: summary, price/volume, mix, trend, GL
bva/agent.py       Claude agent + tools
bva/guardrail.py   checks every figure against tool results
bva/report.py      report assembly + offline commentary
run.py             command line
```
