import json,os
from datetime import datetime,timezone,timedelta
import yfinance as yf
import pandas as pd
IST=timezone(timedelta(hours=5,minutes=30))
now=datetime.now(IST)
stocks=["RELIANCE","TCS","INFY","HDFCBANK","ICICIBANK","SBIN","LT","ITC","BHARTIARTL","TATAMOTORS"]
state=json.load(open("state.json")) if os.path.exists("state.json") else {"cash":100000,"open":[],"closed":[]}
state.setdefault("open",[]);state.setdefault("closed",[]);state.setdefault("cash",100000)
def india_vix():
 try:
  d=yf.Ticker("^INDIAVIX").history(period="5d")
  return round(float(d["Close"].iloc[-1]),2)
 except:return 15.0
def analysis(s):
 try:
  df=yf.Ticker(s+".NS").history(period="5d",interval="5m")
  if len(df)<30:return None
  c,h,l,v=df["Close"],df["High"],df["Low"],df["Volume"]
  price=float(c.iloc[-1]);tp=(h+l+c)/3
  vwap=float((tp*v).cumsum().iloc[-1]/v.cumsum().iloc[-1])
  ema9=float(c.ewm(span=9).mean().iloc[-1]);ema21=float(c.ewm(span=21).mean().iloc[-1])
  d=c.diff();gain=d.clip(lower=0).rolling(14).mean().iloc[-1]
  loss=(-d.clip(upper=0)).rolling(14).mean().iloc[-1]
  rsi=100 if loss==0 else float(100-(100/(1+gain/loss)))
  tr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
  atr=float(tr.rolling(14).mean().iloc[-1])
  vr=float(v.iloc[-1]/v.rolling(20).mean().iloc[-1])
  pattern="Breakout" if price>float(h.iloc[-21:-1].max()) else "None"
  regime="Bullish" if ema9>ema21 and price>vwap else "Weak"
  checks=[(price>vwap,2,"Below VWAP"),(ema9>ema21,1,"EMA weak"),(50<=rsi<=70,1,f"RSI {round(rsi)}"),(vr>1.5,2,f"Volume low {round(vr,2)}x"),(pattern!="None",1,"No breakout"),(regime=="Bullish",1,"Regime weak")]
  score=sum(p for ok,p,b in checks if ok)
  reasons=[b for ok,p,b in checks if not ok]
  prob=[25,32,40,48,58,68,75,82,88][score]
  sl=round(price-1.5*atr,2);target=round(price+3*atr,2)
  qty=max(1,int(1000//max(price-sl,1)))
  return {"symbol":s,"price":round(price,2),"score":score,"prob":prob,"rsi":round(rsi,1),"pattern":pattern,"regime":regime,"qty":qty,"sl":sl,"target":target,"reasons":reasons}
 except Exception as e:
  print(s,"error",e);return None
vix=india_vix()
print("SUPREME AI SCAN",now.strftime("%d-%m-%Y %H:%M IST"),"VIX",vix)
still=[]
for t in state["open"]:
 try:p=float(yf.Ticker(t["symbol"]+".NS").history(period="1d",interval="5m")["Close"].iloc[-1])
 except:p=t["entry"]
 if p>=t["target"] or p<=t["sl"]:
  pnl=round((p-t["entry"])*t["qty"],2)
  state["cash"]=round(state["cash"]+t["entry"]*t["qty"]+pnl,2)
  state["closed"].append({**t,"exit":round(p,2),"pnl":pnl,"exit_time":str(now)})
  print("EXIT",t["symbol"],round(p,2),"PnL",pnl)
 else:still.append(t)
state["open"]=still
results=[r for r in (analysis(s) for s in stocks) if r]
results.sort(key=lambda x:x["score"],reverse=True)
market_open=(9,15)<=(now.hour,now.minute)<=(15,0)
best=results[0] if results else None
taken=None
if not market_open:scan_status="WAITING - Market closed"
elif len(state["open"])>=2:scan_status="WAITING - Already 2 open trades"
elif vix>=20:scan_status=f"WAITING - VIX high {vix}"
elif best and best["score"]>=5 and best["symbol"] not in [t["symbol"] for t in state["open"]]:
 taken=best
 state["open"].append({"symbol":best["symbol"],"entry":best["price"],"qty":best["qty"],"sl":best["sl"],"target":best["target"],"time":str(now)})
 state["cash"]=round(state["cash"]-best["price"]*best["qty"],2)
 scan_status=f"PAPER BUY - {best['symbol']}"
 print("PAPER BUY",best)
else:scan_status="NO TRADE - No stock score 5+"
scan_rows=[]
for r in results:
 if taken and r["symbol"]==taken["symbol"]:status,reason="PAPER BUY","All main gates passed"
 elif not market_open:status,reason="WAITING","Market closed, "+(", ".join(r["reasons"]) or "setup ready")
 elif r["score"]>=5:status,reason="WAITING","Score ready, only best stock selected"
 elif r["score"]==4:status,reason="WAITING",", ".join(r["reasons"])
 else:status,reason="NO TRADE",", ".join(r["reasons"])
 scan_rows.append({**r,"status":status,"reason":reason})
 print(r["symbol"],"| Score",r["score"],"/8 | Prob",r["prob"],"% |",status,"|",reason)
state["scan_rows"]=scan_rows;state["scan_status"]=scan_status
state["last_scan"]=now.strftime("%d-%m-%Y %H:%M IST");state["vix"]=vix
print(scan_status)
json.dump(state,open("state.json","w"),indent=2)
print("STATE SAVED")
