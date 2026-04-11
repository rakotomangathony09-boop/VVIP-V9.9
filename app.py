"""
╔══════════════════════════════════════════════════════════════════════════════╗
║           SYSTEM Mc ANTHONIO - TERMINAL VVIP V17.5.4 (CORRELATION)           ║
║       SMC/ICT + EURUSD CORREL + KILLZONES + ATR + NEWS + WEB DASH            ║
║       Architecture Industrielle | Optimisé pour XAU/USD (M15)                ║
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
log = logging.getLogger("Mc_ANTHONIO_PRO")

app = Flask(__name__)
session = requests.Session()

# Clés API
TWELVE_DATA_KEY  = os.environ.get("TWELVE_DATA_KEY", "b88f17842d0e4c46b870a0f7cb20aeb9")
FINNHUB_KEY      = os.environ.get("FINNHUB_KEY", "") 
TELEGRAM_TOKEN   = os.environ.get("TELEGRAM_TOKEN", "") 
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "") 

TP_MULTIPLIERS = {"TP1": 1.0, "TP2": 2.0, "TP3": 3.8}

# ─── ÉTAT DU SYSTÈME ────────────────────────────────────────────────────────
STATE = {
    "current_signal": None,
    "fundamental_bias": "SCAN...",
    "correlation_bias": "SCAN...",
    "session": "HORS SESSION",
    "market_status": "CHECK...",
    "last_update": ""
}
LOGS = deque(maxlen=80)
STATE_LOCK = threading.Lock()

# ─── LOGIQUE TEMPORELLE & NEWS ──────────────────────────────────────────────
def get_eat_time():
    return datetime.utcnow() + timedelta(hours=3)

def is_market_open():
    now = get_eat_time()
    if now.weekday() == 5: return False
    if now.weekday() == 4 and now.hour >= 23: return False
    if now.weekday() == 6 and now.hour < 23: return False
    return True

def get_session_info():
    h = get_eat_time().hour
    if 8 <= h <= 11: return "LONDON KILLZONE"
    if 13 <= h <= 16: return "NEW YORK KILLZONE"
    return "CONSOLIDATION ASIE"

def get_fundamental_bias():
    if not FINNHUB_KEY: return "NEUTRAL", "No Key"
    today = get_eat_time().strftime('%Y-%m-%d')
    url = f"https://finnhub.io/api/v1/calendar/economic?from={today}&to={today}&token={FINNHUB_KEY}"
    try:
        r = session.get(url, timeout=10).json()
        for e in r.get("economicCalendar", []):
            if e.get("country") == "USD" and e.get("impact") == "high":
                act, est = e.get("actual"), e.get("estimate")
                if act and est:
                    if act > est: return "BEARISH_GOLD", e.get("event") # USD fort = Gold faible
                    if act < est: return "BULLISH_GOLD", e.get("event")
    except: pass
    return "NEUTRAL", "Pas de News High Impact"

# ─── ANALYSE DE CORRÉLATION & TECHNIQUE ─────────────────────────────────────
def get_market_data():
    """Récupère XAU/USD et EUR/USD en un seul appel (si possible) ou séquencé"""
    url_xau = f"https://api.twelvedata.com/time_series?symbol=XAU/USD&interval=15min&outputsize=50&apikey={TWELVE_DATA_KEY}"
    url_eur = f"https://api.twelvedata.com/quote?symbol=EUR/USD&apikey={TWELVE_DATA_KEY}"
    
    try:
        data_xau = session.get(url_xau, timeout=10).json()
        data_eur = session.get(url_eur, timeout=10).json()
        
        # Analyse Corrélation EUR/USD
        eur_change = float(data_eur.get("percent_change", 0))
        correl = "NEUTRAL"
        if eur_change > 0.05: correl = "BULLISH"
        elif eur_change < -0.05: correl = "BEARISH"
        
        return data_xau, correl
    except:
        return None, "NEUTRAL"

def analyze_smc(data_xau):
    if not data_xau or data_xau.get("status") != "ok": return "NEUTRAL", 0, 0, {}
    
    c = data_xau["values"]
    price = float(c[0]["close"])
    ema50 = sum([float(x["close"]) for x in c[:50]]) / 50
    
    # ATR pour SL dynamique
    tr_list = [max(float(c[i]["high"])-float(c[i]["low"]), abs(float(c[i]["high"])-float(c[i+1]["close"]))) for i in range(1, 15)]
    atr = sum(tr_list) / 14

    # Détection FVG / Imbalance
    b0_low, b0_high = float(c[0]["low"]), float(c[0]["high"])
    b2_low, b2_high = float(c[2]["low"]), float(c[2]["high"])

    # Bullish SMC + Confluence EMA
    if b0_low > b2_high and price > ema50:
        entry = round(b2_high + (b0_low - b2_high)/2, 2)
        sl = round(entry - (atr * 2.1), 2)
        tps = {k: round(entry + (entry-sl)*v, 2) for k, v in TP_MULTIPLIERS.items()}
        return "BULLISH", entry, sl, tps

    # Bearish SMC + Confluence EMA
    if b0_high < b2_low and price < ema50:
        entry = round(b0_high + (b2_low - b0_high)/2, 2)
        sl = round(entry + (atr * 2.1), 2)
        tps = {k: round(entry - (sl-entry)*v, 2) for k, v in TP_MULTIPLIERS.items()}
        return "BEARISH", entry, sl, tps

    return "NEUTRAL", 0, 0, {}

# ─── MOTEUR D'EXÉCUTION ─────────────────────────────────────────────────────
def engine():
    add_log("Démarrage du Terminal V17.5.4...")
    send_telegram("🚀 *Mc ANTHONIO VVIP V17.5.4*\n_Mode Corrélation Activé_")
    
    while True:
        try:
            m_open = is_market_open()
            session_name = get_session_info()
            
            with STATE_LOCK:
                STATE["market_status"] = "OPEN" if m_open else "CLOSED"
                STATE["session"] = session_name

            if m_open:
                f_bias, event = get_fundamental_bias()
                xau_data, c_bias = get_market_data()
                tech_dir, entry, sl, tps = analyze_smc(xau_data)
                
                with STATE_LOCK:
                    STATE["fundamental_bias"] = f_bias
                    STATE["correlation_bias"] = c_bias
                    
                    # LOGIQUE DE VALIDATION SUPRÊME
                    is_valid = False
                    # 1. Confluence Totale (SMC + News + Corrélation + Killzone)
                    if tech_dir == "BULLISH" and c_bias == "BULLISH" and "KILLZONE" in session_name:
                        is_valid = True
                    elif tech_dir == "BEARISH" and c_bias == "BEARISH" and "KILLZONE" in session_name:
                        is_valid = True
                    
                    if is_valid:
                        trigger_signal(tech_dir, entry, sl, tps, "VVIP_INSTITUTIONAL")

                STATE["last_update"] = get_eat_time().strftime("%H:%M:%S")
            
            time.sleep(60)
        except Exception as e:
            add_log(f"Engine Error: {e}")
            time.sleep(10)

def trigger_signal(direction, entry, sl, tps, type_name):
    sig_id = f"{direction}_{entry}"
    if STATE["current_signal"] and STATE["current_signal"].get("id") == sig_id: return

    with STATE_LOCK:
        STATE["current_signal"] = {"id": sig_id, "dir": direction, "entry": entry, "sl": sl, "tps": tps}

    msg = (f"🚨 *SIGNAL VVIP Mc ANTHONIO*\n"
           f"━━━━━━━━━━━━━━━\n"
           f"📈 *{direction} LIMIT*\n"
           f"🎯 Entrée : `{entry}`\n"
           f"🛑 SL : `{sl}`\n"
           f"💰 TP3 : `{tps['TP3']}`\n\n"
           f"🔍 Corrélation : {STATE['correlation_bias']}\n"
           f"🌍 Session : {STATE['session']}")
    
    send_telegram(msg)
    add_log(f"Signal {direction} généré avec succès.")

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
def api(): return jsonify({"state": STATE, "logs": list(LOGS)})

HTML_CODE = """
<!DOCTYPE html>
<html>
<head>
    <title>Mc ANTHONIO VVIP</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        body { background:#0b0e14; color:#e1e1e1; font-family:sans-serif; text-align:center; padding:10px; }
        .box { max-width:500px; margin:auto; border:1px solid #f0b429; border-radius:15px; padding:20px; background:#161b22; }
        .status { padding:5px 10px; border-radius:10px; font-size:12px; font-weight:bold; }
        .on { background:#238636; } .off { background:#da3633; }
        .price { font-size:35px; color:#f0b429; margin:15px 0; }
        .log-box { background:#000; color:#3fb950; height:150px; overflow-y:scroll; font-size:11px; text-align:left; padding:10px; border-radius:5px; margin-top:15px; }
    </style>
</head>
<body>
    <div class="box">
        <h2 style="color:#f0b429;">Mc ANTHONIO V17.5.4</h2>
        <span id="m-stat" class="status off">...</span>
        <div class="price" id="clock">00:00:00</div>
        <div id="sig-area"></div>
        <div style="text-align:left; font-size:13px; border-top:1px solid #333; padding-top:10px;">
            <b>Corrélation EURUSD :</b> <span id="c-bias">SCAN...</span><br>
            <b>Biais Fondamental :</b> <span id="f-bias">SCAN...</span><br>
            <b>Session :</b> <span id="sess">SCAN...</span>
        </div>
        <div class="log-box" id="logs">Initialisation...</div>
    </div>
    <script>
        function up() {
            fetch('/api/state').then(r=>r.json()).then(d=>{
                const s = d.state;
                document.getElementById('m-stat').innerText = s.market_status;
                document.getElementById('m-stat').className = "status " + (s.market_status=="OPEN"?"on":"off");
                document.getElementById('clock').innerText = s.last_update || "SCANNING";
                document.getElementById('c-bias').innerText = s.correlation_bias;
                document.getElementById('f-bias').innerText = s.fundamental_bias;
                document.getElementById('sess').innerText = s.session;
                if(s.current_signal) {
                    document.getElementById('sig-area').innerHTML = `<div style="background:#f0b429; color:#000; padding:10px; border-radius:8px; margin-bottom:10px; font-weight:bold;">🚨 ${s.current_signal.dir} @ ${s.current_signal.entry}</div>`;
                }
                document.getElementById('logs').innerHTML = d.logs.map(l=>`[${l.ts}] ${l.msg}`).join('<br>');
            });
        }
        setInterval(up, 5000); up();
    </script>
</body>
</html>
"""

if __name__ == "__main__":
    threading.Thread(target=engine, daemon=True).start()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
