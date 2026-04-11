"""
╔══════════════════════════════════════════════════════════════════════════════╗
║          SYSTEM Mc ANTHONIO - XAUUSD AUTONOMOUS TRADING TERMINAL             ║
║          SMC/ICT Institutional Strategy | Cent Account Optimized             ║
╚══════════════════════════════════════════════════════════════════════════════╝
"""

import os
import time
import math
import json
import logging
import threading
import requests
from datetime import datetime, timedelta
from collections import deque
from flask import Flask, jsonify, render_template_string, request

# ─── Configuration & Logging ────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("ANTHONIO")

app = Flask(__name__)

# Configuration des API (Récupérées depuis l'environnement Render)
TELEGRAM_TOKEN   = os.environ.get("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
TWELVE_DATA_KEY  = os.environ.get("TWELVE_DATA_KEY", "b88f17842d0e4c46b870a0f7cb20aeb9")
FINNHUB_KEY      = os.environ.get("FINNHUB_KEY", "")

# ─── État Global ────────────────────────────────────────────────────────────
STATE = {
    "master_switch": True,
    "current_signal": None,
    "last_analysis": {},
    "session": "CLOSED",
    "news_bias": None,
    "price_cache": {},
    "last_signal_time": 0
}
LOGS = deque(maxlen=150)
STATE_LOCK = threading.Lock()

# Paramètres du compte Cent (USC)
CAPITAL_USC = 500.0
RISK_PCT = 0.02 

# ─── Fonctions de Données Réelles (Aucun Test) ──────────────────────────────
def utc3_now():
    return datetime.utcnow() + timedelta(hours=3)

def add_log(msg):
    ts = utc3_now().strftime("%H:%M:%S")
    LOGS.appendleft({"ts": ts, "msg": msg})
    log.info(msg)

def fetch_real_prices():
    """Récupère les vraies bougies 15m de Twelve Data."""
    url = f"https://api.twelvedata.com/time_series?symbol=XAU/USD&interval=15min&outputsize=20&apikey={TWELVE_DATA_KEY}"
    try:
        response = requests.get(url, timeout=12).json()
        if response.get("status") == "ok":
            return response["values"]
        add_log(f"Twelve Data Error: {response.get('message')}")
    except Exception as e:
        add_log(f"Erreur connexion API: {e}")
    return None

# ─── Moteur SMC/ICT Avancé ──────────────────────────────────────────────────
def analyze_smc(candles):
    if not candles or len(candles) < 10: return None
    
    # Conversion en nombres
    c = [float(x["close"]) for x in candles]
    h = [float(x["high"]) for x in candles]
    l = [float(x["low"]) for x in candles]
    
    analysis = {"judas": False, "mss": False, "fvg": False, "direction": None}
    
    # 1. Détection Judas Swing (Sweep de liquidité)
    prev_high = max(h[1:6])
    prev_low = min(l[1:6])
    if h[0] > prev_high and c[0] < prev_high:
        analysis["judas"] = True
        analysis["direction"] = "SELL"
    elif l[0] < prev_low and c[0] > prev_low:
        analysis["judas"] = True
        analysis["direction"] = "BUY"

    # 2. Market Structure Shift (MSS)
    if analysis["direction"] == "BUY" and c[0] > h[1]:
        analysis["mss"] = True
    elif analysis["direction"] == "SELL" and c[0] < l[1]:
        analysis["mss"] = True

    # 3. Fair Value Gap (FVG)
    if len(c) > 3:
        if l[0] > h[2]: analysis["fvg"] = "BULLISH"
        elif h[0] < l[2]: analysis["fvg"] = "BEARISH"

    return analysis

def calc_lots(entry, sl):
    pips = abs(entry - sl) * 10
    if pips == 0: return 0.01
    lots = (CAPITAL_USC * RISK_PCT) / (pips * 0.10)
    return max(0.01, round(lots, 2))

# ─── Cycle Principal ────────────────────────────────────────────────────────
def trading_engine():
    add_log("Démarrage du moteur Mc ANTHONIO VVIP...")
    while True:
        if STATE["master_switch"]:
            candles = fetch_real_prices()
            if candles:
                price = float(candles[0]["close"])
                analysis = analyze_smc(candles)
                
                # Condition de signal : Judas + MSS obligatoire
                if analysis and analysis["judas"] and analysis["mss"]:
                    direction = analysis["direction"]
                    sl = price - 3.0 if direction == "BUY" else price + 3.0
                    tp = price + 6.0 if direction == "BUY" else price - 6.0
                    
                    new_signal = {
                        "symbol": "XAUUSD",
                        "direction": direction,
                        "entry": price,
                        "sl": sl,
                        "tp": tp,
                        "lots": calc_lots(price, sl),
                        "time": utc3_now().strftime("%H:%M")
                    }
                    with STATE_LOCK:
                        STATE["current_signal"] = new_signal
                    add_log(f"🚨 SIGNAL GÉNÉRÉ : {direction} @ {price}")
            
        time.sleep(300) # Analyse toutes les 5 minutes

# ─── Interface Web & API ────────────────────────────────────────────────────
@app.route('/')
def index():
    return render_template_string(HTML_UI)

@app.route('/api/state')
def get_state():
    with STATE_LOCK:
        return jsonify({"logs": list(LOGS), "signal": STATE["current_signal"]})

HTML_UI = """
<!DOCTYPE html>
<html>
<head>
    <title>Mc ANTHONIO VVIP Terminal</title>
    <style>
        body { background: #090c10; color: #f0b429; font-family: 'Segoe UI', sans-serif; text-align: center; }
        .container { border: 1px solid #1c2333; background: #0d1117; padding: 25px; display: inline-block; margin-top: 50px; border-radius: 12px; box-shadow: 0 10px 30px rgba(0,0,0,0.5); }
        .log-area { background: #000; color: #3fb950; text-align: left; padding: 15px; height: 250px; overflow-y: auto; font-family: monospace; font-size: 13px; margin-top: 20px; border-radius: 5px; }
        .signal-card { border-left: 5px solid #3fb950; background: #161b22; padding: 15px; margin-bottom: 20px; }
        h1 { letter-spacing: 2px; text-shadow: 0 0 10px rgba(240,180,41,0.3); }
    </style>
</head>
<body>
    <div class="container">
        <h1>Mc ANTHONIO VVIP V9.9</h1>
        <div id="signal-display">Recherche de patterns SMC...</div>
        <div class="log-area" id="log-list">Initialisation...</div>
    </div>
    <script>
        function updateUI() {
            fetch('/api/state').then(r => r.json()).then(data => {
                document.getElementById('log-list').innerHTML = data.logs.map(l => `[${l.ts}] ${l.msg}`).join('<br>');
                if(data.signal) {
                    const s = data.signal;
                    document.getElementById('signal-display').innerHTML = `
                        <div class="signal-card">
                            <h2 style="color:${s.direction==='BUY'?'#3fb950':'#f85149'}">${s.direction} XAUUSD</h2>
                            <p>ENTRY: ${s.entry} | SL: ${s.sl} | TP: ${s.tp}</p>
                            <p>LOTS: ${s.lots} (Account Cent)</p>
                        </div>`;
                }
            });
        }
        setInterval(updateUI, 5000);
    </script>
</body>
</html>
"""

if __name__ == "__main__":
    threading.Thread(target=trading_engine, daemon=True).start()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
