"""Realistic MES (Micro E-mini S&P 500) trade economics — the real-cost layer the paper
SPY×10 proxy never modeled.

The paper ledger computed pnl as `points * $5 * contracts` with ZERO frictions. Live, every
trade pays: the bid/ask spread crossed on entry AND exit (slippage), per-contract commission,
and exchange/NFA/clearing fees. On a 1-day-hold daily strategy these frictions are small per
trade but compound across hundreds of trades — they are exactly what separates "great on paper"
from "edge survives live." This module makes a trade's pnl honest.

MES contract spec (CME):
  * $5.00 per index point, tick = 0.25 point = $1.25/tick.
  * Typical bid/ask spread in RTH = 1 tick (0.25). We model crossing HALF the spread on each
    side by default (marketable entry takes the far side ≈ 1 tick total round turn), but the
    conservative preset assumes a full tick of adverse slippage per side.

Fees (retail, per side, per contract — round-turn = 2×):
  * Commission ≈ $0.35–0.85 depending on broker; default $0.35 (Tradovate member) + we add
    exchange+NFA+clearing ≈ $0.37. Default all-in ≈ $0.72/side → ~$1.44 round turn/contract.
"""

from __future__ import annotations

from dataclasses import dataclass


MES_POINT_VALUE = 5.0          # $ per index point
MES_TICK = 0.25                # minimum price increment (points)
MES_TICK_VALUE = 1.25          # $ per tick (MES_TICK * MES_POINT_VALUE)


@dataclass
class MESCosts:
    """Per-side, per-contract frictions. Round turn applies each twice (entry + exit)."""
    commission_per_side: float = 0.35      # broker commission (Tradovate member pricing)
    exch_fees_per_side: float = 0.37       # CME + NFA + clearing, per side per contract
    slippage_ticks_per_side: float = 1.0   # adverse fill vs the printed price, in ticks

    def round_turn_cost(self, contracts: int) -> float:
        """Total $ cost for entering AND exiting `contracts` MES contracts."""
        per_side = (self.commission_per_side + self.exch_fees_per_side
                    + self.slippage_ticks_per_side * MES_TICK_VALUE)
        return per_side * 2.0 * contracts

    def net_pnl(self, entry: float, exit_: float, contracts: int, side: str = "long") -> float:
        """Realistic net $ P&L for a round-turn trade, costs included.

        Points are rounded to the MES tick grid (you cannot fill between ticks), gross P&L is
        valued at $5/point/contract, then all round-turn frictions are subtracted.
        """
        e = round(entry / MES_TICK) * MES_TICK
        x = round(exit_ / MES_TICK) * MES_TICK
        pts = (x - e) if side == "long" else (e - x)
        gross = pts * MES_POINT_VALUE * contracts
        return gross - self.round_turn_cost(contracts)


# Preset models for the go/no-go re-validation.
REALISTIC = MESCosts()                                   # default retail live conditions
CONSERVATIVE = MESCosts(commission_per_side=0.85,        # pricier broker tier
                        exch_fees_per_side=0.37,
                        slippage_ticks_per_side=2.0)     # 2-tick adverse fill per side
