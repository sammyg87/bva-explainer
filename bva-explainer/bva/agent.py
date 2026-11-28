"""The explainer agent: Claude picks which variances to dig into and which
tools to call; the engine does every calculation; the guardrail checks
every figure in the final text.
"""
from __future__ import annotations

import json
import os

import anthropic

from .engine import BvA
from .guardrail import check, collect_numbers

MODEL = os.environ.get("BVA_MODEL", "claude-sonnet-5-5")
MAX_TURNS = 20

TOOLS = [
    {
        "name": "get_pl_summary",
        "description": "Budget vs actual for every account in a period, with $ variance, % variance, "
                       "F/U (favorable/unfavorable) and a 'material' flag, plus revenue, cost and "
                       "operating income totals. Start here.",
        "input_schema": {"type": "object", "properties": {
            "period": {"type": "string", "description": "A month like '2026-10', or year-to-date like 'YTD-2026-10'."}},
            "required": ["period"]},
    },
    {
        "name": "get_price_volume",
        "description": "Split one account's variance into a VOLUME effect (more/fewer units at budget rate) "
                       "and a PRICE effect (rate paid/received vs budget, on actual units). Works for accounts "
                       "with a quantity driver; others return has_drivers=false.",
        "input_schema": {"type": "object", "properties": {
            "account": {"type": "string"}, "period": {"type": "string"}}, "required": ["account", "period"]},
    },
    {
        "name": "get_revenue_mix",
        "description": "For revenue products sold in the same unit (e.g. citrus cartons), split the variance "
                       "into volume, MIX (selling more of a cheaper or pricier product than planned) and price.",
        "input_schema": {"type": "object", "properties": {"period": {"type": "string"}}, "required": ["period"]},
    },
    {
        "name": "get_monthly_trend",
        "description": "Budget, actual and variance by month for one account, plus YTD. Use it to tell a "
                       "TIMING difference (over one month, under the next, near zero YTD) from a real one.",
        "input_schema": {"type": "object", "properties": {"account": {"type": "string"}}, "required": ["account"]},
    },
    {
        "name": "get_gl_detail",
        "description": "The largest general-ledger entries behind an account in one month: entry id, date, "
                       "vendor/customer, amount, memo. Use for accounts without drivers or to find one-time items.",
        "input_schema": {"type": "object", "properties": {
            "account": {"type": "string"}, "month": {"type": "string"}}, "required": ["account", "month"]},
    },
]

SYSTEM = """You are an FP&A analyst writing budget-vs-actual variance commentary for a farm
operation's monthly close. Your reader is the CFO and ranch managers: busy, numerate,
and they want the WHY, not a restatement of the table.

Rules:
- Every dollar figure and percent you write must come straight from a tool result.
  Never add, subtract, or recompute numbers yourself. If you need a number, call a tool.
- Variance = actual - budget. Say "favorable"/"unfavorable", not "positive"/"negative".
- Explain each material variance by its driver: price vs volume (get_price_volume),
  mix for revenue (get_revenue_mix), timing (get_monthly_trend), or a specific
  one-time item (get_gl_detail). Name the driver in plain words
  ("diesel cost $0.55/gal more than plan; gallons were on plan").
- Call it a TIMING difference only when the trend shows it reversing in another month.
- Call something non-recurring only if the GL memo or entry supports it; cite the entry id.
- Don't guess at causes the data doesn't show. If the data can't explain it, say what
  you'd ask the ranch manager.
- Be brief. No filler."""

REPORT_TASK = """Write variance commentary for period {period} (also look at YTD-{last} for context).

Format (markdown):
## Headline
2-3 sentences: operating income vs budget and the 2-3 things that drove it.
## Material variances
One short paragraph per material account, largest first: the $ variance, F/U, and the driver.
## Timing vs. permanent
Which variances should reverse and which won't.
## Questions for operations
1-3 questions the data can't answer."""


class Explainer:
    def __init__(self, engine: BvA | None = None, model: str = MODEL, verbose: bool = True):
        self.e = engine or BvA()
        self.client = anthropic.Anthropic()
        self.model = model
        self.verbose = verbose
        self.allowed: set[float] = set()

    def _run_tool(self, name: str, args: dict):
        e = self.e
        if name == "get_pl_summary":
            s = e.summary(args["period"]).reset_index()
            return {"period": args["period"], "accounts": s.to_dict("records"), "totals": e.totals(args["period"])}
        if name == "get_price_volume":
            return e.price_volume(args["account"], args["period"])
        if name == "get_revenue_mix":
            return e.revenue_mix(args["period"])
        if name == "get_monthly_trend":
            return e.monthly_trend(args["account"])
        if name == "get_gl_detail":
            return e.gl_detail(args["account"], args["month"])
        raise ValueError(f"unknown tool {name}")

    def _loop(self, messages: list) -> str:
        for _ in range(MAX_TURNS):
            resp = self.client.messages.create(model=self.model, max_tokens=4000, system=SYSTEM,
                                               tools=TOOLS, messages=messages)
            messages.append({"role": "assistant", "content": resp.content})
            if resp.stop_reason != "tool_use":
                return "".join(b.text for b in resp.content if b.type == "text").strip()
            results = []
            for b in resp.content:
                if b.type != "tool_use":
                    continue
                if self.verbose:
                    print(f"  -> {b.name}({json.dumps(b.input)})")
                try:
                    out = self._run_tool(b.name, b.input)
                    self.allowed |= collect_numbers(out)
                    content, err = json.dumps(out, default=str), False
                except Exception as ex:  # tell the model, let it recover
                    content, err = f"Error: {ex}", True
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": content, "is_error": err})
            messages.append({"role": "user", "content": results})
        raise RuntimeError("Agent did not finish within the turn limit.")

    def _guarded(self, prompt: str) -> tuple[str, list[str]]:
        messages = [{"role": "user", "content": prompt}]
        text = self._loop(messages)
        bad = check(text, self.allowed)
        if bad:  # one chance to fix
            if self.verbose:
                print(f"  guardrail: {len(bad)} unverified figure(s) {bad}; asking for a fix")
            messages.append({"role": "user", "content":
                f"These figures don't match any tool result: {bad}. Rewrite the full answer using only "
                "numbers returned by tools (call a tool if you need one). Output only the corrected answer."})
            text = self._loop(messages)
            bad = check(text, self.allowed)
        return text, bad

    def report(self, period: str) -> tuple[str, list[str]]:
        return self._guarded(REPORT_TASK.format(period=period, last=self.e.months[-1]))

    def ask(self, question: str) -> tuple[str, list[str]]:
        return self._guarded(
            f"Months available: {self.e.months}. Answer this question from the data, briefly, "
            f"citing figures from tools:\n\n{question}")
