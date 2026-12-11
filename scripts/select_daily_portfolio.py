"""Evidence gate for the LIVE (Alpaca paper) daily portfolio.

Backtests every daily strategy in the repo (stock / futures / crypto registries — all share
the decide(daily) -> plan interface with a next_open -> next_close long hold) on every
candidate Alpaca-tradable symbol, over max yfinance history, with realistic Alpaca costs.

Selection rule (pre-declared, NOT tuned to results):
  * full-history N >= 40 and PF >= 1.25
  * 2021+ era   N >= 15 and PF >= 1.10   (edge must still be alive)
  * net expectancy after costs > 0
Pairs that pass are written to live_daily_universe.json, which the live executor reads.

Costs: equities 2 bp/side slippage (Alpaca is commission-free); crypto 25 bp/side
(Alpaca tier-1 taker fee) + 5 bp slippage.

Usage:  PYTHONPATH=. python scripts/select_daily_portfolio.py [--write]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

from tjrbot.strategies import (crypto_daily, crypto_daily_v2, futures_daily,
                               futures_daily_v2, futures_daily_v3, stock_daily)

OUT = Path(__file__).resolve().parent.parent / "live_daily_universe.json"

EQUITY_SYMBOLS = ["SPY", "QQQ", "IWM", "DIA"]
CRYPTO_SYMBOLS = {"BTC-USD": "BTC/USD", "ETH-USD": "ETH/USD"}
EQ_COST = 0.0002
CRYPTO_COST = 0.0030

EQUITY_STRATS = {**stock_daily.REGISTRY, **futures_daily.REGISTRY,
                 **futures_daily_v2.REGISTRY, **futures_daily_v3.REGISTRY}
# exact duplicates of the stock-daily rules under futures names — test once
for _alias in ("TUESDAY", "DIPBUYER", "RSI2"):
    EQUITY_STRATS.pop(_alias)
CRYPTO_STRATS = {**crypto_daily.REGISTRY, **crypto_daily_v2.REGISTRY,
                 # equity mean-reversion edges also tested on crypto
                 "RSI2": futures_daily_v3.rsi2, "IBS": futures_daily_v3.ibs,
                 "BOLLREV": futures_daily_v3.bollrev}

# crypto trades 24/7, so open->close == close->close; test one mode only
MODES = {"equity": ("o2c", "c2c"), "crypto": ("c2c",)}
GATE = dict(n_full=40, pf_full=1.25, n_recent=15, pf_recent=1.10)
RECENT = "2021-01-01"


def fetch(sym: str) -> pd.DataFrame:
    import yfinance as yf
    df = yf.download(sym, period="max", interval="1d", progress=False, auto_adjust=True)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.rename(columns=str.lower)[["open", "high", "low", "close"]].dropna()
    return df[df.index >= "2000-01-01"]


def simulate(fn, daily: pd.DataFrame, cost: float, mode: str = "o2c"
             ) -> list[tuple[pd.Timestamp, float]]:
    """Return [(entry_day, pct_return_net)] for each trade.

    o2c: signal on day t's close -> buy day t+1 OPEN, sell day t+1 CLOSE (cash session only).
    c2c: signal on day t's close -> buy AT day t's CLOSE (MOC), sell day t+1 CLOSE
         (captures the overnight gap, where most equity mean-reversion pays).
    """
    out = []
    for t in range(200, len(daily) - 1):
        plan = fn(daily.iloc[: t + 1])
        if not plan:
            continue
        nxt = daily.iloc[t + 1]
        o, c = float(nxt["open"]), float(nxt["close"])
        gap = plan.get("requires_gap_down_pct")
        if gap is not None:
            if mode != "o2c" or not (o <= float(plan["prev_close"]) * (1 - gap)):
                continue  # gap-entry strategies only make sense at the open
        entry = o if mode == "o2c" else float(daily["close"].iloc[t])
        out.append((daily.index[t + 1], (c / entry - 1) - 2 * cost))
    return out


def stats(rets: list[float]) -> dict:
    n = len(rets)
    win = sum(r for r in rets if r > 0)
    loss = -sum(r for r in rets if r < 0)
    pf = (win / loss) if loss > 0 else (float("inf") if win > 0 else 0.0)
    return {"n": n, "pf": round(pf, 2), "win": round(sum(r > 0 for r in rets) / n * 100, 1) if n else 0,
            "exp_bp": round(sum(rets) / n * 1e4, 1) if n else 0.0}


def passes(full: dict, rec: dict) -> bool:
    return (full["n"] >= GATE["n_full"] and full["pf"] >= GATE["pf_full"]
            and rec["n"] >= GATE["n_recent"] and rec["pf"] >= GATE["pf_recent"]
            and full["exp_bp"] > 0)


def portfolio_check(selected: list[dict], weight_eq: float = 0.10,
                    weight_cr: float = 0.05) -> None:
    """Combined book: each pair gets a fixed notional slice; report since-2021 stats."""
    daily_pnl: dict = {}
    cache: dict = {}
    for p in selected:
        ysym = {v: k for k, v in CRYPTO_SYMBOLS.items()}.get(p["symbol"], p["symbol"])
        if ysym not in cache:
            cache[ysym] = fetch(ysym)
        strats = EQUITY_STRATS if p["kind"] == "equity" else CRYPTO_STRATS
        cost = EQ_COST if p["kind"] == "equity" else CRYPTO_COST
        w = weight_eq if p["kind"] == "equity" else weight_cr
        for d, r in simulate(strats[p["strategy"]], cache[ysym], cost, p["mode"]):
            if d >= pd.Timestamp(RECENT):
                daily_pnl[d.normalize()] = daily_pnl.get(d.normalize(), 0.0) + w * r
    if not daily_pnl:
        return
    ser = pd.Series(daily_pnl).sort_index()
    eq = (1 + ser).cumprod()
    dd = float((eq / eq.cummax() - 1).min())
    bdays = pd.bdate_range(ser.index.min(), ser.index.max())
    yrs = len(bdays) / 252
    print(f"PORTFOLIO since {RECENT}: CAGR {(eq.iloc[-1] ** (1 / yrs) - 1) * 100:.1f}% · "
          f"maxDD {dd * 100:.1f}% · traded on {len(ser) / len(bdays) * 100:.0f}% of weekdays · "
          f"day-PF {ser[ser > 0].sum() / -ser[ser < 0].sum():.2f}")


def main(argv) -> int:
    write = "--write" in argv
    rows, selected = [], []
    jobs = [(s, s, EQUITY_STRATS, EQ_COST, "equity") for s in EQUITY_SYMBOLS]
    jobs += [(y, a, CRYPTO_STRATS, CRYPTO_COST, "crypto") for y, a in CRYPTO_SYMBOLS.items()]
    for ysym, asym, strats, cost, kind in jobs:
        daily = fetch(ysym)
        for name, fn in strats.items():
            best = None
            for mode in MODES[kind]:
                tr = simulate(fn, daily, cost, mode)
                full = stats([r for _, r in tr])
                rec = stats([r for d, r in tr if d >= pd.Timestamp(RECENT)])
                ok = passes(full, rec)
                rows.append((asym, f"{name}/{mode}", full, rec, ok))
                if ok and (best is None or full["exp_bp"] > best["full"]["exp_bp"]):
                    best = {"strategy": name, "symbol": asym, "kind": kind, "mode": mode,
                            "full": full, "recent": rec}
            if best:
                selected.append(best)
    print(f"{'symbol':8} {'strategy':17} {'N':>5} {'PF':>5} {'win%':>5} {'bp':>6} | "
          f"{'N21':>4} {'PF21':>5} {'bp21':>6}  pass")
    for asym, name, f, r, ok in rows:
        print(f"{asym:8} {name:17} {f['n']:5} {f['pf']:5} {f['win']:5} {f['exp_bp']:6} | "
              f"{r['n']:4} {r['pf']:5} {r['exp_bp']:6}  {'YES' if ok else '-'}")
    print(f"\nselected {len(selected)} pairs")
    portfolio_check(selected)
    if write:
        OUT.write_text(json.dumps({"gate": GATE, "recent_from": RECENT,
                                   "generated": str(pd.Timestamp.now().date()),
                                   "pairs": selected}, indent=2))
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
