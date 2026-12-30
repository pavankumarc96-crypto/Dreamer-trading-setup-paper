import streamlit as st
import json, os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import streamlit.components.v1 as components

st.set_page_config(page_title="Dreamer Supreme", layout="wide")
components.html("<script>setTimeout(function(){window.parent.location.reload();},20000);</script>", height=0)

st.title("🚀 Dreamer Supreme Trading Dashboard")
st.caption("Auto refresh every 20 seconds | Paper Trading")

def load_json(file):
    if os.path.exists(file):
        try:
            with open(file) as f:
                return json.load(f)
        except:
            return {}
    return {}

state = load_json("state.json")
settings = load_json("settings.json")
trades = state.get("trades", []) or state.get("closed_trades", []) or state.get("history", [])

today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
week_start = today - timedelta(days=today.weekday())
month_start = today.replace(day=1)

def trade_date(t):
    d = str(t.get("date") or t.get("exit_date") or t.get("time") or t.get("exit_time") or "")[:10]
    try:
        return datetime.strptime(d, "%Y-%m-%d").date()
    except:
        return None

def trade_pnl(t):
    try:
        return float(t.get("pnl", t.get("profit", t.get("pl", 0))) or 0)
    except:
        return 0

day_pnl = sum(trade_pnl(t) for t in trades if trade_date(t) == today)
week_pnl = sum(trade_pnl(t) for t in trades if trade_date(t) and week_start <= trade_date(t) <= today)
month_pnl = sum(trade_pnl(t) for t in trades if trade_date(t) and month_start <= trade_date(t) <= today)
total_pnl = sum(trade_pnl(t) for t in trades)

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Capital", f"₹{settings.get('capital', 50000)}")
c2.metric("Day Profit", f"₹{day_pnl:,.2f}")
c3.metric("Week Profit", f"₹{week_pnl:,.2f}")
c4.metric("Month Profit", f"₹{month_pnl:,.2f}")
c5.metric("Total Profit", f"₹{total_pnl:,.2f}")

c6, c7, c8 = st.columns(3)
c6.metric("Trades Today", sum(1 for t in trades if trade_date(t) == today))
c7.metric("Total Trades", len(trades))
c8.metric("Last Run", state.get("last_run", "Not run yet"))

st.subheader("📌 Open Position")
st.write(state.get("position") or state.get("open_position") or "No open position")

st.subheader("📊 Market Status")
st.write(state.get("market", "Waiting for first run..."))

st.subheader("📰 Latest News / Signal")
st.write(state.get("news", "No news yet"))
st.write(state.get("signal", "No signal yet"))

st.subheader("📜 Particular Trade P/L")
if trades:
   
