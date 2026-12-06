"""Broker-agnostic futures interface + a Tradovate adapter.

The live futures engine (futures_engine.py) talks only to this abstract interface, so the
specific broker is a pluggable detail. Alpaca CANNOT trade futures, so the existing
tjrbot.execution.alpaca_exec.Broker is NOT usable here — this is a separate seam.

To go live you implement `place_order` / `flatten` / `position` / `equity` against your
broker's real API. The Tradovate adapter below is scaffolded with the real REST shape but
leaves the authenticated HTTP calls as clearly-marked TODOs: it needs your Tradovate
credentials (username, password/API key, device id) which only you can provide, and it should
be exercised against Tradovate's DEMO environment first.

Nothing here places an order until a real adapter is wired AND the engine's two-key live gate
is satisfied (see futures_engine.py).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class FuturesPosition:
    symbol: str
    qty: int            # signed: + long, - short, 0 flat
    avg_price: float


@dataclass
class FuturesOrder:
    symbol: str          # e.g. "MES" (front month resolved by the adapter)
    side: str            # "buy" | "sell"
    qty: int             # contracts
    order_type: str = "market"
    limit_price: float | None = None
    client_order_id: str | None = None


class FuturesBroker(ABC):
    """Minimal surface the live engine needs. Keep it small and broker-neutral."""

    @abstractmethod
    def equity(self) -> float: ...

    @abstractmethod
    def position(self, symbol: str) -> FuturesPosition: ...

    @abstractmethod
    def place_order(self, order: FuturesOrder) -> str:
        """Submit an order; return the broker order id. MUST be idempotent on
        client_order_id (reject/ignore a duplicate) so a double-fired runner never
        double-enters."""

    @abstractmethod
    def flatten(self, symbol: str) -> str:
        """Close any open position in `symbol` at market."""

    @abstractmethod
    def front_month(self, root: str) -> str:
        """Resolve a root like 'MES' to the live front-month contract symbol."""


class PaperFuturesBroker(FuturesBroker):
    """In-memory paper broker for dry-running the engine end-to-end with no real account.
    Fills at the price you pass in (the engine supplies a live quote), tracks one position
    per symbol, and is fully idempotent on client_order_id. Use this until the Tradovate
    DEMO adapter is wired."""

    def __init__(self, start_equity: float = 50_000.0, *, log=print):
        self._eq = start_equity
        self._pos: dict[str, FuturesPosition] = {}
        self._seen_coids: set[str] = set()
        self.log = log

    def equity(self) -> float:
        return self._eq

    def position(self, symbol: str) -> FuturesPosition:
        return self._pos.get(symbol, FuturesPosition(symbol, 0, 0.0))

    def place_order(self, order: FuturesOrder) -> str:
        if order.client_order_id and order.client_order_id in self._seen_coids:
            return f"skip: duplicate {order.client_order_id} (idempotent)"
        if order.client_order_id:
            self._seen_coids.add(order.client_order_id)
        fill = order.limit_price or 0.0
        signed = order.qty if order.side == "buy" else -order.qty
        cur = self.position(order.symbol)
        self._pos[order.symbol] = FuturesPosition(order.symbol, cur.qty + signed, fill)
        self.log(f"[PAPER] {order.side} {order.qty} {order.symbol} @ {fill} "
                 f"(coid {order.client_order_id})")
        return f"paper-fill {order.side} {order.qty} {order.symbol}"

    def flatten(self, symbol: str) -> str:
        cur = self.position(symbol)
        if cur.qty == 0:
            return "skip: flat"
        self._pos[symbol] = FuturesPosition(symbol, 0, 0.0)
        self.log(f"[PAPER] flatten {symbol} ({cur.qty} contracts)")
        return f"paper-flatten {symbol}"

    def front_month(self, root: str) -> str:
        return root  # paper: trade the root directly


class TradovateBroker(FuturesBroker):
    """Tradovate REST adapter — SCAFFOLD. Fill in the authenticated calls against the DEMO
    base URL first (https://demo.tradovateapi.com/v1), then switch to live only after the
    engine's two-key gate and a successful demo run.

    Credentials come from the environment (never hard-code), e.g.:
      TRADOVATE_USERNAME, TRADOVATE_PASSWORD, TRADOVATE_API_KEY, TRADOVATE_DEVICE_ID,
      TRADOVATE_CID, TRADOVATE_SEC
    """

    DEMO_BASE = "https://demo.tradovateapi.com/v1"
    LIVE_BASE = "https://live.tradovateapi.com/v1"

    def __init__(self, *, demo: bool = True, log=print):
        self.base = self.DEMO_BASE if demo else self.LIVE_BASE
        self.demo = demo
        self.log = log
        self._token: str | None = None
        # NOTE: no network call in __init__; authenticate() is explicit so construction is safe.

    def authenticate(self) -> None:
        """TODO: POST {base}/auth/accessTokenRequest with creds from env; store self._token.
        Tradovate access tokens last ~24h; cache + renew. Left unimplemented until creds
        are available and we are testing against DEMO."""
        raise NotImplementedError(
            "TradovateBroker.authenticate: wire real auth against DEMO with env creds first.")

    def equity(self) -> float:
        raise NotImplementedError("TradovateBroker.equity: GET {base}/cashBalance/getcashbalancesnapshot")

    def position(self, symbol: str) -> FuturesPosition:
        raise NotImplementedError("TradovateBroker.position: GET {base}/position/list + /contract/item")

    def place_order(self, order: FuturesOrder) -> str:
        # TODO: POST {base}/order/placeorder with accountId, action (Buy/Sell), orderType,
        # symbol=front_month, orderQty, and a stable `clOrdId`=order.client_order_id for
        # idempotency. Return the Tradovate orderId.
        raise NotImplementedError("TradovateBroker.place_order: implement against DEMO, test, then live.")

    def flatten(self, symbol: str) -> str:
        raise NotImplementedError("TradovateBroker.flatten: liquidatePosition or offsetting market order.")

    def front_month(self, root: str) -> str:
        # TODO: GET {base}/contract/suggest?t=MES to resolve e.g. MESH6 (front month).
        raise NotImplementedError("TradovateBroker.front_month: resolve via /contract/suggest.")
