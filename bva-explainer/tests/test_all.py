"""Run: python -m pytest -q   (or: python tests/test_all.py)"""
import sys, json
from pathlib import Path
from types import SimpleNamespace as NS
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bva.engine import BvA
from bva.guardrail import check, collect_numbers

e = BvA()


def test_price_volume_reconciles_everywhere():
    periods = e.months + [f"YTD-{e.months[-1]}"]
    for p in periods:
        s = e.summary(p)
        for acct in s.index:
            pv = e.price_volume(acct, p)
            if pv["has_drivers"]:
                assert abs(pv["volume_effect"] + pv["price_effect"] - s.loc[acct].variance) < 0.05
        for mx in e.revenue_mix(p):
            assert abs(mx["volume_effect"] + mx["mix_effect"] + mx["price_effect"] - mx["total_variance"]) < 0.05


def test_gl_ties_to_actuals():
    for m in e.months:
        s = e.summary(m)
        for acct in s.index:
            gl = e.gl[(e.gl.account == acct) & (e.gl.month == m)].amount.sum()
            assert abs(gl - s.loc[acct].actual) < 0.01


def test_known_stories():
    pv = e.price_volume("5100", "2026-10")
    assert pv["price_fav_unfav"] == "U" and abs(pv["volume_effect"]) < abs(pv["price_effect"])
    assert e.gl_detail("6000", "2026-09")[0]["amount"] == 18400


def test_guardrail():
    allowed = collect_numbers(e.price_volume("5100", "2026-10"))
    ok = "Diesel was $9,435 unfavorable ($9.4K), almost all price: $9,845 at $4.65 vs $4.10, up 13.4%."
    assert check(ok, allowed) == []
    assert check("Diesel was $9,900 over, up 15%.", allowed) == ["$9,900", "15%"]


def test_agent_loop_with_fake_model():
    """Exercise the tool loop and guardrail retry without an API key."""
    import os; os.environ.setdefault("ANTHROPIC_API_KEY", "test")
    from bva.agent import Explainer
    tool = NS(type="tool_use", id="t1", name="get_price_volume", input={"account": "5100", "period": "2026-10"})
    script = [
        NS(stop_reason="tool_use", content=[tool]),
        NS(stop_reason="end_turn", content=[NS(type="text", text="Diesel $9,435 U; I'd guess $50,000 YTD.")]),
        NS(stop_reason="end_turn", content=[NS(type="text", text="Diesel $9,435 U, price effect $9,845.")]),
    ]
    x = Explainer(e, verbose=False)
    x.client = NS(messages=NS(create=lambda **kw: script.pop(0)))
    text, bad = x.ask("why is diesel over?")
    assert bad == [] and "$9,845" in text and not script


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("pass", name)
