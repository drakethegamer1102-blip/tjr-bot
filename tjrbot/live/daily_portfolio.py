"""LIVE daily portfolio — executes the evidence-gated (strategy, symbol) pairs on Alpaca PAPER.

Why this exists (2026-12-11): every validated edge in the repo was only being SIMULATED in
JSON ledgers, and the one live engine (REBOUND, SPY open->close) was silenced by a cron bug.
The re-validation in scripts/select_daily_portfolio.py showed the daily mean-reversion edges
pay mostly OVERNIGHT on ETFs, so the right execution is close->close:

    near today's close (T-10 min): compute each pair's signal on today's bar (live price as
    the close), then rebalance every symbol to the summed target of the pairs that fire.
    A lot opened today is closed at the next rebalance (1-day hold). A pair that fires
    again simply rolls (no round-trip cost: orders are NETTED per symbol).

Pairs come from live_daily_universe.json (written by the selection script — only pairs that
clear the pre-declared PF/N gate on full history AND 2021+).

Safety (never loosened):
  * PAPER ONLY — refuses to construct unless the broker is a paper account.
  * Per-lot notional slice (equity 15%, crypto 5%) and a hard 100% gross cap (no margin).
  * Protective stop: any lot down STOP_PCT (4%) intraday is sold immediately
    (worst case ~0.6% of equity per lot — well under the 3% risk_per_trade ceiling).
  * Circuit breaker: account down >= 3% on the day -> no new entries (exits still run).
  * Kill switch: env DAILY_LIVE_HALT=1 or file state/HALT -> flatten only, never enter.
  * Idempotent: one rebalance per (kind, day), recorded in the ledger before orders go out
    are reconciled against the broker's real position (the broker is the source of truth).
"""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from ..strategies import (crypto_daily, crypto_daily_v2, futures_daily, futures_daily_v2,
                          futures_daily_v3, stock_daily)

ROOT = Path(__file__).resolve().parents[2]
UNIVERSE = ROOT / "live_daily_universe.json"
LEDGER = ROOT / "live_daily_ledger.json"
HALT_FILE = ROOT / "state" / "HALT"

STRATEGIES = {**crypto_daily.REGISTRY, **crypto_daily_v2.REGISTRY, **futures_daily.REGISTRY,
              **futures_daily_v2.REGISTRY, **futures_daily_v3.REGISTRY, **stock_daily.REGISTRY}


@dataclass
class BookConfig:
    weight_equity: float = 0.15       # notional per equity lot, fraction of account equity
    weight_crypto: float = 0.05       # notional per crypto lot
    gross_cap: float = 1.00           # total book notional <= 100% equity (no margin)
    stop_pct: float = 0.04            # protective stop per lot
    daily_max_loss_pct: float = 0.03  # circuit breaker on new entries


def load_pairs(path: Path = UNIVERSE) -> list[dict]:
    return json.loads(path.read_text())["pairs"]


def is_halted() -> bool:
    return os.getenv("DAILY_LIVE_HALT", "").strip() in ("1", "true", "yes") or HALT_FILE.exists()


@dataclass
class Ledger:
    open_lots: list = field(default_factory=list)
    closed: list = field(default_factory=list)
    done: dict = field(default_factory=dict)      # "equity:2026-12-11" -> summary
    seq: int = 0                                  # lot counter (reports: "since last review")

    @classmethod
    def load(cls, path: Path = LEDGER) -> "Ledger":
        if path.exists():
            d = json.loads(path.read_text())
            return cls(d.get("open_lots", []), d.get("closed", []), d.get("done", {}),
                       d.get("seq", 0))
        return cls()

    def save(self, path: Path = LEDGER) -> None:
        path.write_text(json.dumps({"open_lots": self.open_lots, "closed": self.closed,
                                    "done": self.done, "seq": self.seq}, indent=1, default=str))

    def last_digest(self) -> dict:
        ds = [v for k, v in self.done.items() if k.startswith("digest:")]
        return ds[-1] if ds else {"closed_idx": 0, "seq": 0}   # insertion order = time order


def _round_qty(kind: str, qty: float) -> float:
    return float(math.floor(qty)) if kind == "equity" else math.floor(qty * 1e4) / 1e4


class DailyBook:
    """market adapter must provide:
         is_paper() -> bool, equity() -> float, last_equity() -> float,
         position_qty(symbol) -> float, latest_price(symbol, kind) -> float,
         daily_bars(symbol, kind) -> DataFrame (oldest->newest, LAST ROW = today, close=live),
         market_order(symbol, kind, qty_signed, coid) -> fill price (float)
    """

    def __init__(self, market, pairs: list[dict], ledger: Ledger, cfg: BookConfig | None = None,
                 log=print):
        if not market.is_paper():
            raise RuntimeError("DailyBook is PAPER-ONLY: refusing to run on a live account.")
        self.m, self.pairs, self.led = market, pairs, ledger
        self.cfg = cfg or BookConfig()
        self.log = log

    # ---------- signals ----------
    def firing(self, kind: str, bars: dict[str, pd.DataFrame]) -> list[dict]:
        out = []
        for p in self.pairs:
            if p["kind"] != kind or p["symbol"] not in bars:
                continue
            daily = bars[p["symbol"]]
            plan = STRATEGIES[p["strategy"]](daily)
            if plan and plan.get("requires_gap_down_pct") is None:
                out.append({**p, "note": plan.get("note", "")})
        return out

    # ---------- the once-a-day rebalance ----------
    def rebalance(self, kind: str, day: str) -> dict:
        key = f"{kind}:{day}"
        if key in self.led.done:
            return {"skip": f"{key} already done"}
        symbols = sorted({p["symbol"] for p in self.pairs if p["kind"] == kind})
        bars = {}
        for s in symbols:
            try:
                bars[s] = self.m.daily_bars(s, kind)
            except Exception as e:  # noqa: BLE001
                self.log(f"bars failed {s}: {e}")
        halted = is_halted()
        eq = self.m.equity()
        last = self.m.last_equity() or eq
        breaker = last > 0 and (eq - last) / last <= -self.cfg.daily_max_loss_pct
        fire = [] if (halted or breaker) else self.firing(kind, bars)

        w = self.cfg.weight_equity if kind == "equity" else self.cfg.weight_crypto
        # gross cap across the WHOLE book (other kind's open lots count too)
        other = sum(l["qty"] * l["entry"] for l in self.led.open_lots if l["kind"] != kind)
        budget = max(0.0, self.cfg.gross_cap * eq - other)
        scale = min(1.0, budget / (len(fire) * w * eq)) if fire else 1.0

        new_lots = []
        for p in fire:
            px = float(bars[p["symbol"]]["close"].iloc[-1])
            q = _round_qty(kind, w * scale * eq / px) if px > 0 else 0
            if q > 0:
                self.led.seq += 1
                new_lots.append({"seq": self.led.seq,
                                 "pair": f"{p['strategy']}@{p['symbol']}", "strategy": p["strategy"],
                                 "symbol": p["symbol"], "kind": kind, "qty": q, "entry_day": day,
                                 "note": p["note"]})
        # mark done FIRST so a crash mid-orders can never double-fire the day
        self.led.done[key] = {"fired": [l["pair"] for l in new_lots], "halted": halted,
                              "breaker": bool(breaker)}

        fills: dict[str, float] = {}
        for s in symbols:
            if s not in bars:
                continue  # no data -> don't touch this symbol (its open lots stay open)
            target = sum(l["qty"] for l in new_lots if l["symbol"] == s)
            have = self.m.position_qty(s)
            delta = round(target - have, 6)
            if abs(delta) > 1e-9:
                coid = f"dly-{s.replace('/', '')}-{day}-{kind[0]}"
                try:
                    fills[s] = self.m.market_order(s, kind, delta, coid)
                except Exception as e:  # noqa: BLE001
                    self.log(f"ORDER FAILED {s} {delta:+}: {e}")
                    # roll back lots we could not open; keep old lots open (still held)
                    new_lots = [l for l in new_lots if l["symbol"] != s]
                    continue
            if s not in fills:
                fills[s] = self.m.latest_price(s, kind)

        # close yesterday's lots of this kind at today's netted price
        still = []
        for lot in self.led.open_lots:
            if lot["kind"] == kind and lot["symbol"] in fills:
                self._close(lot, fills[lot["symbol"]], day, "next_close")
            else:
                still.append(lot)
        for l in new_lots:
            l["entry"] = round(fills[l["symbol"]], 4)
            still.append(l)
        self.led.open_lots = still
        self.led.done[key]["opened"] = len(new_lots)
        return self.led.done[key]

    # ---------- protective stop (call every minute while the market trades) ----------
    def check_stops(self, kind: str, day: str) -> list[str]:
        hit = []
        for lot in list(self.led.open_lots):
            if lot["kind"] != kind:
                continue
            px = self.m.latest_price(lot["symbol"], kind)
            if px and px <= lot["entry"] * (1 - self.cfg.stop_pct):
                coid = f"dly-stop-{lot['symbol'].replace('/', '')}-{day}-{len(self.led.closed)}"
                fill = self.m.market_order(lot["symbol"], kind, -lot["qty"], coid)
                self.led.open_lots.remove(lot)
                self._close(lot, fill, day, "stop")
                hit.append(lot["pair"])
        return hit

    def _close(self, lot: dict, px: float, day: str, why: str) -> None:
        pnl = (px - lot["entry"]) * lot["qty"]
        self.led.closed.append({**lot, "exit": round(px, 4), "exit_day": day, "why": why,
                                "pnl": round(pnl, 2),
                                "ret_pct": round((px / lot["entry"] - 1) * 100, 3)})


# ---------------- reporting ----------------
def _stats(trades: list[dict]) -> tuple[int, float, float, float]:
    n = len(trades)
    gw = sum(t["pnl"] for t in trades if t["pnl"] > 0)
    gl = -sum(t["pnl"] for t in trades if t["pnl"] < 0)
    pf = gw / gl if gl > 0 else (float("inf") if gw > 0 else 0.0)
    wr = sum(t["pnl"] > 0 for t in trades) / n * 100 if n else 0.0
    return n, wr, pf, gw - gl


def report(led: Ledger, day: str, equity: float | None = None,
           since: dict | None = None) -> str:
    """Telegram HTML: trades since the last review (= today's) per strategy, then all-time.
    `since` = led.last_digest() — so weekend/overnight crypto trades are never skipped."""
    since = since or {"closed_idx": 0, "seq": 0}
    lines = [f"📒 <b>LIVE DAILY BOOK</b> (Alpaca paper) — {day}"]
    if equity is not None:
        lines.append(f"Account equity ${equity:,.0f}")
    closed_today = led.closed[since["closed_idx"]:]
    opened_today = [l for l in led.open_lots + led.closed if l.get("seq", 0) > since["seq"]]
    lines.append("\n<b>Today's trades by strategy</b>")
    strats = sorted({t["strategy"] for t in closed_today + opened_today})
    if not strats:
        lines.append("• no signals today — no trades (cash is a position)")
    for st in strats:
        cl = [t for t in closed_today if t["strategy"] == st]
        op = [l for l in opened_today if l["strategy"] == st]
        net = sum(t["pnl"] for t in cl)
        parts = [f"<b>{st}</b>"]
        if cl:
            parts.append("closed " + ", ".join(
                f"{t['symbol']} {t['ret_pct']:+.2f}% (${t['pnl']:+,.0f}{' STOP' if t['why'] == 'stop' else ''})"
                for t in cl) + f" → net ${net:+,.0f}")
        if op:
            parts.append("opened " + ", ".join(f"{l['symbol']} {l['qty']:g}@{l['entry']:,.2f}"
                                               for l in op))
        lines.append("• " + " · ".join(parts))
    if closed_today:
        lines.append(f"Today realized: ${sum(t['pnl'] for t in closed_today):+,.0f}")
    lines.append("\n<b>All-time by strategy</b>")
    if not led.closed:
        lines.append("• (no closed trades yet)")
    for st in sorted({t["strategy"] for t in led.closed}):
        n, wr, pf, net = _stats([t for t in led.closed if t["strategy"] == st])
        pf_s = "∞" if pf == float("inf") else f"{pf:.2f}"
        lines.append(f"• {st}: {n}t · {wr:.0f}% win · PF {pf_s} · ${net:+,.0f}"
                     f"{'  ⚠️' if n >= 20 and pf < 0.9 else ''}")
    if led.open_lots:
        lines.append("Holding overnight: " + ", ".join(sorted({l["pair"] for l in led.open_lots})))
    if led.closed:
        n, wr, pf, net = _stats(led.closed)
        pf_s = "∞" if pf == float("inf") else f"{pf:.2f}"
        lines.append(f"<b>Book</b>: {n}t · {wr:.0f}% win · PF {pf_s} · ${net:+,.0f}")
    return "\n".join(lines)


def mark_digest(led: Ledger, day: str) -> None:
    led.done[f"digest:{day}"] = {"closed_idx": len(led.closed), "seq": led.seq}
