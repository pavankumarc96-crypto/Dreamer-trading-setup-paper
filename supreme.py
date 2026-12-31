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

CAPITAL = 30000
MARGIN = 10000
LEVERAGE = 5
MAX_OPEN = 3
MAX_DAY = 3
MIN_SCORE = 75
SL_PCT = 1.0
CHARGE = 40
DAILY_LOSS = float(get("DAILY_LOSS", 2000))
PAUSED = bool(get("PAUSED", False))
AVOID = {clean(x) for x in get("AVOID", [])}
MANUAL_EXIT = {clean(x) for x in get("MANUAL_EXIT", [])}

today = now().strftime("%Y-%m-%d")
if state.get("date") != today:
    state.update({
        "date": today,
        "cash": CAPITAL,
        "day_pnl": 0,
        "trades_today": 0,
        "open": state.get("open", []),
        "closed": state.get("closed", []),
        "alerts": state.get("alerts", []),
        "exited_today": [],
    })
state.setdefault("cash", CAPITAL)
state.setdefault("open", [])
state.setdefault("closed", [])
state.setdefault("alerts", [])
state.setdefault("exited_today", [])
state.setdefault("day_pnl", 0)
state.setdefault("trades_today", 0)

def alert(msg):
    print("ALERT:", msg)
    state["alerts"].append({
        "time": now().strftime("%H:%M"),
        "msg": msg,
    })
    state["alerts"] = state["alerts"][-50:]

SYMBOLS = [
    "RELIANCE", "TCS", "HDFCBANK", "INFY",
    "ICICIBANK", "SBIN", "BHARTIARTL", "ITC",
    "LT", "KOTAKBANK", "AXISBANK", "MARUTI",
    "TITAN", "SUNPHARMA", "ULTRACEMCO", "NTPC",
    "POWERGRID", "M&M", "TATAMOTORS", "ADANIENT",
    "TRENT", "BEL", "VBL", "PERSISTENT",
    "COFORGE", "POLYCAB", "DIXON", "OBEROIRLTY",
    "VOLTAS", "AUROPHARMA", "LUPIN", "TATAPOWER",
    "INDHOTEL", "MPHASIS", "ASHOKLEY",
]

def get_data(sym):
    try:
        import yfinance as yf
        ticker = yf.Ticker(sym + ".NS")
        h = ticker.history(period="5d", interval="15m")
        if h is None or len(h) < 50:
            h = ticker.history(period="6mo", interval="1d")
        return h if h is not None and len(h) >= 50 else None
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
        ema20 = float(close.ewm(span=20).mean().iloc[-1])
        ema50 = float(close.ewm(span=50).mean().iloc[-1])
        diff = close.diff()
        gain = diff.clip(lower=0).rolling(14).mean()
        loss = -diff.clip(upper=0).rolling(14).mean()
        rsi_series = 100 - (100 / (1 + gain / loss))
        rsi = float(rsi_series.iloc[-1])
        vol = float(h["Volume"].iloc[-1])
        avg_vol = float(h["Volume"].rolling(20).mean().iloc[-1] or 1)
        daily = close.resample("1D").last().dropna()
        if len(daily) >= 2:
            change = float(daily.iloc[-1] - daily.iloc[-2])
            change = change / float(daily.iloc[-2]) * 100
        else:
            change = 0
        score = 0
        if last > ema20:
            score += 25
        if ema20 > ema50:
            score += 25
        if 50 < rsi < 68:
            score += 25
        if vol > avg_vol:
            score += 25
        rows.append({
            "symbol": sym,
            "price": round(last, 2),
            "change": round(change, 2),
            "rsi": round(rsi, 1),
            "score": score,
        })
        print(sym, round(last, 2), round(change, 2), score)
    rows.sort(key=lambda x: x["score"], reverse=True)
    state["scan_rows"] = rows[:20]
    state["last_scan"] = now().strftime("%H:%M:%S")
    return rows

def check_exits():
    still_open = []
    now_min = now().hour * 60 + now().minute
    for t in state.get("open", []):
        sym = clean(t["symbol"])
        p = price(sym)
        if p is None:
            still_open.append(t)
            continue
        entry = float(t["entry"])
        qty = int(t["qty"])
        highest = max(float(t.get("highest", entry)), p)
        t["highest"] = round(highest, 2)
        initial_sl = entry * (1 - SL_PCT / 100)
        trailing_sl = highest * (1 - SL_PCT / 100)
        t["sl"] = round(max(initial_sl, trailing_sl), 2)
        t.pop("target", None)
        pnl = (p - entry) * qty
        t["ltp"] = round(p, 2)
        t["pnl"] = round(pnl, 2)
        reason = None
        if sym in MANUAL_EXIT:
            reason = "MANUAL EXIT"
        elif now_min >= 900:
            reason = "SQUARE OFF 3 PM"
        elif p <= t["sl"] and highest > entry:
            reason = "TRAILING SL HIT"
        elif p <= t["sl"]:
            reason = "SL HIT"
        if reason:
            net_pnl = pnl - CHARGE
            t.update({
                "exit": round(p, 2),
                "exit_time": now().strftime("%Y-%m-%d %H:%M"),
                "reason": reason,
                "charges": CHARGE,
                "pnl": round(net_pnl, 2),
            })
            margin = float(t.get("margin", MARGIN))
            state["cash"] = float(state.get("cash", CAPITAL))
            state["cash"] += margin + net_pnl
            state["day_pnl"] = float(state.get("day_pnl", 0))
            state["day_pnl"] += net_pnl
            state["closed"].append(t)
            if sym not in state["exited_today"]:
                state["exited_today"].append(sym)
            alert(f"{reason} {sym} Exit {p:.2f} PnL {net_pnl:.2f}")
        else:
            still_open.append(t)
    state["open"] = still_open

def take_trades(rows):
    if PAUSED:
        alert("Bot paused in settings")
        return
    now_min = now().hour * 60 + now().minute
    if now().weekday() >= 5:
        print("Weekend, no entry")
        return
    if now_min < 570 or now_min > 870:
        print("Entry time only 9:30 AM to 2:30 PM")
        return
    open_syms = {clean(t["symbol"]) for t in state.get("open", [])}
    for r in rows:
        if len(state["open"]) >= MAX_OPEN:
            break
        if int(state.get("trades_today", 0)) >= MAX_DAY:
            break
        if float(state.get("day_pnl", 0)) <= -abs(DAILY_LOSS):
            print("Daily loss limit reached")
            break
        sym = r["symbol"]
        if r["score"] < MIN_SCORE:
            continue
        if sym in open_syms or sym in state["exited_today"]:
            continue
        entry = float(r["price"])
        margin = MARGIN
        qty = int((margin * LEVERAGE) // entry) if entry else 0
        if qty <= 0:
            continue
        trade = {
            "symbol": sym,
            "entry": entry,
            "qty": qty,
            "margin": margin,
            "sl": round(entry * (1 - SL_PCT / 100), 2),
            "highest": entry,
            "score": r["score"],
            "time": now().strftime("%H:%M"),
            "entry_time": now().strftime("%Y-%m-%d %H:%M"),
            "ltp": entry,
            "pnl": 0,
        }
        state["cash"] = float(state.get("cash", CAPITAL)) - margin
        state["open"].append(trade)
        state["trades_today"] = int(state.get("trades_today", 0)) + 1
        open_syms.add(sym)
        alert(
            f"BUY {sym} @ {entry} Qty {qty} "
            f"SL {trade['sl']} Trailing SL ON "
            f"Score {r['score']}"
        )

def main():
    print("Supreme Bot started", now())
    check_exits()
    rows = scan()
    take_trades(rows)
    check_exits()
    save("state.json", state)
    print(
        "Done. Open:", len(state["open"]),
        "Cash:", state["cash"],
        "Day PnL:", state.get("day_pnl"),
    )

if __name__ == "__main__":
    main()
