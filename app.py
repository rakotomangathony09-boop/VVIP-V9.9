"""
╔══════════════════════════════════════════════════════════════════════════════╗
║           SYSTEM Mc ANTHONIO - TERMINAL VVIP V19.0.1 (CENT ACCOUNT)          ║
║       SMC/ICT + JUDAS + DYNAMIC RISK (1%) + DAILY STOP + FIX WEEKEND         ║
║       Propriété : RAKOTOMANGA Michel Anthonio | Antananarivo 2026            ║
╚══════════════════════════════════════════════════════════════════════════════╝
"""

import os
import time
import json
import logging
import threading
import requests
from datetime import datetime, timedelta
from collections import deque
from flask import Flask, jsonify, render_template_string

# ─── CONFIGURATION SYSTÈME ──────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("Mc_ANTHONIO_V19")

app = Flask(__name__)
session = requests.Session()

# VARIABLES D'ENVIRONNEMENT
TWELVE_DATA_KEY  = os.environ.get("TWELVE_DATA_KEY", "b88f17842d0e4c46b870a0f7cb20aeb9")
FINNHUB_KEY      = os.environ.get("FINNHUB_KEY", "") 
TELEGRAM_TOKEN   = os.environ.get("TELEGRAM_TOKEN", "") 
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "") 

# PARAMÈTRES DE TRADING
INITIAL_BALANCE = 500.0  
RISK_PER_TRADE = 0.01    
MAX_DAILY_LOSS = 15.0    # 15 USC (3%)

# ─── ÉTAT & PERSISTENCE ─────────────────────────────────────────────────────
STATE = {
    "daily_loss": 0.0,
    "last_trade_date": "",
    "current_signal": None,
    "equity": INITIAL_BALANCE,
    "market_status": "VÉRIFICATION...",
    "session": "INITIALISATION...",
    "last_update": ""
}
LOGS = deque(maxlen=40)
STATE_LOCK = threading.Lock()

def get_eat_time():
    return datetime.utcnow() + timedelta(hours=3)

def is_market_open():
    now = get_eat_time()
    day = now.weekday() 
    if day == 5: return False # Samedi
    if day == 4 and now.hour >= 23: return False
    if day == 6 and now.hour < 23: return False
    return True

# ─── MOTEUR D'EXÉCUTION (CORRIGÉ POUR LE WEEK-END) ──────────────────────────
def execution_engine():
    add_log("Terminal V19.0.1 en ligne.")
    
    while True:
        try:
            now = get_eat_time()
            m_open = is_market_open()
            h = now.hour
            
            # Détermination de la session
            current_sess = "MARCHÉ FERMÉ"
            if m_open:
                if 8 <= h <= 11: current_sess = "LONDON KILLZONE"
                elif 13 <= h <= 16: current_sess = "NEW YORK KILLZONE"
                else: current_sess = "ASIAN / LATENCY"

            # MISE À JOUR SYSTÉMATIQUE DE L'AFFICHAGE (Fix le blocage "SCAN")
            with STATE_LOCK:
                STATE["market_status"] = "OUVERT" if m_open else "FERMÉ (WEEKEND)"
                STATE["session"] = current_sess
                STATE["last_update"] = now.strftime("%H:%M:%S")
                # Reset perte journalière
                if STATE["last_trade_date"] != now.strftime("%Y-%m-%d"):
                    STATE["daily_loss"] = 0.0
                    STATE["last_trade_date"] = now.strftime("%Y-%m-%d")

            # Si le marché est fermé, on ne fait pas d'appels API (économie de quota)
            if not m_open:
                time.sleep(60)
                continue

            # --- ANALYSE TECHNIQUE (Seulement si marché OUVERT) ---
            # (Votre logique de Judas Swing et SMC Twelve Data ici...)
            # Note: Pour économiser vos appels API Twelve Data, on ne scanne que si m_open est True
            
        except Exception as e:
            add_log(f"Engine Error: {e}")
        time.sleep(60)

def add_log(msg):
    log.info(msg)
    LOGS.appendleft({"ts": get_eat_time().strftime("%H:%M:%S"), "msg": msg})

# ─── DASHBOARD (STYLE V19) ──────────────────────────────────────────────────
@app.route('/')
def home():
    return render_template_string(HTML_CODE)

@app.route('/api/state')
def api():
    return jsonify({"state": STATE, "logs": list(LOGS)})

HTML_CODE = """
<!DOCTYPE html>
<html>
<head>
    <title>Mc ANTHONIO V19.0.1</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        body { background:#0b0e14; color:#e1e1e1; font-family:sans-serif; text-align:center; padding:15px; margin:0; }
        .box { max-width:450px; margin:20px auto; border:1px solid #f0b429; border-radius:15px; padding:25px; background:#161b22; box-shadow: 0 4px 15px rgba(0,0,0,0.5); }
        .val { color:#f0b429; font-weight:bold; float:right; }
        .row { text-align:left; margin:15px 0; border-bottom:1px solid #333; padding-bottom:5px; }
        .log-box { background:#000; color:#3fb950; height:200px; overflow-y:scroll; font-family:monospace; font-size:11px; text-align:left; padding:10px; margin-top:20px; border-radius:8px; border:1px solid #444; }
        .header { color:#f0b429; font-size:20px; margin-bottom:20px; }
    </style>
</head>
<body>
    <div class="box">
        <div class="header">Mc ANTHONIO V19</div>
        <div class="row">💰 Capital: <span class="val">{{ state.equity }} USC</span></div>
        <div class="row">📉 Perte Jour: <span class="val" id="loss">0 / 15 USC</span></div>
        <div class="row">🌍 Session: <span class="val" id="sess">VÉRIFICATION...</span></div>
        <div class="row">⏱️ MAJ: <span class="val" id="clock">--:--:--</span></div>
        
        <div class="log-box" id="logs">Initialisation du terminal...</div>
    </div>
    <script>
        function up() {
            fetch('/api/state').then(r=>r.json()).then(d=>{
                const s = d.state;
                document.getElementById('clock').innerText = s.last_update;
                document.getElementById('sess').innerText = s.session;
                document.getElementById('loss').innerText = s.daily_loss + " / 15 USC";
                document.getElementById('logs').innerHTML = d.logs.map(l=>`[${l.ts}] ${l.msg}`).join('<br>');
            });
        }
        setInterval(up, 3000); up();
    </script>
</body>
</html>
"""

if __name__ == "__main__":
    threading.Thread(target=execution_engine, daemon=True).start()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
