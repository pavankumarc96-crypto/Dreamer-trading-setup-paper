import json, os
import yfinance as yf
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
    state["alerts"].append({"time": now().strftime("%H:%M"), "msg": msg})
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
        rsi = float((100 - (100 / (1 + gain / loss))).iloc[-1])
        vol = float(h["Volume"].iloc[-1])
        avg_vol = float(h["Volume"].rolling(20).mean().iloc[-1] or 1)
        daily = close.resample("1D").last().dropna()
        change = float(daily.iloc[-1] - daily.iloc[-2]) / float(daily.iloc[-2]) * 100 if len(daily) >= 2 else 0
        score = 0
        if last > ema20:
            score += 25
        if ema20 > ema50:
            score += 25
        if 50 < rsi < 68:
            score += 25
        if vol > avg_vol:
            score += 25
        score, chart_reason = supreme_final_score(sym, score, float(state.get("day_pnl", 0)))
        print(sym, round(last, 2), round(change, 2), "FINAL", score, chart_reason)
        rows.append({
            "symbol": sym,
            "price": round(last, 2),
            "change": round(change, 2),
            "rsi": round(rsi, 1),
            "score": score,
            "reason": chart_reason,
        })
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
        t["sl"] = round(max(entry * (1 - SL_PCT / 100), highest * (1 - SL_PCT / 100)), 2)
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
            t.update({"exit": round(p, 2), "exit_time": now().strftime("%Y-%m-%d %H:%M"),
                      "reason": reason, "charges": CHARGE, "pnl": round(net_pnl, 2)})
            margin = float(t.get("margin", MARGIN))
            state["cash"] = float(state.get("cash", CAPITAL)) + margin + net_pnl
            state["day_pnl"] = float(state.get("day_pnl", 0)) + net_pnl
            state["closed"].append(t)
            record_trade(dict(t))
            if sym not in state["exited_today"]:
                state["exited_today"].append(sym)
            alert(f"{reason} {sym} Exit {p:.2f} PnL {net_pnl:.2f}")
            telegram(f"{reason} {sym} Exit {p:.2f} PnL {net_pnl:.2f}")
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
        if len(state["open"]) >= MAX_OPEN or int(state.get("trades_today", 0)) >= MAX_DAY:
            break
        if float(state.get("day_pnl", 0)) <= -abs(DAILY_LOSS):
            print("Daily loss limit reached")
            break
        sym = r["symbol"]
        if r["score"] < MIN_SCORE or sym in open_syms or sym in state["exited_today"]:
            continue
        entry = float(r["price"])
        qty = int((MARGIN * LEVERAGE) // entry) if entry else 0
        if qty <= 0:
            continue
        trade = {"symbol": sym, "entry": entry, "qty": qty, "margin": MARGIN,
                 "sl": round(entry * (1 - SL_PCT / 100), 2), "highest": entry,
                 "score": r["score"], "reason": r.get("reason", ""),
                 "time": now().strftime("%H:%M"), "entry_time": now().strftime("%Y-%m-%d %H:%M"),
                 "ltp": entry, "pnl": 0}
        state["cash"] = float(state.get("cash", CAPITAL)) - MARGIN
        state["open"].append(trade)
        state["trades_today"] = int(state.get("trades_today", 0)) + 1
        open_syms.add(sym)
        alert(f"BUY {sym} @ {entry} Qty {qty} SL {trade['sl']} Score {r['score']} {r.get('reason','')}")
        telegram(f"BUY {sym} @ {entry} Qty {qty} SL {trade['sl']} Score {r['score']}")

def main():
    print("Supreme Bot started", now())
    print("SECTOR:", sector_strength())
    print("GLOBAL:", global_mood(), "PCR:", options_pcr(), "FII/DII:", fii_dii())
    print("LEARN:", learn_report())
    check_exits()
    rows = scan()
    take_trades(rows)
    check_exits()
    save("state.json", state)
    print("Done. Open:", len(state["open"]), "Cash:", state["cash"], "Day PnL:", state.get("day_pnl"))

# ===== SUPREME ADD-ON =====
import datetime as dt
try:
    import requests
except:
    requests = None

RESULT_DATES = {}
BLOCKED_STOCKS = set()
DAILY_LOSS_LIMIT = -1500
_market_cache = None
_news_cache = {}

def _sym(symbol):
    s = str(symbol).upper().strip()
    return s if ("." in s or s.startswith("^") or "=" in s) else s + ".NS"

def _clean(df):
    if df is not None and hasattr(df.columns, "levels"):
        df.columns = df.columns.get_level_values(0)
    return df

def _data(symbol, period, interval):
    try:
        return _clean(yf.download(_sym(symbol), period=period, interval=interval, progress=False, auto_adjust=True))
    except:
        return None

def india_vix():
    d = _data("^INDIAVIX", "2d", "15m")
    try:
        return float(d["Close"].iloc[-1])
    except:
        return None

def market_ok():
    global _market_cache
    if _market_cache is not None:
        return _market_cache
    vix = india_vix()
    if vix and vix > 22:
        _market_cache = (False, f"VIX high {vix:.1f}")
        return _market_cache
    nifty = _data("^NSEI", "5d", "15m")
    try:
        if float(nifty["Close"].iloc[-1]) < float(nifty["Close"].ewm(span=20).mean().iloc[-1]):
            _market_cache = (False, "NIFTY below EMA20")
            return _market_cache
    except:
        pass
    _market_cache = (True, "OK")
    return _market_cache

def sector_strength():
    out = {}
    for name, sym in {"BANK":"^NSEBANK","IT":"^CNXIT","AUTO":"^CNXAUTO","PHARMA":"^CNXPHARMA","FMCG":"^CNXFMCG"}.items():
        d = _data(sym, "5d", "15m")
        try:
            out[name] = round((float(d["Close"].iloc[-1]) / float(d["Close"].iloc[0]) - 1) * 100, 2)
        except:
            out[name] = None
    return out

def global_mood():
    out = {}
    for name, sym in {"SP500_FUT":"ES=F","NASDAQ_FUT":"NQ=F","USDINR":"INR=X","CRUDE":"CL=F"}.items():
        d = _data(sym, "2d", "15m")
        try:
            out[name] = round(float(d["Close"].iloc[-1]), 2)
        except:
            out[name] = None
    return out

def options_pcr():
    return None

def fii_dii():
    return None

def bad_news(symbol):
    name = str(symbol).replace(".NS", "")
    if name in _news_cache:
        return _news_cache[name]
    result = False
    if requests:
        try:
            url = f"https://news.google.com/rss/search?q={name}+stock+fraud+OR+scam+OR+raid&hl=en-IN&gl=IN"
            txt = requests.get(url, timeout=8).text.lower()
            result = any(w in txt for w in ["fraud", "scam", "raid", "default"])
        except:
            result = False
    _news_cache[name] = result
    return result

def telegram(msg):
    token, chat = os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat or not requests:
        print("TELEGRAM OFF:", msg)
        return
    try:
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage", data={"chat_id": chat, "text": msg}, timeout=8)
    except Exception as e:
        print("Telegram error:", e)

def record_trade(trade):
    data = load("trade_journal.json", [])
    trade["time"] = str(dt.datetime.now())
    data.append(trade)
    save("trade_journal.json", data)

def learn_report():
    data = [t for t in load("trade_journal.json", []) if "pnl" in t]
    out = {}
    for t in data:
        out.setdefault(t.get("reason") or "NONE", []).append(float(t["pnl"]))
    return {p: {"trades": len(v), "win_rate": round(sum(x > 0 for x in v) / len(v) * 100, 1), "pnl": round(sum(v), 2)} for p, v in out.items()}

def risk_ok(today_pnl=0):
    if os.path.exists("KILL.txt"):
        return False, "KILL SWITCH ON"
    if today_pnl <= DAILY_LOSS_LIMIT:
        return False, "Daily loss limit hit"
    return True, "OK"

def trailing_sl(entry, price, old_sl):
    return max(old_sl, round(price * 0.99, 2)) if price >= entry * 1.01 else old_sl

def candle_pattern(df):
    a, b = df.iloc[-2], df.iloc[-1]
    body = abs(float(b["Close"]) - float(b["Open"]))
    rng = float(b["High"]) - float(b["Low"]) + 1e-9
    lower = min(float(b["Open"]), float(b["Close"])) - float(b["Low"])
    if b["Close"] > b["Open"] and a["Close"] < a["Open"] and b["Close"] > a["Open"] and b["Open"] < a["Close"]:
        return "BULLISH_ENGULFING"
    if lower > 2 * body and b["Close"] > b["Open"]:
        return "HAMMER"
    if body < 0.1 * rng:
        return "DOJI"
    return None

def supreme_final_score(symbol, old_score, today_pnl=0):
    name = clean(symbol)
    ok, reason = risk_ok(today_pnl)
    if not ok:
        return 0, reason
    if name in BLOCKED_STOCKS:
        return 0, "ASM/GSM blocked"
    if RESULT_DATES.get(name) == str(dt.date.today()):
        return 0, "Results today"
    if bad_news(name):
        return 0, "Bad news"
    ok, reason = market_ok()
    if not ok:
        return 0, reason
    intra = _data(symbol, "5d", "15m")
    daily = _data(symbol, "3mo", "1d")
    if intra is None or daily is None or len(intra) < 30 or len(daily) < 22:
        return int(old_score * 0.5), "Less data"
    today_df = intra[intra.index.date == intra.index[-1].date()]
    if today_df.empty:
        return int(old_score * 0.5), "No today data"
    close = float(today_df["Close"].iloc[-1])
    day_high, day_low = float(today_df["High"].max()), float(today_df["Low"].min())
    prev_high, prev_low = float(daily["High"].iloc[-2]), float(daily["Low"].iloc[-2])
    if close < prev_low or close <= day_low * 1.001:
        return 0, "Below prev low / at day low"
    if float(intra["Volume"].tail(20).mean()) * close < 5000000:
        return 0, "Low liquidity"
    bonus, reasons = 0, []
    if close > prev_high:
        bonus += 8; reasons.append("PrevHighBreak")
    if close >= day_high * 0.997:
        bonus += 5; reasons.append("NearDayHigh")
    if close > day_low * 1.005:
        bonus += 2; reasons.append("AboveDayLow")
    last12 = intra.tail(12)
    h = [float(last12["High"].iloc[i:i+4].max()) for i in (0, 4, 8)]
    l = [float(last12["Low"].iloc[i:i+4].min()) for i in (0, 4, 8)]
    if h[2] > h[1] > h[0] and l[2] > l[1] > l[0]:
        bonus += 5; reasons.append("HH-HL")
    tp = (today_df["High"] + today_df["Low"] + today_df["Close"]) / 3
    vwap = float((tp * today_df["Volume"]).cumsum().iloc[-1] / today_df["Volume"].cumsum().iloc[-1])
    if close > vwap:
        bonus += 5; reasons.append("AboveVWAP")
    if float(intra["Close"].ewm(span=9).mean().iloc[-1]) > float(intra["Close"].ewm(span=21).mean().iloc[-1]):
        bonus += 5; reasons.append("EMA9>21")
    pat = candle_pattern(intra)
    if pat in ("BULLISH_ENGULFING", "HAMMER"):
        bonus += 5; reasons.append(pat)
    resistance = float(daily["High"].iloc[-21:-1].max())
    support = float(daily["Low"].iloc[-21:-1].min())
    if close > resistance:
        bonus += 5; reasons.append("ResistanceBreak")
    elif close > support * 1.02:
        bonus += 2; reasons.append("AboveSupport")
    o, hi, lo = float(today_df["Open"].iloc[-1]), float(today_df["High"].iloc[-1]), float(today_df["Low"].iloc[-1])
    if close > o and hi > lo and (close - o) >= (hi - lo) * 0.5:
        bonus += 5; reasons.append("StrongGreen")
    return min(int(old_score * 0.5) + min(bonus, 50), 100), ",".join(reasons) if reasons else "Weak chart"

def backtest_stock(symbol):
    df = _data(symbol, "59d", "15m")
    if df is None or len(df) < 60:
        return {"symbol": symbol, "trades": 0, "pnl": 0}
    trades = wins = 0; pnl = 0.0; i = 30
    while i < len(df) - 25:
        entry = float(df["Close"].iloc[i])
        ema9 = float(df["Close"].iloc[:i+1].ewm(span=9).mean().iloc[-1])
        ema21 = float(df["Close"].iloc[:i+1].ewm(span=21).mean().iloc[-1])
        if ema9 > ema21 and entry > float(df["High"].iloc[i-20:i].max()):
            sl, target, exit_price = entry * 0.98, entry * 1.04, float(df["Close"].iloc[i+24])
            for j in range(i+1, i+25):
                if float(df["Low"].iloc[j]) <= sl:
                    exit_price = sl; break
                if float(df["High"].iloc[j]) >= target:
                    exit_price = target; break
            profit = (exit_price - entry) / entry * 50000 - 40
            pnl += profit; trades += 1; wins += profit > 0; i += 24
        i += 1
    return {"symbol": symbol, "trades": trades, "win_rate": round(wins / trades * 100, 1) if trades else 0, "pnl_after_charges": round(pnl, 2)}

def angel_robo_order(symbol, token, qty, ltp, paper=True):
    order = {"variety":"ROBO","tradingsymbol":symbol,"symboltoken":str(token),
             "transactiontype":"BUY","exchange":"NSE","ordertype":"LIMIT",
             "producttype":"BO","duration":"DAY","price":str(round(ltp * 1.001, 2)),
             "squareoff":str(round(ltp * 0.04, 2)),"stoploss":str(round(ltp * 0.02, 2)),
             "trailingstoploss":str(round(ltp * 0.01, 2)),"quantity":str(qty)}
    print("ANGEL ROBO PAPER:", order)
    return "PAPER_ONLY" if paper else "LIVE_DISABLED_FOR_SAFETY"

if __name__ == "__main__":
    main()
