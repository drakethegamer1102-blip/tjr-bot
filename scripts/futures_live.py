#!/usr/bin/env python3
"""Runner for the live FUTURES engine (MES). Daily state machine like rebound_live.py.

    python scripts/futures_live.py --open     # near 09:30 ET: enter if a live-ready strat fires
    python scripts/futures_live.py --close     # near 16:00 ET: flatten the 1-day hold
    python scripts/futures_live.py --status     # print state, place no orders

SAFETY: trades PAPER (PaperFuturesBroker) unless BOTH cfg.live is set AND
FUTURES_LIVE_CONFIRM=I_UNDERSTAND. Even then it needs a wired real FuturesBroker (the
Tradovate adapter is a scaffold until you fill in its authenticated calls against DEMO).
Data is real ES=F daily bars (yfinance) as an MES price proxy until the broker feed is wired.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timezone

import pandas as pd

from tjrbot.live.futures_engine import FuturesLiveEngine, FuturesLiveConfig
from tjrbot.live.futures_broker import PaperFuturesBroker

try:
    from tjrbot.notify.telegram import TelegramNotifier
    from tjrbot.config import load_settings
except Exception:
    TelegramNotifier = None
    load_settings = None


def _es_daily() -> pd.DataFrame:
    import yfinance as yf
    df = yf.download("ES=F", period="2y", interval="1d", progress=False, auto_adjust=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df.rename(columns=str.lower)[["open", "high", "low", "close"]].dropna()


def main(argv: list[str]) -> int:
    mode = next((a for a in argv if a in ("--open", "--close", "--status")), "--status")

    daily = _es_daily()
    live_price = float(daily["close"].iloc[-1]) if len(daily) else 0.0

    # PAPER broker until a real FuturesBroker (Tradovate DEMO) is wired + proven.
    broker = PaperFuturesBroker(start_equity=50_000.0)
    cfg = FuturesLiveConfig(contracts=1, live=False)   # live stays False until the two-key gate
    eng = FuturesLiveEngine(broker, _es_daily, cfg)

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    start_eq = broker.equity()

    if mode == "--open":
        msg = eng.open_if_signal(today, live_price, start_eq)
    elif mode == "--close":
        msg = eng.flatten_for_exit()
    else:
        pos = broker.position(broker.front_month("MES"))
        msg = f"status: equity ${broker.equity():,.0f} · MES qty {pos.qty} · strategies {cfg.strategies}"

    gate = "LIVE" if (cfg.live and os.getenv("FUTURES_LIVE_CONFIRM", "").strip() == "I_UNDERSTAND") else "PAPER"
    line = f"📉 FUTURES-LIVE [{gate}] {mode[2:]}: {msg}"
    print(line)
    if load_settings and TelegramNotifier and mode != "--status":
        try:
            s = load_settings()
            if s.telegram_token:
                TelegramNotifier(s.telegram_token, s.telegram_chat_id).send(line)
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
