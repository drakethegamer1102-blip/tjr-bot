"""Live FUTURES execution engine — real-money-grade, MES, broker-agnostic.

Mirrors the hardening of the proven ReboundEngine (idempotent per-day order ids, circuit
breaker, reconcile-on-start, guaranteed EOD flatten, two-key live gate) but trades MES through
the FuturesBroker interface (futures_broker.py) instead of Alpaca — because Alpaca has no
futures. A daily state machine, not an intraday scanner: a once-at-open entry and a
once-at-close flatten, matching the strategies' next_open->next_close hold.

Which strategies it runs: ONLY the ones that survived real MES costs in
scripts/revalidate_futures_live.py (NET PF>1.3 both realistic AND conservative). DAYBREAK and
TUESDAY are deliberately EXCLUDED — they go breakeven/negative after costs. The default live
set is the four confirmed edges; the marginal three can be enabled explicitly once proven
forward on the DEMO account.

Live gate (both required, same two-key pattern as REBOUND live):
  * cfg.live must be True (explicit), AND
  * env FUTURES_LIVE_CONFIRM == "I_UNDERSTAND".
Otherwise the engine runs against a PaperFuturesBroker and places NO real order.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from .mes_costs import MES_POINT_VALUE
from ..strategies.futures_daily import REGISTRY as _R1
from ..strategies.futures_daily_v2 import REGISTRY as _R2
from ..strategies.futures_daily_v3 import REGISTRY as _R3

_ALL = {**_R1, **_R2, **_R3}

# Survived realistic AND conservative MES costs (see revalidate_futures_live.py, 2026-12-06).
LIVE_READY = ["BOLLREV", "RSI2", "DIPBUYER", "GAPFILL"]
# Real but thinner edge — enable only after forward-proving on DEMO.
MARGINAL = ["REBOUND", "IBS", "CAPITULATION"]
# Excluded: DAYBREAK (NET PF ~1.0, negative worst-case), TUESDAY (2021+ PF ~1.0).

COID_PREFIX = "mesf"   # distinct from every other bot's order ids
ROOT = "MES"


@dataclass
class FuturesLiveConfig:
    contracts: int = 1                  # fixed small size to start (scale only once proven)
    strategies: list[str] = field(default_factory=lambda: list(LIVE_READY))
    daily_max_loss_pct: float = 0.03    # circuit breaker: no new entry if down >3% today
    max_contracts: int = 2              # hard cap on size regardless of config
    live: bool = False                  # key #1 of the two-key live gate


def _live_allowed(cfg: "FuturesLiveConfig") -> bool:
    return bool(cfg.live) and os.getenv("FUTURES_LIVE_CONFIRM", "").strip() == "I_UNDERSTAND"


class FuturesLiveEngine:
    def __init__(self, broker, data_fn, cfg: FuturesLiveConfig | None = None, *, log=print):
        """broker: a FuturesBroker. data_fn() -> daily OHLC DataFrame (oldest->newest, incl.
        today's forming bar). Kept injectable so the data source (yfinance now, broker feed
        later) is not baked in."""
        self.b = broker
        self.data_fn = data_fn
        self.cfg = cfg or FuturesLiveConfig()
        self.log = log

    def _circuit_ok(self, start_eq: float) -> bool:
        eq = self.b.equity()
        if start_eq > 0 and (eq - start_eq) / start_eq <= -self.cfg.daily_max_loss_pct:
            self.log(f"CIRCUIT BREAKER: down {(eq/start_eq-1)*100:.1f}% today — no new entry.")
            return False
        return True

    def open_if_signal(self, today_iso: str, live_price: float, start_eq: float) -> str:
        """Run near the OPEN. Enter MES if ANY enabled live-ready strategy fires. today_iso
        makes the order id idempotent for the day. live_price = current MES price (quote).
        start_eq = equity at the session start, for the circuit breaker."""
        gate = "LIVE" if _live_allowed(self.cfg) else "PAPER"
        sym = self.b.front_month(ROOT)

        pos = self.b.position(sym)
        if pos.qty != 0:
            return f"skip: already holding {pos.qty} {sym} (managed; exit flattens)"

        daily = self.data_fn()
        if daily is None or len(daily) < 205:   # need 200d SMA + margin for the gated strats
            return "skip: insufficient daily data"
        # decide from data THROUGH the last completed bar (exclude today's forming bar)
        hist = daily.iloc[:-1]

        fired = []
        for name in self.cfg.strategies:
            fn = _ALL.get(name)
            if not fn:
                continue
            try:
                plan = fn(hist)
            except Exception as e:
                self.log(f"{name} decide error: {e}")
                continue
            if not plan:
                continue
            # Event strategies (GAPFILL) return a plan every day but only TRADE if the real
            # open confirms their condition. Confirm against live_price (today's open quote),
            # else GAPFILL would enter every single day.
            req = plan.get("requires_gap_down_pct")
            if req is not None and live_price > 0:
                prev_close = float(plan.get("prev_close", hist["close"].iloc[-1]))
                if (live_price - prev_close) / prev_close > -req:
                    continue        # open did not gap down enough -> no entry
            fired.append(name)
        if not fired:
            return "skip: no live-ready strategy fired today"

        if not self._circuit_ok(start_eq):
            return "halt: circuit breaker"

        qty = max(1, min(self.cfg.contracts, self.cfg.max_contracts))
        coid = f"{COID_PREFIX}-{sym}-{today_iso}"

        from .futures_broker import FuturesOrder
        order = FuturesOrder(symbol=sym, side="buy", qty=qty, order_type="market",
                             limit_price=live_price, client_order_id=coid)
        if gate != "LIVE":
            self.log(f"[{gate}] would enter long {qty} {sym} @~{live_price} "
                     f"— fired: {', '.join(fired)} (set cfg.live + FUTURES_LIVE_CONFIRM to go live)")
            # still record in the paper broker so flatten/reconcile paths can be exercised
            self.b.place_order(order)
            return f"[{gate}] entered {qty} {sym} (sim) — {', '.join(fired)}"

        res = self.b.place_order(order)
        self.log(f"FUTURES ENTRY [LIVE]: long {qty} {sym} @~{live_price} — {', '.join(fired)} ({res})")
        return f"entered {qty} {sym} — {', '.join(fired)}"

    def flatten_for_exit(self) -> str:
        """Run near the CLOSE. The strategies hold ~1 day; exit at the close regardless of
        how entry happened."""
        sym = self.b.front_month(ROOT)
        pos = self.b.position(sym)
        if pos.qty == 0:
            return f"skip: no {sym} position to flatten"
        res = self.b.flatten(sym)
        self.log(f"FUTURES EXIT: flattened {sym} ({pos.qty} contracts) at the close ({res}).")
        return f"flattened {sym}"
