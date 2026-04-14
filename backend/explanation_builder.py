"""
Explanation Builder + Strategy Mapping (Step 8).

Produces:
  - Human-readable bullet-point explanation
  - Strategy recommendation based on bias
  - Risk level assessment
"""
from typing import List, Optional


# ─── STEP 8: Explanation Builder ─────────────────────────────────────

def build_explanation(context: dict) -> str:
    """
    Build a bullet-point explanation string from decision context.

    Args:
        context: dict with keys from the decision pipeline, e.g.:
            us_change, asia_change, gift_nifty_gap, above_vwap,
            fii_bias, pcr, vix_change, vix_elevated,
            no_trade_reasons, time_reason, gap_direction, ...

    Returns:
        Formatted multi-line bullet string.
    """
    bullets: List[str] = []

    # US markets
    us = context.get("us_change", 0)
    if us > 0:
        bullets.append(f"✅ US markets positive (+{us:.2f}%)")
    elif us < -1:
        bullets.append(f"🔴 US markets sharply negative ({us:.2f}%)")
    elif us < 0:
        bullets.append(f"🟡 US markets mildly negative ({us:.2f}%)")

    # Asia markets
    asia = context.get("asia_change", 0)
    if asia > 0:
        bullets.append(f"✅ Asian markets positive (+{asia:.2f}%)")
    elif asia < 0:
        bullets.append(f"🔴 Asian markets negative ({asia:.2f}%)")

    # GIFT Nifty gap
    gap = context.get("gift_nifty_gap", 0)
    if gap > 0.3:
        bullets.append(f"✅ GIFT Nifty gap up (+{gap:.2f}%)")
    elif gap < -0.3:
        bullets.append(f"🔴 GIFT Nifty gap down ({gap:.2f}%)")
    elif gap != 0:
        bullets.append(f"🟡 GIFT Nifty flat open ({gap:+.2f}%)")

    # VWAP
    above_vwap = context.get("above_vwap")
    if above_vwap is True:
        bullets.append("✅ Price above VWAP — bullish structure")
    elif above_vwap is False:
        bullets.append("🔴 Price below VWAP — bearish structure")

    # FII
    fii_bias = context.get("fii_bias")
    if fii_bias:
        fii_upper = fii_bias.upper()
        if fii_upper == "BUY":
            bullets.append("✅ FII buying confirmed")
        elif fii_upper == "SELL":
            bullets.append("🔴 FII selling pressure")

    # PCR
    pcr = context.get("pcr")
    if pcr is not None:
        if pcr > 1.1:
            bullets.append(f"✅ PCR {pcr:.2f} > 1.1 — bullish sentiment")
        elif pcr < 0.8:
            bullets.append(f"🔴 PCR {pcr:.2f} < 0.8 — bearish sentiment")
        else:
            bullets.append(f"🟡 PCR {pcr:.2f} — neutral range")

    # VIX
    vix_elevated = context.get("vix_elevated", False)
    vix_change = context.get("vix_change", 0)
    if vix_elevated:
        bullets.append(f"⚠️ VIX elevated (change: +{vix_change:.1f}%) — caution advised")
    elif vix_change > 0:
        bullets.append(f"🟡 VIX rising (+{vix_change:.1f}%) — monitor")

    # No-trade reasons
    no_trade_reasons = context.get("no_trade_reasons", [])
    if no_trade_reasons:
        bullets.append("🚫 NO-TRADE conditions triggered:")
        for r in no_trade_reasons:
            bullets.append(f"   → {r}")

    # Time filter
    time_reason = context.get("time_reason")
    if time_reason and not context.get("time_allowed", True):
        bullets.append(f"🕐 {time_reason}")

    # Conflicting signals
    if context.get("conflicting_signals", False):
        bullets.append("⚠️ Conflicting signals detected — reduced confidence")

    if not bullets:
        bullets.append("ℹ️ No significant signals detected")

    return "\n".join(bullets)


# ─── Strategy Mapping ────────────────────────────────────────────────

STRATEGY_MAP = {
    "BULLISH":  "BUY ON DIP ABOVE VWAP",
    "BEARISH":  "SELL ON RISE BELOW VWAP",
    "NEUTRAL":  "WAIT FOR CLEAR BREAKOUT",
    "NO_TRADE": "AVOID TRADING TODAY",
}


def get_strategy(bias: str) -> str:
    """Map bias to actionable strategy string."""
    return STRATEGY_MAP.get(bias.upper(), "WAIT FOR CLEAR BREAKOUT")


# ─── Risk Level ──────────────────────────────────────────────────────

def get_risk_level(confidence: int, vix_elevated: bool = False) -> str:
    """
    Determine risk level from confidence score and VIX state.

    - HIGH:   confidence < 40 or VIX elevated
    - MEDIUM: 40 ≤ confidence < 65
    - LOW:    confidence ≥ 65
    """
    if vix_elevated or confidence < 40:
        return "HIGH"
    if confidence < 65:
        return "MEDIUM"
    return "LOW"
