"""Runner for the LIVE daily book (Alpaca PAPER). See tjrbot/live/daily_portfolio.py.

    PYTHONPATH=. python scripts/daily_live.py --status
    PYTHONPATH=. python scripts/daily_live.py --signals            # what fires right now (no orders)
    PYTHONPATH=. python scripts/daily_live.py --rebalance equity   # force today's equity rebalance
    PYTHONPATH=. python scripts/daily_live.py --report [--telegram] [--mark]
    PYTHONPATH=. python scripts/daily_live.py --daemon [--minutes 320] [--commit]

Daemon schedule (all times from the Alpaca clock / wall clock, so cron lateness is irrelevant):
  * market open  : protective-stop check every minute (equity lots)
  * close - 10min: equity rebalance (signals on today's live bar; enter/roll/exit at the close)
  * close + 15min: after-close digest — paper sims + LIVE DAILY BOOK report to Telegram
  * 23:50 UTC    : crypto rebalance (crypto daily bar closes 00:00 UTC), 7 days a week
  * every 5 min  : crypto protective-stop check
"""

from __future__ import annotations

import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

from tjrbot.config import load_settings
from tjrbot.live.alpaca_market import AlpacaMarket
from tjrbot.live.daily_portfolio import (LEDGER, DailyBook, Ledger, is_halted, load_pairs,
                                         mark_digest, report)
from tjrbot.notify.telegram import TelegramNotifier

ET = "America/New_York"
LEGACY_DIGEST = (
    "python scripts/futures_daily_paper.py --days 5 --no-telegram || true; "
    "python scripts/stock_daily_paper.py --days 5 --no-telegram || true; "
    "python scripts/crypto_daily_paper.py --days 5 --no-telegram || true; "
    "python scripts/daily_strategy_digest.py || true; "
    "python scripts/futures_forward_test.py || true"
)
SIM_LEDGERS = ["futures_daily_ledger.json", "stock_daily_ledger.json",
               "crypto_daily_ledger.json", "futures_forward_ledger.json"]


def _et_now():
    import pandas as pd
    return pd.Timestamp.now(tz=ET)


def git_commit(files: list[str], msg: str) -> None:
    try:
        subprocess.run(["git", "add", *files], check=False)
        r = subprocess.run(["git", "diff", "--cached", "--quiet"])
        if r.returncode == 0:
            return
        subprocess.run(["git", "commit", "-q", "-m", msg], check=False)
        subprocess.run(["git", "pull", "--rebase", "--autostash", "-q", "origin", "main"], check=False)
        subprocess.run(["git", "push", "-q", "origin", "main"], check=False)
    except Exception as e:  # noqa: BLE001
        print("git commit failed:", e)


class Runner:
    def __init__(self, commit: bool = False):
        s = load_settings()
        if not s.alpaca_paper:
            raise SystemExit("REFUSING: daily_live is paper-only (ALPACA_PAPER must be true).")
        self.s = s
        self.mkt = AlpacaMarket(s.alpaca_key, s.alpaca_secret, paper=True)
        self.tg = TelegramNotifier(s.telegram_token, s.telegram_chat_id)
        self.commit = commit

    def book(self, led: Ledger) -> DailyBook:
        return DailyBook(self.mkt, load_pairs(), led, log=print)

    def save(self, led: Ledger, msg: str) -> None:
        led.save()
        if self.commit:
            git_commit([LEDGER.name], f"chore(live): {msg} [skip ci]")

    # ---- actions ----
    def rebalance(self, kind: str, day: str, notify: bool = True) -> dict:
        led = Ledger.load()
        res = self.book(led).rebalance(kind, day)
        if "skip" not in res:
            res["at"] = time.time()
        self.save(led, f"{kind} rebalance {day}")
        print(kind, day, res)
        if notify and "skip" not in res:
            fired = ", ".join(res.get("fired", [])) or "none (flat)"
            extra = " · HALTED" if res.get("halted") else (" · CIRCUIT BREAKER" if res.get("breaker") else "")
            self.tg.send(f"⚙️ daily book {kind} rebalance {day}: {fired}{extra}")
        return res

    def stops(self, kind: str, day: str) -> None:
        led = Ledger.load()
        if not any(l["kind"] == kind for l in led.open_lots):
            return
        hit = self.book(led).check_stops(kind, day)
        if hit:
            self.save(led, f"stop {day}")
            self.tg.send(f"🛑 daily book STOP hit: {', '.join(hit)}")

    def digest(self, day: str, legacy: bool = True) -> None:
        if legacy:
            subprocess.run(LEGACY_DIGEST, shell=True, check=False)
            if self.commit:
                git_commit(SIM_LEDGERS, "chore(sims): paper ledger update [skip ci]")
        led = Ledger.load()
        msg = report(led, day, self.mkt.equity(), led.last_digest())
        self.tg.send(msg)
        mark_digest(led, day)
        self.save(led, f"digest {day}")

    # ---- daemon ----
    def daemon(self, minutes: int) -> None:
        end = time.time() + minutes * 60
        last_crypto_stop = 0.0
        self.tg.send("🫀 daily-book daemon up") if "--announce" in sys.argv else None
        while time.time() < end:
            try:
                self.tick(last_crypto_stop)
                if time.time() - last_crypto_stop > 300:
                    last_crypto_stop = time.time()
            except Exception as e:  # noqa: BLE001
                print("tick error:", repr(e))
            time.sleep(60)

    def tick(self, last_crypto_stop: float) -> None:
        now_utc = datetime.now(timezone.utc)
        et = _et_now()
        day = et.strftime("%Y-%m-%d")
        led = Ledger.load()
        clock = self.mkt.clock()
        # ---- equities ----
        if clock.is_open:
            close = clock.next_close.astimezone(timezone.utc)
            if now_utc >= close - timedelta(minutes=10):
                if f"equity:{day}" not in led.done:
                    self.rebalance("equity", day)
            else:
                self.stops("equity", day)
        # digest once per trading day, after the close
        led = Ledger.load()
        eq_done = led.done.get(f"equity:{day}")
        if (eq_done and f"digest:{day}" not in led.done and not clock.is_open
                and time.time() >= eq_done.get("at", 0) + 25 * 60):   # daily bars final
            self.digest(day)
        # ---- crypto (UTC day closes at 00:00) ----
        cday = now_utc.strftime("%Y-%m-%d")
        if now_utc.hour == 23 and now_utc.minute >= 50:
            if f"crypto:{cday}" not in Ledger.load().done:
                self.rebalance("crypto", cday)
        elif time.time() - last_crypto_stop > 300:
            self.stops("crypto", cday)


def main(argv) -> int:
    commit = "--commit" in argv
    r = Runner(commit=commit)
    day = _et_now().strftime("%Y-%m-%d")
    if "--status" in argv:
        led = Ledger.load()
        print("halted:", is_halted(), "| equity:", r.mkt.equity(), "| clock open:", r.mkt.clock().is_open)
        print("open lots:", [(l["pair"], l["qty"], l["entry"]) for l in led.open_lots])
        print("done:", list(led.done)[-6:])
    if "--signals" in argv:
        led = Ledger()
        b = r.book(led)
        for kind in ("equity", "crypto"):
            syms = sorted({p["symbol"] for p in b.pairs if p["kind"] == kind})
            bars = {}
            for s_ in syms:
                try:
                    bars[s_] = r.mkt.daily_bars(s_, kind)
                except Exception as e:  # noqa: BLE001
                    print(kind, s_, "bars:", e)
            print(kind, "firing now:", [f"{p['strategy']}@{p['symbol']}" for p in b.firing(kind, bars)])
    if "--rebalance" in argv:
        kind = argv[argv.index("--rebalance") + 1]
        d = datetime.now(timezone.utc).strftime("%Y-%m-%d") if kind == "crypto" else day
        r.rebalance(kind, d)
    if "--report" in argv:
        led = Ledger.load()
        msg = report(led, day, r.mkt.equity(), led.last_digest())
        print(msg.replace("<b>", "").replace("</b>", ""))
        if "--telegram" in argv:
            r.tg.send(msg)
        if "--mark" in argv:
            mark_digest(led, day)
            r.save(led, f"digest {day}")
    if "--daemon" in argv:
        mins = int(argv[argv.index("--minutes") + 1]) if "--minutes" in argv else 320
        r.daemon(mins)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
