import streamlit as st
import requests
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

st.set_page_config(page_title="Dreamer Trading", layout="wide")
st.title("📈 Dreamer Trading")

URL = "https://raw.githubusercontent.com/pavankumarc96-crypto/Dreamer-trading-setup-paper/main/state.json"
CAPITAL = 30000
LEVERAGE = 5
CHARGE_PER_TRADE = 40
now = datetime.now(ZoneInfo("Asia/Kolkata"))
today = now.date()
now_min = now.hour * 60 + now.minute

stocks = ["RELIANCE.NS","TCS.NS","HDFCBANK.NS","INFY.NS","ICICIBANK.NS","SBIN.NS","BHARTIARTL.NS","ITC.NS","LT.NS","KOTAKBANK.NS","AXISBANK.NS","MARUTI.NS","TITAN.NS","SUNPHARMA.NS","ULTRACEMCO.NS","NTPC.NS","POWERGRID.NS","M&M.NS","TATAMOTORS.NS","ADANIENT.NS","TRENT.NS","BEL.NS","VBL.NS","PERSISTENT.NS","COFORGE.NS","POLYCAB.NS","DIXON.NS","OBEROIRLTY.NS","VOLTAS.NS","AUROPHARMA.NS","LUPIN.NS","TATAPOWER.NS","INDHOTEL.NS","MPHASIS.NS","ASHOKLEY.NS"]

try:
    state = requests.get(URL, timeout=10).json()
except Exception as e:
    st.error(f"State load failed: {e}")
    st.stop()

open_pos = state.get("open", state.get("open_trades", {}))
open_list = list(open_pos.values()) if isinstance(open_pos, dict) else open_pos
closed = state.get("closed", state.get("history", []))

today_open, old_history = [], []
for p in open_list:
    if not isinstance(p, dict):
        continue
    t = p.get("entry_time") or p.get("time") or p.get("date") or p.get("Date") or ""
    d = pd.to_datetime(t, errors="coerce")
    entry_min = d.hour * 60 + d.minute if pd.notna(d) else 0
    is_old = pd.isna(d) or d.date() < today or entry_min < 570 or entry_min > 870 or now_min < 570 or now_min >= 900
    q = dict(p)
    entry = p.get("entry", p.get("buy", p.get("Buy", 0)))
    q["our_amount"] = round(p.get("margin", entry * p.get("qty", p.get("Qty", 0)) / LEVERAGE), 2)
    q["status"] = "SQUARED OFF" if is_old else "OPEN"
    (old_history if is_old else today_open).append(q)

all_closed = old_history + [c for c in closed if isinstance(c, dict)]
invested = sum(p["our_amount"] for p in today_open)

def get_pnl(c):
    return c.get("pnl", c.get("PNL", c.get("profit", 0))) or 0

def get_date(c):
    t = c.get("exit_time") or c.get("date") or c.get("Date") or c.get("entry_time") or ""
    d = pd.to_datetime(t, errors="coerce")
    return d.date() if pd.notna(d) else None

def pnl_between(start, end):
    rows = [c for c in all_closed if get_date(c) and start <= get_date(c) <= end]
    net = sum(get_pnl(c) for c in rows)
    charges = len(rows) * CHARGE_PER_TRADE
    return net, charges, len(rows)

@st.cache_data(ttl=300)
def analysis_all():
    rows = []
    for sym in stocks:
        try:
            df = yf.download(sym, period="5d", interval="5m", progress=False, auto_adjust=True)
            if df.empty or len(df) < 50:
                continue
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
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
            rows.append({"Stock": sym, "Price": round(float(last["Close"]), 2), "Trend": "UP" if last["Close"] > last["EMA20"] else "DOWN", "RSI": round(float(last["RSI"]), 1), "Chance %": score})
        except Exception:
            pass
    return sorted(rows, key=lambda x: x["Chance %"], reverse=True)

@st.cache_data(ttl=300)
def day_change(sym):
    try:
        df = yf.download(sym, period="5d", interval="1d", progress=False, auto_adjust=True)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        cur, prev = float(df.iloc[-1]["Close"]), float(df.iloc[-2]["Close"])
        return round(cur, 2), round((cur - prev) / prev * 100, 2)
    except Exception:
        return None, None

rows = analysis_all()
picked = [r for r in rows if r["Chance %"] >= 75][:3]
waiting = [r for r in rows if 50 <= r["Chance %"] < 75]

s1, s2, s3, s4, s5, s6, s7 = st.tabs(["1 Market", "2 Picked Stocks", "3 Overall P&L", "4 News", "5 Tomorrow", "6 All Analysis", "7 Day Review"])

with s1:
    st.header("Market Status")
    st.write(now.strftime("%d-%m-%Y %I:%M %p"))
    if now.weekday() < 5 and 555 <= now_min < 930:
        st.success("Market Open")
    else:
        st.error("Market Closed")
    st.write("Our entry: 9:30 AM to 2:30 PM | Square-off: 3:00 PM")
    c1, c2, c3 = st.columns(3)
    c1.metric("Capital", f"₹{CAPITAL:,}")
    c2.metric("Our Amount Invested", f"₹{invested:,.0f}")
    c3.metric("Open Positions", len(today_open))
    st.subheader("Open Positions - Today Fresh")
    st.dataframe(pd.DataFrame(today_open), use_container_width=True) if today_open else st.write("No open positions today")
    st.subheader("Closed Trades - History")
    st.dataframe(pd.DataFrame(all_closed), use_container_width=True) if all_closed else st.write("No trades yet")

with s2:
    st.header("Picked Stocks")
    st.write("Chance 75% or more, max 3 stocks")
    if picked:
        for r in picked:
            qty = int(10000 * LEVERAGE / r["Price"])
            st.success(f"{r['Stock']} | Price ₹{r['Price']} | Chance {r['Chance %']}%")
            st.write(f"Trend {r['Trend']} | RSI {r['RSI']} | Qty {qty} | Our Amount ₹{qty * r['Price'] / LEVERAGE:,.0f} | SL 1% ₹{r['Price'] * 0.99:.2f}")
    else:
        st.warning("No stock picked now")
    st.header("Waiting to Pick")
    st.write("Chance 50% to 74%, waiting for 75%")
    st.dataframe(pd.DataFrame(waiting), use_container_width=True) if waiting else st.write("No waiting stocks")

with s3:
    st.header("Overall P&L")
    yesterday = today - timedelta(days=1)
    last_week_start = today - timedelta(days=today.weekday() + 7)
    last_week_end = last_week_start + timedelta(days=6)
    periods = [
        ("Today", today, today),
        ("Yesterday", yesterday, yesterday),
        ("Previous Week", last_week_start, last_week_end),
        ("This Month", today.replace(day=1), today),
        ("Overall", today.replace(year=today.year - 5), today),
    ]
    data = []
    for name, start, end in periods:
        net, charges, trades = pnl_between(start, end)
        data.append({"Period": name, "Trades": trades, "Gross P&L": round(net + charges, 2), "Broker Charges": charges, "Net P&L": round(net, 2)})
    st.dataframe(pd.DataFrame(data), use_container_width=True)
    st.write(f"Broker charges taken as ₹{CHARGE_PER_TRADE} per closed trade")
    st.subheader("All Closed History")
    st.dataframe(pd.DataFrame(all_closed), use_container_width=True) if all_closed else st.write("No history yet")

with s4:
    st.header("Current Big News")
    shown = 0
    for sym in ["^NSEI", "RELIANCE.NS", "HDFCBANK.NS", "TCS.NS", "INFY.NS", "SBIN.NS"]:
        try:
            for item in yf.Ticker(sym).news[:3]:
                title = item.get("title")
                if not title and "content" in item:
                    title = item["content"].get("title")
                if title and shown < 10:
                    st.write("-", title)
                    shown += 1
        except Exception:
            pass
    if shown == 0:
        st.write("No news found")

with s5:
    st.header("Tomorrow Expectation")
    total, count = 0, 0
    for name, sym in [("US Futures","ES=F"),("Nasdaq Futures","NQ=F"),("Nikkei Japan","^N225"),("Hang Seng","^HSI"),("Crude Oil","CL=F"),("Gold","GC=F"),("USD INR","INR=X")]:
        price, ch = day_change(sym)
        if price:
            st.write(name, price, ch, "%")
            if name in ["US Futures", "Nasdaq Futures", "Nikkei Japan", "Hang Seng"]:
                total += ch
                count += 1
    avg = total / count if count else 0
    st.success("Expected Opening: Gap Up") if avg > 0.3 else st.error("Expected Opening: Gap Down") if avg < -0.3 else st.warning("Expected Opening: Flat")
    st.subheader("Stocks To Watch Tomorrow")
    st.dataframe(pd.DataFrame(rows[:5]), use_container_width=True)

with s6:
    st.header("All Stock Analysis")
    st.dataframe(pd.DataFrame(rows), use_container_width=True)

with s7:
    st.header("Today Day Review")
    for name, sym in [("Nifty","^NSEI"),("Sensex","^BSESN"),("Bank Nifty","^NSEBANK"),("India VIX","^INDIAVIX")]:
        price, ch = day_change(sym)
        if price:
            st.write(name, price, ch, "%")
    vix, _ = day_change("^INDIAVIX")
    st.error("VIX high, risk high, no buy") if vix and vix > 20 else st.success("VIX normal, risk ok")
