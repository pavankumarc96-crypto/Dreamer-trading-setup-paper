import json, time
from datetime import datetime, time as dtime, timedelta
from zoneinfo import ZoneInfo
from xml.etree import ElementTree as ET
import requests, pandas as pd, yfinance as yf

IST = ZoneInfo("Asia/Kolkata")
RUN_SECONDS = 290
STOCKS = {
"RELIANCE.NS":"Energy","TCS.NS":"IT","HDFCBANK.NS":"Bank","INFY.NS":"IT",
"ICICIBANK.NS":"Bank","SBIN.NS":"Bank","BHARTIARTL.NS":"Telecom","ITC.NS":"FMCG",
"LT.NS":"Infra","AXISBANK.NS":"Bank","KOTAKBANK.NS":"Bank","HINDUNILVR.NS":"FMCG",
"BAJFINANCE.NS":"Finance","MARUTI.NS":"Auto","TITAN.NS":"Consumer",
"SUNPHARMA.NS":"Pharma","ULTRACEMCO.NS":"Cement","NTPC.NS":"Power",
"POWERGRID.NS":"Power","M&M.NS":"Auto","TATAMOTORS.NS":"Auto",
"TATASTEEL.NS":"Metal","ADANIENT.NS":"Conglomerate","WIPRO.NS":"IT",
"HCLTECH.NS":"IT","ONGC.NS":"Energy","COALINDIA.NS":"Mining",
"JSWSTEEL.NS":"Metal","GRASIM.NS":"Cement","INDUSINDBK.NS":"Bank"}
NEGATIVE = ["fraud","scam","probe","raid","penalty","downgrade","crash","plunge",
"default","resigns","ban","lawsuit","profit falls","misses estimates","sebi notice",
"insolvency","bankruptcy","weak results"]
POSITIVE = ["profit rises","beats estimates","upgrade","order win","bags order",
"strong results","record profit","expansion","buyback","dividend","growth"]

def now(): return datetime.now(IST)
def load(name, default):
    try:
        with open(name) as f: return json.load(f)
    except Exception: return default
def save(name, data):
    with open(name, "w") as f: json.dump(data, f, indent=2)

settings, state = load("settings.json", {}), load("state.json", {})
CAPITAL = float(settings.get("capital", 100000))
LEVERAGE = float(settings.get("leverage", 5))
MARGIN = float(settings.get("margin_per_trade", 25000))
MAX_DAY = int(settings.get("max_trades_per_day", 2))
MAX_OPEN = int(settings.get("max_open_trades", 2))
DAILY_LOSS = float(settings.get("daily_loss_limit", 2000))
SL_PCT = float(settings.get("sl_percent", 1)) / 100
TARGET_PCT = float(settings.get("target_percent", 2)) / 100
MIN_SCORE = int(settings.get("min_score", 24))
AVOID = set(settings.get("avoid_symbols", []))
PAUSED = bool(settings.get("paused", False))
MANUAL_EXIT = set(settings.get("manual_exit", []))
for k, v in {"cash":CAPITAL,"open":[],"closed":[],"exited_today":[],
             "scan_rows":[],"alerts":[],"news":[],"equity_curve":[]}.items():
    state.setdefault(k, v)
today = now().strftime("%Y-%m-%d")
if state.get("date") != today:
    state.update({"date":today,"exited_today":[],"trades_today":0,
                  "day_pnl":0,"consecutive_losses":0,"cooldown_until":""})
for k, v in {"trades_today":0,"day_pnl":0,"consecutive_losses":0,"cooldown_until":""}.items():
    state.setdefault(k, v)

def clean(s): return s.replace(".NS", "")
def alert(msg):
    print(msg, flush=True)
    state["alerts
