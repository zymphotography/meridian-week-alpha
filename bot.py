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
    "2026-12-24": "13:00",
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
DRY_RUN = os.environ.get("DRY_RUN", "") == "1"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"


def log(msg):
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"[{ts}] {msg}", flush=True)


def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"counter": 0, "days": {}, "entries": {}}


def save_state(state):
    tmp = f"{STATE_FILE}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
    os.replace(tmp, STATE_FILE)


def et_now():
    return datetime.now(timezone.utc) - timedelta(hours=5)


def api(method, path, body=None):
    url = f"{API}{path}"
    headers = {
        "Authorization": f"Bearer {os.environ['CT_API_KEY']}",
        "User-Agent": UA,
        "Accept": "application/json",
    }
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    last_err = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, data=data, headers=headers, method=method)
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except Exception as exc:
            last_err = exc
            if attempt < 3:
                time.sleep(1.5 * (attempt + 1))
    raise last_err


def equity_now():
    return float(api("GET", "/v1/account")["equity"])


def positions_now():
    data = api("GET", "/v1/positions")
    out = {}
    for item in data.get("items", []):
        qty = float(item.get("qty", 0))
        if qty != 0:
            out[item["symbol"]] = item
    return out


def chart(symbol):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=15m&range=5d"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=15) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    result = payload["chart"]["result"][0]
    stamps_raw = result.get("timestamp") or []
    closes_raw = result["indicators"]["quote"][0].get("close") or []
    closes = []
    stamps = []
    for c, s in zip(closes_raw, stamps_raw):
        if c is not None:
            closes.append(float(c))
            stamps.append(int(s))
    return closes, stamps


def today_return(closes, stamps):
    if not closes or len(closes) != len(stamps):
        return None
    last_day = (datetime.fromtimestamp(stamps[-1], tz=timezone.utc) - timedelta(hours=5)).date()
    prev_close = None
    for c, s in zip(closes, stamps):
        d = (datetime.fromtimestamp(s, tz=timezone.utc) - timedelta(hours=5)).date()
        if d < last_day:
            prev_close = c
    if prev_close is None or prev_close == 0:
        return None
    return closes[-1] / prev_close - 1.0


def score_universe():
    ranked = []
    for sym in UNIVERSE:
        try:
            closes, stamps = chart(sym)
            if len(closes) < 30:
                log(f"skip {sym}: only {len(closes)} closes")
                continue
            five = closes[-1] / closes[0] - 1.0
            tret = today_return(closes, stamps)
            today = 0.0 if tret is None else tret
            rets = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))]
            mean = sum(rets) / len(rets)
            vol = math.sqrt(sum((r - mean) ** 2 for r in rets) / (len(rets) - 1))
            score = five + today - vol
            ranked.append({
                "symbol": sym,
                "score": score,
                "five": five,
                "today": today,
                "vol": vol,
            })
        except Exception as exc:
            log(f"score_universe failed for {sym}: {exc}")
    ranked.sort(key=lambda x: x["score"], reverse=True)
    return ranked


def pick_basket(ranked):
    pos = [r["symbol"] for r in ranked if r["score"] > 0]
    if len(pos) >= 2:
        return pos[:BASKET_SIZE], 1.0
    defs = [r["symbol"] for r in ranked if r["symbol"] in DEFENSIVE and r["today"] > -0.002]
    if defs:
        return defs[:BASKET_SIZE], 0.5
    return [], 0.0



def next_tag(state):
    state["counter"] = int(state.get("counter", 0)) + 1
    commit8 = os.environ.get("COMMIT8", "")[:8]
    return "mf1.%s.%d" % (commit8, state["counter"])


def send_order(state, symbol, side, notional=None, qty=None):
    tag = next_tag(state)
    save_state(state)
    body = {
        "client_order_id": tag,
        "symbol": symbol,
        "asset_class": "stock",
        "side": side,
        "type": "market",
        "time_in_force": "day",
    }
    if notional is not None:
        body["notional"] = "%.2f" % float(notional)
    elif qty is not None:
        body["qty"] = ("%f" % float(qty)).rstrip("0").rstrip(".")
    if DRY_RUN:
        log(f"DRY_RUN order {side} {symbol} tag={tag} body={body}")
        return {"status": "dry"}
    order = api("POST", "/v1/orders", body=body)
    log(f"order {side} {symbol} tag={tag} status={order.get('status')}")
    return order


def buy_tranche(state, basket, equity, scale):
    per_name = min(MAX_PER_NAME, MAX_EXPOSURE / max(1, len(basket)))
    entries = state.setdefault("entries", {})
    for symbol in basket:
        notional = equity * per_name * scale
        if notional < 200:
            continue
        send_order(state, symbol, "buy", notional=notional)
        entries.setdefault(symbol, []).append({
            "notional": notional,
            "tag_counter": state["counter"],
        })
    save_state(state)


def flatten(state, reason):
    log(f"flatten: {reason}")
    for symbol, item in positions_now().items():
        qty = float(item.get("qty", 0))
        if qty > 0:
            send_order(state, symbol, "sell", qty=qty)
        elif qty < 0:
            send_order(state, symbol, "buy", qty=abs(qty))
    state["entries"] = {}
    save_state(state)


def session_plan(day):
    hh, mm = SESSIONS[day].split(":")
    close = int(hh) * 60 + int(mm)
    return {
        "tranche1": 582,
        "rotate": min(840, close - 70),
        "flatten": close - 10,
        "close": close,
    }


def run_session(state, day):
    plan = session_plan(day)
    record = state.setdefault("days", {}).setdefault(day, {})
    start_equity = record.get("start_equity")
    if start_equity is None:
        start_equity = equity_now()
        record["start_equity"] = start_equity
    peak_pnl = float(record.get("peak_pnl", 0.0))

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
            flatten(state, "day stop")
            record["done"] = "day_stop"
            save_state(state)
            break
        if peak_pnl > 0.005 and pnl < peak_pnl * 0.5:
            flatten(state, "bank peak")
            record["done"] = "banked"
            save_state(state)
            break

        for symbol, item in positions_now().items():
            qty = float(item.get("qty", 0))
            cost = float(item.get("avg_entry_price") or 0)
            mark = float(item.get("market_price") or item.get("current_price") or 0)
            if qty > 0 and cost > 0 and mark > 0 and (mark / cost - 1.0) <= NAME_STOP:
                send_order(state, symbol, "sell", qty=qty)
                log(f"name stop {symbol} qty={qty} mark={mark} cost={cost}")

        if minute >= plan["flatten"]:
            flatten(state, "pre-close")
            record["done"] = "flattened"
            save_state(state)
            break
        if minute >= plan["rotate"] and not record.get("tranche1"):
            log(f"late start for {day}, skipping")
            record["done"] = "late_skip"
            save_state(state)
            break
        if minute >= plan["tranche1"] and not record.get("tranche1"):
            ranked = score_universe()
            basket, scale = pick_basket(ranked)
            record["basket"] = basket
            record["scale"] = scale
            log(f"tranche1 basket={basket} scale={scale}")
            buy_tranche(state, basket, equity, scale)
            record["tranche1"] = True
            save_state(state)
        elif minute >= plan["rotate"] and not record.get("rotate"):
            ranked = {r["symbol"]: r for r in score_universe()}
            for symbol, item in positions_now().items():
                qty = float(item.get("qty", 0))
                if qty > 0 and symbol in ranked and ranked[symbol]["today"] < -0.006:
                    send_order(state, symbol, "sell", qty=qty)
            record["rotate"] = True
            save_state(state)

        time.sleep(240)

    record["end_equity"] = equity_now()
    save_state(state)
    log(f"session {day} ended end_equity={record['end_equity']:.2f}")


def dry_run_once():
    ranked = score_universe()
    for r in ranked:
        print(
            f"{r['symbol']:4s} score={r['score']:+.5f} five={r['five']:+.5f} "
            f"today={r['today']:+.5f} vol={r['vol']:.5f}"
        )
    basket, scale = pick_basket(ranked)
    print(f"basket={basket} scale={scale}")
    equity = 100000.0
    per_name = min(MAX_PER_NAME, MAX_EXPOSURE / max(1, len(basket)))
    for symbol in basket:
        notional = equity * per_name * scale
        if notional < 200:
            continue
        print(f"intended buy {symbol} notional={notional:.2f}")
    return 0


def main():
    if "--dry-run-once" in sys.argv:
        return dry_run_once()
    if not os.environ.get("CT_API_KEY") or len(os.environ.get("COMMIT8", "")) < 8:
        sys.stderr.write("error: CT_API_KEY and COMMIT8 (>=8 chars) are required\n")
        return 2
    state = load_state()
    log(f"bot up counter={state.get('counter', 0)} dry_run={DRY_RUN}")
    while True:
        now = et_now()
        today = now.strftime("%Y-%m-%d")
        minute = now.hour * 60 + now.minute
        if today in SESSIONS and minute >= 575 and not state.get("days", {}).get(today, {}).get("done"):
            try:
                run_session(state, today)
            except Exception as exc:
                log(f"run_session error: {exc}")
                time.sleep(120)
        if today > max(SESSIONS):
            log("all sessions complete")
            return 0
        time.sleep(300)


if __name__ == "__main__":
    raise SystemExit(main())
