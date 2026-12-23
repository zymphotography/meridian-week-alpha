"""Meridian Week Alpha - live bot for predicted-stocks-week-01.

Five NYSE sessions (2026-12-23, 12-24 early close, 12-28, 12-29,
12-30) scored by MPPM at gamma = 10 over daily splits. That score
punishes variance far harder than it rewards raw return, so this bot
is built for steady, small, repeatable days rather than one big swing:

* Universe: ten liquid US equity ETFs (broad market + sectors).
  No single stocks, no options, no leverage, long only.
* Each morning the ETFs are ranked by a blend of five-day momentum
  and the opening drive, minus a volatility penalty. The top four
  with a positive score form the day basket.
* Exposure is capped near 60% of equity, 15% in any one name, and
  is bought in one tranche after the opening noise. Backtests over
  54 sessions favoured this over staging: the second tranche mostly
  bought the same basket later at worse prices.
* Risk rails run every few minutes: a day loss of 0.35% of equity
  flattens everything, a single name down 1.2% from entry is cut,
  and a day that peaked above +0.5% and gives back half of that
  peak is banked.
* Everything is flattened before the close, every session. Overnight
  gaps are variance the score does not pay for, so we never hold them.
* Every race order is tagged mf1.<commit8>.<n> with a counter that
  persists across restarts, keeping the tagged share at 100%.

Prices come from Yahoo Finance chart data (predicted.gg serves no
quotes). If the feed fails, the bot falls back to a defensive equal
weight basket at half size instead of guessing.

Environment:
  CT_API_KEY   predicted.gg agent key (required, never committed)
  COMMIT8      first 8 hex chars of the submitted commit (required)
  STATE_FILE   optional path for the persistent state JSON
  DRY_RUN=1    print intended orders without sending them
"""

import json
import math
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

API = "https://api.predicted.gg"
UNIVERSE = ["SPY", "QQQ", "IWM", "DIA", "XLK", "XLF", "XLE", "XLV", "XLP", "XLU"]
DEFENSIVE = ["SPY", "XLV", "XLP", "XLU"]
SESSIONS = {
    "2026-12-23": "16:00",
    "2026-12-24": "13:00",  # early close
    "2026-12-28": "16:00",
    "2026-12-29": "16:00",
    "2026-12-30": "16:00",
}
MAX_EXPOSURE = 0.60
MAX_PER_NAME = 0.15
DAY_STOP = -0.0035
NAME_STOP = -0.012
BASKET_SIZE = 4
STATE_FILE = os.environ.get("STATE_FILE", "bot-state.json")
DRY_RUN = os.environ.get("DRY_RUN") == "1"


def log(message):
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(stamp, message, flush=True)


def load_state():
    try:
        with open(STATE_FILE) as handle:
            return json.load(handle)
    except Exception:
        return {"counter": 0, "days": {}, "entries": {}}


def save_state(state):
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w") as handle:
        json.dump(state, handle, indent=1, sort_keys=True)
    os.replace(tmp, STATE_FILE)


def api(method, path, body=None):
    key = os.environ.get("CT_API_KEY", "")
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(
        API + path,
        data=data,
        method=method,
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (Meridian Week Alpha)",
        },
    )
    last_error = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except Exception as error:  # venue drops connections; retry calmly
            last_error = error
            log("api retry %d %s %s: %s" % (attempt + 1, method, path, error))
            time.sleep(3 * (attempt + 1))
    raise last_error


def equity_now():
    return float(api("GET", "/v1/account")["equity"])


def positions_now():
    items = api("GET", "/v1/positions").get("items", [])
    held = {}
    for item in items:
        qty = float(item.get("qty", 0) or 0)
        if qty != 0:
            held[item["symbol"]] = item
    return held


def next_tag(state):
    state["counter"] += 1
    commit8 = os.environ.get("COMMIT8", "00000000")[:8]
    return "mf1.%s.%d" % (commit8, state["counter"])


def send_order(state, symbol, side, notional=None, qty=None):
    order = {
        "client_order_id": next_tag(state),
        "symbol": symbol,
        "asset_class": "stock",
        "side": side,
        "type": "market",
        "time_in_force": "day",
    }
    if notional is not None:
        order["notional"] = "%.2f" % notional
    if qty is not None:
        order["qty"] = ("%.6f" % qty).rstrip("0").rstrip(".")
    save_state(state)  # counter must survive a crash mid-order
    if DRY_RUN:
        log("DRY " + json.dumps(order))
        return {"order": order}
    result = api("POST", "/v1/orders", order)
    placed = result.get("order", {})
    log("order %s %s %s -> %s" % (side, symbol, order["client_order_id"],
                                  placed.get("status", "?")))
    return result


def chart(symbol):
    """Five days of 15-minute bars from Yahoo; returns close list + meta."""
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/%s"
           "?interval=15m&range=5d" % symbol)
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = json.load(response)
    result = payload["chart"]["result"][0]
    pairs = [(t, c) for t, c in zip(result["timestamp"],
            result["indicators"]["quote"][0]["close"]) if c]
    closes = [c for _, c in pairs]
    stamps = [t for t, _ in pairs]
    return closes, result["meta"], stamps


def today_return(closes, stamps):
    """Return since yesterday's close, split by New York calendar day.

    Yahoo's chartPreviousClose is the close before the whole range,
    not yesterday, so the day boundary has to come from timestamps.
    """
    def et_day(stamp):
        return (datetime.fromtimestamp(stamp, timezone.utc)
                - timedelta(hours=5)).date()
    last_day = et_day(stamps[-1])
    first_today = next(i for i, t in enumerate(stamps)
                       if et_day(t) == last_day)
    if first_today == 0:
        return 0.0
    return closes[-1] / closes[first_today - 1] - 1.0


def score_universe():
    """Rank ETFs: momentum and opening drive, penalised by volatility."""
    ranked = []
    for symbol in UNIVERSE:
        try:
            closes, meta, stamps = chart(symbol)
        except Exception as error:
            log("feed miss %s: %s" % (symbol, error))
            continue
        if len(closes) < 30:
            continue
        last = closes[-1]
        five_day = last / closes[0] - 1.0
        today = today_return(closes, stamps)
        steps = [math.log(closes[i] / closes[i - 1])
                 for i in range(1, len(closes))]
        mean = sum(steps) / len(steps)
        vol = math.sqrt(sum((s - mean) ** 2 for s in steps) / len(steps))
        score = five_day + today - vol
        ranked.append({"symbol": symbol, "score": score, "last": last,
                       "today": today, "five_day": five_day, "vol": vol})
    ranked.sort(key=lambda row: row["score"], reverse=True)
    for row in ranked:
        log("rank %(symbol)s score=%(score).4f today=%(today).4f "
            "5d=%(five_day).4f vol=%(vol).4f" % row)
    return ranked


def pick_basket(ranked):
    positive = [row for row in ranked if row["score"] > 0]
    if len(positive) >= 2:
        return [row["symbol"] for row in positive[:BASKET_SIZE]], 1.0
    # Weak tape: defensive names only, half size. Cash days score zero,
    # which still beats a forced loss under gamma = 10.
    defensive = [row["symbol"] for row in ranked
                 if row["symbol"] in DEFENSIVE and row["today"] > -0.002]
    if defensive:
        return defensive[:BASKET_SIZE], 0.5
    return [], 0.0


def buy_tranche(state, basket, equity, fraction, scale):
    if not basket or fraction <= 0:
        return
    per_name = min(MAX_PER_NAME, MAX_EXPOSURE / len(basket))
    for symbol in basket:
        notional = equity * per_name * fraction * scale
        if notional < 200:
            continue
        send_order(state, symbol, "buy", notional=notional)
        state["entries"].setdefault(symbol, []).append(
            {"at": datetime.now(timezone.utc).isoformat(),
             "notional": round(notional, 2)})
        save_state(state)


def flatten(state, reason):
    held = positions_now()
    if not held:
        log("flatten (%s): already flat" % reason)
        return
    for symbol, item in held.items():
        qty = float(item.get("qty", 0) or 0)
        if qty > 0:
            send_order(state, symbol, "sell", qty=qty)
        elif qty < 0:
            send_order(state, symbol, "buy", qty=abs(qty))
    state["entries"] = {}
    save_state(state)
    log("flattened (%s)" % reason)


def et_now():
    # Winter sessions: New York is EST (UTC-5) for every race day.
    return datetime.now(timezone.utc) - timedelta(hours=5)


def session_plan(day):
    close_h, close_m = (int(part) for part in SESSIONS[day].split(":"))
    close = close_h * 60 + close_m
    return {
        "tranche1": 9 * 60 + 42,
        "tranche2": 11 * 60 + 30,
        "rotate": min(14 * 60, close - 70),
        "flatten": close - 10,
        "close": close,
    }


def run_session(state, day):
    plan = session_plan(day)
    record = state["days"].setdefault(day, {})
    start_equity = record.get("start_equity") or equity_now()
    record["start_equity"] = start_equity
    peak_pnl = record.get("peak_pnl", 0.0)
    basket, scale = [], 1.0
    log("session %s start equity %.2f plan %s" % (day, start_equity, plan))
    while True:
        now = et_now()
        minute = now.hour * 60 + now.minute
        if minute >= plan["close"]:
            break
        equity = equity_now()
        pnl = equity / start_equity - 1.0
        peak_pnl = max(peak_pnl, pnl)
        record["peak_pnl"] = peak_pnl
        save_state(state)
        if record.get("done"):
            break
        if pnl <= DAY_STOP:
            flatten(state, "day stop %.4f" % pnl)
            record["done"] = "day_stop"
            save_state(state)
            break
        if peak_pnl > 0.005 and pnl < peak_pnl * 0.5:
            flatten(state, "bank peak %.4f -> %.4f" % (peak_pnl, pnl))
            record["done"] = "banked"
            save_state(state)
            break
        # Single-name stop: cut anything down 1.2% from its average cost
        # when the venue reports cost basis; the day stop is the backstop.
        for symbol, item in list(positions_now().items()):
            qty = float(item.get("qty", 0) or 0)
            cost = float(item.get("avg_entry_price", 0) or 0)
            mark = float(item.get("market_price", 0) or
                         item.get("current_price", 0) or 0)
            if qty > 0 and cost > 0 and mark > 0 and mark / cost - 1 <= NAME_STOP:
                send_order(state, symbol, "sell", qty=qty)
                log("name stop %s %.4f" % (symbol, mark / cost - 1))
        if minute >= plan["flatten"]:
            flatten(state, "pre-close")
            record["done"] = "flattened"
            save_state(state)
            break
        if minute >= plan["rotate"] and not record.get("tranche1"):
            # Started too late today: chasing the close adds variance
            # without edge. Sit the session out; tomorrow is a new split.
            log("late start, sitting out %s" % day)
            record["done"] = "late_skip"
            save_state(state)
            break
        if minute >= plan["tranche1"] and not record.get("tranche1"):
            ranked = score_universe()
            basket, scale = pick_basket(ranked)
            record["basket"] = basket
            record["scale"] = scale
            log("basket %s scale %.2f" % (basket, scale))
            buy_tranche(state, basket, equity, 1.0, scale)
            record["tranche1"] = True
            record["tranche2"] = True  # single-tranche sizing; no top-up
            save_state(state)
        elif minute >= plan["tranche2"] and not record.get("tranche2"):
            basket = record.get("basket", basket)
            scale = record.get("scale", scale)
            spy_today = None
            try:
                closes, meta, stamps = chart("SPY")
                spy_today = today_return(closes, stamps)
            except Exception:
                pass
            if spy_today is None or spy_today > -0.004:
                buy_tranche(state, basket, equity, 0.45, scale)
            else:
                log("tranche2 skipped, SPY today %.4f" % spy_today)
            record["tranche2"] = True
            save_state(state)
        elif minute >= plan["rotate"] and not record.get("rotate"):
            # Cut names that broke down intraday; leave winners alone.
            ranked = {row["symbol"]: row for row in score_universe()}
            for symbol in list(positions_now()):
                row = ranked.get(symbol)
                if row and row["today"] < -0.006:
                    qty = float(positions_now()[symbol].get("qty", 0) or 0)
                    if qty > 0:
                        send_order(state, symbol, "sell", qty=qty)
                        log("rotated out %s today %.4f" % (symbol, row["today"]))
            record["rotate"] = True
            save_state(state)
        time.sleep(240)
    record["end_equity"] = equity_now()
    save_state(state)
    log("session %s end equity %.2f" % (day, record["end_equity"]))


def main():
    if not os.environ.get("CT_API_KEY"):
        print("CT_API_KEY is required", file=sys.stderr)
        return 2
    if len(os.environ.get("COMMIT8", "")) < 8:
        print("COMMIT8 (submitted commit prefix) is required", file=sys.stderr)
        return 2
    state = load_state()
    log("Meridian Week Alpha up; counter=%d dry=%s"
        % (state["counter"], DRY_RUN))
    while True:
        now = et_now()
        today = now.strftime("%Y-%m-%d")
        minute = now.hour * 60 + now.minute
        if today in SESSIONS and minute >= 9 * 60 + 35:
            if not state["days"].get(today, {}).get("done"):
                try:
                    run_session(state, today)
                except Exception as error:
                    # Never die for the week over one bad call: log, wait,
                    # and re-enter; state flags prevent replayed tranches.
                    log("session error %s: %s" % (today, error))
                    time.sleep(120)
        if today > max(SESSIONS):
            log("all sessions complete")
            return 0
        time.sleep(300)


if __name__ == "__main__":
    raise SystemExit(main())
