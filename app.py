import streamlit as st
import requests
import pandas as pd
from datetime import datetime
from zoneinfo import ZoneInfo

st.set_page_config(page_title="Dreamer Trading", layout="wide")
st.title("📈 Dreamer Trading Dashboard")

URL = "https://raw.githubusercontent.com/pavankumarc96-crypto/Dreamer-trading-setup-paper/main/state.json"
today = datetime.now(ZoneInfo("Asia/Kolkata")).date()

try:
    state = requests.get(URL, timeout=10).json()
except Exception as e:
    st.error(f"State load failed: {e}")
    st.stop()

open_pos = state.get("open", {})
open_list = list(open_pos.values()) if isinstance(open_pos, dict) else open_pos
closed = state.get("closed", [])

today_open = []
old_history = []

for p in open_list:
    t = p.get("entry_time") or p.get("time") or p.get("date") or ""
    d = pd.to_datetime(t, errors="coerce")
    if pd.notna(d) and d.date() < today:
        q = dict(p)
        q["status"] = "SQUARED OFF"
        old_history.append(q)
    else:
        today_open.append(p)

all_closed = old_history + closed
cash = state.get("cash", 0)
invested = sum(p.get("entry", 0) * p.get("qty", 0) for p in today_open)
pnl = sum(t.get("pnl", 0) for t in all_closed if isinstance(t, dict))

c1, c2, c3, c4 = st.columns(4)
c1.metric("Cash", f"₹{cash:,.0f}")
c2.metric("Invested Today", f"₹{invested:,.0f}")
c3.metric("Open Positions", len(today_open))
c4.metric("Closed P&L", f"₹{pnl:,.0f}")

st.subheader("Open Positions - Today Fresh")
if today_open:
    st.dataframe(pd.DataFrame(today_open), use_container_width=True)
else:
    st.write("No open positions today")

st.subheader("Closed Trades - History")
if all_closed:
    st.dataframe(pd.DataFrame(all_closed), use_container_width=True)
else:
    st.write("No trades yet")
