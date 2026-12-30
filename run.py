import json, os
from datetime import datetime, timezone, timedelta
import yfinance as yf
import pandas as pd

IST = timezone(timedelta(hours=5, minutes=30))
now = datetime.now(IST)
stocks = ["RELIANCE","TCS","INFY","HDFCBANK","ICICIBANK","SBIN","LT","ITC","BHARTIARTL","TATAMOTORS"]
capital = 100000

state = json.load(open("state.json")) if os.path.exists("state.json") else {"cash":100000,"open":[],"closed":[]}
state.setdefault("open",[]); state.setdefault("closed",[]); state.setdefault("cash",100000)

def india_vix():
    try:
        d = yf.Ticker("^INDIAVIX").history(period="5d")
        return round(float(d["Close"].iloc[-1]),2)
    except:
        return 15.0

def analysis(s):
    try:
        df = yf.Ticker(s+".NS").history(period="5d",interval="5m")
        if len(df) < 30: return None
        close, high, low, vol = df["Close"], df["High"], df["Low"], df["Volume"]
        price = float(close.iloc[-1])
        typical = (high+low+close)/3
        vwap = float((typical*vol).cumsum().iloc[-1]/vol.cumsum().iloc[-1])
        ema9 = float(close.ewm(span=9).mean().iloc[-1])
        ema21 = float(close.ewm(span=21).mean().iloc[-1])
        delta = close.diff()
        gain = delta.clip(lower=0).rolling(14).mean().iloc[-1]
        loss = (-delta.clip(upper=0)).rolling(14).mean().iloc[-1]
        rsi = 100 if loss == 0 else float(100-(100/(1+gain/loss)))
        tr = pd.concat([high-low,(high-close.shift()).abs(),(low-close.shift()).abs()],axis=1).max(axis=1)
        atr = float(tr.rolling(14).mean().iloc[-1])
        vol_ratio = float(vol.iloc[-1]/vol.rolling(20).mean().iloc[-1])
        pattern = "Breakout" if price > float(high.iloc[-21:-1].max()) else "None"
        regime = "Bullish" if ema9 > ema21 and price > vwap else "Weak"
        checks = [
            ("Above VWAP", price > vwap, 2, "Below VWAP"),
            ("EMA9 above EMA21", ema9 > ema21, 1, "EMA weak"),
            ("RSI 50-70", 50 <= rsi <= 70, 1, f"RSI {round(rsi)} not in 50-70"),
            ("Volume strong", vol_ratio > 1.5, 2, f"Volume low {round(vol_ratio,2)}x"),
            ("Breakout pattern", pattern != "None", 1, "No breakout pattern"),
            ("Bullish regime", regime == "Bullish", 1, "Regime weak"),
        ]
        score = sum(p for _,ok,p,_ in checks if ok)
        reasons = [bad for _,ok,_,bad in checks if not ok]
        prob = {0:25,1:32,2:40,3:48,4:58,5:68,6:75,7:82,8:88}[score]
        sl = round(price-1.5*atr,2); target = round(price+3*atr,2)
        qty = max(1,int((capital*0.01)//max(price-sl,1)))
        return {"symbol":s,"price":round(price,2),"score":score,"prob":prob,"rsi":round(rsi,1),
                "pattern":pattern,"regime":regime,"qty":qty,"
