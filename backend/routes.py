"""
API Routes: REST endpoints for sentiment, indicators, and history.
"""
import logging
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from database import get_db
from models import DecisionLog
from cache import cache
from ingestion import get_cached_indicators, fetch_all_indicators
from scoring_engine import compute_decision

logger = logging.getLogger("routes")
router = APIRouter(prefix="/api/v1")


@router.get("/sentiment")
async def get_sentiment():
    """
    Get the latest sentiment decision.
    Returns: permission, bias, confidence, explanation, indicators.
    """
    # Check cache first
    cached = cache.get("latest_decision")
    if cached:
        return cached

    # No cached decision — compute fresh
    indicators = get_cached_indicators()

    # If no indicators cached, try fetching (first request after startup)
    if not indicators:
        try:
            indicators = fetch_all_indicators()
        except Exception as e:
            logger.error(f"Failed to fetch indicators on-demand: {e}")
            indicators = []

    decision = compute_decision(indicators=indicators)
    return decision


@router.get("/indicators")
async def get_indicators():
    """
    Get current snapshot of all tracked indicators.
    """
    indicators = get_cached_indicators()
    if not indicators:
        try:
            indicators = fetch_all_indicators()
        except Exception as e:
            logger.error(f"Failed to fetch indicators: {e}")
            indicators = []

    return {
        "capturedAt": datetime.now(timezone.utc).isoformat(),
        "indicators": indicators,
    }


@router.get("/history")
async def get_history(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """
    Get decision history for backtesting.
    """
    decisions = (
        db.query(DecisionLog)
        .order_by(DecisionLog.evaluated_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    total = db.query(DecisionLog).count()

    return {
        "count": total,
        "decisions": [
            {
                "id": d.id,
                "permission": d.permission,
                "bias": d.bias,
                "confidence": d.confidence,
                "session_window": d.session_window,
                "raw_score": d.raw_score,
                "adjusted_score": d.adjusted_score,
                "gap_label": d.gap_label,
                "gap_pct": d.gap_pct,
                "india_vix": d.india_vix,
                "cboe_vix": d.cboe_vix,
                "explanation": d.explanation,
                "evaluated_at": d.evaluated_at.isoformat() if d.evaluated_at else "",
            }
            for d in decisions
        ],
    }


@router.post("/refresh")
async def force_refresh():
    """Force a data refresh and new decision computation."""
    try:
        indicators = fetch_all_indicators()
        decision = compute_decision(indicators=indicators)
        return {"status": "ok", "decision": decision}
    except Exception as e:
        logger.error(f"Force refresh failed: {e}")
        return {"status": "error", "message": str(e)}


# ═══════════════════════════════════════════════════════════════════════
# NEW: Intraday Decision Endpoint (8-step rule engine)
# ═══════════════════════════════════════════════════════════════════════

from scoring_engine import compute_intraday_decision


@router.get("/intraday-decision")
async def get_intraday_decision(
    above_vwap: Optional[bool] = Query(default=None, description="Is price above VWAP?"),
    fii_bias: Optional[str] = Query(default=None, description="FII bias: BUY or SELL"),
    pcr: Optional[float] = Query(default=None, description="Put-Call Ratio"),
):
    """
    Enhanced intraday decision with full rule engine.

    Returns: trade_allowed, bias, confidence, strategy, risk_level,
             no_trade_reasons, explanation.

    Optional query params allow injecting real-time VWAP/FII/PCR data.
    """
    # Check cache first
    cached = cache.get("latest_intraday_decision")
    if cached and above_vwap is None and fii_bias is None and pcr is None:
        return cached

    indicators = get_cached_indicators()
    if not indicators:
        try:
            indicators = fetch_all_indicators()
        except Exception as e:
            logger.error(f"Failed to fetch indicators for intraday decision: {e}")
            indicators = []

    decision = compute_intraday_decision(
        indicators=indicators,
        above_vwap=above_vwap,
        fii_bias=fii_bias,
        pcr=pcr,
    )
    return decision

