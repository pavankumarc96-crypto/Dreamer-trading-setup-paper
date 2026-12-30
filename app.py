import streamlit as st
import json, os
import streamlit.components.v1 as components

st.set_page_config(page_title="Dreamer Supreme", layout="wide")
components.html("<script>setTimeout(function(){window.parent.location.reload();},20000);</script>", height=0)

st.title("🚀 Dreamer Supreme Trading Dashboard")
st.caption("Auto refresh every 20 seconds | Paper Trading")

state = {}
if os.path.exists("state.json"):
    try:
        with open("state.json") as f:
            state = json.load(f)
    except:
        state = {}

settings = {}
if os.path.exists("settings.json"):
    try:
        with open("settings.json") as f:
            settings = json.load(f)
    except:
        settings = {}

c1, c2, c3, c4 = st.columns(4)
c1.metric("Capital", f"₹{settings.get('capital', 50000)}")
c2.metric("Today P&L", f"₹{state.get('day_pnl', 0)}")
c3.metric("Trades Today", state.get("trades_today", 0))
c4.metric("Last Run", state.get("last_run", "Not run yet"))

st.subheader("📌 Open Position")
st.write(state.get("position") or "No open position")

st.subheader("📊 Market Status")
st.write(state.get("market", "Waiting for first run..."))

st.subheader("📰 Latest News / Signal")
st.write(state.get("news", "No news yet"))
st.write(state.get("signal", "No signal yet"))

st.subheader("📜 Trade History")
trades = state.get("trades", [])
if trades:
    st.dataframe(trades, use_container_width=True)
else:
    st.info("No trades yet")

st.subheader("⚙️ Settings")
st.json(settings)

st.subheader("🧾 Logs")
for log in state.get("logs", [])[-30:]:
    st.text(log)
