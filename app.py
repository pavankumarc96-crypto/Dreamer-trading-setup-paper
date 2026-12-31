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
    q["entry_date"] = str(d.date()) if pd.notna(d) else ""
    q["entry_min"] = entry_min
    (old_history if is_old else today_open).append(q)

all_closed = old_history + [c for c in closed if isinstance(c, dict)]
invested = sum(p["our_amount"] for p in today_open)

def get_pnl(c):
    return c.get("pnl", c.get("PNL", c.get("profit", 0))) or 0

def get_date(c):
    t = c.get("exit_time") or c.get("date") or c.get("Date") or c.get("entry_time") or ""
    d = pd.to_datetime(t, errors="coerce")
    return d.date() if pd.notna(d) else None

today_closed = [
    c for c in all_closed
    if get_date(c) == today and c not in old_history
    or (
        c.get("entry_date") == str(today)
        and 570 <= c.get("entry_min", 0) <= 870
        and now_min >= 900
    )
]

def pnl_between(start, end):
    rows = [c for c in all_closed if get_date(c) and start <= get_date(c) <= end]
    net = sum(get_pnl(c) for c in rows)
    charges = len(rows) * CHARGE_PER_TRADE
    return net, charges, len(rows)

@st.cache_data(ttl=300)
def analysis_all():
    rows = []
    for sym in
