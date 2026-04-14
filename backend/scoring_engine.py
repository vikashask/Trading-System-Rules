"""
Scoring Engine: Orchestrates the full 8-step decision pipeline.
Produces trade permission, bias, confidence score, and human-readable explanation.
"""
import logging
from datetime import datetime, timezone, timedelta
from typing import List, Optional

from config import (
    BIAS_BULLISH_THRESHOLD, BIAS_BEARISH_THRESHOLD,
    INDICATORS, INDICATOR_MAP,
)
from rules_engine import check_time_gate, check_volatility, evaluate_gap, check_fii_flow, IST
from ingestion import get_cached_indicators
from cache import cache
from database import SessionLocal
from models import DecisionLog

logger = logging.getLogger("scoring")


def compute_decision(
    indicators: Optional[List[dict]] = None,
    fii_net_crores: float = 0.0,
    nifty_open: Optional[float] = None,
    nifty_prev_close: Optional[float] = None,
    ist_now: Optional[datetime] = None,
) -> dict:
    """
    Full 8-step decision pipeline.

    Args:
        indicators: List of indicator snapshot dicts (from cache/ingestion).
        fii_net_crores: Previous day FII net flow in crores.
        nifty_open: Today's Nifty opening price (for gap logic).
        nifty_prev_close: Yesterday's Nifty close (for gap logic).
        ist_now: Override current IST time (for testing).

    Returns:
        Complete decision dict with permission, bias, confidence, explanation.
    """
    if ist_now is None:
        ist_now = datetime.now(IST)

    if indicators is None:
        indicators = get_cached_indicators()

    rules_fired = []
    caveats = []
    dominant_factors = []

    # ─── Step 1: Time-Window Gate ────────────────────────────────────
    time_gate = check_time_gate(ist_now)
    rules_fired.append({
        "rule": "TIME_WINDOW_GATE",
        "result": "PASS" if time_gate["permission"] == "ALLOWED" else "BLOCKED",
        "detail": time_gate["reason"],
    })

    if time_gate["permission"] == "NOT_ALLOWED":
        return _build_blocked_response(
            time_gate, ist_now, indicators, rules_fired, caveats,
            reason=time_gate["reason"]
        )

    session_window = time_gate["window_name"]
    session_multiplier = time_gate["multiplier"]

    # ─── Step 2: Volatility Filter ──────────────────────────────────
    # Find VIX values from indicators
    cboe_vix_level = _find_indicator_price(indicators, "^VIX", default=18.0)
    # Use real India VIX if available, otherwise estimate from CBOE
    india_vix_level = _find_indicator_price(indicators, "INDIAVIX", default=0.0)
    if india_vix_level <= 0:
        india_vix_level = cboe_vix_level * 1.1  # fallback proxy

    vol_result = check_volatility(india_vix_level, cboe_vix_level)
    rules_fired.append({
        "rule": "VOLATILITY_FILTER",
        "result": "PASS" if vol_result["permission"] == "ALLOWED" else "BLOCKED",
        "detail": vol_result["reason"],
    })

    if vol_result["permission"] == "NOT_ALLOWED":
        return _build_blocked_response(
            time_gate, ist_now, indicators, rules_fired, caveats,
            reason=vol_result["reason"]
        )

    confidence_penalty = vol_result["confidence_penalty"]
    if confidence_penalty > 0:
        caveats.append(f"India VIX caution: -{confidence_penalty} confidence penalty applied")

    # ─── Step 3: Gap Logic ──────────────────────────────────────────
    # Use Nifty data from indicators if not provided
    if nifty_open is None or nifty_prev_close is None:
        nifty_data = _find_indicator(indicators, "^NSEI")
        if nifty_data:
            nifty_open = nifty_data.get("price", 0)
            nifty_prev_close = nifty_data.get("prev_close", 0)
        else:
            nifty_open = 0
            nifty_prev_close = 0

    gap_result = evaluate_gap(nifty_open, nifty_prev_close, ist_now)
    rules_fired.append({
        "rule": "GAP_LOGIC",
        "result": gap_result["label"],
        "detail": gap_result["note"],
    })

    if gap_result["gate"] == "NOT_ALLOWED":
        return _build_blocked_response(
            time_gate, ist_now, indicators, rules_fired, caveats,
            reason=gap_result["note"],
            gap=gap_result,
        )

    gap_bonus = gap_result["bonus"]

    # ─── Step 4: Signal Computation (already in indicator data) ─────
    # Indicators already have signal_score from ingestion

    # ─── Step 5: Weighted Aggregation ────────────────────────────────
    raw_score = 0.0
    indicator_breakdown = []

    for ind in indicators:
        signal = ind.get("signal_score", 0.0)
        weight = ind.get("weight", 0.0)
        contribution = signal * weight
        raw_score += contribution

        indicator_breakdown.append({
            "symbol": ind["symbol"],
            "name": ind["name"],
            "category": ind.get("category", ""),
            "price": ind.get("price", 0),
            "pct_change": ind.get("pct_change", 0),
            "signal": round(signal, 4),
            "weight": weight,
            "contribution": round(contribution, 4),
            "is_stale": ind.get("is_stale", False),
        })

    raw_score = max(-1.0, min(1.0, raw_score))

    # ─── Step 6: Session Multiplier ──────────────────────────────────
    adjusted_score = raw_score * session_multiplier
    if session_multiplier < 1.0:
        caveats.append(f"{session_window} multiplier applied (×{session_multiplier})")

    # ─── Step 7: Confidence Score + Bias ─────────────────────────────
    confidence = round(abs(adjusted_score) * 100)

    # Apply bonuses/penalties
    confidence += gap_bonus
    confidence -= confidence_penalty

    # FII overlay
    fii_result = check_fii_flow(fii_net_crores)
    confidence += fii_result["bonus"]
    if fii_result["bonus"] > 0:
        rules_fired.append({
            "rule": "FII_FLOW",
            "result": fii_result["direction"],
            "detail": fii_result["reason"],
        })
    else:
        caveats.append(fii_result["reason"])

    confidence = max(0, min(100, confidence))

    # Determine bias
    if adjusted_score > BIAS_BULLISH_THRESHOLD:
        bias = "BULLISH"
    elif adjusted_score < BIAS_BEARISH_THRESHOLD:
        bias = "BEARISH"
    else:
        bias = "NEUTRAL"

    # ─── Step 8: Build Explanation ───────────────────────────────────
    # Sort by |contribution| descending for dominant factors
    sorted_indicators = sorted(
        indicator_breakdown,
        key=lambda x: abs(x["contribution"]),
        reverse=True,
    )
    dominant_factors = sorted_indicators[:3]

    # Stale data caveat
    stale_count = sum(1 for ind in indicators if ind.get("is_stale"))
    if stale_count > 0:
        caveats.append(f"{stale_count} indicator(s) using stale data")
    if stale_count == len(indicators):
        caveats.append("⚠️ ALL indicators stale — confidence may be unreliable")

    explanation = {
        "summary": f"{bias} bias at {confidence}% confidence.",
        "dominantFactors": [
            {
                "indicator": f["name"],
                "pctChange": f["pct_change"],
                "weight": f["weight"],
                "signal": f["signal"],
                "contribution": f["contribution"],
            }
            for f in dominant_factors
        ],
        "rulesFired": rules_fired,
        "indicatorBreakdown": indicator_breakdown,
        "caveats": caveats,
    }

    decision = {
        "timestamp": ist_now.isoformat(),
        "sessionWindow": session_window,
        "permission": "ALLOWED",
        "bias": bias,
        "confidence": confidence,
        "rawScore": round(raw_score, 4),
        "adjustedScore": round(adjusted_score, 4),
        "gap": {
            "label": gap_result["label"],
            "pct": gap_result["gap_pct"],
            "direction": gap_result.get("direction", "FLAT"),
        },
        "volatility": {
            "indiaVix": round(india_vix_level, 2),
            "cboeVix": round(cboe_vix_level, 2),
            "penalty": confidence_penalty,
        },
        "explanation": explanation,
        "indicators": indicator_breakdown,
    }

    # Persist decision
    _persist_decision(decision)

    # Cache latest
    cache.set("latest_decision", decision, ttl=120)

    return decision


def _find_indicator_price(indicators: List[dict], symbol: str, default: float = 0.0) -> float:
    """Find an indicator's current price by symbol."""
    for ind in indicators:
        if ind["symbol"] == symbol:
            return ind.get("price", default)
    return default


def _find_indicator(indicators: List[dict], symbol: str) -> Optional[dict]:
    """Find an indicator dict by symbol."""
    for ind in indicators:
        if ind["symbol"] == symbol:
            return ind
    return None


def _build_blocked_response(
    time_gate: dict,
    ist_now: datetime,
    indicators: List[dict],
    rules_fired: List[dict],
    caveats: List[str],
    reason: str,
    gap: Optional[dict] = None,
) -> dict:
    """Build a NOT_ALLOWED response with explanation."""
    indicator_breakdown = [
        {
            "symbol": ind["symbol"],
            "name": ind["name"],
            "category": ind.get("category", ""),
            "price": ind.get("price", 0),
            "pct_change": ind.get("pct_change", 0),
            "signal": ind.get("signal_score", 0),
            "weight": ind.get("weight", 0),
            "contribution": round(ind.get("signal_score", 0) * ind.get("weight", 0), 4),
            "is_stale": ind.get("is_stale", False),
        }
        for ind in indicators
    ]

    decision = {
        "timestamp": ist_now.isoformat(),
        "sessionWindow": time_gate.get("window_name", "UNKNOWN"),
        "permission": "NOT_ALLOWED",
        "bias": "NEUTRAL",
        "confidence": 0,
        "rawScore": 0.0,
        "adjustedScore": 0.0,
        "gap": {
            "label": gap["label"] if gap else "N/A",
            "pct": gap["gap_pct"] if gap else 0.0,
            "direction": gap.get("direction", "FLAT") if gap else "FLAT",
        },
        "volatility": {
            "indiaVix": 0.0,
            "cboeVix": 0.0,
            "penalty": 0,
        },
        "explanation": {
            "summary": f"Trading NOT ALLOWED — {reason}",
            "dominantFactors": [],
            "rulesFired": rules_fired,
            "indicatorBreakdown": indicator_breakdown,
            "caveats": caveats,
        },
        "indicators": indicator_breakdown,
    }

    _persist_decision(decision)
    cache.set("latest_decision", decision, ttl=120)

    return decision


def _persist_decision(decision: dict) -> None:
    """Write decision to the decision_log table."""
    try:
        db = SessionLocal()
        record = DecisionLog(
            permission=decision["permission"],
            bias=decision["bias"],
            confidence=decision["confidence"],
            raw_score=decision["rawScore"],
            adjusted_score=decision["adjustedScore"],
            session_window=decision["sessionWindow"],
            gap_label=decision["gap"]["label"],
            gap_pct=decision["gap"]["pct"],
            india_vix=decision["volatility"]["indiaVix"],
            cboe_vix=decision["volatility"]["cboeVix"],
            explanation=decision["explanation"],
        )
        db.add(record)
        db.commit()
    except Exception as e:
        logger.error(f"Failed to persist decision: {e}")
        db.rollback()
    finally:
        db.close()


# ═══════════════════════════════════════════════════════════════════════
# NEW: Intraday Decision Pipeline (User's 8-step rule engine)
# ═══════════════════════════════════════════════════════════════════════

from intraday_filters import (
    check_no_trade_filter, check_time_filter,
    check_vwap, check_fii_pcr,
)
from explanation_builder import build_explanation, get_strategy, get_risk_level


def compute_intraday_decision(
    indicators: Optional[List[dict]] = None,
    above_vwap: Optional[bool] = None,
    fii_bias: Optional[str] = None,
    pcr: Optional[float] = None,
    ist_now: Optional[datetime] = None,
) -> dict:
    """
    Enhanced intraday decision pipeline — user's 8-step rule engine.

    Steps:
      1. No-trade filter (2-of-4 condition gate)
      2. Time filter (custom blocked windows)
      3. Gap logic (directional scoring)
      4. VWAP logic
      5. FII + PCR confirmation
      6. Scoring engine (base 50, +10 aligned, -15 VIX, -10 conflict)
      7. Final decision logic
      8. Explanation builder

    Returns the new structured format:
        trade_allowed, bias, confidence, strategy, risk_level,
        no_trade_reasons, explanation
    """
    if ist_now is None:
        ist_now = datetime.now(IST)

    if indicators is None:
        indicators = get_cached_indicators()

    rules_fired = []
    bullish_score = 0
    bearish_score = 0

    # ─── Extract key values from indicators ──────────────────────────
    us_change = _get_avg_change(indicators, ["^GSPC", "^IXIC", "^DJI"])
    asia_change = _get_avg_change(indicators, ["^N225", "^HSI"])
    cboe_vix_level = _find_indicator_price(indicators, "^VIX", default=18.0)
    # Use real India VIX if available
    india_vix_level = _find_indicator_price(indicators, "INDIAVIX", default=0.0)
    if india_vix_level <= 0:
        india_vix_level = cboe_vix_level * 1.1  # fallback proxy

    nifty_data = _find_indicator(indicators, "^NSEI")
    gift_nifty_gap = 0.0
    if nifty_data:
        nifty_price = nifty_data.get("price", 0)
        nifty_prev = nifty_data.get("prev_close", 0)
        if nifty_prev > 0:
            gift_nifty_gap = ((nifty_price - nifty_prev) / nifty_prev) * 100

    vix_data = _find_indicator(indicators, "INDIAVIX") or _find_indicator(indicators, "^VIX")
    vix_change = abs(vix_data.get("pct_change", 0)) if vix_data else 0.0
    vix_elevated = india_vix_level > 18  # Use India VIX threshold

    # Auto-fetch PCR from cache if not provided
    if pcr is None:
        cached_pcr = cache.get("nifty_pcr")
        if cached_pcr and isinstance(cached_pcr, dict):
            pcr = cached_pcr.get("pcr")

    # ─── STEP 1: No-Trade Filter ─────────────────────────────────────
    no_trade = check_no_trade_filter(us_change, asia_change, vix_change, gift_nifty_gap)
    rules_fired.append({
        "rule": "NO_TRADE_FILTER",
        "result": "BLOCKED" if no_trade["no_trade"] else "PASS",
        "detail": f"{no_trade['conditions_met']}/4 conditions met"
                  + (f": {'; '.join(no_trade['reasons'])}" if no_trade["reasons"] else ""),
    })

    # ─── STEP 2: Time Filter ─────────────────────────────────────────
    time_filter = check_time_filter(ist_now)
    rules_fired.append({
        "rule": "TIME_FILTER",
        "result": "PASS" if time_filter["trade_allowed"] else "BLOCKED",
        "detail": time_filter["reason"],
    })

    # ─── STEP 3: Gap Logic — Directional Scoring ─────────────────────
    gap_direction = "UP" if gift_nifty_gap > 0 else ("DOWN" if gift_nifty_gap < 0 else "FLAT")

    if gift_nifty_gap > 0.3 and us_change > 0:
        bullish_score += 1
        rules_fired.append({
            "rule": "GAP_LOGIC", "result": "BULLISH",
            "detail": f"Gap up ({gift_nifty_gap:+.2f}%) + US positive → bullish +1",
        })
    elif gift_nifty_gap < -0.3 and us_change < 0:
        bearish_score += 1
        rules_fired.append({
            "rule": "GAP_LOGIC", "result": "BEARISH",
            "detail": f"Gap down ({gift_nifty_gap:+.2f}%) + US negative → bearish +1",
        })
    else:
        rules_fired.append({
            "rule": "GAP_LOGIC", "result": "NEUTRAL",
            "detail": f"Gap {gift_nifty_gap:+.2f}%, US {us_change:+.2f}% — no directional alignment",
        })

    # ─── STEP 4: VWAP ────────────────────────────────────────────────
    vwap_result = check_vwap(above_vwap)
    bullish_score += vwap_result["bullish_score"]
    bearish_score += vwap_result["bearish_score"]
    rules_fired.append({
        "rule": "VWAP_LOGIC",
        "result": ("BULLISH" if vwap_result["bullish_score"] > 0 else
                   "BEARISH" if vwap_result["bearish_score"] > 0 else "SKIPPED"),
        "detail": vwap_result["reason"],
    })

    # ─── STEP 5: FII + PCR ───────────────────────────────────────────
    fii_pcr_result = check_fii_pcr(fii_bias, pcr)
    bullish_score += fii_pcr_result["bullish_score"]
    bearish_score += fii_pcr_result["bearish_score"]
    rules_fired.append({
        "rule": "FII_PCR_CONFIRMATION",
        "result": ("BULLISH" if fii_pcr_result["bullish_score"] > 0 else
                   "BEARISH" if fii_pcr_result["bearish_score"] > 0 else "SKIPPED"),
        "detail": fii_pcr_result["reason"],
    })

    # ─── STEP 6: Scoring Engine (base 50) ────────────────────────────
    confidence = 50
    confidence += max(bullish_score, bearish_score) * 10   # +10 per aligned condition

    if vix_elevated:
        confidence -= 15
        rules_fired.append({
            "rule": "VIX_PENALTY", "result": "PENALTY",
            "detail": f"VIX elevated at {cboe_vix_level:.1f} → -15 confidence",
        })

    conflicting = bullish_score > 0 and bearish_score > 0
    if conflicting:
        confidence -= 10
        rules_fired.append({
            "rule": "CONFLICT_PENALTY", "result": "PENALTY",
            "detail": f"Conflicting signals (bull: {bullish_score}, bear: {bearish_score}) → -10",
        })

    confidence = max(0, min(100, confidence))

    # ─── STEP 7: Final Decision ──────────────────────────────────────
    if no_trade["no_trade"]:
        trade_allowed = False
        bias = "NO_TRADE"
    elif not time_filter["trade_allowed"]:
        trade_allowed = False
        bias = "NO_TRADE"
    else:
        if bullish_score > bearish_score:
            bias = "BULLISH"
        elif bearish_score > bullish_score:
            bias = "BEARISH"
        else:
            bias = "NEUTRAL"
        trade_allowed = confidence >= 60

    # ─── STEP 8: Explanation ─────────────────────────────────────────
    explanation_context = {
        "us_change": us_change,
        "asia_change": asia_change,
        "gift_nifty_gap": gift_nifty_gap,
        "above_vwap": above_vwap,
        "fii_bias": fii_bias,
        "pcr": pcr,
        "vix_change": vix_change,
        "vix_elevated": vix_elevated,
        "no_trade_reasons": no_trade["reasons"] if no_trade["no_trade"] else [],
        "time_allowed": time_filter["trade_allowed"],
        "time_reason": time_filter["reason"],
        "gap_direction": gap_direction,
        "conflicting_signals": conflicting,
    }

    explanation_text = build_explanation(explanation_context)
    strategy = get_strategy(bias)
    risk_level = get_risk_level(confidence, vix_elevated)

    # Build indicator breakdown for compatibility
    indicator_breakdown = [
        {
            "symbol": ind["symbol"],
            "name": ind["name"],
            "category": ind.get("category", ""),
            "price": ind.get("price", 0),
            "pct_change": ind.get("pct_change", 0),
            "signal": ind.get("signal_score", 0),
            "weight": ind.get("weight", 0),
            "contribution": round(ind.get("signal_score", 0) * ind.get("weight", 0), 4),
            "is_stale": ind.get("is_stale", False),
        }
        for ind in indicators
    ]

    decision = {
        "timestamp": ist_now.isoformat(),
        "sessionWindow": time_filter["reason"],
        # ─── Primary response (user's format) ────
        "trade_allowed": trade_allowed,
        "bias": bias,
        "confidence": confidence,
        "strategy": strategy,
        "risk_level": risk_level,
        "no_trade_reasons": no_trade["reasons"] if no_trade["no_trade"] else [],
        "explanation": explanation_text,
        # ─── Scoring detail ──────────────────────
        "bullish_score": bullish_score,
        "bearish_score": bearish_score,
        # ─── Backward-compatible fields ──────────
        "permission": "ALLOWED" if trade_allowed else "NOT_ALLOWED",
        "rawScore": round(bullish_score - bearish_score, 4),
        "adjustedScore": round(
            (bullish_score - bearish_score) / max(bullish_score + bearish_score, 1), 4
        ),
        "gap": {
            "label": ("GAP_UP" if gift_nifty_gap > 0.3
                      else "GAP_DOWN" if gift_nifty_gap < -0.3
                      else "FLAT"),
            "pct": round(gift_nifty_gap, 4),
            "direction": gap_direction,
        },
        "volatility": {
            "indiaVix": round(india_vix_level, 2),
            "cboeVix": round(cboe_vix_level, 2),
            "penalty": 15 if vix_elevated else 0,
        },
        "rules_fired": rules_fired,
        "indicators": indicator_breakdown,
    }

    _persist_decision(decision)
    cache.set("latest_intraday_decision", decision, ttl=120)

    return decision


def _get_avg_change(indicators: List[dict], symbols: List[str]) -> float:
    """Average pct_change across a group of indicator symbols."""
    values = [ind.get("pct_change", 0.0) for ind in indicators if ind["symbol"] in symbols]
    return sum(values) / len(values) if values else 0.0
