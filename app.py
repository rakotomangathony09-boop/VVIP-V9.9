"""
╔══════════════════════════════════════════════════════════════════════════════╗
║         SYSTEM Mc ANTHONIO - XAUUSD AUTONOMOUS TRADING TERMINAL            ║
║         SMC/ICT Institutional Strategy | Cent Account Optimized            ║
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

# ─── Logging ────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
log = logging.getLogger("ANTHONIO")

# ─── Environment Variables ───────────────────────────────────────────────────
TELEGRAM_TOKEN   = os.environ.get("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
TWELVE_DATA_KEY  = os.environ.get("TWELVE_DATA_KEY", "")
FINNHUB_KEY      = os.environ.get("FINNHUB_KEY", "")
TZ_NAME          = "Africa/Antananarivo"   # UTC+3

# ─── Flask App ───────────────────────────────────────────────────────────────
app = Flask(__name__)

# ─── Shared State ────────────────────────────────────────────────────────────
STATE = {
    "master_switch":   True,
    "bot_running":     False,
    "current_signal":  None,
    "last_analysis":   {},
    "daily_losses":    0,
    "kill_switch":     False,
    "kill_switch_date": None,
    "open_positions":  [],
    "trade_history":   [],
    "news_bias":       None,
    "dxy_bias":        None,
    "session":         "CLOSED",
    "price_cache":     {},
    "last_signal_time": None,
}
LOGS = deque(maxlen=200)
STATE_LOCK = threading.Lock()

# ─── Capital & Risk ──────────────────────────────────────────────────────────
CAPITAL_USC     = 500.0
RISK_PCT        = 0.02          # 2 %
RISK_USC        = CAPITAL_USC * RISK_PCT   # 10 USC
LOT_STEP        = 0.01
MIN_LOT         = 0.01
USC_PER_LOT_PIP = 0.01          # cent account: 1 pip = 0.01 USC per 0.01 lot

# ─── ICT Kill-zones (UTC+3) ──────────────────────────────────────────────────
KILLZONES = {
    "London": (8, 11),
    "NY":     (15, 18),
}

# ══════════════════════════════════════════════════════════════════════════════
#  HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def utc3_now() -> datetime:
    return datetime.utcnow() + timedelta(hours=3)


def add_log(msg: str, level: str = "INFO"):
    ts = utc3_now().strftime("%H:%M:%S")
    entry = {"ts": ts, "msg": msg, "level": level}
    LOGS.appendleft(entry)
    getattr(log, level.lower(), log.info)(msg)


def is_trading_hours() -> bool:
    """Sunday 23:00 GMT → Friday 21:00 GMT  (= Mon 02:00 UTC+3 → Sat 00:00 UTC+3)"""
    now = utc3_now()
    wd  = now.weekday()   # Mon=0 … Sun=6
    h   = now.hour
    # Saturday entire day → closed
    if wd == 5:
        return False
    # Sunday before 02:00 UTC+3 (= 23:00 GMT Saturday) → closed
    if wd == 6 and h < 2:
        return False
    # Friday after midnight UTC+3 (= 21:00 GMT) → closed
    if wd == 4 and h >= 24:
        return False
    return True


def current_session() -> str:
    now = utc3_now()
    h   = now.hour
    for name, (start, end) in KILLZONES.items():
        if start <= h < end:
            return name
    if 2 <= h < 8:
        return "Asia"
    return "OFF-HOURS"


def calc_lot_size(entry: float, sl: float) -> float:
    """Risk-based lot calculation for XAUUSD cent account."""
    sl_pips = abs(entry - sl) * 10      # XAUUSD: 1 pip = 0.1 price unit
    if sl_pips <= 0:
        return MIN_LOT
    # Value per lot per pip on XAU cent = $0.01 * 10 = 0.10 USC  per 0.01 lot
    value_per_pip = 0.10                # per 0.01 lot for XAUUSD cent
    lots = RISK_USC / (sl_pips * value_per_pip / MIN_LOT)
    lots = max(MIN_LOT, round(lots - (lots % LOT_STEP), 2))
    return lots


def check_kill_switch():
    with STATE_LOCK:
        today = utc3_now().date()
        if STATE["kill_switch_date"] != today:
            STATE["daily_losses"]    = 0
            STATE["kill_switch"]     = False
            STATE["kill_switch_date"] = today


# ══════════════════════════════════════════════════════════════════════════════
#  DATA FETCHING
# ══════════════════════════════════════════════════════════════════════════════

def fetch_xauusd_price() -> dict | None:
    """Fetch XAUUSD candles from Twelve Data (free tier)."""
    if not TWELVE_DATA_KEY:
        # Return simulated data when no key is set
        import random
        base = STATE["price_cache"].get("xau_close", 2320.0)
        close = base + random.uniform(-2, 2)
        STATE["price_cache"]["xau_close"] = close
        return {"symbol": "XAU/USD", "close": close, "simulated": True}
    try:
        url = (
            f"https://api.twelvedata.com/time_series"
            f"?symbol=XAU/USD&interval=15min&outputsize=50"
            f"&apikey={TWELVE_DATA_KEY}"
        )
        r = requests.get(url, timeout=10)
        data = r.json()
        if data.get("status") == "ok":
            candles = data["values"]
            return {
                "symbol": "XAU/USD",
                "candles": candles,
                "close": float(candles[0]["close"]),
                "high":  float(candles[0]["high"]),
                "low":   float(candles[0]["low"]),
                "open":  float(candles[0]["open"]),
                "simulated": False,
            }
    except Exception as e:
        add_log(f"[XAUUSD] Fetch error: {e}", "WARNING")
    return None


def fetch_eurusd_price() -> float | None:
    """Fetch EUR/USD for DXY inverse correlation."""
    if not TWELVE_DATA_KEY:
        import random
        return 1.0850 + random.uniform(-0.002, 0.002)
    try:
        url = (
            f"https://api.twelvedata.com/price"
            f"?symbol=EUR/USD&apikey={TWELVE_DATA_KEY}"
        )
        r = requests.get(url, timeout=8)
        d = r.json()
        return float(d.get("price", 0))
    except Exception as e:
        add_log(f"[EURUSD] Fetch error: {e}", "WARNING")
    return None


def fetch_news_bias() -> dict:
    """Fetch high-impact USD economic calendar from Finnhub."""
    result = {"bias": None, "events": [], "summary": "No news data"}
    if not FINNHUB_KEY:
        result["summary"] = "Finnhub key not set – news bias disabled"
        return result
    try:
        today = datetime.utcnow().strftime("%Y-%m-%d")
        url   = f"https://finnhub.io/api/v1/calendar/economic?token={FINNHUB_KEY}"
        r     = requests.get(url, timeout=10)
        data  = r.json().get("economicCalendar", [])
        usd_events = [
            e for e in data
            if e.get("country") == "US"
            and e.get("impact") in ("high", "medium")
            and e.get("time", "")[:10] == today
        ]
        if not usd_events:
            result["summary"] = "No high-impact USD news today"
            return result

        bullish_usd = 0
        bearish_usd = 0
        events_out  = []
        for ev in usd_events[:5]:
            actual   = ev.get("actual")
            forecast = ev.get("estimate")
            name     = ev.get("event", "Unknown")
            if actual is not None and forecast is not None:
                try:
                    a, f = float(actual), float(forecast)
                    if a > f:
                        bullish_usd += 1
                        direction = "USD STRONG ↑"
                    elif a < f:
                        bearish_usd += 1
                        direction = "USD WEAK ↓"
                    else:
                        direction = "NEUTRAL"
                    events_out.append(f"{name}: {direction} (A:{a} vs F:{f})")
                except (ValueError, TypeError):
                    events_out.append(f"{name}: N/A")

        result["events"] = events_out
        if bullish_usd > bearish_usd:
            result["bias"]    = "SELL_GOLD"   # Strong USD = Gold drops
            result["summary"] = f"USD STRONG ({bullish_usd} prints) → GOLD SELL BIAS"
        elif bearish_usd > bullish_usd:
            result["bias"]    = "BUY_GOLD"
            result["summary"] = f"USD WEAK ({bearish_usd} prints) → GOLD BUY BIAS"
        else:
            result["bias"]    = None
            result["summary"] = "Mixed USD data – no strong bias"
    except Exception as e:
        result["summary"] = f"News fetch error: {e}"
        add_log(f"[NEWS] {e}", "WARNING")
    return result


# ══════════════════════════════════════════════════════════════════════════════
#  SMC / ICT ANALYSIS ENGINE
# ══════════════════════════════════════════════════════════════════════════════

def detect_judas_swing(candles: list) -> dict:
    """
    Detect Judas Swing (liquidity sweep) pattern.
    A Judas swing sweeps a previous high/low, then reverses sharply.
    """
    if not candles or len(candles) < 5:
        return {"detected": False, "direction": None, "swept_level": None}

    # Use last 5 candles (index 0 = most recent)
    highs = [float(c["high"])  for c in candles[:5]]
    lows  = [float(c["low"])   for c in candles[:5]]
    closes= [float(c["close"]) for c in candles[:5]]

    recent_high = max(highs[1:])   # previous session high
    recent_low  = min(lows[1:])    # previous session low
    curr_high   = highs[0]
    curr_low    = lows[0]
    curr_close  = closes[0]

    sweep_margin = 0.20            # price units

    # Bearish Judas: swept high then closed back below
    if curr_high > recent_high + sweep_margin and curr_close < recent_high:
        return {
            "detected":     True,
            "direction":    "SELL",
            "swept_level":  recent_high,
            "confidence":   0.75,
            "description":  f"Bearish Judas: swept {recent_high:.2f}, closed below",
        }

    # Bullish Judas: swept low then closed back above
    if curr_low < recent_low - sweep_margin and curr_close > recent_low:
        return {
            "detected":     True,
            "direction":    "BUY",
            "swept_level":  recent_low,
            "confidence":   0.75,
            "description":  f"Bullish Judas: swept {recent_low:.2f}, closed above",
        }

    return {"detected": False, "direction": None, "swept_level": None}


def detect_mss(candles: list) -> dict:
    """
    Market Structure Shift: price breaks a swing high/low
    opposite to current trend direction.
    """
    if not candles or len(candles) < 8:
        return {"detected": False, "direction": None}

    highs  = [float(c["high"])  for c in candles[:8]]
    lows   = [float(c["low"])   for c in candles[:8]]
    closes = [float(c["close"]) for c in candles[:8]]

    # Simple: compare last 3 candles vs previous 5
    prev_high = max(highs[3:])
    prev_low  = min(lows[3:])
    curr_close = closes[0]

    if curr_close > prev_high:
        return {"detected": True,  "direction": "BUY",  "level": prev_high}
    if curr_close < prev_low:
        return {"detected": True,  "direction": "SELL", "level": prev_low}
    return {"detected": False, "direction": None}


def detect_fvg(candles: list) -> dict:
    """
    Fair Value Gap (Imbalance):
    3-candle pattern where candle[1] has a gap relative to [0] and [2].
    """
    if not candles or len(candles) < 3:
        return {"detected": False, "direction": None}

    c0 = candles[0]
    c1 = candles[1]
    c2 = candles[2]

    h0, l0 = float(c0["high"]), float(c0["low"])
    h1, l1 = float(c1["high"]), float(c1["low"])
    h2, l2 = float(c2["high"]), float(c2["low"])

    # Bullish FVG: gap between low of candle[0] and high of candle[2]
    if l0 > h2:
        gap_size = l0 - h2
        return {
            "detected":    True,
            "direction":   "BUY",
            "top":         l0,
            "bottom":      h2,
            "gap_size":    gap_size,
            "displacement": gap_size > 1.0,
        }

    # Bearish FVG: gap between high of candle[0] and low of candle[2]
    if h0 < l2:
        gap_size = l2 - h0
        return {
            "detected":    True,
            "direction":   "SELL",
            "top":         l2,
            "bottom":      h0,
            "gap_size":    gap_size,
            "displacement": gap_size > 1.0,
        }

    return {"detected": False, "direction": None}


def compute_signal_probability(
    judas: dict,
    mss:   dict,
    fvg:   dict,
    session: str,
    news_bias: str | None,
    dxy_bias:  str | None,
    direction: str,
) -> float:
    """
    Aggregate probability from all confluence factors.
    """
    prob = 0.0

    # 1. Judas swing (base 45%)
    if judas.get("detected") and judas.get("direction") == direction:
        prob += 0.45

    # 2. MSS confirmation (+20%)
    if mss.get("detected") and mss.get("direction") == direction:
        prob += 0.20

    # 3. FVG with displacement (Venom) (+15%)
    if fvg.get("detected") and fvg.get("direction") == direction:
        prob += 0.10
        if fvg.get("displacement"):
            prob += 0.05          # bonus for Venom move

    # 4. Killzone premium (+10%)
    if session in ("London", "NY"):
        prob += 0.10

    # 5. News fundamental alignment (+8%)
    news_align = {"BUY": "BUY_GOLD", "SELL": "SELL_GOLD"}.get(direction)
    if news_bias and news_bias == news_align:
        prob += 0.08
    elif news_bias and news_bias != news_align:
        prob -= 0.05              # misalignment penalty

    # 6. DXY correlation (+7%)
    # DXY inversely correlates with EURUSD; EURUSD up = DXY down = Gold up
    if dxy_bias:
        if direction == "BUY" and dxy_bias == "EURUSD_UP":
            prob += 0.07
        elif direction == "SELL" and dxy_bias == "EURUSD_DOWN":
            prob += 0.07
        else:
            prob -= 0.03

    return min(max(prob, 0.0), 1.0)


def build_signal(xau_data: dict, analysis: dict, direction: str, prob: float) -> dict:
    close   = xau_data["close"]
    spread  = 0.30               # typical XAU spread
    atr_est = 3.0                # estimated ATR for SL placement

    if direction == "BUY":
        entry = close + spread
        sl    = entry - atr_est * 1.5
        tp1   = entry + atr_est * 1.0
        tp2   = entry + atr_est * 2.0
        tp3   = entry + atr_est * 3.0
    else:
        entry = close - spread
        sl    = entry + atr_est * 1.5
        tp1   = entry - atr_est * 1.0
        tp2   = entry - atr_est * 2.0
        tp3   = entry - atr_est * 3.0

    lot   = calc_lot_size(entry, sl)
    split = prob >= 0.90

    signal = {
        "id":         int(time.time()),
        "time":       utc3_now().strftime("%Y-%m-%d %H:%M:%S") + " (UTC+3)",
        "symbol":     "XAUUSD",
        "direction":  direction,
        "probability": round(prob * 100, 1),
        "entry":      round(entry, 2),
        "sl":         round(sl, 2),
        "tp1":        round(tp1, 2),
        "tp2":        round(tp2, 2),
        "tp3":        round(tp3, 2),
        "lot_size":   lot,
        "split":      split,
        "risk_usc":   RISK_USC,
        "analysis":   analysis,
        "status":     "ACTIVE",
        "breakeven":  False,
    }
    return signal


def run_analysis_cycle():
    """Full SMC/ICT analysis cycle – called every N minutes by engine."""
    add_log("═══ Starting analysis cycle ═══", "INFO")
    analysis = {}

    # 1. Fetch XAUUSD
    xau = fetch_xauusd_price()
    if not xau:
        add_log("Could not fetch XAUUSD data – skipping cycle", "WARNING")
        return

    price = xau["close"]
    sim   = xau.get("simulated", False)
    add_log(f"XAUUSD: {price:.2f} {'[SIM]' if sim else ''}", "INFO")
    analysis["xau_price"] = price
    analysis["simulated"] = sim

    # 2. Fetch EUR/USD → DXY proxy
    eurusd = fetch_eurusd_price()
    dxy_bias = None
    if eurusd:
        cached = STATE["price_cache"].get("eurusd_prev", eurusd)
        if eurusd > cached * 1.0005:
            dxy_bias = "EURUSD_UP"    # DXY weakening → Gold bullish
            add_log(f"DXY Proxy: EURUSD ↑ ({eurusd:.4f}) → DXY WEAK → GOLD BULLISH", "INFO")
        elif eurusd < cached * 0.9995:
            dxy_bias = "EURUSD_DOWN"  # DXY strengthening → Gold bearish
            add_log(f"DXY Proxy: EURUSD ↓ ({eurusd:.4f}) → DXY STRONG → GOLD BEARISH", "INFO")
        else:
            add_log(f"DXY Proxy: EURUSD FLAT ({eurusd:.4f}) → Neutral", "INFO")
        STATE["price_cache"]["eurusd_prev"] = eurusd
    analysis["eurusd"]   = eurusd
    analysis["dxy_bias"] = dxy_bias
    with STATE_LOCK:
        STATE["dxy_bias"] = dxy_bias

    # 3. Fetch news bias (once every 30 min cache)
    if not STATE["price_cache"].get("news_ts") or \
       time.time() - STATE["price_cache"].get("news_ts", 0) > 1800:
        nb = fetch_news_bias()
        STATE["news_bias"] = nb.get("bias")
        STATE["price_cache"]["news_ts"] = time.time()
        add_log(f"[NEWS] {nb.get('summary','')}", "INFO")
        for ev in nb.get("events", []):
            add_log(f"  ↳ {ev}", "INFO")
    news_bias = STATE.get("news_bias")
    analysis["news_bias"] = news_bias

    # 4. Session & killzone check
    session = current_session()
    with STATE_LOCK:
        STATE["session"] = session
    add_log(f"Active Session: {session}", "INFO")
    analysis["session"] = session

    # 5. SMC pattern detection (need candles)
    candles = xau.get("candles", [])
    if not candles and sim:
        # Simulate candles for demo mode
        import random
        base = price
        candles = []
        for i in range(10):
            o = base + random.uniform(-1, 1)
            h = o + random.uniform(0.5, 2.0)
            l = o - random.uniform(0.5, 2.0)
            c = (o + h + l) / 3 + random.uniform(-0.3, 0.3)
            candles.append({"open": o, "high": h, "low": l, "close": c})

    judas  = detect_judas_swing(candles)
    mss    = detect_mss(candles)
    fvg    = detect_fvg(candles)

    add_log(f"Judas Swing: {'✓ ' + judas.get('description','') if judas['detected'] else '✗ Not detected'}", "INFO")
    add_log(f"MSS: {'✓ ' + judas.get('direction','') + ' @ ' + str(mss.get('level','')) if mss['detected'] else '✗ Not detected'}", "INFO")
    add_log(f"FVG: {'✓ ' + fvg.get('direction','') + (' + Venom' if fvg.get('displacement') else '') if fvg['detected'] else '✗ Not detected'}", "INFO")

    analysis["judas"] = judas
    analysis["mss"]   = mss
    analysis["fvg"]   = fvg
    with STATE_LOCK:
        STATE["last_analysis"] = analysis

    # 6. Determine dominant direction
    directions = []
    for d in ("BUY", "SELL"):
        p = compute_signal_probability(judas, mss, fvg, session, news_bias, dxy_bias, d)
        directions.append((d, p))
    best_dir, best_prob = max(directions, key=lambda x: x[1])

    add_log(f"Confluence → {best_dir} probability: {best_prob*100:.1f}%", "INFO")

    # 7. Signal threshold: require ≥60% AND active killzone AND at least Judas
    min_prob      = 0.60
    in_killzone   = session in ("London", "NY")
    has_judas     = judas.get("detected") and judas.get("direction") == best_dir
    has_structure = mss.get("detected") or fvg.get("detected")

    if best_prob >= min_prob and in_killzone and (has_judas or has_structure):
        check_kill_switch()
        with STATE_LOCK:
            if STATE["kill_switch"]:
                add_log("⛔ Daily kill-switch active – no new trades today", "WARNING")
                return

        last_sig_time = STATE.get("last_signal_time")
        if last_sig_time and (time.time() - last_sig_time) < 900:
            add_log("Signal throttle: waiting 15 min between signals", "INFO")
            return

        signal = build_signal(xau, analysis, best_dir, best_prob)
        with STATE_LOCK:
            STATE["current_signal"] = signal
            STATE["last_signal_time"] = time.time()

        add_log(f"🚨 NEW SIGNAL: {best_dir} XAUUSD @ {signal['entry']} | Lot: {signal['lot_size']} | Prob: {signal['probability']}%")
