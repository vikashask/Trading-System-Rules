"""
Rules Engine: Stateless functions that evaluate time-window gates,
volatility filters, and gap logic. Each returns a structured result.
"""
from datetime import datetime, timezone, timedelta
from typing import Optional
from config import (
    SESSION_WINDOWS, SessionWindow,
    GAP_FLAT_THRESHOLD, GAP_MODERATE_THRESHOLD, GAP_CONFIDENCE_BONUS,
    INDIA_VIX_CAUTION, INDIA_VIX_EXTREME, CBOE_VIX_EXTREME, INDIA_VIX_PENALTY,
    FII_THRESHOLD_CRORES, FII_CONFIDENCE_BONUS,
    BIAS_BULLISH_THRESHOLD, BIAS_BEARISH_THRESHOLD,
)

# IST offset
IST = timezone(timedelta(hours=5, minutes=30))


def _get_ist_now() -> datetime:
    """Current time in IST."""
    return datetime.now(IST)


def _time_to_minutes(hour: int, minute: int) -> int:
    return hour * 60 + minute


# ─── Step 1: Time-Window Gate ────────────────────────────────────────

def check_time_gate(ist_now: Optional[datetime] = None) -> dict:
    """
    Determine current session window and whether trading is allowed.
    Returns: {permission, window_name, multiplier, reason}
    """
    if ist_now is None:
        ist_now = _get_ist_now()

    current_minutes = ist_now.hour * 60 + ist_now.minute

    for win in SESSION_WINDOWS:
        win_start = _time_to_minutes(win.start_hour, win.start_minute)
        win_end = _time_to_minutes(win.end_hour, win.end_minute)

        if win_start <= current_minutes < win_end:
            if not win.trade_allowed:
                return {
                    "permission": "NOT_ALLOWED",
                    "window_name": win.name,
                    "multiplier": win.multiplier,
                    "reason": f"{win.name} — trading not permitted",
                }
            return {
                "permission": "ALLOWED",
                "window_name": win.name,
                "multiplier": win.multiplier,
                "reason": f"{win.name} session active",
            }

    # Fallback (should not reach here)
    return {
        "permission": "NOT_ALLOWED",
        "window_name": "OFF_MARKET",
        "multiplier": 0.0,
        "reason": "Outside market hours",
    }


# ─── Step 2: Volatility Filter ──────────────────────────────────────

def check_volatility(india_vix: float, cboe_vix: float) -> dict:
    """
    Check VIX levels against thresholds.
    Returns: {permission, confidence_penalty, reason}
    """
    if india_vix > INDIA_VIX_EXTREME:
        return {
            "permission": "NOT_ALLOWED",
            "confidence_penalty": 0,
            "reason": f"India VIX at {india_vix:.1f} (extreme fear, threshold: {INDIA_VIX_EXTREME})",
        }

    if cboe_vix > CBOE_VIX_EXTREME and india_vix > 20:
        return {
            "permission": "NOT_ALLOWED",
            "confidence_penalty": 0,
            "reason": f"Global + local fear convergence (CBOE VIX: {cboe_vix:.1f}, India VIX: {india_vix:.1f})",
        }

    penalty = INDIA_VIX_PENALTY if india_vix > INDIA_VIX_CAUTION else 0
    reason = (
        f"India VIX at {india_vix:.1f} — caution penalty applied (-{INDIA_VIX_PENALTY})"
        if penalty > 0
        else f"India VIX at {india_vix:.1f} — normal"
    )

    return {
        "permission": "ALLOWED",
        "confidence_penalty": penalty,
        "reason": reason,
    }


# ─── Step 3: Gap Logic ──────────────────────────────────────────────

def evaluate_gap(
    nifty_open: float,
    nifty_prev_close: float,
    ist_now: Optional[datetime] = None,
) -> dict:
    """
    Evaluate opening gap for Nifty.
    Returns: {gate, label, gap_pct, direction, bonus, note}
    """
    if ist_now is None:
        ist_now = _get_ist_now()

    if nifty_prev_close == 0:
        return {
            "gate": "ALLOWED",
            "label": "NO_DATA",
            "gap_pct": 0.0,
            "direction": "FLAT",
            "bonus": 0,
            "note": "Insufficient data for gap calculation",
        }

    gap_pct = ((nifty_open - nifty_prev_close) / nifty_prev_close) * 100
    abs_gap = abs(gap_pct)
    direction = "UP" if gap_pct > 0 else ("DOWN" if gap_pct < 0 else "FLAT")

    # Extreme gap: block during opening bell (09:15–09:30)
    current_minutes = ist_now.hour * 60 + ist_now.minute
    is_opening_bell = 9 * 60 + 15 <= current_minutes < 9 * 60 + 30

    if abs_gap >= GAP_MODERATE_THRESHOLD and is_opening_bell:
        return {
            "gate": "NOT_ALLOWED",
            "label": "EXTREME_GAP",
            "gap_pct": round(gap_pct, 4),
            "direction": direction,
            "bonus": 0,
            "note": f"Extreme gap ({gap_pct:+.2f}%) — wait for gap-fill; blocked during opening bell",
        }

    if abs_gap >= GAP_FLAT_THRESHOLD:
        bias_dir = "BULLISH" if gap_pct > 0 else "BEARISH"
        return {
            "gate": "ALLOWED",
            "label": "MODERATE_GAP",
            "gap_pct": round(gap_pct, 4),
            "direction": direction,
            "bonus": GAP_CONFIDENCE_BONUS,
            "bias_direction": bias_dir,
            "note": f"Moderate gap ({gap_pct:+.2f}%) → +{GAP_CONFIDENCE_BONUS} confidence bonus, {bias_dir} tilt",
        }

    return {
        "gate": "ALLOWED",
        "label": "FLAT_OPEN",
        "gap_pct": round(gap_pct, 4),
        "direction": "FLAT",
        "bonus": 0,
        "note": f"Flat open ({gap_pct:+.2f}%) — no gap adjustment",
    }


# ─── FII Flow Check ─────────────────────────────────────────────────

def check_fii_flow(net_buy_crores: float) -> dict:
    """
    Evaluate FII daily flow impact.
    Returns: {bonus, direction, reason}
    """
    if abs(net_buy_crores) < FII_THRESHOLD_CRORES:
        return {
            "bonus": 0,
            "direction": "NEUTRAL",
            "reason": f"FII net ₹{net_buy_crores:,.0f} Cr — below ±{FII_THRESHOLD_CRORES} threshold, no adjustment",
        }

    if net_buy_crores > 0:
        return {
            "bonus": FII_CONFIDENCE_BONUS,
            "direction": "BULLISH",
            "reason": f"FII net buy ₹{net_buy_crores:,.0f} Cr → +{FII_CONFIDENCE_BONUS} bullish bonus",
        }
    else:
        return {
            "bonus": FII_CONFIDENCE_BONUS,
            "direction": "BEARISH",
            "reason": f"FII net sell ₹{abs(net_buy_crores):,.0f} Cr → +{FII_CONFIDENCE_BONUS} bearish confidence",
        }
