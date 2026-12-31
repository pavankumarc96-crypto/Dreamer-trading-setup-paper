import streamlit as st
import requests
import pandas as pd

st.set_page_config(page_title="Dreamer Trading", layout="wide")
st.title("📈 Dreamer Trading Dashboard")

URL = "https://raw.githubusercontent.com/pavankumarc96-crypto/Dreamer-trading-setup-paper/main/state.json"

try:
    state = requests.get(URL, timeout=10).json()
except Exception as e:
    st.error(f"State load failed: {e}")
    st.stop()

open_pos = state.get("open", {})
if isinstance(open_pos, dict):
    open_list = list(open_pos.values())
else:
    open_list = open_pos

closed = state.get("closed", [])
cash = state.get("cash", 0)
invested = sum(p.get("entry", 0) * p.get("qty", 0) for p in open_list)
pnl = sum(t.get("pnl", 0) for t in closed)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Cash", f"₹{cash:,.0f}")
c2.metric("Invested", f"₹{invested:,.0f}")
c3.metric("Open Positions", len(open_list))
c4.metric("Closed P&L", f"₹{pnl:,.0f}")

st.subheader("Open Positions")
if open_list:
    st.dataframe(pd.DataFrame(open_list), use_container_width=True)
else:
    st.write("No open positions")

st.subheader("Closed Trades")
if closed:
    st.dataframe(pd.DataFrame(closed), use_container_width=True)
else:
    st.write("No trades yet")
