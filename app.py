"""
╔══════════════════════════════════════════════════════════════════════════════╗
║          SYSTEM Mc ANTHONIO - TERMINAL VVIP V17.5.1 (FINALE PRO)             ║
║      SMC/ICT + DUAL-MODE + MULTI-TP + ATR MGMT + WEEKEND SLEEP               ║
║      Architecture Anti-404 | Optimisé pour Comptes Cent (XAU/USD)            ║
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
log = logging.getLogger("Mc_ANTHONIO_V17")

app = Flask(__name__)

# Clés API (Priorité aux Variables d'environnement Render)
TWELVE_DATA_KEY  = os.environ.get("TWELVE_DATA_KEY", "b88f17842d0e4c46b870a0f7cb20aeb9")
FINNHUB_KEY      = os.environ.get("FINNHUB_KEY", "") 
TELEGRAM_TOKEN   = os.environ.get("TELEGRAM_TOKEN", "") 
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "") 

# Paramètres de Risque & Multi-TP
RISK_LEVELS = {
    "VVIP_CONFLUENCE": {"pos": 4, "desc": "🔥 NEWS + SMC (MAX PROBA)"},
    "SMC_PURE": {"pos": 3, "desc": "📊 SMC TECHNIQUE (SANS NEWS)"}
}

TP_MULTIPLIERS = {
    "TP1": 1.0,  # Objectif sécurisé (Ratio 1:1)
    "TP2": 2.0,  # Objectif principal (Ratio 1:2)
    "TP3": 3.5   # Objectif tendance (Ratio 1:3.5)
}

# ─── ÉTAT DU SYSTÈME ────────────────────────────────────────────────────────
STATE = {
    "current_signal": None,
    "fundamental_bias": "SCANNANT...",
    "last_event_name": "En attente...",
    "last_update": "",
    "daily_check_done": False,
    "market_status": "OPEN"
}
LOGS = deque(maxlen=150)
STATE_LOCK = threading.Lock()

# ─── FONCTIONS DE GESTION ───────────────────────────────────────────────────
def is_market_open():
    """Vérifie si le marché de l'Or est ouvert (Heure Madagascar UTC+3)"""
    now = datetime.utcnow() + timedelta(hours=3)
    day = now.weekday()  # 0=Lundi, 4=Vendredi, 5=Samedi, 6=Dimanche
    hour = now.hour

    # Fermeture : Vendredi à 23h00 (Mada)
    if day == 4 and hour >= 23: return False
    # Samedi : Toujours fermé
    if day == 5: return False
    # Dimanche : Fermé jusqu'à 23h00 (Mada)
    if day == 6 and hour < 23: return False
    
    return True

def send_telegram(msg):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID: return
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    try:
        requests.post(url, json={"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "Markdown"}, timeout=10)
    except Exception as e:
        log.error(f"Erreur Telegram : {e}")

def add_log(msg):
    ts = (datetime.utcnow() + timedelta(hours=3)).strftime("%H:%M:%S")
    LOGS.appendleft({"ts": ts, "msg": msg})
    log.info(msg)

def calculate_atr(candles, period=14):
    try:
        tru_ranges = []
        for i in range(1, period + 1):
            h, l = float(candles[i]["high"]), float(candles[i]["low"])
            pc = float(candles[i+1]["close"])
            tr = max(h - l, abs(h - pc), abs(l - pc))
            tru_ranges.append(tr)
        return sum(tru_ranges) / period
    except: return 2.5 # Moyenne sécurisée pour XAU/USD

# ─── MOTEURS D'ANALYSE (FONDAMENTAL & TECHNIQUE) ───────────────────────────
def get_fundamental_bias():
    if not FINNHUB_KEY: return "NEUTRAL", "Clé API manquante"
    today = datetime.utcnow().strftime('%Y-%m-%d')
    url = f"https://finnhub.io/api/v1/calendar/economic?from={today}&to={today}&token={FINNHUB_KEY}"
    try:
        r = requests.get(url, timeout=10).json()
        events = r.get("economicCalendar", [])
        for event in events:
            if event.get("country") == "USD" and event.get("impact") == "high":
                act, est = event.get("actual"), event.get("estimate")
                if act is not None and est is not None:
                    # Logique Or : USD Fort = Or Baisse | USD Faible = Or Monte
                    if act > est: return "BEARISH_GOLD", event.get("event")
                    elif act < est: return "BULLISH_GOLD", event.get("event")
    except: pass
    return "NEUTRAL", "Aucune news majeure"

def get_smc_analysis():
    url = f"https://api.twelvedata.com/time_series?symbol=XAU/USD&interval=15min&outputsize=100&apikey={TWELVE_DATA_KEY}"
    try:
        r = requests.get(url, timeout=10).json()
        if r.get("status") != "ok": return "NEUTRAL", 0, 0, {}
        c = r["values"]
        
        # 1. Filtre EMA 50 & ATR
        closes = [float(x["close"]) for x in c[:50]]
        ema50 = sum(closes) / 50
        price = float(c[0]["close"])
        atr = calculate_atr(c)
        
        # 2. Détection Structure (MSS & FVG)
        b0_low, b0_high = float(c[0]["low"]), float(c[0]["high"])
        b2_low, b2_high = float(c[2]["low"]), float(c[2]["high"])
        h_prev = max([float(x["high"]) for x in c[1:11]])
        l_prev = min([float(x["low"]) for x in c[1:11]])

        # LOGIQUE BUY (Bullish MSS + FVG + Prix > EMA50)
        if b0_low > b2_high and price > h_prev and price > ema50:
            entry = round(b2_high + (b0_low - b2_high) / 2, 2)
            sl = round(entry - (atr * 1.5), 2)
            dist = entry - sl
            tps = {k: round(entry + (dist * v), 2) for k, v in TP_MULTIPLIERS.items()}
            return "BULLISH", entry, sl, tps
            
        # LOGIQUE SELL (Bearish MSS + FVG + Prix < EMA50)
        if b0_high < b2_low and price < l_prev and price < ema50:
            entry = round(b0_high + (b2_low - b0_high) / 2, 2)
            sl = round(entry + (atr * 1.5), 2)
            dist = sl - entry
            tps = {k: round(entry - (dist * v), 2) for k, v in TP_MULTIPLIERS.items()}
            return "BEARISH", entry, sl, tps
            
    except Exception as e:
        log.error(f"Erreur SMC : {e}")
    return "NEUTRAL", 0, 0, {}

# ─── CORE ENGINE ────────────────────────────────────────────────────────────
def main_engine():
    send_telegram("🚀 *TERMINAL Mc ANTHONIO V17.5.1 ACTIVÉ*\nMode: SMC + Multi-TP + Veille Auto\nStatut: Opérationnel ✅")
    add_log("Moteur lancé avec succès.")

    while True:
        try:
            if not is_market_open():
                STATE["market_status"] = "CLOSED (WEEKEND)"
                STATE["current_signal"] = None
                time.sleep(3600) # Vérification horaire pendant le weekend
                continue
            
            STATE["market_status"] = "OPEN"
            now = datetime.utcnow() + timedelta(hours=3)
            
            # Rapport Matinal
            if now.hour == 8 and not STATE["daily_check_done"]:
                send_telegram(f"📅 *RAPPORT VVIP*\nMarché ouvert. Le terminal scanne le XAU/USD.")
                STATE["daily_check_done"] = True
            if now.hour == 9: STATE["daily_check_done"] = False

            with STATE_LOCK:
                # Analyse
                bias, event_name = get_fundamental_bias()
                tech_dir, entry_p, sl_p, tps = get_smc_analysis()
                
                STATE["fundamental_bias"] = bias
                STATE["last_event_name"] = event_name
                
                final_strat = None
                if bias != "NEUTRAL" and tech_dir != "NEUTRAL":
                    if (bias == "BULLISH_GOLD" and tech_dir == "BULLISH") or \
                       (bias == "BEARISH_GOLD" and tech_dir == "BEARISH"):
                        final_strat = "VVIP_CONFLUENCE"
                elif tech_dir != "NEUTRAL":
                    final_strat = "SMC_PURE"

                if final_strat:
                    trigger_signal(tech_dir, entry_p, sl_p, tps, final_strat)
                
                STATE["last_update"] = now.strftime("%H:%M:%S")
        except Exception as e:
            add_log(f"Erreur Cycle : {e}")
        
        time.sleep(60)

def trigger_signal(direction, price, sl, tps, strat_key):
    if STATE["current_signal"] and STATE["current_signal"]["entry"] == price: return

    config = RISK_LEVELS[strat_key]
    STATE["current_signal"] = {
        "dir": direction, "entry": price, "sl": sl, "tps": tps,
        "type": config["desc"], "pos": config["pos"],
        "time": (datetime.utcnow() + timedelta(hours=3)).strftime("%H:%M")
    }
    
    msg = (f"🔔 *NOUVEAU SIGNAL VVIP*\n━━━━━━━━━━━━━━━\n"
           f"📈 *Actif* : XAU/USD (Or)\n🎯 *Ordre* : {direction} LIMIT\n💎 *Entrée* : `{price}`\n"
           f"━━━━━━━━━━━━━━━\n🛑 *STOP LOSS* : `{sl}`\n\n"
           f"✅ *TP 1* : `{tps['TP1']}`\n✅ *TP 2* : `{tps['TP2']}`\n🚀 *TP 3* : `{tps['TP3']}`\n"
           f"━━━━━━━━━━━━━━━\n📋 *Gestion* : Ouvrir {config['pos']} positions\n"
           f"🔥 *Strat* : {config['desc']}\n⏰ *Heure* : {STATE['current_signal']['time']} (Mada)")
    send_telegram(msg)
    add_log(f"SIGNAL {direction} envoyé sur Telegram.")

# ─── INTERFACE WEB FLASK ─────────────────────────────────────────────────────
@app.route('/')
def index(): return render_template_string(HTML_DASHBOARD)

@app.route('/api/state')
def api_state(): return jsonify({"state": STATE, "logs": list(LOGS)})

HTML_DASHBOARD = """
<!DOCTYPE html>
<html>
<head>
    <title>Mc ANTHONIO VVIP</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        body { background: #0b0e14; color: #e1e1e1; font-family: sans-serif; padding: 20px; }
        .container { max-width: 800px; margin: auto; border: 1px solid #f0b429; padding: 20px; border-radius: 10px; }
        h1 { color: #f0b429; text-align: center; }
        .card { background: #161b22; padding: 15px; margin: 10px 0; border-radius: 5px; border-left: 4px solid #f0b429; }
        .signal { background: #f0b429; color: #000; font-weight: bold; padding: 15px; border-radius: 5px; text-align: center; }
        .log-box { background: #000; color: #00ff00; height: 180px; overflow-y: scroll; font-family: monospace; font-size: 12px; padding: 10px; border: 1px solid #333; }
    </style>
</head>
<body>
    <div class="container">
        <h1>TERMINAL Mc ANTHONIO VVIP</h1>
        <div id="status-market" style="text-align:center; font-weight:bold; margin-bottom:10px; color:#f0b429;"></div>
        <div id="signal-area"></div>
        <div class="card">
            <b>Biais Fondamental :</b> <span id="bias-val">Scanning...</span><br>
            <b>Dernière News :</b> <span id="event-val">N/A</span>
        </div>
        <div class="log-box" id="logs">Initialisation du système...</div>
        <p style="text-align:right; font-size:10px;">Dernière synchro : <span id="sync-time">-</span> (Mada Time)</p>
    </div>
    <script>
        function refresh() {
            fetch('/api/state').then(r => r.json()).then(d => {
                const s = d.state;
                document.getElementById('status-market').innerText = "STATUT : " + s.market_status;
                document.getElementById('bias-val').innerText = s.fundamental_bias;
                document.getElementById('event-val').innerText = s.last_event_name;
                document.getElementById('sync-time').innerText = s.last_update;
                if(s.current_signal) {
                    document.getElementById('signal-area').innerHTML = `
                        <div class="signal">🚨 ${s.current_signal.dir} LIMIT @ ${s.current_signal.entry} (ACTIF)</div>`;
                }
                document.getElementById('logs').innerHTML = d.logs.map(l => `[${l.ts}] ${l.msg}`).join('<br>');
            });
        }
        setInterval(refresh, 5000);
        refresh();
    </script>
</body>
</html>
"""

if __name__ == "__main__":
    threading.Thread(target=main_engine, daemon=True).start()
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
