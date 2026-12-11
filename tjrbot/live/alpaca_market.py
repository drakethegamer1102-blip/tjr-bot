"""Alpaca adapter for DailyBook (paper). History from yfinance, today's bar + prices + orders
from Alpaca, so signals see today's live bar near the close."""

from __future__ import annotations

import time

import pandas as pd

YF = {"BTC/USD": "BTC-USD", "ETH/USD": "ETH-USD"}


class AlpacaMarket:
    def __init__(self, key: str, secret: str, paper: bool, feed: str = "iex"):
        from alpaca.data.historical import CryptoHistoricalDataClient, StockHistoricalDataClient
        from alpaca.trading.client import TradingClient
        self._paper = paper
        self.tc = TradingClient(key, secret, paper=paper)
        self.sd = StockHistoricalDataClient(key, secret)
        self.cd = CryptoHistoricalDataClient(key, secret)
        self.feed = feed

    # ---- account ----
    def is_paper(self) -> bool:
        return bool(self._paper)

    def equity(self) -> float:
        return float(self.tc.get_account().equity)

    def last_equity(self) -> float:
        a = self.tc.get_account()
        return float(a.last_equity or a.equity)

    def clock(self):
        return self.tc.get_clock()

    def position_qty(self, symbol: str) -> float:
        try:
            return float(self.tc.get_open_position(symbol.replace("/", "")).qty)
        except Exception:
            return 0.0

    # ---- prices ----
    def latest_price(self, symbol: str, kind: str) -> float:
        if kind == "crypto":
            from alpaca.data.requests import CryptoLatestTradeRequest
            t = self.cd.get_crypto_latest_trade(CryptoLatestTradeRequest(symbol_or_symbols=symbol))
            return float(t[symbol].price)
        from alpaca.data.requests import StockLatestTradeRequest
        t = self.sd.get_stock_latest_trade(StockLatestTradeRequest(symbol_or_symbols=symbol,
                                                                   feed=self.feed))
        return float(t[symbol].price)

    def daily_bars(self, symbol: str, kind: str) -> pd.DataFrame:
        import yfinance as yf
        df = yf.download(YF.get(symbol, symbol), period="2y", interval="1d", progress=False,
                         auto_adjust=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df = df.rename(columns=str.lower)[["open", "high", "low", "close"]].dropna()
        tz = "UTC" if kind == "crypto" else "America/New_York"
        today = pd.Timestamp.now(tz=tz).normalize().tz_localize(None)
        df.index = pd.DatetimeIndex(df.index).tz_localize(None).normalize()
        hist = df[df.index < today]
        px = self.latest_price(symbol, kind)
        if kind == "equity":
            from alpaca.data.requests import StockSnapshotRequest
            snap = self.sd.get_stock_snapshot(StockSnapshotRequest(symbol_or_symbols=symbol,
                                                                   feed=self.feed))[symbol]
            db = snap.daily_bar
            if db is None or pd.Timestamp(db.timestamp).tz_convert(tz).normalize().tz_localize(None) != today:
                raise RuntimeError(f"{symbol}: no live daily bar for today")
            o, h, l = float(db.open), float(db.high), float(db.low)
        else:
            if today not in df.index:
                raise RuntimeError(f"{symbol}: no live daily bar for today")
            r = df.loc[today]
            o, h, l = float(r["open"]), float(r["high"]), float(r["low"])
        row = pd.DataFrame({"open": [o], "high": [max(h, px)], "low": [min(l, px)], "close": [px]},
                           index=[today])
        return pd.concat([hist, row])

    # ---- orders ----
    def market_order(self, symbol: str, kind: str, qty_signed: float, coid: str) -> float:
        from alpaca.trading.enums import OrderSide, TimeInForce
        from alpaca.trading.requests import MarketOrderRequest
        side = OrderSide.BUY if qty_signed > 0 else OrderSide.SELL
        req = MarketOrderRequest(symbol=symbol, qty=abs(qty_signed), side=side,
                                 time_in_force=TimeInForce.GTC if kind == "crypto" else TimeInForce.DAY,
                                 client_order_id=coid)
        o = self.tc.submit_order(req)
        for _ in range(60):                       # wait up to ~60s for the fill price
            o = self.tc.get_order_by_id(o.id)
            if o.filled_avg_price and str(o.status).lower().endswith("filled"):
                return float(o.filled_avg_price)
            time.sleep(1)
        if o.filled_avg_price:
            return float(o.filled_avg_price)
        return self.latest_price(symbol, kind)
