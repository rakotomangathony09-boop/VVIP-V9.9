"""
╔══════════════════════════════════════════════════════════════════════════════╗
║           SYSTEM Mc ANTHONIO - TERMINAL VVIP V18.3.0 (JUDAS EDITION)         ║
║       SMC/ICT + JUDAS SWING + SMT CORREL + DYNAMIC RISK + WEB DASH           ║
╚══════════════════════════════════════════════════════════════════════════════╝
"""

import os
import time
import logging
import threading
import requests
from datetime import datetime, timedelta
from collections import deque
from flask import Flask, jsonify, render_template_string

# ─── CONFIGURATION ──────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("Mc_ANTHONIO_JUDAS")

app = Flask(__name__)
session = requests.Session()

# CLES API (Render Environment Variables)
TWELVE_DATA_KEY  = os.environ.get("TWELVE_DATA_KEY")
FINNHUB_KEY      = os.environ.get("FINNHUB_KEY") 
TELEGRAM_TOKEN   = os.environ.get("TELEGRAM_TOKEN") 
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID") 

# PARAMÈTRES TRADING
RISK_PER_TRADE = 0.01 
TP_MULTIPLIERS = {"TP1": 1.0, "TP2": 2.2, "TP3": 4.5}

# ─── ÉTAT DU SYSTÈME ────────────────────────────────────────────────────────
STATE = {
    "current_signal": None,
    "judas_detected": False,
    "fundamental_bias": "SCAN...",
    "correlation_bias": "SCAN...",
    "session": "INITIALISATION",
    "last_update": "",
    "account_equity": 1000.0
}
LOGS = deque(maxlen=60)
STATE_LOCK = threading.Lock()

# ─── UTILITAIRES ────────────────────────────────────────────────────────────
def get_eat_time():
    return datetime.utcnow() + timedelta(hours=3)

def calculate_lot_size(entry, sl):
    risk_amount = STATE["account_equity"] * RISK_PER_TRADE
    dist = abs(entry - sl)
    if dist == 0: return 0.01
    lot = risk_amount / (dist * 100) 
    return round(max(0.01, min(lot, 5.0)), 2)

# ─── DÉTECTION JUDAS SWING ──────────────────────────────────────────────────
def detect_judas_swing(candles):
    """
    Détecte une manipulation au-delà des hauts/bas récents lors de l'ouverture
    """
    if len(candles) < 20: return False
    
    # On prend les 15 dernières bougies pour définir le range récent
    recent_high = max([float(x["high"]) for x in candles[5:15]])
    recent_low = min([float(x["low"]) for x in candles[5:15]])
    
    current_high = float(candles[0]["high"])
    current_low = float(candles[0]["low"])
    
    # Si le prix perce le haut mais rejette violemment = Judas Bearish potentiel
    if current_high > recent_high and float(candles[0]["close"]) < recent_high:
        return "BEARISH_JUDAS"
    # Si le prix perce le bas mais rejette violemment = Judas Bullish potentiel
    if current_low < recent_low and float(candles[0]["close"]) > recent_low:
        return "BULLISH_JUDAS"
        
    return None

# ─── ANALYSE TECHNIQUE (SMC + JUDAS) ────────────────────────────────────────
def get_market_data():
    if not TWELVE_DATA_KEY: return None, "NEUTRAL"
    url_xau = f"https://api.twelvedata.com/time_series?symbol=XAU/USD&interval=15min&outputsize=50&apikey={TWELVE_DATA_KEY}"
    url_eur = f"https://api.twelvedata.com/quote?symbol=EUR/USD&apikey={TWELVE_DATA_KEY}"
    try:
        data_xau = session.get(url_xau, timeout=10).json()
        data_eur = session.get(url_eur, timeout=10).json()
        eur_change = float(data_eur.get("percent_change", 0))
        correl = "BULLISH" if eur_change > 0.02 else "BEARISH" if eur_change < -0.02 else "NEUTRAL"
        return data_xau, correl
    except: return None, "NEUTRAL"

def analyze_full_ict(data_xau):
    if not data_xau or data_xau.get("status") != "ok": return "NEUTRAL", 0, 0, {}
    
    c = data_xau["values"]
    price = float(c[0]["close"])
    judas = detect_judas_swing(c)
    
    # ATR & EMA
    ema50 = sum([float(x["close"]) for x in c[:50]]) / 50
    tr_list = [max(float(c[i]["high"])-float(c[i]["low"]), abs(float(c[i]["high"])-float(c[i+1]["close"]))) for i in range(1, 15)]
    atr = sum(tr_list) / 14

    # FVG / Imbalance
    b0_low, b0_high = float(c[0]["low"]), float(c[0]["high"])
    b2_low, b2_high = float(c[2]["low"]), float(c[2]["high"])

    # Entrée Bullish (FVG + Rejet Judas Low)
    if (b0_low > b2_high or judas == "BULLISH_JUDAS") and price > ema50:
        entry = round(price, 2)
        sl = round(entry - (atr * 2.2), 2)
        tps = {k: round(entry + (entry-sl)*v, 2) for k, v in TP_MULTIPLIERS.items()}
        return "BULLISH", entry, sl, tps

    # Entrée Bearish (FVG + Rejet Judas High)
    if (b0_high < b2_low or judas == "BEARISH_JUDAS") and price < ema50:
        entry = round(price, 2)
        sl = round(entry + (atr * 2.2), 2)
        tps = {k: round(entry - (sl-entry)*v, 2) for k, v in TP_MULTIPLIERS.items()}
        return "BEARISH", entry, sl, tps

    return "NEUTRAL", 0, 0, {}

# ─── ENGINE & TELEGRAM ──────────────────────────────────────────────────────
def engine():
    add_log("Démarrage V18.3 - Mode Judas Swing Activé")
    while True:
        try:
            h = get_eat_time().hour
            is_killzone = (8 <= h <= 11) or (13 <= h <= 16)
            session_tag = "LONDON KZ" if 8 <= h <= 11 else "NY KZ" if 13 <= h <= 16 else "OFF-SESSION"
            
            xau_data, c_bias = get_market_data()
            tech_dir, entry, sl, tps = analyze_full_ict(xau_data)
            
            with STATE_LOCK:
                STATE.update({"session": session_tag, "correlation_bias": c_bias, "last_update": get_eat_time().strftime("%H:%M:%S")})
                
                # Validation Confluence
                if is_killzone and tech_dir != "NEUTRAL" and tech_dir == c_bias:
                    lot = calculate_lot_size(entry, sl)
                    trigger_signal(tech_dir, entry, sl, tps, lot)
            
            time.sleep(60)
        except Exception as e:
            add_log(f"Error: {e}")
            time.sleep(15)

def trigger_signal(direction, entry, sl, tps, lot):
    sig_id = f"{direction}_{entry}_{get_eat_time().day}"
    if STATE["current_signal"] and STATE["current_signal"]["id"] == sig_id: return
    
    STATE["current_signal"] = {"id": sig_id, "dir": direction, "entry": entry, "sl": sl, "tps": tps, "lot": lot}
    msg = (f"🦊 *JUDAS SWING VALIDÉ*\n"
           f"━━━━━━━━━━━━━━━\n"
           f"🎯 ORDRE : `{direction} MARKET`\n"
           f"💰 LOT : `{lot}` (Risque 1%)\n"
           f"🎯 PRIX : `{entry}`\n"
           f"🛑 SL : `{sl}`\n"
           f"🚀 TP3 : `{tps['TP3']}`\n\n"
           f"⚡ *Mc ANTHONIO VVIP*")
    send_telegram(msg)
    add_log(f"Signal {direction} (Judas) envoyé.")

def send_telegram(msg):
    if not TELEGRAM_TOKEN: return
    try: session.post(f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage", 
                      json={"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "Markdown"})
    except: pass

def add_log(msg):
    log.info(msg)
    LOGS.appendleft({"ts": get_eat_time().strftime("%H:%M:%S"), "msg": msg})

# ─── DASHBOARD ──────────────────────────────────────────────────────────────
@app.route('/')
def home(): return render_template_string(HTML_CODE)

@app.route('/api/state')
def api_state(): return jsonify({"state": STATE, "logs": list(LOGS)})

HTML_CODE = """
<!DOCTYPE html>
<html>
<head>
    <title>Mc ANTHONIO V18.3</title>
    <style>
        body { background:#0b0e14; color:#e1e1e1; font-family:sans-serif; padding:20px; text-align:center; }
        .card { max-width:500px; margin:auto; border:1px solid #f0b429; padding:20px; border-radius:12px; background:#161b22; }
        .btn-judas { color:#f0b429; border:1px solid #f0b429; padding:5px 10px; border-radius:20px; font-size:10px; }
        .log-box { background:#000; color:#3fb950; height:150px; overflow-y:auto; font-size:11px; text-align:left; padding:10px; margin-top:20px; }
    </style>
</head>
<body>
    <div class="card">
        <h2 style="color:#f0b429;">Mc ANTHONIO V18.3 <span class="btn-judas">JUDAS ACTIVE</span></h2>
        <div id="sig-area"></div>
        <p>Session: <span id="sess">...</span></p>
        <p>Corrélation: <span id="correl">...</span></p>
        <div class="log-box" id="logs">...</div>
    </div>
    <script>
        function update(){
            fetch('/api/state').then(r=>r.json()).then(d=>{
                const s = d.state;
                document.getElementById('sess').innerText = s.session;
                document.getElementById('correl').innerText = s.correlation_bias;
                if(s.current_signal) document.getElementById('sig-area').innerHTML = `<div style="background:#f0b429; color:#000; padding:10px; border-radius:5px;">🚨 ${s.current_signal.dir} @ ${s.current_signal.entry}</div>`;
                document.getElementById('logs').innerHTML = d.logs.map(l=>`[${l.ts}] ${l.msg}`).join('<br>');
            });
        }
        setInterval(update, 5000); update();
    </script>
</body>
</html>
"""

if __name__ == "__main__":
    threading.Thread(target=engine, daemon=True).start()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
