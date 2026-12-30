import yfinance as yf, pandas as pd, datetime, json, os, pytz
IST=pytz.timezone('Asia/Kolkata'); CAPITAL=30000
stocks=["RELIANCE.NS","TCS.NS","HDFCBANK.NS","INFY.NS","SBIN.NS",
        "ITC.NS","LT.NS","AXISBANK.NS","KOTAKBANK.NS","BHARTIARTL.NS"]
state={"open_trades":{},"history":[]}
if os.path.exists("state.json"):
    state=json.load(open("state.json"))

def get_df(sym):
    df=yf.download(sym,period="5d",interval="5m",progress=False,auto_adjust=True)
    if df is None or df.empty or len(df)<50: return None
    if isinstance(df.columns,pd.MultiIndex):
        df.columns=df.columns.get_level_values(0)
    return df.dropna()

def price_of(sym):
    try:
        df=get_df(sym)
        return float(df.iloc[-1]['Close']) if df is not None else None
    except Exception: return None

def pattern(df):
    a,b=df.iloc[-2],df.iloc[-1]
    body=abs(b['Close']-b['Open'])
    wick=min(b['Open'],b['Close'])-b['Low']
    if b['Close']>b['Open'] and a['Close']<a['Open'] and b['Close']>a['Open'] and b['Open']<a['Close']:
        return "BULLISH_ENGULFING"
    if wick>2*body and b['Close']>b['Open']: return "HAMMER"
    if body<0.1*(b['High']-b['Low']+1e-9): return "DOJI"
    if b['Close']>df['High'].iloc[-21:-1].max(): return "BREAKOUT"
    return None

def analysis(sym):
    try:
        df=get_df(sym)
        if df is None: return None
        df['EMA9']=df['Close'].ewm(span=9).mean()
        df['EMA21']=df['Close'].ewm(span=21).mean()
        d=df['Close'].diff(); gain=d.clip(lower=0).rolling(14).mean()
        loss=(-d.clip(upper=0)).rolling(14).mean()
        df['RSI']=100-(100/(1+gain/loss.replace(0,1e-9)))
        tp=(df['High']+df['Low']+df['Close'])/3
        df['VWAP']=(tp*df['Volume']).cumsum()/df['Volume'].cumsum()
        df['VOL_AVG']=df['Volume'].rolling(20).mean()
        df['ATR']=(df['High']-df['Low']).rolling(14).mean()
        last=df.iloc[-1]; score=0; pat=pattern(df)
        if last['Close']>last['VWAP']: score+=1
        if last['EMA9']>last['EMA21']: score+=1
        if 50<last['RSI']<70: score+=1
        if last['Volume']>1.5*last['VOL_AVG']: score+=1
        if pat in ("BULLISH_ENGULFING","HAMMER","BREAKOUT"): score+=2
        gap=abs(last['EMA9']-last['EMA21'])/last['Close']*100
        if datetime.datetime.now(IST).weekday()==3: regime="EXPIRY_DAY"
        elif gap>0.3 and last['Close']>last['VWAP']: regime="TRENDING_UP"
        elif gap>0.3 and last['Close']<last['VWAP']: regime="TRENDING_DOWN"
        else: regime="SIDEWAYS"
        if regime=="SIDEWAYS" and pat=="BREAKOUT": score-=2
        if regime=="TRENDING_DOWN": score-=2
        price=float(last['Close'])
        sl_dist=max(1.5*float(last['ATR']),price*0.005)
        qty=min(int(300//sl_dist),int(CAPITAL//price))
        return {"symbol":sym,"price":round(price,2),"score":score,
                "rsi":round(float(last['RSI']),1),"pattern":pat,
                "regime":regime,"qty":qty,
                "sl":round(price-sl_dist,2),
                "target":round(price+2*sl_dist,2)}
    except Exception as e:
        print(sym,"error",e); return None

def india_vix():
    try:
        df=yf.download("^INDIAVIX",period="2d",interval="15m",progress=False)
        if isinstance(df.columns,pd.MultiIndex):
            df.columns=df.columns.get_level_values(0)
        return round(float(df['Close'].iloc[-1]),2)
    except Exception: return None

now=datetime.datetime.now(IST)
print("SUPREME AI SCAN",now,"VIX",india_vix())

# Check open trades exit
for sym in list(state["open_trades"].keys()):
    trade=state["open_trades"][sym]; price=price_of(sym)
    if price is None: continue
    print("OPEN",sym,price,trade)
    if price<=trade["sl"] or price>=trade["target"]:
        pnl=round((price-trade["entry"])*trade["qty"]-40,2)
        state["history"].append({**trade,"symbol":sym,"exit":round(price,2),
                                 "pnl":pnl,"exit_time":str(now)})
        del state["open_trades"][sym]
        print("EXIT",sym,"PnL",pnl)

# New entry, max 3 open, market time only
market_open=now.weekday()<5 and datetime.time(9,15)<=now.time()<=datetime.time(15,10)
vix=india_vix()
if market_open and len(state["open_trades"])<3 and not (vix and vix>22):
    results=[r for s in stocks if s not in state["open_trades"]
             and (r:=analysis(s))]
    results.sort(key=lambda x:x["score"],reverse=True)
    for r in results: print(r)
    if results and results[0]["score"]>=5 and results[0]["qty"]>0:
        best=results[0]
        state["open_trades"][best["symbol"]]={"entry":best["price"],
            "qty":best["qty"],"sl":best["sl"],"target":best["target"],
            "pattern":best["pattern"],"regime":best["regime"],
            "score":best["score"],"entry_time":str(now)}
        print("PAPER BUY",best)
    else:
        print("NO TRADE. Setup weak.")
else:
    print("No new entry. Market closed or limit or VIX high.")

json.dump(state,open("state.json","w"),indent=2)
print("STATE SAVED",state)
