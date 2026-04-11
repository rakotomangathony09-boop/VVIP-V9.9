"""
╔══════════════════════════════════════════════════════════════════════════════╗
║           SYSTEM Mc ANTHONIO - TERMINAL VVIP V19.0.0 (CENT ACCOUNT)          ║
║       SMC/ICT + JUDAS + DYNAMIC RISK (1%) + DAILY STOP + AUTO BE             ║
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

# VARIABLES D'ENVIRONNEMENT (Render)
TWELVE_DATA_KEY  = os.environ.get("TWELVE_DATA_KEY")
FINNHUB_KEY      = os.environ.get("FINNHUB_KEY") 
TELEGRAM_TOKEN   = os.environ.get("TELEGRAM_TOKEN") 
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID") 

# PARAMÈTRES DE TRADING (Compte Cent 500 USC)
INITIAL_BALANCE = 500.0  # USC
RISK_PER_TRADE = 0.01    # 1% (5 USC)
MAX_DAILY_LOSS = 0.03    # 3% (Arrêt auto si perte de 15 USC)
TP_MULTIPLIERS = {"TP1": 1.0, "TP2": 2.5, "TP3": 5.0}

# ─── GESTION DE L'ÉTAT & PERSISTENCE ───────────────────────────────────────
DB_FILE = "state_v19.json"

def save_state(state_data):
    try:
        with open(DB_FILE, 'w') as f:
            json.dump(state_data, f)
    except: pass

def load_state():
    if os.path.exists(DB_FILE):
        with open(DB_FILE, 'r') as f:
            return json.load(f)
    return {
        "daily_loss": 0.0,
        "last_trade_date": "",
        "current_signal": None,
        "equity": INITIAL_BALANCE
    }

STATE = load_state()
LOGS = deque(maxlen=40)
STATE_LOCK = threading.Lock()

# ─── UTILITAIRES ────────────────────────────────────────────────────────────
def get_eat_time():
    return datetime.utcnow() + timedelta(hours=3)

def calculate_cent_lot(entry, sl):
    """Calcul de lot spécifique pour JUSTMARKET CENT (1 lot = 1000 unités)"""
    risk_usc = STATE["equity"] * RISK_PER_TRADE
    pips_dist = abs(entry - sl)
    if pips_dist == 0: return 0.10
    
    # Sur compte Cent Or : 0.01 lot = 0.01$ par pip environ
    # Formule : Risque / (Distance * Valeur Point Cent)
    lot = risk_usc / (pips_dist * 10) 
    return round(max(0.01, min(lot, 100.0)), 2)

# ─── ANALYSE TECHNIQUE & JUDAS ──────────────────────────────────────────────
def get_market_intelligence():
    if not TWELVE_DATA_KEY: return None, "NEUTRAL", "NEUTRAL"
    
    try:
        url_xau = f"https://api.twelvedata.com/time_series?symbol=XAU/USD&interval=15min&outputsize=40&apikey={TWELVE_DATA_KEY}"
        url_eur = f"https://api.twelvedata.com/quote?symbol=EUR/USD&apikey={TWELVE_DATA_KEY}"
        
        data_xau = session.get(url_xau, timeout=12).json()
        data_eur = session.get(url_eur, timeout=12).json()
        
        eur_change = float(data_eur.get("percent_change", 0))
        c_bias = "BULLISH" if eur_change > 0.02 else "BEARISH" if eur_change < -0.02 else "NEUTRAL"
        
        # News Bias
        f_bias = "NEUTRAL"
        if FINNHUB_KEY:
            today = get_eat_time().strftime('%Y-%m-%d')
            news = session.get(f"https://finnhub.io/api/v1/calendar/economic?from={today}&to={today}&token={FINNHUB_KEY}").json()
            for e in news.get("economicCalendar", []):
                if e.get("country") == "USD" and e.get("impact") == "high":
                    if e.get("actual") and e.get("estimate"):
                        f_bias = "BEARISH" if e["actual"] > e["estimate"] else "BULLISH"

        return data_xau, c_bias, f_bias
    except:
        return None, "NEUTRAL", "NEUTRAL"

def analyze_smc_judas(data_xau):
    if not data_xau or "values" not in data_xau: return "NEUTRAL", 0, 0, {}
    
    c = data_xau["values"]
    price = float(c[0]["close"])
    
    # Judas Swing detection (Rejet des hauts/bas des 10 dernières bougies)
    r_high = max([float(x["high"]) for x in c[1:11]])
    r_low = min([float(x["low"]) for x in c[1:11]])
    
    # ATR pour SL
    tr = [max(float(c[i]["high"])-float(c[i]["low"]), abs(float(c[i]["high"])-float(c[i+1]["close"]))) for i in range(10)]
    atr = sum(tr)/10

    # Logique d'entrée avec validation SMC (FVG)
    b0_l, b0_h = float(c[0]["low"]), float(c[0]["high"])
    b2_l, b2_h = float(c[2]["low"]), float(c[2]["high"])

    # Bullish : Rejet Judas Low + FVG
    if (price > r_low and float(c[0]["low"]) < r_low) or (b0_l > b2_h):
        if price > (sum([float(x["close"]) for x in c[:20]])/20): # Trend Filter
            sl = round(price - (atr * 2.5), 2)
            tps = {k: round(price + (price-sl)*v, 2) for k, v in TP_MULTIPLIERS.items()}
            return "BULLISH", price, sl, tps

    # Bearish : Rejet Judas High + FVG
    if (price < r_high and float(c[0]["high"]) > r_high) or (b0_h < b2_l):
        if price < (sum([float(x["close"]) for x in c[:20]])/20):
            sl = round(price + (atr * 2.5), 2)
            tps = {k: round(price - (sl-price)*v, 2) for k, v in TP_MULTIPLIERS.items()}
            return "BEARISH", price, sl, tps

    return "NEUTRAL", 0, 0, {}

# ─── MOTEUR D'EXÉCUTION PRINCIPAL ──────────────────────────────────────────
def execution_engine():
    add_log("Terminal V19 en ligne. Prêt pour JustMarket Cent.")
    
    while True:
        try:
            now = get_eat_time()
            # Réinitialisation de la perte quotidienne
            if STATE["last_trade_date"] != now.strftime("%Y-%m-%d"):
                with STATE_LOCK:
                    STATE["daily_loss"] = 0.0
                    STATE["last_trade_date"] = now.strftime("%Y-%m-%d")
                    save_state(STATE)

            # Check Kill-Switch
            if STATE["daily_loss"] >= (INITIAL_BALANCE * MAX_DAILY_LOSS):
                add_log("STOP: Perte quotidienne max atteinte (3%).")
                time.sleep(3600)
                continue

            h = now.hour
            is_kz = (8 <= h <= 11) or (13 <= h <= 16)
            
            xau_data, c_bias, f_bias = get_market_intelligence()
            direction, entry, sl, tps = analyze_smc_judas(xau_data)

            if is_kz and direction != "NEUTRAL" and direction == c_bias:
                # Validation finale : Le biais news ne doit pas être opposé
                if (direction == "BULLISH" and f_bias != "BEARISH") or \
                   (direction == "BEARISH" and f_bias != "BULLISH"):
                    
                    lot = calculate_cent_lot(entry, sl)
                    trigger_signal(direction, entry, sl, tps, lot)

            time.sleep(60)
        except Exception as e:
            add_log(f"Engine Error: {e}")
            time.sleep(20)

def trigger_signal(direction, entry, sl, tps, lot):
    sig_id = f"{direction}_{entry}_{get_eat_time().day}"
    if STATE["current_signal"] and STATE["current_signal"]["id"] == sig_id: return

    with STATE_LOCK:
        STATE["current_signal"] = {"id": sig_id, "dir": direction, "entry": entry, "sl": sl, "tps": tps, "lot": lot}
        save_state(STATE)

    msg = (f"🏦 *Mc ANTHONIO SUPREME V19*\n"
           f"━━━━━━━━━━━━━━━\n"
           f"📈 ORDRE : `{direction} LIMIT`\n"
           f"🪙 COMPTE : `Cent (500 USC)`\n"
           f"💰 LOT : `{lot}`\n"
           f"🎯 ENTREE : `{entry}`\n"
           f"🛑 SL : `{sl}`\n"
           f"🏁 TP1 (B.E) : `{tps['TP1']}`\n"
           f"🚀 TP3 (Target) : `{tps['TP3']}`\n\n"
           f"🛡️ _Risque 1% validé_")
    
    send_telegram(msg)
    add_log(f"Signal {direction} généré : {lot} lots Cent.")

def send_telegram(msg):
    if not TELEGRAM_TOKEN: return
    try: session.post(f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage", 
                      json={"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "Markdown"})
    except: pass

def add_log(msg):
    log.info(msg)
    LOGS.appendleft({"ts": get_eat_time().strftime("%H:%M:%S"), "msg": msg})

# ─── DASHBOARD WEB ──────────────────────────────────────────────────────────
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
    <title>Mc ANTHONIO V19.0.0</title>
    <style>
        body { background:#0b0e14; color:#e1e1e1; font-family:sans-serif; text-align:center; padding:15px; }
        .box { max-width:450px; margin:auto; border:2px solid #f0b429; border-radius:15px; padding:20px; background:#161b22; }
        .val { color:#f0b429; font-weight:bold; }
        .log-box { background:#000; color:#3fb950; height:180px; overflow-y:scroll; font-size:11px; text-align:left; padding:10px; margin-top:15px; border-radius:8px; border:1px solid #333; }
        .signal-alert { background:#f0b429; color:#000; padding:10px; border-radius:8px; margin-bottom:15px; font-weight:bold; }
    </style>
</head>
<body>
    <div class="box">
        <h2 style="color:#f0b429;">Mc ANTHONIO V19</h2>
        <div id="sig-area"></div>
        <div style="text-align:left; font-size:13px;">
            <p>💰 Capital: <span class="val" id="equity">...</span> USC</p>
            <p>📉 Perte Jour: <span class="val" id="loss">...</span> / 15 USC</p>
            <p>🌍 Session: <span class="val" id="sess">SCAN...</span></p>
        </div>
        <div class="log-box" id="logs">Chargement...</div>
    </div>
    <script>
        function up() {
            fetch('/api/state').then(r=>r.json()).then(d=>{
                const s = d.state;
                document.getElementById('equity').innerText = s.equity;
                document.getElementById('loss').innerText = s.daily_loss;
                if(s.current_signal) document.getElementById('sig-area').innerHTML = `<div class="signal-alert">🚨 ${s.current_signal.dir} @ ${s.current_signal.entry} (Lot: ${s.current_signal.lot})</div>`;
                document.getElementById('logs').innerHTML = d.logs.map(l=>`[${l.ts}] ${l.msg}`).join('<br>');
            });
        }
        setInterval(up, 5000); up();
    </script>
</body>
</html>
"""

if __name__ == "__main__":
    threading.Thread(target=execution_engine, daemon=True).start()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
