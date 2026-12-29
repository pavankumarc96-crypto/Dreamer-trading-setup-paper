import yfinance as yf, pandas as pd, datetime, pytz, json, os
IST=pytz.timezone('Asia/Kolkata'); CAPITAL=30000; PER_TRADE=10000; MAX_TRADES=3; TRAIL_PCT=0.7
stocks=["RELIANCE.NS","TCS.NS","HDFCBANK.NS","INFY.NS","ICICIBANK.NS","SBIN.NS","BHARTIARTL.NS","ITC.NS","LT.NS","KOTAKBANK.NS","AXISBANK.NS","MARUTI.NS","TITAN.NS","SUNPHARMA.NS","ULTRACEMCO.NS","NTPC.NS","POWERGRID.NS","M&M.NS","TATAMOTORS.NS","ADANIENT.NS","TRENT.NS","BEL.NS","VBL.NS","PERSISTENT.NS","COFORGE.NS","POLYCAB.NS","DIXON.NS","OBEROIRLTY.NS","VOLTAS.NS","AUROPHARMA.NS","LUPIN.NS","TATAPOWER.NS","INDHOTEL.NS","MPHASIS.NS","ASHOKLEY.NS"]
state={"open_trades":{},"history":[]}
if os.path.exists("state.json"):
    state=json.load(open("state.json"))
def price_of(sym):
    try:
        df=yf.download(sym,period="5d",interval="1d",progress=False,auto_adjust=True)
        if isinstance(df.columns,pd.MultiIndex): df.columns=df.columns.get_level_values(0)
        return float(df.iloc[-1]['Close'])
    except: return None
def analysis(sym):
    try:
        df=yf.download(sym,period="5d",interval="5m",progress=False,auto_adjust=True)
        if df.empty or len(df)<50: return None
        if isinstance(df.columns,pd.MultiIndex): df.columns=df.columns.get_level_values(0)
        df['EMA20']=df['Close'].ewm(span=20).mean(); df['EMA50']=df['Close'].ewm(span=50).mean()
        d=df['Close'].diff(); gain=d.clip(lower=0).rolling(14).mean(); loss=-d.clip(upper=0).rolling(14).mean()
        df['RSI']=100-(100/(1+gain/loss)); df['VOL_AVG']=df['Volume'].rolling(20).mean()
        last=df.iloc[-1]; score=0
        if last['Close']>last['EMA20']: score+=25
        if last['EMA20']>last['EMA50']: score+=25
        if 50<last['RSI']<68: score+=25
        if last['Volume']>last['VOL_AVG']: score+=25
        return score,float(last['Close'])
    except: return None
now=datetime.datetime.now(IST)
print("Auto run",now)
if now.weekday()<5:
    for sym,tr in list(state["open_trades"].items()):
        price=price_of(sym)
        if not price: continue
        if price>tr['high']:
            tr['high']=price; tr['sl']=max(tr['sl'],price*(1-TRAIL_PCT/100))
        if price<=tr['sl']:
            pnl=(price-tr['buy'])*tr['qty']-40
            state["history"].append({"Date":str(now.date()),"Stock":sym,"Buy":round(tr['buy'],2),"Exit":round(price,2),"Qty":tr['qty'],"PNL":round(pnl,2)})
            del state["open_trades"][sym]; print("EXIT",sym,price,pnl)
    if 10<=now.hour<15 and len(state["open_trades"])<MAX_TRADES:
        rows=[]
        for sym in stocks:
            r=analysis(sym)
            if r: rows.append((r[0],sym,r[1]))
        rows.sort(reverse=True); print("Top",rows[:5])
        for score,sym,price in [r for r in rows if r[0]>=75][:3]:
            if sym not in state["open_trades"] and len(state["open_trades"])<MAX_TRADES:
                qty=int(PER_TRADE/price)
                if qty>0:
                    state["open_trades"][sym]={'buy':price,'sl':price*0.99,'qty':qty,'high':price}
                    print("BUY",sym,price,qty,score)
json.dump(state,open("state.json","w"),indent=2)
print(state)
