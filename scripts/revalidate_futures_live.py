#!/usr/bin/env python3
"""GO/NO-GO re-validation: do the futures-daily strategies survive REAL MES costs?

Runs every futures-daily strategy over full real ES=F history with the next_open->next_close
fill model, but prices each trade through tjrbot.live.mes_costs (tick rounding + commission +
exchange/NFA fees + slippage) instead of the frictionless `points * $5 * contracts` the paper
ledger used. Prints gross vs NET PF/expectancy so you can see exactly how much the edge pays
away to costs, and which strategies still clear the live bar (NET PF > 1.3, adequate N).

Usage:
    python scripts/revalidate_futures_live.py                # realistic costs, 1 contract
    python scripts/revalidate_futures_live.py --conservative # worst-case slippage/commission
    python scripts/revalidate_futures_live.py --contracts 2
"""
from __future__ import annotations

import sys

import pandas as pd

from tjrbot.strategies.futures_daily import REGISTRY as _R1
from tjrbot.strategies.futures_daily_v2 import REGISTRY as _R2
from tjrbot.strategies.futures_daily_v3 import REGISTRY as _R3
from tjrbot.live.mes_costs import REALISTIC, CONSERVATIVE, MES_POINT_VALUE

REGISTRY = {**_R1, **_R2, **_R3}


def fetch() -> pd.DataFrame:
    import yfinance as yf
    df = yf.download("ES=F", period="max", interval="1d", progress=False, auto_adjust=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df.rename(columns=str.lower)[["open", "high", "low", "close"]].dropna()


def simulate(decide, daily: pd.DataFrame, costs, contracts: int):
    """Walk history; return (gross_pnls, net_pnls) lists of per-trade $ P&L."""
    gross, net, days = [], [], []
    idx = daily.index
    for t in range(len(daily) - 2):
        window = daily.iloc[: t + 1]
        try:
            plan = decide(window)
        except Exception:
            continue
        if not plan:
            continue
        nxt = daily.iloc[t + 1]
        entry = float(nxt["open"])
        gap_req = plan.get("requires_gap_down_pct")
        if gap_req is not None:
            prev_close = float(plan.get("prev_close", daily["close"].iloc[t]))
            if not (entry <= prev_close * (1 - gap_req)):
                continue
        exit_ = (float(daily.iloc[t + 2]["close"]) if plan.get("exit") == "next_next_close"
                 and t + 2 < len(daily) else float(nxt["close"]))
        side = plan.get("side", "long")
        pts = (exit_ - entry) if side == "long" else (entry - exit_)
        gross.append(pts * MES_POINT_VALUE * contracts)
        net.append(costs.net_pnl(entry, exit_, contracts, side))
        days.append(str(idx[t + 1].date()))
    return gross, net, days


def stats(pnls):
    n = len(pnls)
    if not n:
        return dict(n=0, win=0, pf=0, exp=0, net=0)
    wins = [p for p in pnls if p > 0]
    gl = abs(sum(p for p in pnls if p < 0))
    gp = sum(wins)
    return dict(n=n, win=100 * len(wins) / n, pf=(gp / gl if gl else float("inf")),
                exp=sum(pnls) / n, net=sum(pnls))


def main(argv):
    costs = CONSERVATIVE if "--conservative" in argv else REALISTIC
    contracts = int(argv[argv.index("--contracts") + 1]) if "--contracts" in argv else 1
    label = "CONSERVATIVE (worst-case)" if costs is CONSERVATIVE else "REALISTIC"
    daily = fetch()
    rt = costs.round_turn_cost(contracts)
    print(f"=== MES live-cost re-validation · {label} · {contracts} contract(s) ===")
    print(f"ES=F {len(daily)} bars {daily.index[0].date()}..{daily.index[-1].date()} | "
          f"round-turn cost ${rt:.2f}/trade\n")
    print(f"{'strategy':14s} {'N':>4s} {'win%':>5s} {'grossPF':>7s} {'NETpf':>6s} "
          f"{'net$exp':>8s} {'NET$total':>11s}  verdict")
    rows = []
    for name, fn in REGISTRY.items():
        g, n_, days = simulate(fn, daily, costs, contracts)
        G, N = stats(g), stats(n_)
        rec = stats([p for p, d in zip(n_, days) if d >= "2021-01-01"])
        live_ok = N["pf"] > 1.3 and rec["pf"] > 1.15 and N["n"] >= 30
        verdict = "✅ LIVE" if live_ok else ("marginal" if N["pf"] > 1.1 else "❌ no")
        rows.append((N["net"], name))
        gpf = "inf" if G["pf"] == float("inf") else f"{G['pf']:.2f}"
        npf = "inf" if N["pf"] == float("inf") else f"{N['pf']:.2f}"
        print(f"{name:14s} {N['n']:>4d} {N['win']:>4.0f}% {gpf:>7s} {npf:>6s} "
              f"${N['exp']:>6.0f} ${N['net']:>10,.0f}  {verdict}  (2021+ PF {rec['pf']:.2f})")
    print(f"\n  combined NET: ${sum(r[0] for r in rows):+,.0f}")
    print("  LIVE bar = NET PF>1.3 AND 2021+ PF>1.15 AND N>=30.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
