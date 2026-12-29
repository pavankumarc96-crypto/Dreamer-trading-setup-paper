import streamlit as st
import yfinance as yf
import pandas as pd
import datetime
import pytz
IST = pytz.timezone('Asia/Kolkata')
CAPITAL = 30000
PER_TRADE = 10000
MAX_TRADES = 3
STOP_LOSS_PCT = 1.0
TRAIL_PCT = 0.7
st.set_page_config(page_title="My Trading App", layout="centered")
st.title("My Trading App")
if 'open_trades' not in st.session_state:
    st.session_state.open_trades = {}
if 'history' not in st.session_state:
    st.session_state.history = []
stocks = [
"RELIANCE.NS","TCS.NS","HDFCBANK.NS","INFY.NS","ICICIBANK.NS",
"SBIN.NS","BHARTIARTL.NS","ITC.NS","LT.NS","KOTAKBANK.NS",
"AXISBANK.NS","MARUTI.NS","TITAN.NS","SUNPHARMA.NS","ULTRACEMCO.NS",
"NTPC.NS","POWERGRID.NS","M&M.NS","TATAMOTORS.NS","ADANIENT.NS",
"TRENT.NS","BEL.NS","VBL.NS","PERSISTENT.NS","COFORGE.NS",
"POLYCAB.NS","DIXON.NS","OBEROIRLTY.NS","VOLTAS.NS","AUROPHARMA.NS",
"LUPIN.NS","TATAPOWER.NS","INDHOTEL.NS","MPHASIS.NS","ASHOKLEY.NS"
]
def day_change(symbol):
    try:
        df = yf.download(symbol, period="5d", interval="1d", progress=False, auto_adjust=True)
        if df.empty or len(df) < 2:
            return None, None
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        today = float(df.iloc[-1]['Close'])
        prev = float(df.iloc[-2]['Close'])
        return today, (today - prev) / prev * 100
    except:
        return None, None
def get_data(symbol):
    try:
        df = yf.download(symbol, period="5d", interval="5m", progress=False, auto_adjust=True)
        if df.empty or len(df) < 50:
            return None
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df['EMA20'] = df['Close'].ewm(span=20).mean()
        df['EMA50'] = df['Close'].ewm(span=50).mean()
        d = df['Close'].diff()
        gain = d.clip(lower=0).rolling(14).mean()
        loss = -d.clip(upper=0).rolling(14).mean()
        df['RSI'] = 100 - (100 / (1 + gain / loss))
        df['VOL_AVG'] = df['Volume'].rolling(20).mean()
        return df
    except:
        return None
def analysis(df):
    last = df.iloc[-1]
    score = 0
    trend = "DOWN"
    if last['Close'] > last['EMA20']:
        score += 25
        trend = "UP"
    if last['EMA20'] > last['EMA50']:
        score += 25
    if 50 < last['RSI'] < 68:
        score += 25
    if last['Volume'] > last['VOL_AVG']:
        score += 25
    return score, float(last['Close']), trend, float(last['RSI'])
def check_exit():
    for sym, tr in list(st.session_state.open_trades.items()):
        price, ch = day_change(sym)
        if price is None:
            continue
        if price > tr['high']:
            tr['high'] = price
            new_sl = price * (1 - TRAIL_PCT / 100)
            if new_sl > tr['sl']:
                tr['sl'] = new_sl
        if price <= tr['sl']:
            pnl = (price - tr['buy']) * tr['qty'] - 40
            st.session_state.history.append({
                "Date": datetime.datetime.now(IST).date(),
                "Stock": sym,
                "Buy": round(tr['buy'], 2),
                "Exit": round(price, 2),
                "Qty": tr['qty'],
                "PNL": round(pnl, 2)
            })
            del st.session_state.open_trades[sym]
now = datetime.datetime.now(IST)
today = now.date()
market_open = now.weekday() < 5 and ((now.hour == 9 and now.minute >= 15) or (10 <= now.hour < 15) or (now.hour == 15 and now.minute <= 30))
buy_time = now.weekday() < 5 and 10 <= now.hour < 15
check_exit()
hist = pd.DataFrame(st.session_state.history)
def pnl_for(days=None, month=False, year=False):
    if hist.empty:
        return 0
    df = hist.copy()
    df['Date'] = pd.to_datetime(df['Date']).dt.date
    if days is not None:
        df = df[df['Date'] > today - datetime.timedelta(days=days)]
    if month:
        df = df[(pd.to_datetime(df['Date']).dt.month == today.month) & (pd.to_datetime(df['Date']).dt.year == today.year)]
    if year:
        df = df[pd.to_datetime(df['Date']).dt.year == today.year]
    return round(df['PNL'].sum(), 2)
today_pnl = pnl_for(days=1)
week_pnl = pnl_for(days=7)
month_pnl = pnl_for(month=True)
year_pnl = pnl_for(year=True)
overall_pnl = round(hist['PNL'].sum(), 2) if not hist.empty else 0
rows = []
for sym in stocks:
    df = get_data(sym)
    if df is None:
        continue
    score, price, trend, rsi = analysis(df)
    rows.append({"Stock": sym, "Price": round(price, 2), "Trend": trend, "RSI": round(rsi, 1), "Chance %": score})
rows = sorted(rows, key=lambda x: x["Chance %"], reverse=True)
picked = [r for r in rows if r["Chance %"] >= 75][:3]
slide1, slide2, slide3, slide4, slide5, slide6, slide7 = st.tabs([
"1 Market",
"2 Picked Stocks",
"3 News",
"4 Tomorrow",
"5 All Analysis",
"6 Day Review",
"7 Profit Loss"
])
with slide1:
    st.header("Market Status")
    st.write(now.strftime("%d-%m-%Y %I:%M %p"))
    if market_open:
        st.success("Market Open")
        st.write("Buy time 10 AM to 3 PM" if buy_time else "Buy will start at 10 AM")
    else:
        st.error("Market Closed")
        st.write("Market will open soon at 9:15 AM")
        st.write("Our buy time will start at 10 AM")
    if st.button("Refresh"):
        st.rerun()
    st.header("Today Trading Details")
    st.metric("Today Profit / Loss", today_pnl)
    st.write("Capital:", CAPITAL)
    st.write("Per Trade:", PER_TRADE)
    st.write("Max Trades:", MAX_TRADES)
    st.write("Stop Loss: 1%")
    st.write("Trailing Stop Loss: ON")
    st.write("Target: No fixed target, profit maximum")
    st.header("Open Position")
    if not st.session_state.open_trades:
        st.write("No open trade")
    else:
        for sym, tr in st.session_state.open_trades.items():
            price, ch = day_change(sym)
            if price is None:
                price = tr['buy']
            pnl = (price - tr['buy']) * tr['qty'] - 40
            st.write(sym, "Qty", tr['qty'])
            st.write("Buy", round(tr['buy'], 2), "Now", round(price, 2), "High", round(tr['high'], 2))
            st.write("Trailing SL", round(tr['sl'], 2))
            st.write("Running PNL", round(pnl, 2))
    st.header("Closed Trades Today")
    if hist.empty:
        st.write("No trade closed today")
    else:
        st.dataframe(hist[pd.to_datetime(hist['Date']).dt.date == today], use_container_width=True)
with slide2:
    st.header("Picked Stocks Today")
    st.write("Chance 75% or more only")
    if not picked:
        st.warning("No strong stock picked now")
        for r in rows[:5]:
            st.write(r["Stock"], r["Price"], r["Trend"], "Chance", r["Chance %"], "%")
    else:
        for r in picked:
            qty = int(PER_TRADE / r["Price"])
            st.success(r["Stock"])
            st.write("Price", r["Price"], "Qty", qty, "Amount", qty * r["Price"])
            st.write("Trend", r["Trend"], "RSI", r["RSI"], "Chance", r["Chance %"], "%")
            st.write("Stop Loss 1%", round(r["Price"] * 0.99, 2))
            st.write("Trailing SL ON, No fixed target")
    if buy_time:
        if st.button("Auto Paper Buy Picked Stocks"):
            for r in picked:
                sym = r["Stock"]
                price = r["Price"]
                if sym not in st.session_state.open_trades and len(st.session_state.open_trades) < MAX_TRADES:
                    qty = int(PER_TRADE / price)
                    if qty > 0:
                        st.session_state.open_trades[sym] = {'buy': price, 'sl': price * 0.99, 'qty': qty, 'high': price}
            st.rerun()
    else:
        st.info("Auto buy will work 10 AM to 3 PM")
with slide3:
    st.header("Current Big News")
    shown = 0
    for sym in ["^NSEI", "RELIANCE.NS", "HDFCBANK.NS", "TCS.NS", "INFY.NS", "SBIN.NS"]:
        try:
            for item in yf.Ticker(sym).news[:3]:
                title = item.get('title')
                link = item.get('link')
                if not title and 'content' in item:
                    title = item['content'].get('title')
                    link = item['content'].get('canonicalUrl', {}).get('url')
                if title and shown < 10:
                    st.write("-", title)
                    if link:
                        st.write(link)
                    shown += 1
        except:
            pass
    if shown == 0:
        st.write("No news found")
with slide4:
    st.header("Tomorrow Expectation")
    items = [("US Futures", "ES=F"), ("Nasdaq Futures", "NQ=F"), ("Nikkei Japan", "^N225"), ("Hang Seng", "^HSI"), ("Crude Oil", "CL=F"), ("Gold", "GC=F"), ("USD INR", "INR=X")]
    total = 0
    count = 0
    for name, sym in items:
        price, ch = day_change(sym)
        if price:
            st.write(name, round(price, 2), round(ch, 2), "%")
            if name in ["US Futures", "Nasdaq Futures", "Nikkei Japan", "Hang Seng"]:
                total += ch
                count += 1
    avg = total / count if count else 0
    if avg > 0.3:
        st.success("Expected Opening: Gap Up")
    elif avg < -0.3:
        st.error("Expected Opening: Gap Down")
    else:
        st.warning("Expected Opening: Flat")
    st.write("Global Average", round(avg, 2), "%")
    st.subheader("Stocks To Watch Tomorrow")
    for r in rows[:5]:
        st.write(r["Stock"], r["Price"], "Chance", r["Chance %"], "%")
with slide5:
    st.header("All Stock Analysis")
    st.dataframe(pd.DataFrame(rows), use_container_width=True)
with slide6:
    st.header("Today Day Review")
    for name, sym in [("Nifty", "^NSEI"), ("Sensex", "^BSESN"), ("Bank Nifty", "^NSEBANK"), ("India VIX", "^INDIAVIX")]:
        price, ch = day_change(sym)
        if price:
            st.write(name, round(price, 2), round(ch, 2), "%")
    changes = []
    for sym in stocks:
        price, ch = day_change(sym)
        if ch is not None:
            changes.append((ch, sym, price))
    changes.sort(reverse=True)
    st.subheader("Top 5 Gainers")
    for ch, sym, price in changes[:5]:
        st.write(sym, round(price, 2), round(ch, 2), "%")
    st.subheader("Top 5 Losers")
    for ch, sym, price in changes[-5:]:
        st.write(sym, round(price, 2), round(ch, 2), "%")
    vix, v_ch = day_change("^INDIAVIX")
    if vix and vix > 20:
        st.error("VIX high, risk high, no buy")
    else:
        st.success("VIX normal, risk ok")
with slide7:
    st.header("Profit / Loss Report")
    st.metric("Today Profit / Loss", today_pnl)
    st.metric("This Week Profit / Loss", week_pnl)
    st.metric("This Month Profit / Loss", month_pnl)
    st.metric("This Year Profit / Loss", year_pnl)
    st.metric("Overall Profit / Loss", overall_pnl)
    st.write("Capital:", CAPITAL)
    st.write("Capital + Overall PNL:", CAPITAL + overall_pnl)
    if not hist.empty:
        total_trades = len(hist)
        win_trades = len(hist[hist['PNL'] > 0])
        loss_trades = len(hist[hist['PNL'] <= 0])
        st.write("Total Trades:", total_trades)
        st.write("Win Trades:", win_trades)
        st.write("Loss Trades:", loss_trades)
        st.write("Win Rate %:", round(win_trades / total_trades * 100, 1))
        st.subheader("Day Wise Profit / Loss")
        daily = hist.groupby('Date')['PNL'].sum().reset_index()
        st.dataframe(daily, use_container_width=True)
        st.subheader("Month Wise Profit / Loss")
        monthly = hist.copy()
        monthly['Month'] = pd.to_datetime(monthly['Date']).dt.strftime('%Y-%m')
        st.dataframe(monthly.groupby('Month')['PNL'].sum().reset_index(), use_container_width=True)
        st.subheader("Year Wise Profit / Loss")
        yearly = hist.copy()
        yearly['Year'] = pd.to_datetime(yearly['Date']).dt.year
        st.dataframe(yearly.groupby('Year')['PNL'].sum().reset_index(), use_container_width=True)
        st.subheader("All Trades History")
        st.dataframe(hist, use_container_width=True)
    else:
        st.write("No trade history yet")
