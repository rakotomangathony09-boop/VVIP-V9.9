"""
╔══════════════════════════════════════════════════════════════════════════════╗
║          SYSTEM Mc ANTHONIO - TERMINAL VVIP FINAL VERSION (OPTIMIZED)        ║
║      SMC/ICT + REAL-TIME ECONOMIC NEWS INTERPRETER (USD/XAU)                 ║
║      Optimized for Cent Accounts | Anti-404 Render Architecture             ║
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

# ─── CONFIGURATION & LOGGING ────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("Mc_ANTHONIO")

app = Flask(__name__)

# Clés API
TWELVE_DATA_KEY = os.environ.get("TWELVE_DATA_KEY", "b88f17842d0e4c46b870a0f7cb20aeb9")
FINNHUB_KEY     = os.environ.get("FINNHUB_KEY", "") 

# Hiérarchie des News (Poids pour éviter le bruit)
NEWS_WEIGHTS = {
    "Non-Farm Payrolls": 3, "CPI": 3, "FOMC": 3, 
    "Retail Sales": 2, "Unemployment Rate": 2, "ISM": 1
}

# ─── ÉTAT DU SYSTÈME ────────────────────────────────────────────────────────
STATE = {
    "master_switch": True,
    "current_signal": None,
    "fundamental_bias": "NEUTRAL",
    "last_event_name": "Aucun",
    "market_session": "SCANNING",
    "last_update": ""
}
LOGS = deque(maxlen=200)
STATE_LOCK = threading.Lock()

def add_log(msg):
    ts = (datetime.utcnow() + timedelta(hours=3)).strftime("%H:%M:%S")
    LOGS.appendleft({"ts": ts, "msg": msg})
    log.info(msg)

# ─── 1. MOTEUR FONDAMENTAL (INTERPRÉTATION NEWS) ─────────────────────────────
def get_economic_interpretation():
    if not FINNHUB_KEY:
        return "NEUTRAL", "Clé Finnhub manquante"

    today = datetime.utcnow().strftime('%Y-%m-%d')
    url = f"https://finnhub.io/api/v1/calendar/economic?from={today}&to={today}&token={FINNHUB_KEY}"
    
    try:
        r = requests.get(url, timeout=10).json()
        events = r.get("economicCalendar", [])
        for event in events:
            name = event.get("event", "")
            if event.get("country") == "USD" and event.get("impact") == "high":
                # Vérification de l'importance réelle de la news
                weight = sum(v for k, v in NEWS_WEIGHTS.items() if k in name)
                if weight < 1: continue 

                act = event.get("actual")
                est = event.get("estimate")
                
                if act is not None and est is not None:
                    if act > est: return "BEARISH_GOLD", name
                    elif act < est: return "BULLISH_GOLD", name
    except Exception as e:
        add_log(f"Erreur API News : {e}")
    return "NEUTRAL", "Aucune news majeure"

# ─── 2. MOTEUR TECHNIQUE SMC/ICT (FVG & MSS) ─────────────────────────────────
def get_technical_analysis():
    # On récupère 20 bougies pour analyser la structure et les trous de liquidité
    url = f"https://api.twelvedata.com/time_series?symbol=XAU/USD&interval=15min&outputsize=20&apikey={TWELVE_DATA_KEY}"
    try:
        r = requests.get(url, timeout=10).json()
        if r.get("status") != "ok": 
            add_log(f"TwelveData Error: {r.get('message')}")
            return None
        
        c = r["values"] # Ordre: [0] est le plus récent
        
        # --- A. Détection du Fair Value Gap (FVG) ---
        # Un FVG Bullish est un vide entre le High de i-2 et le Low de i
        b0_low, b0_high = float(c[0]["low"]), float(c[0]["high"])
        b2_low, b2_high = float(c[2]["low"]), float(c[2]["high"])
        
        fvg_bullish = b0_low > b2_high
        fvg_bearish = b0_high < b2_low
        
        # --- B. Market Structure Shift (MSS) ---
        last_close = float(c[0]["close"])
        h_prev = max([float(x["high"]) for x in c[1:10]])
        l_prev = min([float(x["low"]) for x in c[1:10]])
        
        if last_close > h_prev and fvg_bullish: return "BULLISH"
        if last_close < l_prev and fvg_bearish: return "BEARISH"
        
    except Exception as e: 
        add_log(f"Erreur Technique: {e}")
        return None
    return "NEUTRAL"

# ─── 3. SYNERGIE & GÉNÉRATION DE SIGNAL ──────────────────────────────────────
def trading_logic_main():
    add_log("Moteur Mc ANTHONIO VVIP V15 Activé.")
    while True:
        try:
            with STATE_LOCK:
                bias, event = get_economic_interpretation()
                STATE["fundamental_bias"] = bias
                STATE["last_event_name"] = event
                
                tech = get_technical_analysis()
                
                # Confluence News + SMC (MSS + FVG)
                if bias == "BULLISH_GOLD" and tech == "BULLISH":
                    generate_signal("BUY")
                elif bias == "BEARISH_GOLD" and tech == "BEARISH":
                    generate_signal("SELL")
                
                STATE["last_update"] = (datetime.utcnow() + timedelta(hours=3)).strftime("%H:%M:%S")
        except Exception as e:
            add_log(f"Erreur Cycle : {e}")
        
        time.sleep(60) 

def generate_signal(direction):
    STATE["current_signal"] = {
        "dir": direction,
        "type": "SMC/ICT + NEWS",
        "time": (datetime.utcnow() + timedelta(hours=3)).strftime("%H:%M"),
        "status": "ACTIVE"
    }
    add_log(f"🚨 SIGNAL CONFIRMÉ : {direction} (Confluence V15)")

# ─── 4. INTERFACE WEB ────────────────────────────────────────────────────────
@app.route('/')
def dashboard():
    return render_template_string(HTML_UI)

@app.route('/api/state')
def api_state():
    return jsonify({"state": STATE, "logs": list(LOGS)})

HTML_UI = """
<!DOCTYPE html>
<html lang="fr">
<head>
    <meta charset="UTF-8">
    <title>Mc ANTHONIO VVIP TERMINAL</title>
    <style>
        body { background:#090c10; color:#f0b429; font-family:'Segoe UI', monospace; text-align:center; padding:20px; }
        .terminal { border:2px solid #f0b429; background:#0d1117; padding:30px; border-radius:15px; display:inline-block; min-width:600px; box-shadow:0 0 30px rgba(240,180,41,0.15); }
        .status-grid { display:grid; grid-template-columns: 1fr 1fr; gap:20px; margin:20px 0; }
        .stat-card { background:#161b22; border:1px solid #1c2333; padding:15px; border-radius:8px; }
        .log-box { background:#000; color:#3fb950; text-align:left; padding:15px; height:200px; overflow-y:auto; font-size:12px; border-radius:5px; border:1px solid #1c2333; }
        .BULLISH_GOLD { color:#3fb950; font-weight:bold; }
        .BEARISH_GOLD { color:#f85149; font-weight:bold; }
        .signal-alert { background:#f0b429; color:#000; padding:10px; font-weight:bold; margin-bottom:20px; border-radius:5px; animation: blink 1s infinite; }
        @keyframes blink { 50% { opacity: 0.5; } }
    </style>
</head>
<body>
    <div class="terminal">
        <h1>Mc ANTHONIO VVIP V15.0</h1>
        <p><i>SMC Core & Economic Intelligence</i></p>
        <div id="signal-container"></div>
        <div class="status-grid">
            <div class="stat-card"><b>Biais Fondamental</b><br><span id="bias-val">-</span></div>
            <div class="stat-card"><b>News Détectée</b><br><span id="event-val" style="color:#fff">-</span></div>
        </div>
        <div class="log-box" id="log-display">Initialisation...</div>
        <p style="font-size:10px; color:#586069; margin-top:10px;">Dernière mise à jour : <span id="time-val">-</span></p>
    </div>
    <script>
        function update() {
            fetch('/api/state').then(r => r.json()).then(data => {
                const s = data.state;
                document.getElementById('bias-val').innerText = s.fundamental_bias;
                document.getElementById('bias-val').className = s.fundamental_bias;
                document.getElementById('event-val').innerText = s.last_event_name;
                document.getElementById('time-val').innerText = s.last_update;
                if(s.current_signal) {
                    document.getElementById('signal-container').innerHTML = `
                        <div class="signal-alert">
                            STRATÉGIE V15 : ${s.current_signal.dir} XAU/USD (${s.current_signal.time})
                        </div>`;
                }
                const logs = document.getElementById('log-display');
                logs.innerHTML = data.logs.map(l => `[${l.ts}] ${l.msg}`).join('<br>');
            });
        }
        setInterval(update, 3000);
    </script>
</body>
</html>
"""

if __name__ == "__main__":
    threading.Thread(target=trading_logic_main, daemon=True).start()
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
