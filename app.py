import streamlit as st
import requests
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

st.set_page_config(page_title="Dreamer Trading", layout="wide")
st.title("📈 Dreamer Trading")
if st.button("Refresh"):
    st.cache_data.clear()
    st.rerun()

URL = (
    "https://raw.githubusercontent.com/"
    "pavankumarc96-crypto/"
    "Dreamer-trading-setup-paper/main/state.json"
)
CAPITAL = 30000
PER_TRADE = 10000
MAX_TRADES = 3
LEVERAGE = 5
CHARGE = 40
now = datetime.now(ZoneInfo("Asia/Kolkata"))
today = now.date()
now_min = now.hour * 60 + now.minute

stocks = [
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS",
    "INFY.NS", "ICICIBANK.NS", "SBIN.NS",
    "BHARTIARTL.NS", "ITC.NS", "LT.NS",
    "KOTAKBANK.NS", "AXISBANK.NS", "MARUTI.NS",
    "TITAN.NS", "SUNPHARMA.NS", "ULTRACEMCO.NS",
    "NTPC.NS", "POWERGRID.NS", "M&M.NS",
    "TATAMOTORS.NS", "ADANIENT.NS", "TRENT.NS",
    "BEL.NS", "VBL.NS", "PERSISTENT.NS",
    "COFORGE.NS", "POLYCAB.NS", "DIXON.NS",
    "OBEROIRLTY.NS", "VOLTAS.NS", "AUROPHARMA.NS",
    "LUPIN.NS", "TATAPOWER.NS", "INDHOTEL.NS",
    "MPHASIS.NS", "ASHOKLEY.NS",
]

try:
    state = requests.get(URL, timeout=10).json()
except Exception as e:
    st.error(f"State load failed: {e}")
    st.stop()

open_pos = state.get("open", state.get("open_trades", {}))
if isinstance(open_pos, dict):
    open_list = list(open_pos.values())
else:
    open_list = open_pos
closed = state.get("closed", state.get("history", []))

today_open = []
old_history = []
for p in open_list:
    if not isinstance(p, dict):
        continue
    t = p.get("entry_time") or p.get("time") or ""
    t = t or p.get("date") or p.get("Date") or ""
    d = pd.to_datetime(t, errors="coerce")
    if pd.notna(d):
        entry_min = d.hour * 60 + d.minute
    else:
        entry_min = 0
    is_old = (
        pd.isna(d)
        or d.date() < today
        or entry_min < 570
        or entry_min > 870
        or now_min < 570
        or now_min >= 900
    )
    q = dict(p)
    entry = p.get("entry", p.get("buy", p.get("Buy", 0)))
    qty = p.get("qty", p.get("Qty", 0))
    margin = p.get("margin", entry * qty / LEVERAGE)
    q["our_amount"] = round(margin, 2)
    q["status"] = "SQUARED OFF" if is_old else "OPEN"
    if pd.notna(d):
        q["entry_date"] = str(d.date())
    else:
        q["entry_date"] = ""
    q["entry_min"] = entry_min
    if is_old:
        old_history.append(q)
    else:
        today_open.append(q)

closed_list = [c for c in closed if isinstance(c, dict)]
all_closed = old_history + closed_list
invested = sum(p["our_amount"] for p in today_open)

def get_pnl(c):
    return c.get("pnl", c.get("PNL", c.get("profit", 0))) or 0

def get_date(c):
    t = c.get("exit_time") or c.get("date") or ""
    t = t or c.get("Date") or c.get("entry_time") or ""
    d = pd.to_datetime(t, errors="coerce")
    if pd.notna(d):
        return d.date()
    return None

today_closed = []
for c in closed_list:
    if get_date(c) == today:
        today_closed.append(c)
for c in old_history:
    same_day = c.get("entry_date") == str(today)
    in_time = 570 <= c.get("entry_min", 0) <= 870
    if same_day and in_time and now_min >= 900:
        today_closed.append(c)

def pnl_between(start, end):
    rows = []
    for c in all_closed:
        cd = get_date(c)
        if cd and start <= cd <= end:
            rows.append(c)
    net = sum(get_pnl(c) for c in rows)
    charges = len(rows) * CHARGE
    return net, charges, len(rows)

def get_df(sym):
    ticker = yf.Ticker(sym)
    df = ticker.history(period="5d", interval="15m")
    if df is None or len(df) < 50:
        df = ticker.history(period="6mo", interval="1d")
    return df

@st.cache_data(ttl=600)
def analysis_all():
    rows = []
    for sym in stocks:
        try:
            df = get_df(sym)
            if df is None or len(df) < 50:
                continue
            df["EMA20"] = df["Close"].ewm(span=20).mean()
            df["EMA50"] = df["Close"].ewm(span=50).mean()
            diff = df["Close"].diff()
            gain = diff.clip(lower=0).rolling(14).mean()
            loss = -diff.clip(upper=0).rolling(14).mean()
            df["RSI"] = 100 - (100 / (1 + gain / loss))
            df["VOL_AVG"] = df["Volume"].rolling(20).mean()
            last = df.iloc[-1]
            score = 0
            if last["Close"] > last["EMA20"]:
                score += 25
            if last["EMA20"] > last["EMA50"]:
                score += 25
            if 50 < last["RSI"] < 68:
                score += 25
            if last["Volume"] > last["VOL_AVG"]:
                score += 25
            trend = "UP"
            if last["Close"] <= last["EMA20"]:
                trend = "DOWN"
            daily = df["Close"].resample("1D").last()
            daily = daily.dropna()
            if len(daily) >= 2:
                change = daily.iloc[-1] - daily.iloc[-2]
                change = change / daily.iloc[-2] * 100
            else:
                change = 0
            rows.append({
                "Stock": sym,
                "Price": round(float(last["Close"]), 2),
                "Day %": round(float(change), 2),
                "Trend": trend,
                "RSI": round(float(last["RSI"]), 1),
                "Chance %": score,
            })
        except Exception:
            pass
    rows = sorted(rows, key=lambda x: x["Chance %"])
    rows.reverse()
    return rows

@st.cache_data(ttl=600)
def day_change(sym):
    try:
        df = yf.Ticker(sym).history(
            period="5d", interval="1d"
        )
        cur = float(df.iloc[-1]["Close"])
        prev = float(df.iloc[-2]["Close"])
        change = round((cur - prev) / prev * 100, 2)
        return round(cur, 2), change
    except Exception:
        return None, None

with st.spinner("Stock analysis loading, wait..."):
    rows = analysis_all()
picked = [r for r in rows if r["Chance %"] >= 75][:3]
waiting = [r for r in rows if 50 <= r["Chance %"] < 75]
if not waiting:
    waiting = rows[3:13]

tabs = st.tabs([
    "1 Market", "2 Picked Stocks", "3 Overall P&L",
    "4 News", "5 Tomorrow", "6 All Analysis
