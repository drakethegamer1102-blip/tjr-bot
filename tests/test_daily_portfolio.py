import pandas as pd
import pytest

from tjrbot.live import daily_portfolio as dp
from tjrbot.live.daily_portfolio import BookConfig, DailyBook, Ledger, mark_digest, report


class FakeMarket:
    def __init__(self, bars, paper=True, equity=100_000.0, last_equity=None):
        self.bars, self.paper = bars, paper
        self.eq, self.last = equity, last_equity or equity
        self.pos: dict[str, float] = {}
        self.orders: list[tuple] = []
        self.px_override: dict[str, float] = {}

    def is_paper(self): return self.paper
    def equity(self): return self.eq
    def last_equity(self): return self.last
    def position_qty(self, s): return self.pos.get(s, 0.0)

    def latest_price(self, s, kind):
        return self.px_override.get(s, float(self.bars[s]["close"].iloc[-1]))

    def daily_bars(self, s, kind): return self.bars[s]

    def market_order(self, s, kind, q, coid):
        self.orders.append((s, q, coid))
        self.pos[s] = self.pos.get(s, 0.0) + q
        return self.latest_price(s, kind)


def _bars(closes, lows=None, highs=None):
    idx = pd.bdate_range("2024-01-01", periods=len(closes))
    c = pd.Series(closes, index=idx, dtype=float)
    return pd.DataFrame({"open": c, "high": highs if highs is not None else c + 1,
                         "low": lows if lows is not None else c - 1, "close": c})


def _ibs_firing_bars():
    # last bar closes at its low -> IBS = 0 (< 0.2) fires
    closes = [100 + i * 0.1 for i in range(250)]
    b = _bars(closes)
    b.iloc[-1, b.columns.get_loc("low")] = b["close"].iloc[-1]
    return b


PAIRS = [{"strategy": "IBS", "symbol": "SPY", "kind": "equity", "mode": "c2c"},
         {"strategy": "REBOUND", "symbol": "SPY", "kind": "equity", "mode": "c2c"}]


def test_refuses_live_account():
    with pytest.raises(RuntimeError):
        DailyBook(FakeMarket({}, paper=False), PAIRS, Ledger())


def test_enters_sized_slice_and_is_idempotent(monkeypatch):
    monkeypatch.setattr(dp, "is_halted", lambda: False)
    m = FakeMarket({"SPY": _ibs_firing_bars()})
    led = Ledger()
    book = DailyBook(m, PAIRS, led, BookConfig(weight_equity=0.15))
    res = book.rebalance("equity", "2024-12-20")
    assert res["fired"] == ["IBS@SPY"]
    px = float(m.bars["SPY"]["close"].iloc[-1])
    assert m.pos["SPY"] == int(0.15 * 100_000 / px)
    assert book.rebalance("equity", "2024-12-20") == {"skip": "equity:2024-12-20 already done"}
    assert len(m.orders) == 1


def test_next_day_exit_books_pnl_and_netting(monkeypatch):
    monkeypatch.setattr(dp, "is_halted", lambda: False)
    m = FakeMarket({"SPY": _ibs_firing_bars()})
    led = Ledger()
    book = DailyBook(m, PAIRS, led)
    book.rebalance("equity", "d1")
    qty = m.pos["SPY"]
    # day 2: no signal (strong close at the high), price +1%
    b = m.bars["SPY"].copy()
    nxt = b["close"].iloc[-1] * 1.01
    b.loc[b.index[-1] + pd.offsets.BDay(1)] = [nxt, nxt, nxt - 2, nxt]
    m.bars["SPY"] = b
    book.rebalance("equity", "d2")
    assert m.pos["SPY"] == 0
    assert len(led.closed) == 1 and led.closed[0]["pnl"] == pytest.approx((nxt - b["close"].iloc[-2]) * qty, rel=1e-6)
    assert not led.open_lots


def test_gross_cap_scales_down(monkeypatch):
    monkeypatch.setattr(dp, "is_halted", lambda: False)
    bars = _ibs_firing_bars()
    m = FakeMarket({"SPY": bars, "QQQ": bars.copy()})
    pairs = [{"strategy": "IBS", "symbol": s, "kind": "equity"} for s in ("SPY", "QQQ")]
    DailyBook(m, pairs, Ledger(), BookConfig(weight_equity=0.8, gross_cap=1.0)).rebalance("equity", "d")
    px = float(bars["close"].iloc[-1])
    assert (m.pos["SPY"] + m.pos["QQQ"]) * px <= 100_000


def test_circuit_breaker_and_halt_block_entries(monkeypatch):
    monkeypatch.setattr(dp, "is_halted", lambda: False)
    m = FakeMarket({"SPY": _ibs_firing_bars()}, equity=96_000, last_equity=100_000)
    res = DailyBook(m, PAIRS, Ledger()).rebalance("equity", "d")
    assert res["breaker"] and res["fired"] == [] and not m.orders
    monkeypatch.setattr(dp, "is_halted", lambda: True)
    m2 = FakeMarket({"SPY": _ibs_firing_bars()})
    m2.pos["SPY"] = 10  # halted -> flatten what is held
    res2 = DailyBook(m2, PAIRS, Ledger()).rebalance("equity", "d")
    assert res2["halted"] and m2.pos["SPY"] == 0


def test_stop_closes_losing_lot(monkeypatch):
    monkeypatch.setattr(dp, "is_halted", lambda: False)
    m = FakeMarket({"SPY": _ibs_firing_bars()})
    led = Ledger()
    book = DailyBook(m, PAIRS, led, BookConfig(stop_pct=0.04))
    book.rebalance("equity", "d1")
    entry = led.open_lots[0]["entry"]
    m.px_override["SPY"] = entry * 0.95
    assert book.check_stops("equity", "d2") == ["IBS@SPY"]
    assert m.pos["SPY"] == 0 and led.closed[0]["why"] == "stop"


def test_missing_bars_leaves_symbol_untouched(monkeypatch):
    monkeypatch.setattr(dp, "is_halted", lambda: False)

    class Broken(FakeMarket):
        def daily_bars(self, s, kind):
            raise RuntimeError("feed down")
    m = Broken({"SPY": _ibs_firing_bars()})
    m.pos["SPY"] = 5
    DailyBook(m, PAIRS, Ledger()).rebalance("equity", "d")
    assert m.pos["SPY"] == 5 and not m.orders


def test_report_has_today_section_per_strategy(monkeypatch):
    monkeypatch.setattr(dp, "is_halted", lambda: False)
    m = FakeMarket({"SPY": _ibs_firing_bars()})
    led = Ledger()
    DailyBook(m, PAIRS, led).rebalance("equity", "d1")
    txt = report(led, "d1", 100_000, led.last_digest())
    assert "Today's trades by strategy" in txt and "IBS" in txt and "opened SPY" in txt
    mark_digest(led, "d1")
    txt2 = report(led, "d2", 100_000, led.last_digest())
    assert "no signals today" in txt2
