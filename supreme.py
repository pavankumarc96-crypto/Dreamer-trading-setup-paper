import json,os,re,datetime as dt
import yfinance as yf
from datetime import datetime,timezone,timedelta
try: import requests
except: requests=None
IST=timezone(timedelta(hours=5,minutes=30))
def now(): return datetime.now(IST)
def load(n,d):
 try:
  with open(n) as f: return json.load(f)
 except: return d
def save(n,d):
 with open(n,"w") as f: json.dump(d,f,indent=2)
def clean(s): return str(s).upper().replace(".NS","").strip()
def chart_url(s): return "https://www.tradingview.com/chart/?symbol=NSE%3A"+clean(s).replace("&","%26")
settings=load("settings.json",{}); state=load("state.json",{})
def get(k,d): return settings.get(k,settings.get(k.lower(),d))
CAPITAL,MARGIN,LEVERAGE,MAX_OPEN,MIN_SCORE,SL_PCT,CHARGE=30000,10000,5,3,75,1.0,40
PAUSED=bool(get("PAUSED",False))
AVOID={clean(x) for x in get("AVOID",[])}; MANUAL_EXIT={clean(x) for x in get("MANUAL_EXIT",[])}
RESULT_DATES=dict(get("RESULT_DATES",{})); BLOCKED_STOCKS={clean(x) for x in get("BLOCKED_STOCKS",[])}
_market_cache=None; _news_cache={}; _sector_cache=None; _pcr_cache="NOT_CHECKED"; _fii_cache="NOT_CHECKED"; _pattern_cache={}
today=now().strftime("%Y-%m-%d")
if state.get("date")!=today:
 state.update({"date":today,"cash":state.get("cash",CAPITAL),"day_pnl":0,"trades_today":0,"open":state.get("open",[]),"closed":state.get("closed",[]),"alerts":state.get("alerts",[]),"exited_today":[]})
for k,v in [("cash",CAPITAL),("open",[]),("closed",[]),("alerts",[]),("exited_today",[]),("day_pnl",0),("trades_today",0)]: state.setdefault(k,v)
def update_equity():
 state["capital"]=round(float(state.get("cash",CAPITAL))+sum(float(t.get("margin",MARGIN)) for t in state.get("open",[])),2)
 state["equity"]=round(state["capital"]+sum(float(t.get("pnl",0)) for t in state.get("open",[])),2)
 state["total_pnl"]=round(state["capital"]-CAPITAL,2)
 state["total_charges"]=round(sum(float(t.get("charges",0)) for t in state.get("closed",[])),2)
update_equity()
def broker_charges(entry,exit_price,qty):
 buy,sell=entry*qty,exit_price*qty
 brokerage=min(20,buy*0.0003)+min(20,sell*0.0003)
 stt=sell*0.00025
 exchange=(buy+sell)*0.0000297
 sebi=(buy+sell)*0.000001
 stamp=buy*0.00003
 gst=(brokerage+exchange+sebi)*0.18
 return round(brokerage+stt+exchange+sebi+stamp+gst,2)
def alert(m):
 print("ALERT:",m); state["alerts"].append({"time":now().strftime("%H:%M"),"msg":m}); state["alerts"]=state["alerts"][-50:]
SYMBOLS=["RELIANCE","TCS","HDFCBANK","INFY","ICICIBANK","SBIN","BHARTIARTL","ITC","LT","KOTAKBANK","AXISBANK","MARUTI","TITAN","SUNPHARMA","ULTRACEMCO","NTPC","POWERGRID","M&M","TMPV","ADANIENT","TRENT","BEL","VBL","PERSISTENT","COFORGE","POLYCAB","DIXON","OBEROIRLTY","VOLTAS","AUROPHARMA","LUPIN","TATAPOWER","INDHOTEL","MPHASIS","ASHOKLEY"]
SECTOR_OF={"HDFCBANK":"BANK","ICICIBANK":"BANK","SBIN":"BANK","KOTAKBANK":"BANK","AXISBANK":"BANK","TCS":"IT","INFY":"IT","PERSISTENT":"IT","COFORGE":"IT","MPHASIS":"IT","MARUTI":"AUTO","M&M":"AUTO","TMPV":"AUTO","ASHOKLEY":"AUTO","SUNPHARMA":"PHARMA","AUROPHARMA":"PHARMA","LUPIN":"PHARMA","ITC":"FMCG","VBL":"FMCG","RELIANCE":"ENERGY","NTPC":"ENERGY","POWERGRID":"ENERGY","TATAPOWER":"ENERGY","ADANIENT":"ENERGY","BHARTIARTL":"TELECOM","LT":"INFRA","ULTRACEMCO":"CEMENT","TITAN":"CONSUMER","TRENT":"CONSUMER","BEL":"DEFENCE","POLYCAB":"ELECTRICAL","DIXON":"ELECTRONICS","OBEROIRLTY":"REALTY","VOLTAS":"CONSUMER","INDHOTEL":"HOTEL"}
def _sym(s):
 s=str(s).upper().strip(); return s if ("." in s or s.startswith("^") or "=" in s) else s+".NS"
def _clean(df):
 if df is not None and hasattr(df.columns,"levels"): df.columns=df.columns.get_level_values(0)
 return df
def _data(s,p,i):
 try: return _clean(yf.download(_sym(s),period=p,interval=i,progress=False,auto_adjust=True))
 except: return None
def get_data(sym):
 try:
  t=yf.Ticker(sym+".NS"); h=t.history(period="5d",interval="15m")
  if h is None or len(h)<50: h=t.history(period="6mo",interval="1d")
  return h if h is not None and len(h)>=50 else None
 except Exception as e: print(sym,"data error",e); return None
def price(sym):
 h=get_data(sym); return float(h["Close"].iloc[-1]) if h is not None else None
def india_vix():
 d=_data("^INDIAVIX","5d","15m")
 try: return round(float(d["Close"].dropna().iloc[-1]),2)
 except: return None
def market_ok():
 global _market_cache
 if _market_cache is not None: return _market_cache
 v=india_vix()
 if v and v>22: _market_cache=(False,f"VIX high {v:.1f}"); return _market_cache
 n=_data("^NSEI","5d","15m")
 try:
  state["nifty"]=round(float(n["Close"].iloc[-1]),2); state["nifty_ema20"]=round(float(n["Close"].ewm(span=20).mean().iloc[-1]),2)
  if state["nifty"]<state["nifty_ema20"]: _market_cache=(False,"NIFTY below EMA20"); return _market_cache
 except: pass
 _market_cache=(True,"OK"); return _market_cache
def sector_strength():
 global _sector_cache
 if _sector_cache is not None: return _sector_cache
 out={}
 for name,sym in {"BANK":"^NSEBANK","IT":"^CNXIT","AUTO":"^CNXAUTO","PHARMA":"^CNXPHARMA","FMCG":"^CNXFMCG"}.items():
  d=_data(sym,"5d","15m")
  try: out[name]=round((float(d["Close"].iloc[-1])/float(d["Close"].iloc[0])-1)*100,2)
  except: out[name]=None
 _sector_cache=out; return out
def global_mood():
 out={}
 for name,(sym,fb) in {"SP500_FUT":("ES=F","^GSPC"),"NASDAQ_FUT":("NQ=F","^IXIC"),"USDINR":("INR=X",None),"CRUDE":("CL=F","BZ=F")}.items():
  val=None
  for s in [sym,fb]:
   if not s: continue
   for p,i in [("5d","1h"),("5d","1d"),("1mo","1d")]:
    d=_data(s,p,i)
    try: val=round(float(d["Close"].dropna().iloc[-1]),2); break
    except: pass
   if val is not None: break
  out[name]=val
 return out
def _nse_get(url):
 if not requests: return None
 for _ in range(2):
  try:
   s=requests.Session(); s.headers.update({"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64)","Accept":"application/json,text/plain,*/*","Accept-Language":"en-US,en;q=0.9","Referer":"https://www.nseindia.com/option-chain"})
   s.get("https://www.nseindia.com",timeout=8); s.get("https://www.nseindia.com/option-chain",timeout=8); r=s.get(url,timeout=8)
   print("NSE status:",r.status_code,url.split("?")[0])
   if r.status_code==200: return r.json()
  except Exception as e: print("NSE data blocked:",e)
 return None
def options_pcr():
 global _pcr_cache
 if _pcr_cache!="NOT_CHECKED": return _pcr_cache
 data=_nse_get("https://www.nseindia.com/api/option-chain-indices?symbol=NIFTY")
 try:
  rows=data["records"]["data"]; pe=sum(d.get("PE",{}).get("openInterest",0) for d in rows); ce=sum(d.get("CE",{}).get("openInterest",0) for d in rows)
  if not ce: pe=data["filtered"]["PE"]["totOI"]; ce=data["filtered"]["CE"]["totOI"]
  _pcr_cache=round(pe/ce,2) if ce else None
 except: _pcr_cache=None
 return _pcr_cache
def fii_dii():
 global _fii_cache
 if _fii_cache!="NOT_CHECKED": return _fii_cache
 _fii_cache=_nse_get("https://www.nseindia.com/api/fiidiiTradeReact"); return _fii_cache
def bad_news(symbol):
 name=clean(symbol)
 if name in _news_cache: return _news_cache[name]
 result=False
 if requests:
  try:
   q=requests.utils.quote(f'"{name}" NSE stock India'); url=f"https://news.google.com/rss/search?q={q}+when:2d&hl=en-IN&gl=IN&ceid=IN:en"
   txt=requests.get(url,timeout=8,headers={"User-Agent":"Mozilla/5.0"}).text
   titles=[re.sub(r"<.*?>","",t).lower() for t in re.findall(r"<item>.*?<title>(.*?)</title>",txt,re.S|re.I)[:5]]
   bad=["fraud","scam","raid","sebi ban","trading suspended","defaulted","insolvency","bankruptcy","arrested"]
   result=any(any(w in t for w in bad) for t in titles)
   if result: print(name,"BAD NEWS TITLE:",titles)
  except Exception as e: print(name,"news check failed, not blocking:",e); result=False
 _news_cache[name]=result; return result
def telegram(msg):
 token,chat=os.getenv("TELEGRAM_TOKEN"),os.getenv("TELEGRAM_CHAT_ID")
 if not token or not chat or not requests: print("TELEGRAM OFF:",msg); return
 try: requests.post(f"https://api.telegram.org/bot{token}/sendMessage",data={"chat_id":chat,"text":msg},timeout=8)
 except Exception as e: print("Telegram error:",e)
def record_trade(t):
 data=load("trade_journal.json",[]); t["time"]=str(dt.datetime.now()); data.append(t); save("trade_journal.json",data)
def learn_report():
 data=[t for t in load("trade_journal.json",[]) if "pnl" in t]; out={}
 for t in data:
  for s in str(t.get("entry_reason") or "NONE").split(","): out.setdefault(s,[]).append(float(t["pnl"]))
 return {p:{"trades":len(v),"win_rate":round(sum(x>0 for x in v)/len(v)*100,1),"pnl":round(sum(v),2)} for p,v in out.items()}
def risk_ok():
 if os.path.exists("KILL.txt"): return False,"KILL SWITCH ON"
 return True,"OK"
def candle_pattern(df):
 try:
  a,b=df.iloc[-2],df.iloc[-1]; body=abs(float(b["Close"])-float(b["Open"])); rng=float(b["High"])-float(b["Low"])+1e-9; lower=min(float(b["Open"]),float(b["Close"]))-float(b["Low"])
  if b["Close"]>b["Open"] and a["Close"]<a["Open"] and b["Close"]>a["Open"] and b["Open"]<a["Close"]: return "BULLISH_ENGULFING"
  if lower>2*body and b["Close"]>b["Open"]: return "HAMMER"
  if body<0.1*rng: return "DOJI"
 except: pass
 return None
def supreme_final_score(symbol,old):
 name=clean(symbol); ok,reason=risk_ok()
 if not ok: return 0,reason
 if name in BLOCKED_STOCKS: return 0,"ASM/GSM blocked"
 if RESULT_DATES.get(name)==str(dt.date.today()): return 0,"Results today"
 if bad_news(name): return 0,"Bad news"
 ok,reason=market_ok()
 if not ok: return 0,reason
 intra,daily=_data(symbol,"5d","15m"),_data(symbol,"3mo","1d")
 if intra is None or daily is None or len(intra)<30 or len(daily)<22: return int(old*0.5),"Less data"
 td=intra[intra.index.date==intra.index[-1].date()]
 if td.empty: return int(old*0.5),"No today data"
 close=float(td["Close"].iloc[-1]); dh=float(td["High"].max()); dl=float(td["Low"].min()); ph=float(daily["High"].iloc[-2]); pl=float(daily["Low"].iloc[-2])
 if close<pl or close<=dl*1.001: return 0,"Below prev low / at day low"
 if float(intra["Volume"].tail(20).mean())*close<5000000: return 0,"Low liquidity"
 bonus,reasons=0,[]
 if close>ph: bonus+=8; reasons.append("PrevHighBreak")
 if close>=dh*0.997: bonus+=5; reasons.append("NearDayHigh")
 if close>dl*1.005: bonus+=2; reasons.append("AboveDayLow")
 last12=intra.tail(12); h=[float(last12["High"].iloc[i:i+4].max()) for i in (0,4,8)]; l=[float(last12["Low"].iloc[i:i+4].min()) for i in (0,4,8)]
 if h[2]>h[1]>h[0] and l[2]>l[1]>l[0]: bonus+=5; reasons.append("HH-HL")
 tp=(td["High"]+td["Low"]+td["Close"])/3; vwap=float((tp*td["Volume"]).cumsum().iloc[-1]/td["Volume"].cumsum().iloc[-1])
 if close>vwap: bonus+=5; reasons.append("AboveVWAP")
 if float(intra["Close"].ewm(span=9).mean().iloc[-1])>float(intra["Close"].ewm(span=21).mean().iloc[-1]): bonus+=5; reasons.append("EMA9>21")
 pat=candle_pattern(intra)
 if pat in ("BULLISH_ENGULFING","HAMMER"): bonus+=5; reasons.append(pat)
 res=float(daily["High"].iloc[-21:-1].max()); sup=float(daily["Low"].iloc[-21:-1].min())
 if close>res: bonus+=5; reasons.append("ResistanceBreak")
 elif close>sup*1.02: bonus+=2; reasons.append("AboveSupport")
 o,hi,lo=float(td["Open"].iloc[-1]),float(td["High"].iloc[-1]),float(td["Low"].iloc[-1])
 if close>o and hi>lo and (close-o)>=(hi-lo)*0.5: bonus+=5; reasons.append("StrongGreen")
 return min(int(old*0.5)+min(bonus,50),100),",".join(reasons) if reasons else "Weak chart"
def chart_patterns(symbol):
 name=clean(symbol)
 if name in _pattern_cache: return _pattern_cache[name]
 d=_data(symbol,"3mo","1d"); out=[]
 if d is None or len(d)<30: _pattern_cache[name]=out; return out
 close=float(d["Close"].iloc[-1]); lows=d["Low"].tail(30); highs=d["High"].tail(30); low1=float(lows.iloc[:15].min()); low2=float(lows.iloc[15:].min())
 if abs(low1-low2)/low1<0.01 and close>low2*1.02: out.append("DOUBLE_BOTTOM")
 if float(highs.tail(10).max())<float(highs.head(10).max()) and float(lows.tail(10).min())>float(lows.head(10).min()): out.append("TRIANGLE")
 if float(d["Close"].iloc[-6])/float(d["Close"].iloc[-16])-1>0.05 and float(d["High"].tail(5).max())/float(d["Low"].tail(5).min())-1<0.03: out.append("BULL_FLAG")
 _pattern_cache[name]=out; return out
def supreme_extra_score(symbol,score,reason):
 if score<=0: return score,reason
 report=learn_report()
 for s in str(reason).split(","):
  r=report.get(s)
  if r and r["trades"]>=10 and r["win_rate"]<40: return 0,"WeakSetupBlocked:"+s
 bonus,extra=0,[]; sec=SECTOR_OF.get(clean(symbol)); val=sector_strength().get(sec) if sec else None
 if val is not None and val>0: bonus+=3; extra.append(sec+"Sector+")
 pcr=options_pcr()
 if pcr is not None:
  if pcr<0.6: return 0,"PCR very low "+str(pcr)
  if 0.8<=pcr<=1.3: bonus+=2; extra.append("PCR_OK")
 try:
  net=float([x for x in fii_dii() if "FII" in str(x.get("category",""))][0]["netValue"])
  if net>0: bonus+=3; extra.append("FII_BUY")
  elif net<-3000: bonus-=3; extra.append("FII_SELL")
 except: pass
 pats=chart_patterns(symbol)
 if pats: bonus+=5; extra+=pats
 return max(0,min(100,score+bonus)),reason+(","+",".join(extra) if extra else "")
def scan():
 rows=[]
 for sym in SYMBOLS:
  if sym in AVOID: continue
  h=get_data(sym)
  if h is None: rows.append({"symbol":sym,"price":0,"change":0,"rsi":0,"score":0,"reason":"No data","chart":chart_url(sym)}); continue
  close=h["Close"]; last=float(close.iloc[-1])
  ema9=float(close.ewm(span=9).mean().iloc[-1]); ema20=float(close.ewm(span=20).mean().iloc[-1]); ema21=float(close.ewm(span=21).mean().iloc[-1]); ema50=float(close.ewm(span=50).mean().iloc[-1])
  diff=close.diff(); gain=diff.clip(lower=0).rolling(14).mean(); loss=-diff.clip(upper=0).rolling(14).mean(); rsi=float((100-(100/(1+gain/loss))).iloc[-1])
  vol=float(h["Volume"].iloc[-1]); avg=float(h["Volume"].rolling(20).mean().iloc[-1] or 1)
  daily=close.resample("1D").last().dropna(); change=float(daily.iloc[-1]-daily.iloc[-2])/float(daily.iloc[-2])*100 if len(daily)>=2 else 0
  try:
   td=h[h.index.date==h.index[-1].date()]; do=float(td["Open"].iloc[0]); dh=float(td["High"].max()); dl=float(td["Low"].min()); tp=(td["High"]+td["Low"]+td["Close"])/3; vwap=float((tp*td["Volume"]).cumsum().iloc[-1]/td["Volume"].cumsum().iloc[-1])
  except: do=dh=dl=vwap=last
  try:
   dhigh=h["High"].resample("1D").max().dropna(); dlow=h["Low"].resample("1D").min().dropna(); ph=float(dhigh.iloc[-2]); pl=float(dlow.iloc[-2]); res=float(dhigh.iloc[-21:-1].max()); sup=float(dlow.iloc[-21:-1].min())
  except: ph=pl=res=sup=last
  score=(25 if last>ema20 else 0)+(25 if ema20>ema50 else 0)+(25 if 50<rsi<68 else 0)+(25 if vol>avg else 0); base=score
  score,reason=supreme_final_score(sym,score); score,reason=supreme_extra_score(sym,score,reason); sec=SECTOR_OF.get(sym,"OTHER")
  print(sym,round(last,2),round(change,2),"FINAL",score,reason)
  rows.append({"symbol":sym,"price":round(last,2),"change":round(change,2),"rsi":round(rsi,1),"score":score,"base_score":base,"reason":reason,"trend":"UP" if last>ema20 else "DOWN","ema9":round(ema9,2),"ema20":round(ema20,2),"ema21":round(ema21,2),"ema50":round(ema50,2),"volume":int(vol),"avg_volume":int(avg),"volume_ratio":round(vol/avg,2) if avg else 0,"vwap":round(vwap,2),"day_open":round(do,2),"day_high":round(dh,2),"day_low":round(dl,2),"prev_high":round(ph,2),"prev_low":round(pl,2),"support":round(sup,2),"resistance":round(res,2),"sector":sec,"sector_strength":sector_strength().get(sec),"candle_pattern":candle_pattern(h),"chart_patterns":chart_patterns(sym),"bad_news":bad_news(sym),"chart":chart_url(sym),"qty":int((MARGIN*LEVERAGE)//last) if last else 0,"sl":round(last*(1-SL_PCT/100),2)})
 rows.sort(key=lambda x:x["score"],reverse=True); state["scan_rows"]=rows; state["last_scan"]=now().strftime("%Y-%m-%d %H:%M:%S"); return rows
def check_exits():
 still=[]; mins=now().hour*60+now().minute
 for t in state.get("open",[]):
  sym=clean(t["symbol"]); p=price(sym)
  if p is None: still.append(t); continue
  entry,qty=float(t["entry"]),int(t["qty"]); highest=max(float(t.get("highest",entry)),p); t["highest"]=round(highest,2)
  t["sl"]=round(max(entry*(1-SL_PCT/100),highest*(1-SL_PCT/100)),2); t.pop("target",None); pnl=(p-entry)*qty; t["ltp"]=round(p,2); t["pnl"]=round(pnl,2); t["chart"]=chart_url(sym); reason=None
  if sym in MANUAL_EXIT: reason="MANUAL EXIT"
  elif mins>=900: reason="SQUARE OFF 3 PM"
  elif p<=t["sl"] and highest>entry: reason="TRAILING SL HIT"
  elif p<=t["sl"]: reason="SL HIT"
  if reason:
   charges=broker_charges(entry,p,qty); net=pnl-charges; t.update({"exit":round(p,2),"exit_time":now().strftime("%Y-%m-%d %H:%M"),"reason":reason,"charges":charges,"pnl":round(net,2)})
   state["cash"]=float(state.get("cash",CAPITAL))+float(t.get("margin",MARGIN))+net; state["day_pnl"]=float(state.get("day_pnl",0))+net; state["closed"].append(t); record_trade(dict(t))
   if sym not in state["exited_today"]: state["exited_today"].append(sym)
   alert(f"{reason} {sym} Exit {p:.2f} PnL {net:.2f} Charges {charges:.2f}"); telegram(f"{reason} {sym} Exit {p:.2f} PnL {net:.2f} Charges {charges:.2f}")
  else: still.append(t)
 state["open"]=still; update_equity()
def angel_place_order(symbol,qty,ltp):
 tokens=json.loads(os.getenv("ANGEL_TOKENS","{}")); token=tokens.get(clean(symbol))
 if os.getenv("LIVE_TRADING","false").lower()!="true" or not token: print("ANGEL PAPER ONLY",symbol,qty,ltp,"token:",bool(token)); return "PAPER_ONLY"
 try:
  import pyotp
  from SmartApi import SmartConnect
  api=SmartConnect(os.environ["ANGEL_API_KEY"]); login=api.generateSession(os.environ["ANGEL_CLIENT_CODE"],os.environ["ANGEL_PIN"],pyotp.TOTP(os.environ["ANGEL_TOTP_SECRET"]).now())
  if not login.get("status"): raise RuntimeError(login)
  tick=lambda p:str(round(round(p/0.05)*0.05,2))
  return api.placeOrder({"variety":"ROBO","tradingsymbol":clean(symbol)+"-EQ","symboltoken":str(token),"transactiontype":"BUY","exchange":"NSE","ordertype":"LIMIT","producttype":"BO","duration":"DAY","price":tick(ltp*1.001),"squareoff":tick(ltp*0.04),"stoploss":tick(ltp*0.01),"trailingstoploss":tick(ltp*0.005),"quantity":str(qty)})
 except Exception as e: print("ANGEL ORDER FAILED, no retry:",e); telegram("ANGEL ORDER FAILED "+symbol+" "+str(e)); return None
def take_trades(rows):
 if PAUSED: alert("Bot paused in settings"); return
 mins=now().hour*60+now().minute
 if now().weekday()>=5: print("Weekend, no entry"); return
 if mins<570 or mins>870: print("Entry time only 9:30 AM to 2:30 PM"); return
 open_syms={clean(t["symbol"]) for t in state.get("open",[])}
 for r in rows:
  if len(state["open"])>=MAX_OPEN: break
  sym=r["symbol"]
  if r["score"]<MIN_SCORE or sym in open_syms: continue
  entry=float(r["price"]); qty=int((MARGIN*LEVERAGE)//entry) if entry else 0
  if qty<=0: continue
  trade={"symbol":sym,"entry":entry,"qty":qty,"margin":MARGIN,"sl":round(entry*(1-SL_PCT/100),2),"highest":entry,"score":r["score"],"entry_reason":r.get("reason",""),"time":now().strftime("%H:%M"),"entry_time":now().strftime("%Y-%m-%d %H:%M"),"ltp":entry,"pnl":0,"chart":chart_url(sym),"rsi":r.get("rsi"),"trend":r.get("trend"),"vwap":r.get("vwap"),"sector":r.get("sector")}
  state["cash"]=float(state.get("cash",CAPITAL))-MARGIN; state["open"].append(trade); state["trades_today"]=int(state.get("trades_today",0))+1; open_syms.add(sym)
  alert(f"BUY {sym} @ {entry} Qty {qty} SL {trade['sl']} Score {r['score']} {r.get('reason','')}"); telegram(f"BUY {sym} @ {entry} Qty {qty} SL {trade['sl']} Score {r['score']}"); angel_place_order(sym,qty,entry)
 update_equity()
def backtest_stock(symbol):
 df=_data(symbol,"59d","15m")
 if df is None or len(df)<60: return {"symbol":symbol,"trades":0,"pnl":0}
 trades=wins=0; pnl=0.0; i=30
 while i<len(df)-25:
  entry=float(df["Close"].iloc[i]); ema9=float(df["Close"].iloc[:i+1].ewm(span=9).mean().iloc[-1]); ema21=float(df["Close"].iloc[:i+1].ewm(span=21).mean().iloc[-1])
  if ema9>ema21 and entry>float(df["High"].iloc[i-20:i].max()):
   sl,target,exit_price=entry*0.98,entry*1.04,float(df["Close"].iloc[i+24])
   for j in range(i+1,i+25):
    if float(df["Low"].iloc[j])<=sl: exit_price=sl; break
    if float(df["High"].iloc[j])>=target: exit_price=target; break
   qty=int(50000//entry); profit=(exit_price-entry)*qty-broker_charges(entry,exit_price,qty); pnl+=profit; trades+=1; wins+=profit>0; i+=24
  i+=1
 return {"symbol":symbol,"trades":trades,"win_rate":round(wins/trades*100,1) if trades else 0,"pnl_after_charges":round(pnl,2)}
def run_backtest_all():
 for sym in SYMBOLS: print("BACKTEST",backtest_stock(sym))
def main():
 print("Supreme Bot started",now(),"Capital:",state.get("capital"))
 state["sector"]=sector_strength(); state["global"]=global_mood(); state["pcr"]=options_pcr(); state["fii_dii"]=fii_dii(); state["vix"]=india_vix()
 ok,why=market_ok(); state["market_ok"]=ok; state["market_reason"]=why; state["learn"]=learn_report()
 print("SECTOR:",state["sector"]); print("GLOBAL:",state["global"],"PCR:",state["pcr"],"FII/DII:",state["fii_dii"]); print("VIX:",state["vix"],"MARKET:",ok,why); print("LEARN:",state["learn"])
 check_exits(); rows=scan(); take_trades(rows); check_exits(); state["learn"]=learn_report(); update_equity(); save("state.json",state)
 print("Done. Open:",len(state["open"]),"Cash:",state["cash"],"Capital:",state["capital"],"Equity:",state["equity"],"Total PnL:",state["total_pnl"],"Charges:",state["total_charges"],"Day PnL:",state.get("day_pnl"),"Trades today:",state.get("trades_today"))
if __name__=="__main__":
 run_backtest_all() if os.getenv("BACKTEST")=="1" else main()
