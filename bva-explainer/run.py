"""Budget-vs-Actual Explainer

  python run.py                         # AI commentary for the latest month
  python run.py --period YTD-2026-10    # year to date
  python run.py --offline               # rule-based commentary, no API key needed
  python run.py --ask "Why is harvest labor over in September?"
"""
import argparse
from pathlib import Path

from bva.engine import BvA
from bva.report import build, offline_commentary

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--period", help="'2026-10' or 'YTD-2026-10' (default: latest month)")
ap.add_argument("--data", default="data", help="folder with budget.csv, actuals.csv, gl_detail.csv")
ap.add_argument("--offline", action="store_true", help="no AI; rule-based commentary")
ap.add_argument("--ask", help="ask a question about the variances instead of writing a report")
args = ap.parse_args()

e = BvA(args.data)
period = args.period or e.months[-1]

if args.ask:
    from bva.agent import Explainer
    answer, bad = Explainer(e).ask(args.ask)
    print("\n" + answer)
    if bad:
        print(f"\n⚠️ Guardrail: could not verify {bad}")
    raise SystemExit

if args.offline:
    text, bad, mode = offline_commentary(e, period), [], "rule-based (offline)"
else:
    from bva.agent import Explainer
    print(f"Writing commentary for {period}...")
    text, bad = Explainer(e).report(period)
    mode = "AI agent, guardrail-checked"

md = build(e, period, text, bad, mode)
out = Path("reports") / f"bva_{period}.md"
out.parent.mkdir(exist_ok=True)
out.write_text(md)
print(md)
print(f"\nSaved {out}")
