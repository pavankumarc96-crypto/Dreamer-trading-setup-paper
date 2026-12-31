import json, os
from datetime import datetime, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30))
def now():
    return datetime.now(IST)

def load(name, default):
    try:
        with open(name) as f:
            return json.load(f)
    except:
        return default

def save(name, data):
    with open(name, "w") as f:
        json.dump(data, f, indent=2)

def clean(sym):
    return str(sym).upper().replace(".NS", "").strip()

settings = load("settings.json", {})
state = load("state.json", {})

def get(key, default):
    return settings.get(key, settings.get(key.lower(), default))

CAPITAL = float(get("CAPITAL", 100000))
MARGIN = float(get("MARGIN", 10000))
LEVERAGE = float(get("LEVERAGE", 5))
MAX_OPEN = int(get("MAX_OPEN", 3))
MAX_DAY = int(get("MAX_DAY", 5))
MIN_SCORE = int(get("MIN_SCORE", 70))
SL_PCT = float(get("SL_PCT", 0.7))
TARGET_PCT = float(get("TARGET_PCT", 1.4))
DAILY_LOSS = float(get("DAILY_LOSS", 2000))
PAUSED = bool(get("PAUSED", False))
AVOID = {clean(x) for x in get("AVOID", [])}
MANUAL_EXIT = {clean(x) for x in get("MANUAL_EXIT", [])}

today = now().strftime("%Y-%m-%d")
if state.get("date") != today:
    state.update({"date": today, "cash": CAPITAL, "day_pnl": 0, "trades_today": 0, "open": state.get("open", []), "closed": [], "alerts": [], "exited_today": []})
state.setdefault("cash", CAPITAL)
state.setdefault("open", [])
state.setdefault("closed", [])
state.setdefault("alerts", [])
state.setdefault("exited_today", [])

def alert(msg):
    print("ALERT:", msg)
    state["alerts"].append({"time": now().strftime("%H:%M"), "msg": msg})
    state["alerts"] = state["alerts"][-50:]

SYMBOLS = ["RELIANCE","TCS","INFY","HDFCBANK","ICICIBANK","SBIN","LT","ITC","HINDUNILVR","BHARTIARTL","KOTAKBANK","AXISBANK","MARUTI","TITAN","SUNPHARMA","NTPC","POWERGRID","ULTRACEMCO","NESTLEIND","ONGC","TATAMOTORS","M&M","BAJFINANCE","HCLTECH","WIPRO","ADANIENT","JSWSTEEL","TATASTEEL","COALINDIA","BPCL"]

def get_data(sym):
    try:
        import yfinance as yf
        h = yf.Ticker(sym + ".NS").history(period="5d", interval="5m")
        return h if h is not None and len(h) >= 20 else None
    except Exception as e:
        print(sym, "data error", e)
        return None

def price(sym):
    h = get_data(sym)
    return float(h["Close"].iloc[-1]) if h is not None else None

def scan():
    rows = []
    for sym in SYMBOLS:
        if sym in AVOID:
            continue
        h = get_data(sym)
        if h is None:
            continue
        close = h["Close"]
        last = float(close.iloc[-1])
        open_ = float(h["Open"].iloc[0])
        high, low = float(h["High"].max()), float(h["Low"].min())
        vol = float(h["Volume"].iloc[-1])
        avg_vol = float(h["Volume"].tail(20).mean() or 1)
        ema9 = float(close.ewm(span=9).mean().iloc[-1])
        ema21 = float(close.ewm(span=21).mean().iloc[-1])
        change = (last - open_) / open_ * 100 if open_ else 0
        score = 0
        if last > ema9: score += 25
        if ema9 > ema21: score += 25
        if change > 0.5: score += 20
        elif change > 0: score += 10
        if vol > avg_vol * 1.5: score += 20
        elif vol > avg_vol: score += 10
        if high > low and last > low + (high - low) * 0.8: score += 10
        rows.append({"symbol": sym, "price": round(last, 2), "change": round(change, 2), "score": score})
        print(sym, round(last, 2), round(change, 2), score)
    rows.sort(key=lambda x: x["score"], reverse=True)
    state["scan_rows"] = rows[:20]
    state["last_scan"] = now().strftime("%H:%M:%S")
    return rows

def check_exits():
    still_open = []
    for t in state.get("open", []):
        sym = clean(t["symbol"])
        p = price(sym)
        if p is None:
            still_open.append(t)
            continue
        pnl = (p - t["entry"]) * t["qty"]
        t["ltp"], t["pnl"] = round(p, 2), round(pnl, 2)
        reason = "MANUAL EXIT" if sym in MANUAL_EXIT else "SL HIT" if p <= t["sl"] else "TARGET HIT" if p >= t["target"] else None
        if reason:
            t.update({"exit": round(p, 2), "exit_time": now().strftime("%H:%M"), "reason": reason})
            state["cash"] = float(state.get("cash", CAPITAL)) + t["margin"] + pnl
            state["day_pnl"] = float(state.get("day_pnl", 0)) + pnl
            state["closed"].append(t)
            state["exited_today"].append(sym)
            alert(f"{reason} {sym} Exit {p:.2f} PnL {pnl:.2f}")
        else:
            still_open.append(t)
    state["open"] = still_open

def take_trades(rows):
    if PAUSED:
        alert("Bot paused in settings")
        return
    open_syms = {clean(t["symbol"]) for t in state.get("open", [])}
    for r in rows:
        if len(state["open"]) >= MAX_OPEN or int(state.get("trades_today", 0)) >= MAX_DAY:
            break
        if float(state.get("day_pnl", 0)) <= -abs(DAILY_LOSS):
            print("Daily loss limit reached")
            break
        sym = r["symbol"]
        if r["score"] < MIN_SCORE or sym in open_syms or sym in state["exited_today"]:
            continue
        entry = float(r["price"])
        margin = min(MARGIN, float(state.get("cash", CAPITAL)))
        qty = int((margin * LEVERAGE) // entry) if entry else 0
        if qty <= 0 or margin <= 0:
            continue
        trade = {"symbol": sym, "entry": entry, "qty": qty, "margin": margin, "sl": round(entry * (1 - SL_PCT / 100), 2), "target": round(entry * (1 + TARGET_PCT / 100), 2), "score": r["score"], "time": now().strftime("%H:%M"), "ltp": entry, "pnl": 0}
        state["cash"] = float(state["cash"]) - margin
        state["open"].append(trade)
        state["trades_today"] = int(state.get("trades_today", 0)) + 1
        open_syms.add(sym)
        alert(f"BUY {sym} @ {entry} Qty {qty} SL {trade['sl']} Target {trade['target']} Score {r['score']}")

def main():
    print("Supreme Bot started", now())
    check_exits()
    rows = scan()
    take_trades(rows)
    check_exits()
    save("state.json", state)
    print("Done. Open:", len(state["open"]), "Cash:", state["cash"], "Day PnL:", state.get("day_pnl"))

if __name__ == "__main__":
    main()
