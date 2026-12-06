#!/usr/bin/env python3
"""Self-contained FORWARD TEST of the live-ready futures strategies against the REAL market.

No broker account needed. Each run pulls real ES=F daily bars (the MES underlier) and walks
the live engine's decision forward, one day at a time, pricing every fill through the realistic
MES cost model (tick rounding + commission + fees + slippage). It persists a ledger so the test
accumulates over calendar time — a genuine forward test (decisions made as data arrives), not a
backtest replay.

This is the honest pre-broker proof: real market PRICES, realistically MODELED fills. The only
thing it cannot reproduce without a real account is actual exchange fill quality — which is
exactly what a later Tradovate DEMO run adds.

How a day is scored (matches FuturesLiveEngine + the strategies' next_open->next_close hold):
  * On day D's close, each live-ready strategy decides from data THROUGH D.
  * If any fires, we ENTER at day D+1's real OPEN and EXIT at day D+1's real CLOSE,
    net of MES costs for `contracts` contracts.
  * One position per day (OR across strategies): if several fire, we still trade one unit
    (the engine enters once); the `fired` list records who agreed.

State: futures_forward_ledger.json  (committed back by the workflow so it persists).

Usage:
  python scripts/futures_forward_test.py             # update ledger with any newly-closed days
  python scripts/futures_forward_test.py --rebuild   # wipe + replay from inception date
  python scripts/futures_forward_test.py --no-telegram
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

from tjrbot.live.futures_engine import LIVE_READY, _ALL
from tjrbot.live.mes_costs import REALISTIC

try:
    from tjrbot.notify.telegram import TelegramNotifier
    from tjrbot.config import load_settings
except Exception:
    TelegramNotifier = None
    load_settings = None

LEDGER = Path(__file__).resolve().parent.parent / "futures_forward_ledger.json"
INCEPTION = "2026-12-05"      # forward test counts only days on/after this (set at build time)
CONTRACTS = 1
START_EQUITY = 50_000.0


def _es_daily() -> pd.DataFrame:
    import yfinance as yf
    df = yf.download("ES=F", period="2y", interval="1d", progress=False, auto_adjust=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df.rename(columns=str.lower)[["open", "high", "low", "close"]].dropna()


def _load() -> dict:
    if LEDGER.exists():
        return json.loads(LEDGER.read_text())
    return {"equity": START_EQUITY, "inception": INCEPTION, "trades": []}


def _save(led: dict) -> None:
    LEDGER.write_text(json.dumps(led, indent=1))


def _decide_for_entry(hist: pd.DataFrame, next_open: float) -> list[str]:
    """Which live-ready strategies actually fire for entry at `next_open`.

    Most strategies fully decide on the last close. GAPFILL is event-driven: its plan
    carries `requires_gap_down_pct` + `prev_close` and only TRADES if the real next open
    gaps down that far vs the prior close. We confirm that here against the actual open,
    exactly as the live runner must — without it GAPFILL would 'fire' every day."""
    fired = []
    for name in LIVE_READY:
        fn = _ALL.get(name)
        if not fn:
            continue
        try:
            plan = fn(hist)
        except Exception:
            continue
        if not plan:
            continue
        req = plan.get("requires_gap_down_pct")
        if req is not None:
            prev_close = float(plan.get("prev_close", hist["close"].iloc[-1]))
            gap = (next_open - prev_close) / prev_close
            if gap > -req:          # open did NOT gap down enough -> no GAPFILL trade
                continue
        fired.append(name)
    return fired


def run(rebuild: bool = False) -> dict:
    daily = _es_daily()
    led = _load()
    if rebuild:
        led = {"equity": START_EQUITY, "inception": INCEPTION, "trades": []}
    seen = {t["entry_day"] for t in led["trades"]}

    # For each day D (>= inception) that has a NEXT day with a real open+close, decide on D
    # and realize the trade on D+1. idx positions: decide from daily[:i+1], trade daily[i+1].
    idx = daily.index
    for i in range(len(daily) - 1):
        d_entry = str(idx[i + 1].date())
        if d_entry < INCEPTION or d_entry in seen:
            continue
        hist = daily.iloc[: i + 1]             # data THROUGH day D (the decision bar)
        if len(hist) < 205:
            continue
        nxt = daily.iloc[i + 1]
        entry, exit_ = float(nxt["open"]), float(nxt["close"])
        fired = _decide_for_entry(hist, entry)   # confirm event strats vs the real open
        if not fired:
            continue
        net = REALISTIC.net_pnl(entry, exit_, CONTRACTS, "long")
        led["equity"] += net
        led["trades"].append({
            "decide_day": str(idx[i].date()), "entry_day": d_entry,
            "entry": round(entry, 2), "exit": round(exit_, 2),
            "net_pnl": round(net, 2), "contracts": CONTRACTS, "fired": fired,
        })
    _save(led)
    return led


def report(led: dict) -> str:
    ts = led["trades"]
    n = len(ts)
    net = sum(t["net_pnl"] for t in ts)
    wins = sum(1 for t in ts if t["net_pnl"] > 0)
    wr = (100 * wins / n) if n else 0
    gl = abs(sum(t["net_pnl"] for t in ts if t["net_pnl"] < 0))
    gp = sum(t["net_pnl"] for t in ts if t["net_pnl"] > 0)
    pf = (gp / gl) if gl else (float("inf") if gp else 0)
    last = ts[-1] if ts else None
    lines = [f"🧪 <b>FUTURES FORWARD TEST</b> (real ES=F, realistic MES costs, {CONTRACTS} contract)"]
    lines.append(f"since {led.get('inception', INCEPTION)} · {n} trades · {wr:.0f}% win · "
                 f"PF {pf:.2f} · net ${net:+,.0f} · equity ${led['equity']:,.0f}")
    if last:
        lines.append(f"last: {last['entry_day']} {'/'.join(last['fired'])} "
                     f"${last['net_pnl']:+,.0f}")
    if n < 30:
        lines.append(f"⏳ {30 - n} more trades to a meaningful read (bar: NET PF>1.3 over ~30).")
    return "\n".join(lines)


def main(argv):
    led = run(rebuild="--rebuild" in argv)
    body = report(led)
    print(body.replace("<b>", "").replace("</b>", ""))
    if "--no-telegram" not in argv and load_settings and TelegramNotifier:
        try:
            s = load_settings()
            if s.telegram_token:
                TelegramNotifier(s.telegram_token, s.telegram_chat_id).send(body)
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
