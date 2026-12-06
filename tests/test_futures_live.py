"""Tests for the live futures engine, broker interface, and MES cost model."""
import os

import pandas as pd
import pytest

from tjrbot.live.mes_costs import REALISTIC, CONSERVATIVE, MES_POINT_VALUE
from tjrbot.live.futures_broker import PaperFuturesBroker, FuturesOrder
from tjrbot.live.futures_engine import FuturesLiveEngine, FuturesLiveConfig, LIVE_READY, _live_allowed


# ---------- cost model ----------
def test_cost_model_subtracts_frictions():
    # 4-point winner on 1 MES = $20 gross; net must be less by the round-turn cost.
    gross = 4 * MES_POINT_VALUE
    net = REALISTIC.net_pnl(entry=5000.0, exit_=5004.0, contracts=1, side="long")
    assert net < gross
    assert abs((gross - net) - REALISTIC.round_turn_cost(1)) < 1e-6

def test_cost_model_rounds_to_tick():
    # entry/exit snapped to 0.25 grid: 5000.10 -> 5000.00, 5004.20 -> 5004.25 => 4.25 pts
    net = REALISTIC.net_pnl(5000.10, 5004.20, 1, "long")
    expected = 4.25 * MES_POINT_VALUE - REALISTIC.round_turn_cost(1)
    assert abs(net - expected) < 1e-6

def test_conservative_costs_more():
    assert CONSERVATIVE.round_turn_cost(1) > REALISTIC.round_turn_cost(1)

def test_short_side_pnl():
    net = REALISTIC.net_pnl(entry=5004.0, exit_=5000.0, contracts=1, side="short")
    assert net > 0  # price fell, short profits


# ---------- paper broker idempotency ----------
def test_paper_broker_idempotent_on_coid():
    b = PaperFuturesBroker(log=lambda *a: None)
    o = FuturesOrder("MES", "buy", 1, limit_price=5000.0, client_order_id="x-1")
    b.place_order(o)
    assert b.position("MES").qty == 1
    b.place_order(o)                      # duplicate coid -> ignored
    assert b.position("MES").qty == 1     # not doubled

def test_paper_broker_flatten():
    b = PaperFuturesBroker(log=lambda *a: None)
    b.place_order(FuturesOrder("MES", "buy", 2, limit_price=5000.0, client_order_id="x-2"))
    b.flatten("MES")
    assert b.position("MES").qty == 0


# ---------- two-key live gate ----------
def test_live_gate_requires_both_keys(monkeypatch):
    monkeypatch.delenv("FUTURES_LIVE_CONFIRM", raising=False)
    assert _live_allowed(FuturesLiveConfig(live=True)) is False     # env missing
    assert _live_allowed(FuturesLiveConfig(live=False)) is False    # flag off
    monkeypatch.setenv("FUTURES_LIVE_CONFIRM", "I_UNDERSTAND")
    assert _live_allowed(FuturesLiveConfig(live=False)) is False    # still need flag
    assert _live_allowed(FuturesLiveConfig(live=True)) is True      # both keys

def test_excluded_strategies_not_in_default_set():
    cfg = FuturesLiveConfig()
    assert "DAYBREAK" not in cfg.strategies
    assert "TUESDAY" not in cfg.strategies
    assert set(cfg.strategies) == set(LIVE_READY)


# ---------- engine paper flow ----------
def _synthetic_daily(n=260, start=4000.0):
    # build a gently rising series so SMA gates are satisfiable; enough bars for 200d SMA
    idx = pd.date_range("2024-01-01", periods=n, freq="B")
    closes = [start + i * 0.5 for i in range(n)]
    return pd.DataFrame({"open": closes, "high": [c + 2 for c in closes],
                         "low": [c - 2 for c in closes], "close": closes}, index=idx)

def test_engine_paper_never_errors_and_places_no_live_order(monkeypatch):
    monkeypatch.delenv("FUTURES_LIVE_CONFIRM", raising=False)
    b = PaperFuturesBroker(log=lambda *a: None)
    daily = _synthetic_daily()
    eng = FuturesLiveEngine(b, lambda: daily, FuturesLiveConfig(live=True), log=lambda *a: None)
    # live=True but env missing -> gate closed -> paper path, no exception
    msg = eng.open_if_signal("2026-12-06", live_price=float(daily["close"].iloc[-1]), start_eq=50_000.0)
    assert isinstance(msg, str)

def test_gapfill_requires_real_gap_down():
    """Regression: GAPFILL returns a plan every day (it defers the gap check to the open).
    The forward-test must confirm the plan's requires_gap_down_pct against the REAL next
    open, or GAPFILL 'fires' 100% of days. See scripts/futures_forward_test._decide_for_entry."""
    import scripts.futures_forward_test as F
    daily = _synthetic_daily(n=260)          # gently RISING -> opens never gap down
    hist = daily.iloc[:-1]
    flat_open = float(daily["open"].iloc[-1])
    assert "GAPFILL" not in F._decide_for_entry(hist, flat_open)   # no gap -> no fire
    prev_close = float(hist["close"].iloc[-1])
    gapped_open = prev_close * 0.99          # -1% gap down -> GAPFILL should fire
    assert "GAPFILL" in F._decide_for_entry(hist, gapped_open)

def test_engine_insufficient_data_skips():
    b = PaperFuturesBroker(log=lambda *a: None)
    short = _synthetic_daily(n=50)
    eng = FuturesLiveEngine(b, lambda: short, FuturesLiveConfig(), log=lambda *a: None)
    msg = eng.open_if_signal("2026-12-06", live_price=4000.0, start_eq=50_000.0)
    assert "insufficient" in msg
