"""
Data Ingestion Service: fetches global indicator data via yfinance + NSE direct,
normalizes to % change and signal scores, stores in cache + DB.
Falls back to realistic demo data if sources are unavailable.
"""
import logging
import random
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional

try:
    import yfinance as yf
    YFINANCE_AVAILABLE = True
except ImportError:
    YFINANCE_AVAILABLE = False

from config import INDICATORS, IndicatorConfig, VIX_NEUTRAL_LEVEL, VIX_RANGE
from cache import cache
from database import SessionLocal
from models import IndicatorSnapshot
from nse_data import get_nse_fetcher

logger = logging.getLogger("ingestion")

# Track consecutive failures per symbol
_failure_counts: Dict[str, int] = {}

# ─── Demo Data (realistic base prices for when sources are unavailable) ────
DEMO_BASE_PRICES = {
    "^GSPC":    5280.00,
    "^IXIC":    16750.00,
    "^DJI":     39200.00,
    "^N225":    38500.00,
    "^HSI":     17200.00,
    "^NSEI":    22400.00,
    "^BSESN":   73500.00,
    "CL=F":     78.50,
    "BZ=F":     82.30,
    "DX-Y.NYB": 104.20,
    "INR=X":    83.15,
    "^TNX":     4.28,
    "^VIX":     16.50,
    "INDIAVIX": 14.20,
}


def _compute_signal(pct_change: float, config: IndicatorConfig) -> float:
    """Normalize % change to signal score in [-1.0, +1.0]."""
    if config.is_inverted:
        return max(-1.0, min(1.0, pct_change))
    return max(-1.0, min(1.0, pct_change / config.threshold))


def _compute_vix_signal(vix_level: float) -> float:
    """VIX-specific signal: low VIX = bullish, high VIX = bearish."""
    signal = (VIX_NEUTRAL_LEVEL - vix_level) / VIX_RANGE
    return max(-1.0, min(1.0, signal))


def _compute_india_vix_signal(vix_level: float) -> float:
    """India VIX signal: neutral at 14, range 7."""
    INDIA_VIX_NEUTRAL = 14.0
    INDIA_VIX_RANGE = 7.0
    signal = (INDIA_VIX_NEUTRAL - vix_level) / INDIA_VIX_RANGE
    return max(-1.0, min(1.0, signal))


def _generate_demo_indicator(config: IndicatorConfig) -> dict:
    """Generate realistic demo data for one indicator."""
    base_price = DEMO_BASE_PRICES.get(config.symbol, 100.0)

    # Generate a realistic % change (mostly small moves, occasionally larger)
    pct_change = random.gauss(0.15, 0.8)  # slight bullish bias, realistic vol
    pct_change = max(-3.0, min(3.0, pct_change))

    prev_close = base_price
    current_price = base_price * (1 + pct_change / 100)

    if config.is_inverted:
        # For VIX variants, generate a level around their typical range
        if config.symbol == "INDIAVIX":
            current_price = max(8, min(30, base_price + random.gauss(0, 1.5)))
        else:
            current_price = max(10, min(35, base_price + random.gauss(0, 2)))
        prev_close = base_price
        pct_change = ((current_price - prev_close) / prev_close) * 100

        if config.symbol == "INDIAVIX":
            signal = _compute_india_vix_signal(current_price)
        else:
            signal = _compute_vix_signal(current_price)
    else:
        signal = _compute_signal(pct_change, config)

    return {
        "symbol": config.symbol,
        "name": config.name,
        "category": config.category,
        "price": round(current_price, 4),
        "prev_close": round(prev_close, 4),
        "pct_change": round(pct_change, 4),
        "signal_score": round(signal, 4),
        "weight": config.weight,
        "is_stale": False,
        "source": "DEMO",
        "captured_at": datetime.now(timezone.utc).isoformat(),
    }


# ─── NSE Direct Fetcher ─────────────────────────────────────────────

def _fetch_nse_indicator(config: IndicatorConfig, nse_bulk_data: Dict) -> Optional[dict]:
    """
    Fetch an NSE-sourced indicator using pre-fetched bulk data.

    Args:
        config: The indicator config
        nse_bulk_data: Result from NSEDataFetcher.fetch_all_nse_data()
    """
    raw = None

    if config.symbol == "^NSEI":
        raw = nse_bulk_data.get("NIFTY50")
    elif config.symbol == "^BSESN":
        raw = nse_bulk_data.get("SENSEX")
    elif config.symbol == "INDIAVIX":
        raw = nse_bulk_data.get("INDIAVIX")

    if raw is None:
        logger.warning(f"NSE data not available for {config.symbol}")
        _failure_counts[config.symbol] = _failure_counts.get(config.symbol, 0) + 1
        return None

    try:
        current_price = raw["price"]
        prev_close = raw["prev_close"]

        if prev_close == 0:
            pct_change = 0.0
        else:
            pct_change = ((current_price - prev_close) / prev_close) * 100

        # Signal computation
        if config.is_inverted:
            if config.symbol == "INDIAVIX":
                signal = _compute_india_vix_signal(current_price)
            else:
                signal = _compute_vix_signal(current_price)
        else:
            signal = _compute_signal(pct_change, config)

        # Reset failure count
        _failure_counts[config.symbol] = 0

        return {
            "symbol": config.symbol,
            "name": config.name,
            "category": config.category,
            "price": round(current_price, 4),
            "prev_close": round(prev_close, 4),
            "open": round(raw.get("open", current_price), 4),
            "pct_change": round(pct_change, 4),
            "signal_score": round(signal, 4),
            "weight": config.weight,
            "is_stale": False,
            "source": "NSE",
            "captured_at": datetime.now(timezone.utc).isoformat(),
        }
    except Exception as e:
        logger.error(f"Failed to process NSE data for {config.symbol}: {e}")
        _failure_counts[config.symbol] = _failure_counts.get(config.symbol, 0) + 1
        return None


# ─── yfinance Fetcher (with session fix) ─────────────────────────────

def _fetch_yfinance_indicator(config: IndicatorConfig) -> Optional[dict]:
    """Fetch a single indicator via yfinance."""
    if not YFINANCE_AVAILABLE:
        return None

    try:
        ticker = yf.Ticker(config.symbol)
        hist = ticker.history(period="2d")

        if hist.empty or len(hist) < 1:
            logger.warning(f"No data for {config.symbol}")
            _failure_counts[config.symbol] = _failure_counts.get(config.symbol, 0) + 1
            return None

        current_price = float(hist["Close"].iloc[-1])

        if len(hist) >= 2:
            prev_close = float(hist["Close"].iloc[-2])
        else:
            prev_close = current_price

        if prev_close == 0:
            pct_change = 0.0
        else:
            pct_change = ((current_price - prev_close) / prev_close) * 100

        # Signal computation
        if config.is_inverted:
            signal = _compute_vix_signal(current_price)
        else:
            signal = _compute_signal(pct_change, config)

        # Reset failure count on success
        _failure_counts[config.symbol] = 0

        return {
            "symbol": config.symbol,
            "name": config.name,
            "category": config.category,
            "price": round(current_price, 4),
            "prev_close": round(prev_close, 4),
            "pct_change": round(pct_change, 4),
            "signal_score": round(signal, 4),
            "weight": config.weight,
            "is_stale": False,
            "source": "YFINANCE",
            "captured_at": datetime.now(timezone.utc).isoformat(),
        }

    except Exception as e:
        logger.error(f"Failed to fetch {config.symbol}: {e}")
        _failure_counts[config.symbol] = _failure_counts.get(config.symbol, 0) + 1
        return None


# ─── Unified Fetch ───────────────────────────────────────────────────

def fetch_single_indicator(
    config: IndicatorConfig,
    nse_bulk_data: Optional[Dict] = None,
) -> Optional[dict]:
    """
    Fetch a single indicator from the appropriate source.
    Routes to NSE direct API or yfinance based on config.source.
    """
    if config.source == "NSE":
        if nse_bulk_data is not None:
            return _fetch_nse_indicator(config, nse_bulk_data)
        else:
            # Fetch NSE data on-demand (less efficient than bulk)
            fetcher = get_nse_fetcher()
            bulk = fetcher.fetch_all_nse_data()
            return _fetch_nse_indicator(config, bulk)
    else:
        return _fetch_yfinance_indicator(config)


def fetch_all_indicators() -> List[dict]:
    """
    Fetch all configured indicators from their respective sources.
    Updates cache and DB.
    """
    logger.info("Starting indicator fetch cycle...")
    results = []
    nse_success = 0
    yf_success = 0
    demo_count = 0

    # ── Step 1: Bulk-fetch NSE data (one call for Nifty, Sensex, VIX) ──
    nse_bulk_data = {}
    nse_indicators = [c for c in INDICATORS if c.source == "NSE"]
    if nse_indicators:
        try:
            fetcher = get_nse_fetcher()
            nse_bulk_data = fetcher.fetch_all_nse_data()
            logger.info(f"NSE bulk fetch complete: {sum(1 for v in nse_bulk_data.values() if v)} items")
        except Exception as e:
            logger.error(f"NSE bulk fetch failed: {e}")

    # ── Step 2: Fetch each indicator from its source ───────────────────
    for config in INDICATORS:
        data = fetch_single_indicator(config, nse_bulk_data)

        if data is None:
            # Use cached value if available, mark as stale
            cached = cache.get(f"indicator:{config.symbol}")
            if cached:
                cached["is_stale"] = True
                results.append(cached)
            else:
                # Fallback to demo data for this indicator
                demo = _generate_demo_indicator(config)
                demo["is_stale"] = True
                demo["source"] = "DEMO"
                results.append(demo)
                demo_count += 1
        else:
            if data.get("source") == "NSE":
                nse_success += 1
            elif data.get("source") == "YFINANCE":
                yf_success += 1
            cache.set(f"indicator:{config.symbol}", data, ttl=90)
            results.append(data)

    # ── Step 3: If ALL yfinance indicators failed, use demo for them ───
    yf_indicators = [c for c in INDICATORS if c.source == "YFINANCE"]
    yf_results_in_list = [r for r in results if r.get("source") == "YFINANCE" and not r.get("is_stale")]
    if len(yf_indicators) > 0 and len(yf_results_in_list) == 0:
        logger.warning("⚠️ All yfinance indicators failed. Using DEMO data for global markets.")
        # Replace failed yfinance entries with demo data
        new_results = []
        for r in results:
            if r.get("source") != "NSE" and r.get("is_stale", False):
                # Find config for this symbol
                cfg = next((c for c in INDICATORS if c.symbol == r["symbol"]), None)
                if cfg and cfg.source == "YFINANCE":
                    demo = _generate_demo_indicator(cfg)
                    cache.set(f"indicator:{cfg.symbol}", demo, ttl=90)
                    new_results.append(demo)
                    demo_count += 1
                else:
                    new_results.append(r)
            else:
                new_results.append(r)
        results = new_results

    # Persist snapshots to DB
    _persist_snapshots(results)

    # Cache the full results set
    cache.set("all_indicators", results, ttl=90)

    # Cache NSE-specific data for scoring engine
    if nse_bulk_data.get("PCR"):
        cache.set("nifty_pcr", nse_bulk_data["PCR"], ttl=90)

    logger.info(
        f"Fetch cycle complete: NSE={nse_success} LIVE, "
        f"YFinance={yf_success} LIVE, Demo={demo_count} | "
        f"Total={len(results)} indicators"
    )
    return results


def _persist_snapshots(snapshots: List[dict]) -> None:
    """Write indicator snapshots to the database."""
    db = None
    try:
        db = SessionLocal()
        for snap in snapshots:
            record = IndicatorSnapshot(
                indicator_symbol=snap["symbol"],
                name=snap["name"],
                category=snap["category"],
                price=snap["price"],
                prev_close=snap["prev_close"],
                pct_change=snap["pct_change"],
                signal_score=snap["signal_score"],
                weight=snap["weight"],
                is_stale=snap["is_stale"],
            )
            db.add(record)
        db.commit()
    except Exception as e:
        logger.error(f"DB persist failed: {e}")
        if db:
            db.rollback()
    finally:
        if db:
            db.close()


def get_cached_indicators() -> List[dict]:
    """Get latest indicators from cache (used by API)."""
    cached = cache.get("all_indicators")
    if cached:
        return cached

    # Fallback: try individual keys
    results = []
    for config in INDICATORS:
        data = cache.get(f"indicator:{config.symbol}")
        if data:
            results.append(data)
    return results
