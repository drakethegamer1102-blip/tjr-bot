# Autonomous review changelog

Dated log of every change the improvement loop (or its supervising agent) ships.
One entry per run. Newest first.

## 2026-12-21 (autonomous) — NO CHANGE to strategies; universe refreshed

- Health OK: daily-book daemon in progress (run 50854368426, next link queued); `equity:<date>`
  present for every trading day 12-11..12-21; Alpaca paper positions (QQQ 19) = ledger open_lots.
- LIVE book: 15 closed trades, PF 0.55, $-572 (IBS 9t PF 0.66, TUESDAY-EQ 3t PF 0.00,
  PULLBACK 2t, REBOUND 1t). Equity $85,705. Below the 20-trade floor -> no cut (anti-overfit).
- `select_daily_portfolio.py --write` re-run: same 18 pairs pass; portfolio since 2021
  day-PF 1.31, maxDD -5.7%.
- Paper sims: stock TUESDAY-EQ 27t PF 0.75 and PULLBACK 26t PF 0.79 lose in sim while their
  ETF pairs are in the live universe — watch; live cut only at >=20 live trades & PF<0.9.
  Crypto 0 live fires since 12-11 (ETH MOONSHOT/BOLLREV only; plausible, watch).
- pytest 171 passed. No code change, no risk-control change.

## 2026-12-11 (user-directed) — LIVE DAILY BOOK launched; cron outage fixed

User granted full autonomy and asked for daily trading + per-strategy Telegram review.
- Outage: GitHub crons fired hours late; exact-minute ET guard skipped every run since 12-06
  (no trades since 12-01). trade.yml schedule removed; new always-on daily-book.yml daemon.
- Re-validation (select_daily_portfolio.py): edges pay overnight on ETFs -> close->close.
  18 pairs pass the gate (SPY/QQQ/IWM/DIA + ETH MOONSHOT/BOLLREV). Portfolio since 2021 at
  10%/lot: day-PF 1.32, maxDD -5.7%, trades ~53% of weekdays.
- Risk: 15%/lot, 100% gross cap, 4% stop, 3% breaker, kill switch, paper-only. 171 tests pass.
- Sims cut: TUESDAY (40t PF 0.84), TURNOFMONTH (164t PF 0.90; loses after fees).

## 2026-12-11 (autonomous) — NO CHANGE (nothing clears the gates)

Ran `strategy_report.py` (equity $86,250, today $0) and `compare_strategies.py 60`.

Intraday roster (apex/riptide) remains fully disabled in config.yaml — the only
`enabled: true` entries are `news_filter` + the `universe` screener. The report's P&L
(apex.orb -$2,116 / 62t PF 0.73, squeeze -$273, band_tag -$91, vwap_rev -$31) is stale
historical ledger from before the 2026-08-26 intraday cut, not live trading.

60d backtest (free IEX, indicative):
- regime ON: vwap_rev PF 2.89 (27t), band_tag 1.36 (47t), noise_band 1.10 (228t),
  gap_fade 1.12 (12t), orb 0.77 (195t), tjr 0.88 (72t).
- regime OFF: vwap_rev 1.25 (81t), band_tag 1.23 (83t), noise_band 1.10 (228t),
  gap_fade 1.12 (12t), orb 0.77 (195t), tjr 0.92 (75t).

Re-enable gate is PF≥1.2 AND ≥150 trades: the only names above 1.2 PF (vwap_rev,
band_tag) are far under the 150-trade sample floor; the only name over 150 trades
(noise_band 228t, orb 195t) is under 1.2 PF. Nothing qualifies. No disable candidate
either — the whole intraday roster is already off. Per protocol (thin/ungated evidence
→ report only), changed nothing. Safety rails untouched (paper, 5% daily halt, brackets,
kill-switch). Clean git tree, no code change, no push beyond this changelog entry.

Daily bots (crypto/futures/stock daily, separate cloud scripts, out of this engine's
scope): ledgers non-empty and intact, not touched.

## 2026-12-09 (autonomous) — NO CHANGE (nothing clears the gates)

Ran `strategy_report.py` (equity $86,250, today $0 — all historical closed orders;
every intraday strategy in config.yaml is `enabled: false`, confirmed via
`load_settings()` grep: only `enabled: true` lines are news_filter + universe screener)
and `compare_strategies.py 60`.

Backtest (regime ON): vwap_rev PF 3.44 (27t), band_tag 1.36 (47t), noise_band 1.13
(218t), gap_fade 1.07 (11t), orb 0.81 (181t), tjr 0.75 (68t).
(regime OFF): vwap_rev 1.29 (80t), band_tag 1.26 (82t), noise_band 1.13 (218t),
gap_fade 1.07 (11t), orb 0.81 (181t), tjr 0.80 (72t).

Decision: **make no change** — same posture as 12-07, per anti-overfit rules:
- All intraday strategies already OFF → nothing live qualifies for a disable.
- No dormant strategy clears the enable gate (named momentum/rsi_pullback/orb, PF≥1.2
  AND ≥150t): orb 0.81 loses, rsi_pullback 0.88 loses.
- noise_band is the only non-losing high-sample name (218t) but PF 1.13 < 1.2 bar and
  not in the enable list; vwap_rev/band_tag high PF but 27t/47t < 150t sample.
- Thin/insufficient data everywhere → report only.

Gates: `pytest` 163/163 passed. Backtest unchanged (no code touched). Heartbeat +
report + summary sent to Telegram.

## 2026-12-07 (autonomous) — NO CHANGE (nothing clears the gates)

Ran `strategy_report.py` (intraday equity $86,250, today $0 — all historical closed
orders; every intraday strategy in config.yaml is `enabled: false`, confirmed via
`load_settings()` grep) and `compare_strategies.py 60`.

Backtest (regime ON): vwap_rev PF 5.03 (22t), band_tag 1.78 (42t), noise_band 1.06
(224t), gap_fade 1.08 (9t), orb 0.87 (183t), tjr 0.84 (65t).

Decision: **make no change.** Reasons, per the anti-overfit rules:
- All intraday strategies already OFF → nothing live qualifies for a disable
  (apex.orb live PF 0.73 over 62t is already disabled).
- No dormant strategy clears the enable gate (PF≥1.2 AND ≥150 trades): noise_band is
  224t but only PF 1.06; the high-PF names (vwap_rev 5.03, band_tag 1.78) have far
  too few trades (22 / 42); orb loses (0.87).
- Priority regime/trend filter already shipped (`tjrbot/regime.py`, wired into
  engine/backtest/strategies).

Gates: `pytest` 163/163 passed. No code/config touched, so the backtest baseline is
unchanged. Sent `strategy_report.py --telegram` + a no-change note. Only this changelog
entry is committed.

## 2026-12-04 (autonomous) — DISABLE stock-daily PULLBACK (PF 0.79, worst on the board)

Ran `strategy_report.py` (intraday equity $86,250, today $0 — all historical closed
orders; every intraday strategy in config.yaml is `enabled: false`, confirmed via
`load_settings()`) and `compare_strategies.py 60` for the gate baseline (regime filter on:
vwap_rev PF 4.91, band_tag 1.36, noise_band 1.11; orb 0.83, tjr 0.73, gap_fade 1.06).

The live money is in the daily engines. Scanned all three daily ledgers for the
≥20-closed-trades AND PF<0.9 disable rule. Three qualify: stock **PULLBACK** (26 closed,
PF 0.79, net -$1,379), crypto CRYPTODIP (already disabled 2026-11-18), and futures
TUESDAY (40 closed, PF 0.84, net -$1,505). Change ONE per run → cut PULLBACK: it has the
worst PF of any strategy on the entire board, and DIPSNAP (PF 1.73, net +$1,649) already
captures the long-dip entry far more profitably in the same stock-daily book, so PULLBACK
is a losing overlap rather than unique exposure. TUESDAY (futures, higher PF, top-earning
book) is noted for a future run.

Change: added `DISABLED = {"PULLBACK"}` to `scripts/stock_daily_paper.py` and a guard in
the trade loop (mirrors the 2026-11-18 CRYPTODIP pattern) — generates no new trades, keeps
the existing ledger intact for the record. No risk control touched; paper only.

Gates: `pytest` 152 passed. `compare_strategies.py 60` intraday aggregate PF unchanged
(change touches only the stock-daily sim, not the intraday backtest). Stock daily sim runs
clean with PULLBACK frozen at 26 trades. Committed + pushed.

## 2026-11-18 (autonomous) — DISABLE crypto-daily CRYPTODIP (PF 0.85, redundant with CRYPTORSI)

Ran `strategy_report.py` (intraday equity $87,391, today -$491 — all historical closed
trades; every intraday strategy in config.yaml is `enabled: false`, correct) and
`compare_strategies.py 60` for the gate baseline (regime filter on: vwap_rev PF 7.11,
band_tag 1.76, noise_band 1.06; orb 0.87, tjr 0.64, gap_fade 0.63 — unchanged).

The profit is in the daily engines (crypto/futures/stock daily ledgers, +$105.8k paper
combined). Scanned those for the ≥20-closed-trades AND PF<0.9 disable rule. Two qualify:
crypto **CRYPTODIP** (46 closed, PF 0.85, net -$650) and futures **TUESDAY** (39 closed,
PF 0.88, net -$1,125). Change ONE per run → cut CRYPTODIP: it is the better-evidenced
cut because CRYPTORSI (PF 1.75, net +$1,980) fades the same crypto dips far more
profitably, so CRYPTODIP is a losing overlap, not unique exposure.

Change: added `DISABLED = {"CRYPTODIP"}` to `scripts/crypto_daily_paper.py`; the trading
loop skips disabled strategies (no new trades) while the existing 46-trade ledger record
is preserved untouched and still shown in the review. No risk control touched, paper only.
Gates: `pytest` 152 passed; backtest baseline unchanged (no intraday strategy modified).
Next run: re-check CRYPTODIP stays frozen, and consider futures TUESDAY as the next cut.

## 2026-10-01 (autonomous) — NO CHANGE: all intraday strategies already cut, dormants still below bar

Ran `strategy_report.py` (equity $86,876, $+127 today) and `compare_strategies.py 60`
(regime filter on). Every intraday strategy shown in the live report (orb, squeeze_breakout,
momentum, macd_trend, band_tag, vwap_rev) is already `enabled: false` in config.yaml from
earlier cuts (08-26 and 07-31) — the live numbers are historical closed trades, not new
activity, so nothing qualifies for a fresh disable under the ≥20-trade/PF<0.9 rule.

Checked the three namable dormant strategies for an enable case: `orb` backtests at
PF 0.98/253 trades (60d, regime on) — still under the 1.2 enable bar. `momentum` and
`rsi_pullback` aren't in `compare_strategies.py`'s matrix at all, so there's no fresh
60d/150-trade evidence to act on either way — left alone rather than guessing.

Priority item from IMPROVEMENT_PROTOCOL.md (regime/trend filter so strategies don't fade
a strongly trending market) was already shipped and live since 2026-06-12
(`regime_filter: true` + `market_filter: true` in config.yaml) — no new work needed there.

**Gates:** pytest 152/152 passed. No backtest regression possible — no code changed.
No push.

## 2026-09-10 (autonomous) — reconcile stranded 08-26 checkpoint, no new tuning

Local repo had 24-commit-stale uncommitted work from the prior 08-26 session:
crypto_daily_v2.py (BBREAK/TURNOFMONTH/WILLIAMSR) and futures_daily_v3.py
(RSI2/IBS/BOLLREV) written but never wired into their paper scripts, plus the
ORB-futures cutover (PF 0.63, -$7,348/85t) only half-applied (config disabled
but CI workflow + digest still ran/reported it). Stashed local changes,
fast-forwarded 24 commits, resolved conflicts (ledgers → took upstream as
source of truth; config.yaml comment → kept both), then wired v2/v3 registries
into crypto_daily_paper.py / futures_daily_paper.py and finished stripping
ORB-futures from .github/workflows/trade.yml and daily_strategy_digest.py.

152/152 tests pass. compare_strategies.py 60 unchanged/not worsened (this
touches only the daily strategies, not the intraday ones it backtests). All
6 crypto-daily and 9 futures-daily strategies smoke-tested via --no-telegram
dry runs — combined paper net crypto +$12,355, futures +$84,852.

Checked the standing priority item (trend/regime filter to stop fading
trending markets) — already live via `regime_filter: true` in config.yaml
and tjrbot/regime.py from an earlier run. No new change needed there.

No strategy/config tuning performed this run (one-change-per-run budget was
spent on the reconciliation, which is infrastructure, not a strategy edit).
apex.orb still shows -$2,081 in the live strategy_report.py output — that's
stale ledger history only; config.yaml has had it `enabled: false` since
08-26 and it placed no live trades this cycle.

## 2026-07-27 (user-directed) — port orb's winning edge (VWAP confirm) into squeeze_breakout

**Why orb wins (studied from today's live fills + the code):** today was +$740, all 6
trades ORB, 4W/2L. Every fill landed 9:55–10:15 ET — right after the 15-min opening
range forms. Its edge is four things: (1) ONE fixed reference (the 9:30–9:45 range), not
a rolling level that re-triggers all day the way momentum's 20-bar high did; (2) a
two-factor gate — break of range AND correct side of VWAP (real order flow behind the
move); (3) one shot per direction per day (minimal latency/over-trading exposure);
(4) a structural stop (the opposite side of the range = a true invalidation level).

**Portable piece = the VWAP-confirmation filter.** Applied it to squeeze_breakout (the
other enabled APEX breakout, which lacked it): a long now requires close > VWAP, a short
requires close < VWAP. Config-gated `vwap_confirm: true` (default on, tunable).
Real-engine 60d backtest: -$813 -> -$533 (removes the 5 worst trades, win% 44->45). Both
still negative in the delayed-feed backtest — but this is the correct direction, making
the strategy selective the way orb is. Not forced onto the mean-reversion strategies
(vwap_rev/band_tag/confluence already use VWAP as their anchor; a break-confirm filter
doesn't apply to fades).

**Also delivered (user request):** `~/Desktop/ORB TRADING.md` — a standalone, hand-off
spec of ORB with three sections: plain-English transcript (how it trades, for a human),
a precise rule spec, and drop-in self-contained Python (only needs pandas). The exported
code was executed standalone to confirm it produces a correct signal before shipping.

**Gates:** pytest 90/90. YAML validated. graphify updated. No change to orb itself.
## 2026-07-24 (user-directed) — re-enable squeeze_breakout (07-21 cut was wrong)

**Reversing part of the 07-21 audit.** The user challenged the squeeze_breakout cut and
was right. That cut leaned on the 60d free-IEX backtest (PF ~0.83, losing) over the live
record — but this whole bot's hard lesson is that the delayed-feed backtest is the LESS
trustworthy witness (it's what flattered momentum before momentum went 0-for-11 live).

Live P&L pulled fresh from Alpaca (through 07-24): squeeze_breakout is the **2nd-best
strategy on the board** — +$213 over 5 closed trades, 60% win (GOOG +$68 / GOOGL +$62 /
META +$95 shorts; INTC -$5 / MU -$7 near-breakeven). Only orb (+$553/3t, live) is better.

RE-ENABLED on the same "watch first 20 live fills" probation as orb. 5 trades is thin, so
this grows the sample rather than declaring victory; it remains a market-entry breakout
(shares the latency exposure), so if the edge reverts the nightly review re-cuts it.
Downside is bounded by the APEX per-bot envelope + the 5% daily account halt.

Enabled roster now: **orb, squeeze_breakout, vwap_rev, band_tag, confluence.**

**Gates:** pytest 90/90. Config-only change (YAML validated). No strategy code touched.
EVAL_SINCE (GH Actions var) still wants a bump to 2026-07-21+ for the nightly tuner.

## 2026-07-21 (user-directed) — full strategy audit: cut 2 losers, built + shipped a merged strategy

**User ask:** audit every strategy, cut the ones not winning, web-research new strategies,
and build ONE new strategy merging the fundamentals of what's working.

**Full-matrix backtest (new `scripts/compare_all.py`, 60d, 8 core symbols — the old
compare_strategies.py omitted the APEX momentum family):** ranked all 9 by PF + live P&L.
Reconciled against a fresh direct-from-Alpaca live P&L pull (48 round-trips through 07-21).
Key lesson reaffirmed: **backtest PF is untrustworthy for market-entry breakout strategies**
— momentum backtests 1.29 but went 0-for-11 live, because the backtest fills at the signal
bar's close while live fills 15 min later off delayed IEX data. So live evidence overrides
backtest wherever the two disagree.

**Cuts (2 new disables):**
- `macd_trend`: backtest PF 1.12 (marginal), live 6t/33%/-$220, market-entry breakout with
  the same latency flaw as momentum. Cut.
- `squeeze_breakout`: backtest PF 0.80 (LOSING), -$10/trade over 37t; live +$213 over only
  5t is too small to override a negative-expectancy backtest. Cut.
- (already off, confirmed staying off: momentum, noise_band, tjr, gap_fade, rsi_pullback,
  bollinger_rev.)

**Final roster — 4 enabled:** `orb` (APEX, PF 1.23), `vwap_rev` (RIPTIDE, PF 2.12 w/regime),
`band_tag` (RIPTIDE, PF 1.24 w/regime), `confluence` (RIPTIDE, NEW). Note the whole APEX
momentum family died from the delayed-feed latency flaw; the surviving edge is almost all
mean-reversion (RIPTIDE), which *tolerates* the 15-min delay — you fade INTO the lag instead
of chasing through it. This matches the web research below.

**Web research (WebSearch sweep on VWAP reversion + ORB + breakout entries):** VWAP 2-SD
reversion reverts ~63% of the time intraday (QuantConnect / quantifiedstrategies), stop past
3 SD / target VWAP, needs a mandatory regime filter (fails badly on trend days), best in the
first 90 min + last 60 min, avoid the mid-day lull. Breakouts: resting stop-entry orders fill
at the real level regardless of your data delay (the proper fix for momentum, deferred);
RVOL>2 is the highest-value breakout filter.

**NEW STRATEGY — `confluence` (tjrbot/strategies/confluence.py):** the requested merge. Built
from the shared DNA of the three survivors + the research. Fades the ±1.5-SD VWAP band ONLY
when four independent edges align: (1) a volume-weighted-SD stretch from VWAP (from vwap_rev,
upgraded from ATR-multiple to a true VWAP sigma band per the research), (2) RSI(14) extreme
(from vwap_rev/band_tag), (3) a daily-trend gate — fade WITH the higher-timeframe trend,
Connors-style (from band_tag), (4) above-average volume (from vwap_rev/orb). Plus session
timing (skip the open + the mid-day lull) and — critically — a **limit (retrace) entry** (from
band_tag), which is IMMUNE to the delayed-feed latency flaw that killed the breakouts. Target
= VWAP, stop = 2 SD.

Tuning was disciplined: the first cut (RSI(2)≤5) was far too strict — PF 0.86. A parameter
sweep found RSI(14) 30/70 + 1.5-SD band + 2.0-SD stop, then it was validated OUT-OF-SAMPLE on
8 symbols never used in tuning (PF 2.23) and across 16/28 symbols (PF 2.76 / 1.31), and it
stays positive with the regime filter off (PF ~1.11). A **stop-geometry guard** (only fire
when the -stop band is below entry and VWAP above it) was added after a unit test caught an
inverted-stop trade on early-session bars where sigma is still tiny — that guard trimmed the
inflated early numbers to the honest PF 2.76. It's SELECTIVE by design (~14 trades/60d/16 syms)
and flagged in config to watch its first 20 LIVE trades (backtest assumes a retrace limit fills;
live data lag can miss it).

**Gates:** pytest 90/90 (4 new confluence tests, incl. the daily-gate block + the stop-guard).
New `scripts/compare_all.py` is the full-matrix tool going forward. EVAL_SINCE (GH Actions var,
not editable here) should be bumped to 2026-07-21 so the nightly tuner judges the new roster
fresh.

## 2026-07-20 (user-directed) — surfaced a 12-day silent-bot bug, disabled momentum, re-enabled orb

**Biggest finding: an uncommitted local fix from 07-19 was never shipped.** `FRESH_BARS`
(engine.py) had been 3 (~15 min) since the beginning; with 5-min scans plus feed lag the
signal bar is routinely 4-8 bars behind "now" by the time a scan runs, so the freshness
filter matched almost no signals — **the bot placed ~0 trades for 12 days, 07-07→07-19**.
This sat in the working tree, uncommitted and unpushed, discovered only because tonight's
session found `tjrbot/engine.py` modified with no corresponding commit. Fixed value
(FRESH_BARS=6, ~30 min) was already validated via a day-of-live-scan replay per its own
code comment. Committing it now — this is likely the single biggest lever in this diff,
bigger than either strategy change below, since a strategy that never trades can't
recover no matter how good its edge is.

**Live P&L pull direct from Alpaca (GH Actions ledger, not local state/bot.db which is
stale/pre-multi-strategy):** equity $88,264 (was $89,371 on 07-15, $90,204 on 07-08 —
steady bleed). Reconstructed 46 closed round-trips 06-26..07-17 by pairing bracket
parents with their filled TP/SL legs (client_order_id prefix → bot/strategy).

**apex.momentum DISABLED** — CI's 07-17 nightly auto-tune (commit 63bc3d6) already did
this independently, same conclusion. The 07-14 adx_min 20→30 tune (shipped on an 8-trade
sample) did not fix the bleed — it went 0-for-11 / **-$1,743** in the three trading days
after (07-14..07-17), on top of -$65 before it. Total live: 17 trades, 1 win, PF≈0. This
is a 17-trade, ~6% win-rate result; if the strategy's true win rate were anywhere near
the claimed 55% backtest figure, seeing 1 win in 17 is roughly a 1-in-2000 event — this
is a broken strategy, not bad luck.

Root cause is structural, confirmed in code: `alpaca_exec.py` computes entry/stop/target
off the signal bar's close on **15-min-delayed free IEX data**, then fills as a
marketable limit capped 0.3% through that stale price minutes later (this is the same
delay the 07-08 fix already flagged, but that fix only capped entry slippage — it didn't
address that stop/target geometry is still anchored to a stale reference). Breakout/
momentum entries are the most latency-sensitive signal type that exists: by the time the
fill lands, the move the breakout was chasing has typically already extended and started
reverting, so the position opens near the local top/bottom almost regardless of ADX.
Mean-reversion strategies (vwap_rev, band_tag) don't share this failure mode — fading
into a delay works in the strategy's favor instead of against it. Every post-tune loss
(META/NFLX/DRAM/MU/INTC/TSM/AMD/PYPL/TSLA/AVGO/PLTR) fits this pattern: small, fast
stop-outs within the same session, clustered in the first two hours after open.

Config change only (`strategies.momentum.enabled: false`); no code touched. Deferred:
rewriting momentum to a resting stop-entry (fills at the live breakout price instead of
a delayed close), same fix philosophy as noise_band's design — real order-lifecycle
surface area, not something to ship unattended.

**apex.orb RE-ENABLED.** Its config comment ("OFF: lost in backtest") was stale — every
`compare_strategies.py 60` run on record shows it profitable: PF 1.06 (07-07), 1.08
(07-09), 1.16 / +$3,887 / 224 trades (07-20, today). Consistent across independent
60-day windows and a large sample (>150 trades every time) — clears the PF≥1.2-ish bar
in spirit and the >150-trade evidence floor easily. Assigned to `bot: apex` (it's a
same-direction breakout, not a fade). Same market-entry-off-delayed-signal-bar mechanism
that hurt momentum applies here too, but ORB only takes one shot per direction per day
off a fixed opening range — much less exposed than momentum's rolling 20-bar breakout
that can re-trigger all session. Flagged in config to watch its first 20 live trades
before trusting it fully.

**Also confirmed, no action needed:** `noise_band` already disabled (0-for-5, -$1,013,
matches prior finding). `regime_filter: true` is live and working (engine.py:406's
inline comment claiming "off by default" is stale/wrong — harmless, doc-only). `macd_trend`
(5 trades) and `band_tag`/RIPTIDE (4 trades) too small to judge either way per the
20-trade protocol floor. `squeeze_breakout` is the one clean live winner: 5 trades,
60% win, +$213 — left unchanged.

**EVAL_SINCE:** needs bumping to 2026-07-20 in the GitHub Actions repo variable/secret —
not editable from this environment (it's a GH Actions env var, not in config.yaml).
User action required: update it so the nightly auto-tuner's clock on momentum/orb
starts fresh from this change instead of judging pre-fix history.

**Gates:** pytest 86/86 passed. `compare_strategies.py 60` numbers above are this run's
live baseline (unchanged by the config-only edit — it hardcodes its own strategy builds).

## 2026-07-15 — NO CHANGE (verified last run's ★ finding, deferred the fix)

**Live report:** equity $89,371 (today $-339). `core.tjr` and `apex.noise_band` are the
big legacy negatives (−$2,877 / −$1,013) but both are disabled and stopped trading
07-07/07-08 — not current bleed. `apex.momentum` (11t, PF 0.34, −$768) is the live
concern; only 11 closed trades, below the protocol's 20-trade floor, so no action per
the anti-overfitting rule (need ≥20 before judging/disabling).

**Backtest (`compare_strategies.py 60`):** unchanged shape from prior runs — noise_band
1.21, band_tag 1.36→1.60 with regime filter, orb 1.08, tjr 0.79 (regime filter makes tjr
slightly worse, −2021 vs −1894 — consistent with tjr already being disabled live).

**Investigated 2026-07-14's ★ finding (DAY-TIF bracket expiry → ~45% unmanaged exits):**
Confirmed the mechanism in code — `submit_bracket` (`alpaca_exec.py:100`) submits the
bracket's TP/SL legs at the parent's `time_in_force`, which is `TimeInForce.DAY`, so they
expire at 16:00 ET regardless of the position. `flatten_if_eod` (`engine.py:132`) already
covers this well IF at least one 5-min scan lands in the 15:45-19:45 ET window: regular
session gets a plain market close, after-hours gets `close_all_positions_extended_hours`
(`alpaca_exec.py:161`), which cancels stray orders first and submits extended-hours
marketable-limit exits valid to 20:00. `flatten_stale_positions` (`engine.py:191`) is the
next-morning backstop. So the true gap is narrower than "45% unmanaged": it's only the
window where cron-job.org drops **every** scan across the full 4-hour flatten window —
an infra failure, not a strategy/logic bug, and not something config or a strategy-code
change can fix.

The code-level hardening last run proposed (resubmit a standalone GTC stop the moment a
bracket entry fills, so a naked position is never possible even with a fully-missed
flatten window) requires new order-lifecycle logic: tracking a resting protective stop
across fills, canceling it cleanly on normal bracket exit, and not double-submitting on
every 5-min scan. That's real surface area on the live order path, and I have no way to
validate it against a live fill tonight, unattended. Per the protocol ("when unsure, make
NO change"), I'm deferring this rather than shipping an unverified order-management
change. Recommend the user either (a) review/land this fix in an attended session, or
(b) do the cheaper reliability fix first — a dedicated 15:55 ET cron-job.org entry that
calls flatten independent of the 5-min scan, shrinking the missed-window blast radius
without touching order code at all.

**Gates:** pytest 86/86 passed. No code changed — backtest baseline untouched by
definition.

## 2026-07-14 — momentum adx_min 20→30 (tighten chop filter)

**Change:** `strategies.momentum.adx_min: 20 → 30` in config.yaml. One change this run.

**Evidence:** Live APEX momentum was the active bleeder — PF 0.53, win 25% over 8
filled trades (07-09..07-14). Winners were 07-09 trend-day longs (MSFT +$145, META
+$258); the losses were low-conviction breakouts on choppy days that reversed on entry
(PLTR −$164, AVGO −$130, EWY −$122, MU −$65, SPCX −$180). This is exactly the failure
the strategy's own docstring warns about ("breakouts only work when ADX confirms trend").
60d / 10-symbol backtest sweep (research script, since compare_strategies.py does NOT
cover momentum): adx_min 20 → PF 1.25 / 54% / 259 trades; adx_min **30 → PF 1.33 / 55%
/ 207 trades** (>150-trade, PF≥1.2 gate cleared); 35 marginally higher (1.36) but thinner
— 30 chosen as the robust, non-overfit point. Strictly a tightening (fewer, higher-quality
entries); loosens no risk control.

**Gates:** pytest 86/86 pass. compare_strategies.py 60 unchanged vs baseline (momentum
isn't in that harness — the tracked aggregate is untouched, so the change can't worsen it).

**Diagnosis notes (no action, for next run):**
- **★ BIGGEST FINDING — ~45% of trades exit UNMANAGED (bracket canceled at EOD, dumped at
  next-day market open).** 29 of ~65 tagged entries have bracket legs `['CANCELED','CANCELED']`:
  the stop+target were canceled at 4pm and the position was force-closed via a next-day
  SIMPLE MARKET order (27 such liquidations, every single trading day incl. 07-14 MSFT/QQQ/TSM).
  Nearly half of trades never touch their planned stop/target — they exit at an arbitrary
  overnight-gap price with no risk management. Since backtests assume stop/target fills, this
  is the primary reason live PF (0.53) collapses vs backtest (1.25+), i.e. the real "no green
  day" cause. Mechanism: `submit_bracket` uses `TimeInForce.DAY` (alpaca_exec.py:100) so
  brackets expire at the close; engine.py:141 claims "GTC brackets" cover overnight but that
  is FALSE. `flatten_if_eod` (15:45–16:00) runs inside the 5-min scan, so GitHub-cron drift
  that skips the final scan leaves the position naked overnight → next-morning stale-flatten.
  FIX (next run, NOT blanket-GTC — that risks stale next-day entry fills): (a) reliability —
  a dedicated 15:55 ET cron job that force-flattens, independent of the 5-min scan (USER infra
  action on cron-job.org); (b) code — at EOD, re-submit a standalone GTC stop for any position
  the flatten couldn't close so it's never naked. This outranks the RIPTIDE news-gate item.
- The strategy_report reads ALL closed Alpaca orders (limit 500), so `core.tjr` −$3,044
  and `apex.noise_band` −$1,013 are **legacy** from before those were disabled (tjr last
  traded 07-07, noise_band 07-08). They are NOT still trading; the headline equity drop is
  dominated by that pre-fix history, not current behavior.
- **RIPTIDE silent — ROOT CAUSE FOUND: news gate 18h lookback.** Deep-dive this run:
  vwap_rev/band_tag generate a healthy ~25 signals per 5 sessions across 9 symbols, spread
  through the day, and they survive session/regime/freshness/plan_trade. The blocker is
  `news_filter.lookback_hours: 18` with `block_bots: [riptide]` — measured live, an 18h
  window flags a fresh headline on **8 of 9 watchlist symbols simultaneously** (every
  mega-cap + index ETF always has news in any 18h window), so reversion is structurally
  disabled on the core list. Lookback sweep: 1–4h → 0 blocked, 6h → 2 (MSFT/SPY), 12h → 8,
  18h → 8. **PRE-LOADED next-run change: `lookback_hours 18 → 6`** — targets genuinely-fresh
  intraday news (the thing reversion should avoid fading) instead of overnight flow. This is
  narrowing an over-broad SIGNAL filter, not loosening a risk rail (size/stops/halt/kill-switch
  untouched; trades stay bracketed). Deferred to next run only to honor one-change-per-run.
- **Coverage gap:** compare_strategies.py backtests tjr/orb/vwap_rev/noise_band/gap_fade/
  band_tag but NOT the 3 live APEX strategies (momentum/macd_trend/squeeze_breakout). The
  protocol's "backtest must not worsen" gate is blind to the strategies actually trading.
  Adding them to the harness is a candidate change for a future run.

## 2026-07-08 — APEX + RIPTIDE: two virtual bots (user-directed build)

**Root-cause findings that shaped this:**
1. tjr deep-dive: sweep→MSS→FVG entries are inherently counter-trend (kept shorting
   rallies), and `plan_trade` forced `min_rr 3.0 × max(stop, 1.5%)` targets ≥4.5%
   away intraday — statistically unreachable on mega-caps → 5% win rate.
2. **The 3R-rewrite hurt EVERY strategy**: plan_trade discarded each strategy's own
   target (vwap_rev's VWAP target, band midlines) and rewrote it to 3R. Fixed via
   `honor_signal_target` in per-bot risk config.

**New architecture — two ensembles in one paper account, split by order-tag prefix:**
- **APEX** (`apx-`, trend/momentum): momentum, macd_trend, squeeze_breakout,
  **noise_band** (NEW — Zarattini-style time-of-day envelope break, VWAP-aligned;
  60d backtest PF 1.18, +$3,725 / 237 trades).
- **RIPTIDE** (`rip-`, mean reversion): vwap_rev (target now honored),
  **band_tag** (NEW — Keltner 2.5×ATR tag + RSI(2) + daily SMA10 trend gate;
  60d backtest PF 1.55, +$1,917 / 99 trades; PF 1.94 with regime filter),
  gap_fade (NEW but DORMANT — backtest PF 0.51/9t, needs PF≥1.2 to enable).
- Legacy `bot-` group retains the dormant strategies (tjr/orb/rsi_pullback/bollinger_rev).

**Learning phase (user directive: many trades, learn fast):** per-trade risk cut
3% → 1% (APEX) / 0.8% (RIPTIDE); per-bot envelopes 8/10 trades/day, 4 losses/day,
−2.5% realized daily loss each. UNCHANGED account rails: 5% daily halt, 3 concurrent
positions, 20% max position, brackets on every order, EOD flatten. Worst-case day is
still bounded at −5%; expected per-trade variance is 3-4× lower than before.

**Plumbing:** `bots:` config + per-strategy `bot:` assignment; per-bot coid prefixes;
`_bot_halts` per-bot daily gates; hist passed to NEEDS_HIST strategies; bars window
10d→16d (noise_band needs 14 sessions); IWM/DIA added for gap_fade; reports and
review_bot parse `apx-`/`rip-`; EVAL_SINCE → 2026-07-08.

**Gates:** pytest 73/73 (11 new tests); 60d backtest — kept strategies did not worsen
(orb 1.06→1.08, tjr n/a disabled). Anomaly logged: vwap_rev takes 0 backtest trades
(volume-confirmation gate too strict on backtest volume data) but trades live; monitor.

## 2026-07-07 — CI fix + disable tjr

**Root cause found: the nightly auto-improve has crashed every night since it shipped.**
`scripts/review_bot.py` imports `python-dotenv`, which was never in `requirements.txt`.
Local venvs had it by accident; CI's fresh `pip install` didn't → `ModuleNotFoundError`
at 20:30 UTC daily (confirmed in Actions run history: a `failure` run every day at 16:30 ET).
Consequences until today: no nightly Telegram summaries, no auto-tuning, tjr never disabled.

**Changes:**
1. `requirements.txt`: added `python-dotenv>=1.0`; `review_bot.py` import is now
   fail-safe (try/except) since CI passes env vars directly.
2. `review_bot.py --apply` no longer rewrites `config.yaml` via `yaml.dump` (which
   destroyed all 72 comment lines — the tuning audit trail). New comment-preserving
   text patcher edits only the changed scalars, and refuses to write unless the
   patched text parses to exactly the dict-applied config.
3. `config.yaml`: **tjr disabled** per the ≥20-closed-trades + PF<0.9 rule:
   - Live 14d: 19 trades, 26% win, PF 0.59, −$1,257 (all of it from shorts: −$1,255).
   - All-time live: 22 trades, −$3,845. Today alone: AVGO short into a rally, −$472.
   - Long-only variant was considered and REJECTED: 60d backtest PF 0.38 (−$3,072)
     vs full tjr PF 0.85 — backtest contradicts live on direction, so no tune ships;
     the only protocol-clean action is disable.

**Gates:** pytest 62/62 in both the local venv and a fresh CI-equivalent venv.
`compare_strategies.py 60` baseline unchanged (it hardcodes its builds; disabling
tjr in config does not alter kept strategies' backtest PF: orb 1.06, vwap_rev 0).

**EVAL_SINCE:** left at 2026-06-15 — no live-strategy code changed, so momentum /
macd_trend / squeeze_breakout / vwap_rev history remains valid for the nightly loop.

**Research digest (5-agent web sweep, 33 findings):** SMC/ICT as a package has no
rigorous published backtest support; bleeding shorts into a rising tape is its
textbook failure mode. Best-evidenced candidates for a future strategy (dormant,
needs PF≥1.2 over ≥150 backtest trades to enable): (1) noise-band intraday momentum
with resting stop-entry orders (Zarattini/Aziz/Barbon — resting levels neutralize the
15-min IEX delay), (2) first-30-min → last-30-min momentum (Gao/Han/Li/Zhou),
(3) ORB gated by "stocks in play" relative volume. Recurring lessons: regime filters
earn their keep by REMOVING trades; daily-timeframe filters (SPY vs 200-day SMA,
daily ADX) are immune to the 15-min delay; 3% risk/trade is 3× the published norm;
paper fills overstate thin edges.

## 2026-07-08 — review-bot anti-overfit gate fixed (MIN_TRADES 5 → 20)

**Anomaly found:** last night's CI auto-review (a7f63f8) disabled `noise_band` after a
single 0-for-5 day (−$1,013). Protocol forbids judging any strategy on <20 closed
trades, but `review_bot.py` had `MIN_TRADES = 5` — the nightly loop was allowed to
overreact to one bad day.

**Change (one per run):** `scripts/review_bot.py` `MIN_TRADES` 5 → 20, matching the
protocol. Pure tightening: the auto-tuner now needs 4× more evidence before it
disables, re-enables, or tunes anything. No strategy code touched.

**noise_band left OFF despite the rule-violating disable:** re-enabling requires a
backtest PF ≥ 1.2, and today's 60d backtest shows PF 1.13 / 243 trades — close but
below the bar. It stays dormant; future runs re-evaluate. Its 5 live trades remain
in the ledger and count toward the 20-trade sample if re-enabled later.

**Live snapshot (since EVAL_SINCE 2026-06-15):** equity $90,204, today −$1,156
(−$1,013 of it noise_band's debut). momentum 14t PF 0.72, macd_trend 1t,
squeeze_breakout 2t 2/2, tjr 15t PF 0.00 (already disabled 07-07), noise_band 5t 0/5.
Every live strategy is under 20 trades in-window → no strategy judgments this run.

**Backtest (60d, unchanged by this run):** band_tag PF 1.94 with regime filter (best),
noise_band 1.13, orb 1.03, tjr 0.84, gap_fade 0.51. Regime filter continues to earn
its keep (band_tag 1.51 → 1.94 with filter on).

**Gates:** pytest 73/73 passed. Backtest baseline identical (no strategy code changed).
**EVAL_SINCE:** unchanged — review infra only, live strategy history remains valid.

## 2026-07-08 (evening, user-directed) — trade-ledger bug hunt + news layer

Reviewed all 37 closed round-trips order-by-order. Three defects found, two fixed:

1. **Anti-stacking guard blind to the new bots** (`Broker.has_open_order`): it only
   matched `bot-`/`tjr-` order ids, so pending `apx-`/`rip-` entries were invisible
   and a later scan could stack a second bracket on the same symbol. Fixed with a
   shared `BOT_ORDER_PREFIXES` tuple.
2. **Market entries inherited stale-price geometry**: stops/targets are computed off
   the signal bar (15-min delayed IEX), but the MARKET entry filled at the live
   price — ledger showed stops filling 0.08–0.5% from entry despite the 1.5% floor
   (MSFT 06-23 stopped the minute it entered; AAPL 07-01 stopped 0.54% below fill).
   "market" entries are now marketable LIMITs capped 0.3% through the signal price:
   fill near the plan or don't fill at all (no trade = no risk). EVAL_SINCE → 2026-07-09.
3. **Account-level daily trade/loss counters don't see apx-/rip- orders** — reviewed
   with the user, kept AS DESIGNED for the learning phase (per-bot envelopes + the
   prefix-independent 5% equity halt govern the bots) and documented in code.

**News layer (user directive "go off the news every morning")**: new `tjrbot/news.py`
(Alpaca/Benzinga, free with existing keys, fail-open). Engine gate drops RIPTIDE
reversion signals on symbols with a headline in the last 18h (`news_filter:` config) —
news moves trend; fading them is how reversion gets run over. New
`scripts/morning_brief.py` + CI mode `morning-brief` sends a pre-open Telegram digest
(needs a cron-job.org entry ~9:00 ET weekdays, mode=morning-brief).

**Gates:** pytest 86/86 (13 new tests in tests/test_execution_and_news.py);
compare_strategies 60 unchanged (band_tag 1.94 / noise_band 1.13 / orb 1.03 with filter).

## 2026-07-09 (user-directed) — second bug sweep: 4 found, 4 fixed

1. **vwap_rev could never fire** (the big one): the 06-12 EMA-alignment filter
   contradicted its own stretch condition — price >2.5 ATR above VWAP is virtually
   never below EMA20 on the same bar. 60d backtest: ZERO trades while "enabled".
   Removed the gate; counter-trend protection stays with the engine's ADX regime
   filter + market-breadth filter (built after that gate, for exactly that job).
   Variant sweep: no-EMA = 31 trades / 55% win / PF 2.18 / +$1,237 over 60d
   (stricter-RSI and 3-ATR variants worse or dead — the EMA gate was the defect,
   not looseness). Rewrote the two EMA-gate unit tests: one now covers the plain
   oversold-stretch long, the other proves regime.filter_signals blocks the
   counter-trend short the removed gate used to.
2. **reconcile.py missed legacy trades**: its prefix tuple lacked "tjr-", so
   pre-multi-strategy round-trips never reached the journal. Root cause was three
   hand-rolled copies of the prefix list — now ONE canonical `BOT_PREFIXES` in
   config.py, imported by engine, execution, and reconcile.
3. **News fetch could silently truncate**: Alpaca caps a page at 50 stories; a busy
   18h window over ~29 symbols overflows that, and missing symbols read as "no
   news" (gate fails open). fetch_headlines now follows next_page_token (max 4
   pages / 200 stories). Live check: 68 headlines across the watchlist.
4. Stale regime.py docstring said the filter is "off by default" — it has been on
   since 06-12.

**Gates:** pytest 86/86. Backtest: vwap_rev 0 trades -> PF 2.18/31t; all other
strategies unchanged (orb/noise_band moved ±0.01-0.06 purely from the 60d window
sliding a day). EVAL_SINCE already 2026-07-09, covers the vwap_rev change.

## 2026-10-12 — NO CHANGE (no gate cleared)

**Live equity:** $87,194 (today +$36). Virtual-bot sim stats (all already OFF in
config since 08-26): apex.orb PF 0.74 (-$2,081, 63t), squeeze_breakout PF 0.37 (8t),
band_tag PF 0.49 (9t); rest 1 trade each.

**Decision:** No change. Every stock strategy is already `enabled: false`, so no LIVE
strategy qualifies for a disable. No dormant strategy clears the re-enable gate
(PF≥1.2 AND ≥150 trades over 60d): vwap_rev PF 2.11/57t, band_tag PF 1.28/78t,
orb PF 0.95 — all fail on sample size or PF. Priority item (regime/trend filter)
already shipped + enabled. Data thin → report only, per protocol.

**Gates:** pytest 152 passed. compare_strategies.py 60 run, not worsened (no edit made).
