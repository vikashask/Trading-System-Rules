"""
Intraday Filters Module — Steps 1, 2, 4, 5 of the rule engine.

Provides:
  - No-trade filter (multi-condition risk gate)
  - Time filter (custom blocked windows)
  - VWAP validation
  - FII + PCR confirmation
"""
from datetime import datetime, timezone, timedelta
from typing import Optional, List

IST = timezone(timedelta(hours=5, minutes=30))


# ─── STEP 1: No-Trade Filter ────────────────────────────────────────

def check_no_trade_filter(
    us_change: float,
    asia_change: float,
    vix_change: float,
    gift_nifty_gap: float,
) -> dict:
    """
    If any 2 of the 4 conditions are true → no_trade = True.

    Conditions:
      1. us_change < -1   (US markets fell > 1%)
      2. asia_change < 0  (Asian markets negative)
      3. vix_change > 8   (VIX spiked > 8%)
      4. |gift_nifty_gap| > 1  (GIFT Nifty gap > 1%)

    Returns:
        {"no_trade": bool, "reasons": list[str]}
    """
    reasons: List[str] = []

    if us_change < -1:
        reasons.append(f"US markets fell {us_change:.2f}% (threshold: -1%)")

    if asia_change < 0:
        reasons.append(f"Asian markets negative at {asia_change:.2f}%")

    if vix_change > 8:
        reasons.append(f"VIX spiked {vix_change:.2f}% (threshold: +8%)")

    if abs(gift_nifty_gap) > 1:
        direction = "up" if gift_nifty_gap > 0 else "down"
        reasons.append(f"GIFT Nifty gap {direction} {gift_nifty_gap:+.2f}% (threshold: ±1%)")

    no_trade = len(reasons) >= 2

    return {
        "no_trade": no_trade,
        "reasons": reasons,
        "conditions_met": len(reasons),
    }


# ─── STEP 2: Time Filter ────────────────────────────────────────────

def check_time_filter(ist_now: Optional[datetime] = None) -> dict:
    """
    Block trading during specific windows:
      - 09:15–09:30 (opening volatility)
      - 11:30–13:30 (lunch lull / low volume)
      - After 14:45  (close proximity)

    Returns:
        {"trade_allowed": bool, "bias": str, "reason": str}
    """
    if ist_now is None:
        ist_now = datetime.now(IST)

    h, m = ist_now.hour, ist_now.minute
    current_minutes = h * 60 + m

    # Before market open
    if current_minutes < 9 * 60 + 15:
        return {
            "trade_allowed": False,
            "bias": "NO_TRADE",
            "reason": "Market not yet open",
        }

    # 09:15–09:30 — opening volatility block
    if 9 * 60 + 15 <= current_minutes < 9 * 60 + 30:
        return {
            "trade_allowed": False,
            "bias": "NO_TRADE",
            "reason": "Opening 15-min volatility window (09:15–09:30)",
        }

    # 11:30–13:30 — lunch lull block
    if 11 * 60 + 30 <= current_minutes < 13 * 60 + 30:
        return {
            "trade_allowed": False,
            "bias": "NO_TRADE",
            "reason": "Lunch lull / low volume window (11:30–13:30)",
        }

    # After 14:45 — close proximity
    if current_minutes >= 14 * 60 + 45:
        return {
            "trade_allowed": False,
            "bias": "NO_TRADE",
            "reason": "Close proximity — no new entries after 14:45",
        }

    # Active trading windows: 09:30–11:30 and 13:30–14:45
    return {
        "trade_allowed": True,
        "bias": None,
        "reason": "Active trading window",
    }


# ─── STEP 4: VWAP Logic ─────────────────────────────────────────────

def check_vwap(above_vwap: Optional[bool]) -> dict:
    """
    VWAP-based directional scoring.

    Args:
        above_vwap: True if price is above VWAP, False if below, None if unknown.

    Returns:
        {"bullish_score": int, "bearish_score": int, "reason": str}
    """
    if above_vwap is None:
        return {
            "bullish_score": 0,
            "bearish_score": 0,
            "reason": "VWAP data not provided — skipped",
        }

    if above_vwap:
        return {
            "bullish_score": 1,
            "bearish_score": 0,
            "reason": "Price above VWAP → bullish +1",
        }
    else:
        return {
            "bullish_score": 0,
            "bearish_score": 1,
            "reason": "Price below VWAP → bearish +1",
        }


# ─── STEP 5: FII + PCR Confirmation ─────────────────────────────────

def check_fii_pcr(
    fii_bias: Optional[str] = None,
    pcr: Optional[float] = None,
) -> dict:
    """
    Combine FII flow direction with Put-Call Ratio for confirmation.

    Rules:
      - fii_bias == "BUY"  and pcr > 1.1 → bullish +1
      - fii_bias == "SELL" and pcr < 0.8 → bearish +1

    Returns:
        {"bullish_score": int, "bearish_score": int, "reason": str}
    """
    if fii_bias is None or pcr is None:
        return {
            "bullish_score": 0,
            "bearish_score": 0,
            "reason": "FII/PCR data not provided — skipped",
        }

    fii_upper = fii_bias.upper() if isinstance(fii_bias, str) else ""

    if fii_upper == "BUY" and pcr > 1.1:
        return {
            "bullish_score": 1,
            "bearish_score": 0,
            "reason": f"FII buying + PCR {pcr:.2f} > 1.1 → bullish confirmation",
        }

    if fii_upper == "SELL" and pcr < 0.8:
        return {
            "bullish_score": 0,
            "bearish_score": 1,
            "reason": f"FII selling + PCR {pcr:.2f} < 0.8 → bearish confirmation",
        }

    return {
        "bullish_score": 0,
        "bearish_score": 0,
        "reason": f"FII {fii_upper} + PCR {pcr:.2f} — no clear confirmation",
    }
