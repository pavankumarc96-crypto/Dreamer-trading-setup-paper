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

def clean(sym):
    return str(sym).upper().replace(".NS", "").strip()

def chart_url(sym):
    return "https://www.tradingview.com/chart/?symbol=NSE%3A" + clean(sym).replace("&", "%26")

try:
    state = requests.get(URL, timeout=10).json()
except Exception as e:
    st.error(f"State load failed: {e}")
    st.stop()

scan_map = {}
for r in state.get("scan_rows", []):
    if isinstance(r, dict) and r.get("symbol"):
        scan_map[clean(r["symbol"])] = r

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
       t = c.get("date") or c.get("exit_time") or ""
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
            bot = scan_map.get(clean(sym), {})
            rows.append({
                "Stock": clean(sym),
                "Price": round(float(last["Close"]), 2),
                "Day %": round(float(change), 2),
                "Trend": trend,
                "RSI": round(float(last["RSI"]), 1),
                "Chance %": score,
                "Final Score": bot.get("score", score),
                "Reason": bot.get("reason", "Bot scan waiting"),
                "Chart": chart_url(sym),
            })
        except Exception:
            pass
    rows = sorted(rows, key=lambda x: x["Final Score"])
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
picked = [r for r in rows if r["Final Score"] >= 75][:3]
waiting = [r for r in rows if 50 <= r["Final Score"] < 75]
if not waiting:
    waiting = rows[3:13]

tabs = st.tabs([
    "1 Market",
    "2 Picked Stocks",
    "3 Overall P&L",
    "4 News",
    "5 Tomorrow",
    "6 All Analysis",
    "7 Day Review",
])
s1, s2, s3, s4, s5, s6, s7 = tabs

with s1:
    st.header("Market Status - Today")
    st.write(now.strftime("%d-%m-%Y %I:%M %p"))
    st.write("Bot Last Scan:", state.get("last_scan", "waiting"))
    if now.weekday() < 5 and 555 <= now_min < 930:
        st.success("Market Open")
    else:
        st.error("Market Closed")
        st.write("Market opens 9:15 AM")
    st.write("Our entry: 9:30 AM to 2:30 PM")
    st.write("No new entry after 2:30 PM")
    st.write("Square-off: 3:00 PM, next day fresh")
    c1, c2, c3 = st.columns(3)
    c1.metric("Capital", f"Rs {CAPITAL:,}")
    c2.metric("Our Amount Invested", f"Rs {invested:,.0f}")
    c3.metric("Open Positions", len(today_open))
    st.write(f"Per Trade Our Amount: Rs {PER_TRADE:,}")
    st.write(f"Max Trades: {MAX_TRADES}")
    st.write("Stop Loss: 1%")
    st.write("Trailing Stop Loss: ON")
    st.write("Target: No fixed target, profit maximum")
    today_net, today_ch, today_tr = pnl_between(today, today)
    st.metric("Today Profit / Loss", f"Rs {today_net:,.2f}")
    st.subheader("Open Positions - Today")
    if today_open:
        for p in today_open:
            st.write(p)
            if p.get("symbol"):
                st.link_button("Open Chart " + clean(p["symbol"]), chart_url(p["symbol"]))
    else:
        st.write("No open positions today")
    st.subheader("Closed Positions - Today")
    if today_closed:
        st.dataframe(pd.DataFrame(today_closed))
    else:
        st.write("No closed positions today")

with s2:
    st.header("Picked Stocks")
    st.write(f"Total stocks analysed: {len(rows)}")
    st.write("Final Score 75 or more, max 3 stocks")
    if picked:
        for r in picked:
            qty = int(PER_TRADE * LEVERAGE / r["Price"])
            amount = qty * r["Price"] / LEVERAGE
            sl = r["Price"] * 0.99
            st.success(
                f"{r['Stock']} Price Rs {r['Price']} "
                f"Final Score {r['Final Score']}"
            )
            st.write("Reason:", r["Reason"])
            st.write(
                f"Trend {r['Trend']} RSI {r['RSI']} "
                f"Day {r['Day %']}% Qty {qty} "
                f"Our Amount Rs {amount:,.0f} "
                f"SL 1% Rs {sl:.2f}"
            )
            st.write("Trailing SL ON, no fixed target")
            st.link_button("Open Chart " + r["Stock"], r["Chart"])
    else:
        st.warning("No stock picked now")
        if rows:
            st.write("Top stocks now:")
            for r in rows[:3]:
                st.write(r["Stock"], "Final Score", r["Final Score"], "Reason:", r["Reason"])
                st.link_button("Open Chart " + r["Stock"], r["Chart"])
    st.header("Waiting to Pick")
    st.write("Final Score 50 to 74, waiting for 75")
    if waiting:
        st.dataframe(
            pd.DataFrame(waiting),
            column_config={"Chart": st.column_config.LinkColumn("Chart", display_text="Open Chart")},
        )
    else:
        st.error("Stock data not loading, refresh")

with s3:
    st.header("Overall P&L")
    yesterday = today - timedelta(days=1)
    week_start = today - timedelta(days=today.weekday() + 7)
    week_end = week_start + timedelta(days=6)
    month_start = today.replace(day=1)
    year_start = today.replace(month=1, day=1)
    old_start = today.replace(year=today.year - 5)
    periods = [
        ("Today", today, today),
        ("Yesterday", yesterday, yesterday),
        ("Previous Week", week_start, week_end),
        ("This Month", month_start, today),
        ("This Year", year_start, today),
        ("Overall", old_start, today),
    ]
    data = []
    for name, start, end in periods:
        net, charges, trades = pnl_between(start, end)
        data.append({
            "Period": name,
            "Trades": trades,
            "Gross P&L": round(net + charges, 2),
            "Broker Charges": charges,
            "Net P&L": round(net, 2),
        })
    st.dataframe(pd.DataFrame(data))
    st.write(f"Broker charges Rs {CHARGE} per trade")
    overall_net, overall_ch, overall_tr = pnl_between(
        old_start, today
    )
    st.write(f"Capital: Rs {CAPITAL:,}")
    st.write(
        f"Capital + Overall P&L: "
        f"Rs {CAPITAL + overall_net:,.2f}"
    )
    win = len([c for c in all_closed if get_pnl(c) > 0])
    loss_tr = len([c for c in all_closed if get_pnl(c) <= 0])
    st.write(f"Total Trades: {len(all_closed)}")
    st.write(f"Win Trades: {win}")
    st.write(f"Loss Trades: {loss_tr}")
    if all_closed:
        rate = round(win / len(all_closed) * 100, 1)
        st.write(f"Win Rate: {rate}%")
    hist_rows = []
    for c in all_closed:
        if get_date(c):
            hist_rows.append({
                "Date": get_date(c),
                "PNL": get_pnl(c),
            })
    if hist_rows:
        hist = pd.DataFrame(hist_rows)
        hist["Date"] = pd.to_datetime(hist["Date"])
        st.subheader("Day Wise P&L")
        daily = hist.groupby("Date")["PNL"].sum()
        st.dataframe(daily.reset_index())
        st.subheader("Month Wise P&L")
        hist["Month"] = (
            hist["Date"].dt.year.astype(str)
            + "-"
            + hist["Date"].dt.month.astype(str)
        )
        monthly = hist.groupby("Month")["PNL"].sum()
        st.dataframe(monthly.reset_index())
        st.subheader("Year Wise P&L")
        hist["Year"] = hist["Date"].dt.year
        yearly = hist.groupby("Year")["PNL"].sum()
        st.dataframe(yearly.reset_index())
    st.subheader("All Closed History")
    if all_closed:
        st.dataframe(pd.DataFrame(all_closed))
    else:
        st.write("No history yet")

with s4:
    st.header("Current Big News")
    shown = 0
    news_syms = [
        "^NSEI", "RELIANCE.NS", "HDFCBANK.NS",
        "TCS.NS", "INFY.NS", "SBIN.NS",
    ]
    for sym in news_syms:
        try:
            for item in yf.Ticker(sym).news[:3]:
                title = item.get("title")
                link = item.get("link")
                if not title and "content" in item:
                    content = item["content"]
                    title = content.get("title")
                    url_data = content.get("canonicalUrl", {})
                    link = url_data.get("url")
                if title and shown < 10:
                    st.write("-", title)
                    if link:
                        st.write(link)
                    shown += 1
        except Exception:
            pass
    if shown == 0:
        st.warning("News data not loading now")

with s5:
    st.header("Tomorrow Expectation")
    markets = [
        ("US Futures", "ES=F"),
        ("Nasdaq Futures", "NQ=F"),
        ("Nikkei Japan", "^N225"),
        ("Hang Seng", "^HSI"),
        ("Crude Oil", "CL=F"),
        ("Gold", "GC=F"),
        ("USD INR", "INR=X"),
    ]
    total = 0
    count = 0
    for name, sym in markets:
        price, ch = day_change(sym)
        if price:
            st.write(name, price, ch, "%")
            if count < 4:
                total += ch
                count += 1
        else:
            st.write(name, "data not loading")
    avg = total / count if count else 0
    st.write(f"Global Average: {round(avg, 2)}%")
    if avg > 0.3:
        st.success("Expected Opening: Gap Up")
    elif avg < -0.3:
        st.error("Expected Opening: Gap Down")
    else:
        st.warning("Expected Opening: Flat")
    st.subheader("Stocks To Watch Tomorrow")
    if rows:
        st.dataframe(
            pd.DataFrame(rows[:5]),
            column_config={"Chart": st.column_config.LinkColumn("Chart", display_text="Open Chart")},
        )

with s6:
    st.header("All Stock Analysis")
    st.write(f"Total stocks: {len(rows)}")
    st.write("Tap Open Chart in Chart column")
    if rows:
        st.dataframe(
            pd.DataFrame(rows),
            column_config={"Chart": st.column_config.LinkColumn("Chart", display_text="Open Chart")},
        )
    else:
        st.error("Stock data not loading, refresh")

with s7:
    st.header("Today Day Review")
    indices = [
        ("Nifty", "^NSEI"),
        ("Sensex", "^BSESN"),
        ("Bank Nifty", "^NSEBANK"),
        ("India VIX", "^INDIAVIX"),
    ]
    for name, sym in indices:
        price, ch = day_change(sym)
        if price:
            st.write(name, price, ch, "%")
        else:
            st.write(name, "data not loading")
    if rows:
        by_day = sorted(rows, key=lambda x: x["Day %"])
        st.subheader("Top 5 Gainers")
        st.dataframe(pd.DataFrame(by_day[-5:][::-1]))
        st.subheader("Top 5 Losers")
        st.dataframe(pd.DataFrame(by_day[:5]))
    vix, _ = day_change("^INDIAVIX")
    if vix and vix > 20:
        st.error("VIX high, risk high, no buy")
    else:
        st.success("VIX normal, risk ok")
