import json, os, re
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

def chart_url(sym):
    return "https://www.tradingview.com/chart/?symbol=NSE%3A" + clean(sym).replace("&", "%26")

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
    state.update({"date": today, "cash": CAPITAL, "day_pnl": 0, "trades_today": 0,
                  "open": state.get("open", []), "closed": state.get("closed", []),
                  "alerts": state.get("alerts", []), "exited_today": []})
for k, v in [("cash", CAPITAL), ("open", []), ("closed", []), ("alerts", []),
             ("exited_today", []), ("day_pnl", 0), ("trades_today", 0)]:
    state.setdefault(k, v)

def alert(msg):
    print("ALERT:", msg)
    state["alerts"].append({"time": now().strftime("%H:%M"), "msg": msg})
    state["alerts"] = state["alerts"][-50:]

SYMBOLS = ["RELIANCE","TCS","HDFCBANK","INFY","ICICIBANK","SBIN","BHARTIARTL","ITC",
"LT","KOTAKBANK","AXISBANK","MARUTI","TITAN","SUNPHARMA","ULTRACEMCO","NTPC",
"POWERGRID","M&M","TMPV","ADANIENT","TRENT","BEL","VBL","PERSISTENT",
"COFORGE","POLYCAB","DIXON","OBEROIRLTY","VOLTAS","AUROPHARMA","LUPIN","TATAPOWER",
"INDHOTEL","MPHASIS","ASHOKLEY"]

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
            rows.append({"symbol": sym, "price": 0, "change": 0, "rsi": 0,
                         "score": 0, "reason": "No data", "chart": chart_url(sym)})
            continue
        close = h["Close"]
        last = float(close.iloc[-1])
        ema9 = float(close.ewm(span=9).mean().iloc[-1])
        ema20 = float(close.ewm(span=20).mean().iloc[-1])
        ema21 = float(close.ewm(span=21).mean().iloc[-1])
        ema50 = float(close.ewm(span=50).mean().iloc[-1])
        diff = close.diff()
        gain = diff.clip(lower=0).rolling(14).mean()
        loss = -diff.clip(upper=0).rolling(14).mean()
        rsi = float((100 - (100 / (1 + gain / loss))).iloc[-1])
        vol = float(h["Volume"].iloc[-1])
        avg_vol = float(h["Volume"].rolling(20).mean().iloc[-1] or 1)
        daily = close.resample("1D").last().dropna()
        change = float(daily.iloc[-1] - daily.iloc[-2]) / float(daily.iloc[-2]) * 100 if len(daily) >= 2 else 0
        try:
            today_df = h[h.index.date == h.index[-1].date()]
            day_open = float(today_df["Open"].iloc[0])
            day_high = float(today_df["High"].max())
            day_low = float(today_df["Low"].min())
            tp = (today_df["High"] + today_df["Low"] + today_df["Close"]) / 3
            vwap = float((tp * today_df["Volume"]).cumsum().iloc[-1] / today_df["Volume"].cumsum().iloc[-1])
        except:
            day_open = day_high = day_low = vwap = last
        try:
            d_high = h["High"].resample("1D").max().dropna()
            d_low = h["Low"].resample("1D").min().dropna()
            prev_high = float(d_high.iloc[-2]); prev_low = float(d_low.iloc[-2])
            resistance = float(d_high.iloc[-21:-1].max()); support = float(d_low.iloc[-21:-1].min())
        except:
            prev_high = prev_low = resistance = support = last
        score = 0
        if last > ema20: score += 25
        if ema20 > ema50: score += 25
        if 50 < rsi < 68: score += 25
        if vol > avg_vol: score += 25
        base_score = score
        score, chart_reason = supreme_final_score(sym, score, float(state.get("day_pnl", 0)))
        score, chart_reason = supreme_extra_score(sym, score, chart_reason)
        sec = SECTOR_OF.get(sym, "OTHER")
        print(sym, round(last, 2), round(change, 2), "FINAL", score, chart_reason)
        rows.append({
            "symbol": sym, "price": round(last, 2), "change": round(change, 2),
            "rsi": round(rsi, 1), "score": score, "base_score": base_score,
            "reason": chart_reason, "trend": "UP" if last > ema20 else "DOWN",
            "ema9": round(ema9, 2), "ema20": round(ema20, 2),
            "ema21": round(ema21, 2), "ema50": round(ema50, 2),
            "volume": int(vol), "avg_volume": int(avg_vol),
            "volume_ratio": round(vol / avg_vol, 2) if avg_vol else 0,
            "vwap": round(vwap, 2), "day_open": round(day_open, 2),
            "day_high": round(day_high, 2), "day_low": round(day_low, 2),
            "prev_high": round(prev_high, 2), "prev_low": round(prev_low, 2),
            "support": round(support, 2), "resistance": round(resistance, 2),
            "sector": sec, "sector_strength": sector_strength().get(sec),
            "candle_pattern": candle_pattern(h),
            "chart_patterns": chart_patterns(sym),
            "bad_news": bad_news(sym), "chart": chart_url(sym),
            "qty": int((MARGIN * LEVERAGE) // last) if last else 0,
            "sl": round(last * (1 - SL_PCT / 100), 2),
        })
    rows.sort(key=lambda x: x["score"], reverse=True)
    state["scan_rows"] = rows
    state["last_scan"] = now().strftime("%Y-%m-%d %H:%M:%S")
    return rows

def check_exits():
    still_open = []
    now_min = now().hour * 60 + now().minute
    for t in state.get("open", []):
        sym = clean(t["symbol"])
        p = price(sym)
        if p is None:
            still_open.append(t); continue
        entry, qty = float(t["entry"]), int(t["qty"])
        highest = max(float(t.get("highest", entry)), p)
        t["highest"] = round(highest, 2)
        t["sl"] = round(max(entry * (1 - SL_PCT/100), highest * (1 - SL_PCT/100)), 2)
        t.pop("target", None)
        pnl = (p - entry) * qty
        t["ltp"], t["pnl"] = round(p, 2), round(pnl, 2)
        t["chart"] = chart_url(sym)
        reason = None
        if sym in MANUAL_EXIT: reason = "MANUAL EXIT"
        elif now_min >= 900: reason = "SQUARE OFF 3 PM"
        elif p <= t["sl"] and highest > entry: reason = "TRAILING SL HIT"
        elif p <= t["sl"]: reason = "SL HIT"
        if reason:
            net_pnl = pnl - CHARGE
            t.update({"exit": round(p,2), "exit_time": now().strftime("%Y-%m-%d %H:%M"),
                      "reason": reason, "charges": CHARGE, "pnl": round(net_pnl,2)})
            state["cash"] = float(state.get("cash", CAPITAL)) + float(t.get("margin", MARGIN)) + net_pnl
            state["day_pnl"] = float(state.get("day_pnl", 0)) + net_pnl
            state["closed"].append(t)
            record_trade(dict(t))
            if sym not in state["exited_today"]: state["exited_today"].append(sym)
            alert(f"{reason} {sym} Exit {p:.2f} PnL {net_pnl:.2f}")
            telegram(f"{reason} {sym} Exit {p:.2f} PnL {net_pnl:.2f}")
        else:
            still_open.append(t)
    state["open"] = still_open

def take_trades(rows):
    if PAUSED:
        alert("Bot paused in settings"); return
    now_min = now().hour * 60 + now().minute
    if now().weekday() >= 5:
        print("Weekend, no entry"); return
    if now_min < 570 or now_min > 870:
        print("Entry time only 9:30 AM to 2:30 PM"); return
    open_syms = {clean(t["symbol"]) for t in state.get("open", [])}
    for r in rows:
        if len(state["open"]) >= MAX_OPEN or int(state.get("trades_today",0)) >= MAX_DAY: break
        if float(state.get("day_pnl",0)) <= -abs(DAILY_LOSS):
            print("Daily loss limit reached"); break
        sym = r["symbol"]
        if r["score"] < MIN_SCORE or sym in open_syms or sym in state["exited_today"]: continue
        entry = float(r["price"])
        qty = int((MARGIN * LEVERAGE) // entry) if entry else 0
        if qty <= 0: continue
        trade = {"symbol": sym, "entry": entry, "qty": qty, "margin": MARGIN,
                 "sl": round(entry*(1-SL_PCT/100),2), "highest": entry, "score": r["score"],
                 "entry_reason": r.get("reason",""), "time": now().strftime("%H:%M"),
                 "entry_time": now().strftime("%Y-%m-%d %H:%M"), "ltp": entry, "pnl": 0,
                 "chart": chart_url(sym), "rsi": r.get("rsi"), "trend": r.get("trend"),
                 "vwap": r.get("vwap"), "sector": r.get("sector")}
        state["cash"] = float(state.get("cash", CAPITAL)) - MARGIN
        state["open"].append(trade)
        state["trades_today"] = int(state.get("trades_today",0)) + 1
        open_syms.add(sym)
        alert(f"BUY {sym} @ {entry} Qty {qty} SL {trade['sl']} Score {r['score']} {r.get('reason','')}")
        telegram(f"BUY {sym} @ {entry} Qty {qty} SL {trade['sl']} Score {r['score']}")
        angel_place_order(sym, qty, entry)

def main():
    print("Supreme Bot started", now())
    state["sector"] = sector_strength()
    state["global"] = global_mood()
    state["pcr"] = options_pcr()
    state["fii_dii"] = fii_dii()
    state["vix"] = india_vix()
    ok, why = market_ok()
    state["market_ok"] = ok; state["market_reason"] = why
    state["learn"] = learn_report()
    print("SECTOR:", state["sector"])
    print("GLOBAL:", state["global"], "PCR:", state["pcr"], "FII/DII:", state["fii_dii"])
    print("VIX:", state["vix"], "MARKET:", ok, why)
    print("LEARN:", state["learn"])
    check_exits(); rows = scan(); take_trades(rows); check_exits()
    state["learn"] = learn_report()
    save("state.json", state)
    print("Done. Open:", len(state["open"]), "Cash:", state["cash"], "Day PnL:", state.get("day_pnl"))

import datetime as dt
try:
    import requests
except:
    requests = None

RESULT_DATES = dict(get("RESULT_DATES", {}))
BLOCKED_STOCKS = {clean(x) for x in get("BLOCKED_STOCKS", [])}
DAILY_LOSS_LIMIT = -1500
_market_cache = None; _news_cache = {}; _sector_cache = None
_pcr_cache = "NOT_CHECKED"; _fii_cache = "NOT_CHECKED"; _pattern_cache = {}
SECTOR_OF = {"HDFCBANK":"BANK","ICICIBANK":"BANK","SBIN":"BANK","KOTAKBANK":"BANK","AXISBANK":"BANK",
"TCS":"IT","INFY":"IT","PERSISTENT":"IT","COFORGE":"IT","MPHASIS":"IT","MARUTI":"AUTO","M&M":"AUTO",
"TMPV":"AUTO","ASHOKLEY":"AUTO","SUNPHARMA":"PHARMA","AUROPHARMA":"PHARMA","LUPIN":"PHARMA",
"ITC":"FMCG","VBL":"FMCG","RELIANCE":"ENERGY","NTPC":"ENERGY","POWERGRID":"ENERGY",
"TATAPOWER":"ENERGY","ADANIENT":"ENERGY","BHARTIARTL":"TELECOM","LT":"INFRA",
"ULTRACEMCO":"CEMENT","TITAN":"CONSUMER","TRENT":"CONSUMER","BEL":"DEFENCE",
"POLYCAB":"ELECTRICAL","DIXON":"ELECTRONICS","OBEROIRLTY":"REALTY",
"VOLTAS":"CONSUMER","INDHOTEL":"HOTEL"}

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
    d = _data("^INDIAVIX", "5d", "15m")
    try: return round(float(d["Close"].dropna().iloc[-1]), 2)
    except: return None

def market_ok():
    global _market_cache
    if _market_cache is not None: return _market_cache
    vix = india_vix()
    if vix and vix > 22:
        _market_cache = (False, f"VIX high {vix:.1f}"); return _market_cache
    nifty = _data("^NSEI", "5d", "15m")
    try:
        state["nifty"] = round(float(nifty["Close"].iloc[-1]), 2)
        state["nifty_ema20"] = round(float(nifty["Close"].ewm(span=20).mean().iloc[-1]), 2)
        if float(nifty["Close"].iloc[-1]) < float(nifty["Close"].ewm(span=20).mean().iloc[-1]):
            _market_cache = (False, "NIFTY below EMA20"); return _market_cache
    except: pass
    _market_cache = (True, "OK"); return _market_cache

def sector_strength():
    global _sector_cache
    if _sector_cache is not None: return _sector_cache
    out = {}
    for name, sym in {"BANK":"^NSEBANK","IT":"^CNXIT","AUTO":"^CNXAUTO","PHARMA":"^CNXPHARMA","FMCG":"^CNXFMCG"}.items():
        d = _data(sym, "5d", "15m")
        try: out[name] = round((float(d["Close"].iloc[-1])/float(d["Close"].iloc[0])-1)*100, 2)
        except: out[name] = None
    _sector_cache = out; return out

def global_mood():
    out = {}
    items = {"SP500_FUT":("ES=F","^GSPC"),"NASDAQ_FUT":("NQ=F","^IXIC"),
             "USDINR":("INR=X",None),"CRUDE":("CL=F","BZ=F")}
    for name, (sym, fallback) in items.items():
        value = None
        for s in [sym, fallback]:
            if not s: continue
            for period, interval in [("5d","1h"),("5d","1d"),("1mo","1d")]:
                d = _data(s, period, interval)
                try:
                    value = round(float(d["Close"].dropna().iloc[-1]), 2)
                    break
                except: pass
            if value is not None: break
        out[name] = value
    return out

def _nse_get(url):
    if not requests: return None
    for attempt in range(2):
        try:
            s = requests.Session()
            s.headers.update({"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                              "Accept":"application/json,text/plain,*/*",
                              "Accept-Language":"en-US,en;q=0.9",
                              "Referer":"https://www.nseindia.com/option-chain"})
            s.get("https://www.nseindia.com", timeout=8)
            s.get("https://www.nseindia.com/option-chain", timeout=8)
            r = s.get(url, timeout=8)
            print("NSE status:", r.status_code, url.split("?")[0])
            if r.status_code == 200:
                return r.json()
        except Exception as e:
            print("NSE data blocked:", e)
    return None

def options_pcr():
    global _pcr_cache
    if _pcr_cache != "NOT_CHECKED": return _pcr_cache
    data = _nse_get("https://www.nseindia.com/api/option-chain-indices?symbol=NIFTY")
    try:
        rows = data["records"]["data"]
        pe = sum(d.get("PE",{}).get("openInterest",0) for d in rows)
        ce = sum(d.get("CE",{}).get("openInterest",0) for d in rows)
        if not ce:
            pe = data["filtered"]["PE"]["totOI"]
            ce = data["filtered"]["CE"]["totOI"]
        _pcr_cache = round(pe/ce,2) if ce else None
    except: _pcr_cache = None
    return _pcr_cache

def fii_dii():
    global _fii_cache
    if _fii_cache != "NOT_CHECKED": return _fii_cache
    _fii_cache = _nse_get("https://www.nseindia.com/api/fiidiiTradeReact")
    return _fii_cache

def bad_news(symbol):
    name = clean(symbol)
    if name in _news_cache: return _news_cache[name]
    result = False
    if requests:
        try:
            query = requests.utils.quote(f'"{name}" NSE stock India')
            url = f"https://news.google.com/rss/search?q={query}+when:2d&hl=en-IN&gl=IN&ceid=IN:en"
            txt = requests.get(url, timeout=8, headers={"User-Agent":"Mozilla/5.0"}).text
            titles = re.findall(r"<item>.*?<title>(.*?)</title>", txt, re.S | re.I)[:5]
            titles = [re.sub(r"<.*?>", "", t).lower() for t in titles]
            bad = ["fraud","scam","raid","sebi ban","trading suspended",
                   "defaulted","insolvency","bankruptcy","arrested"]
            result = any(any(w in t for w in bad) for t in titles)
            if result: print(name, "BAD NEWS TITLE:", titles)
        except Exception as e:
            print(name, "news check failed, not blocking:", e)
            result = False
    _news_cache[name] = result; return result

def telegram(msg):
    token, chat = os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat or not requests:
        print("TELEGRAM OFF:", msg); return
    try:
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      data={"chat_id":chat,"text":msg}, timeout=8)
    except Exception as e: print("Telegram error:", e)

def record_trade(trade):
    data = load("trade_journal.json", [])
    trade["time"] = str(dt.datetime.now()); data.append(trade)
    save("trade_journal.json", data)

def learn_report():
    data = [t for t in load("trade_journal.json", []) if "pnl" in t]
    out = {}
    for t in data:
        for setup in str(t.get("entry_reason") or "NONE").split(","):
            out.setdefault(setup, []).append(float(t["pnl"]))
    return {p:
