"""
Configuration: Indicator catalog, rule defaults, session windows.
All constants in one place for easy tuning.
"""
from dataclasses import dataclass, field
from typing import Dict, List

# ─── Indicator Catalog ──────────────────────────────────────────────

@dataclass
class IndicatorConfig:
    symbol: str
    name: str
    category: str          # EQUITY | COMMODITY | CURRENCY | BOND | VOLATILITY
    weight: float           # 0.0 – 1.0, must sum to 1.0
    threshold: float        # normalization threshold (% or absolute)
    is_inverted: bool = False  # True for VIX (high = bearish)
    source: str = "YFINANCE"   # YFINANCE | NSE — determines data fetch route

INDICATORS: List[IndicatorConfig] = [
    # ── Global Indicators (via yfinance) ──────────────────────────
    IndicatorConfig("^GSPC",     "S&P 500",              "EQUITY",     0.12, 1.5),
    IndicatorConfig("^IXIC",     "NASDAQ Composite",     "EQUITY",     0.08, 2.0),
    IndicatorConfig("^DJI",      "Dow Jones",            "EQUITY",     0.04, 1.5),
    IndicatorConfig("^N225",     "Nikkei 225",           "EQUITY",     0.06, 2.0),
    IndicatorConfig("^HSI",      "Hang Seng",            "EQUITY",     0.05, 2.5),
    IndicatorConfig("CL=F",      "Crude Oil WTI",        "COMMODITY",  0.08, 3.0),
    IndicatorConfig("BZ=F",      "Brent Crude",          "COMMODITY",  0.04, 3.0),
    IndicatorConfig("DX-Y.NYB",  "US Dollar Index",      "CURRENCY",   0.06, 0.8),
    IndicatorConfig("INR=X",     "USD/INR",              "CURRENCY",   0.04, 0.5),
    IndicatorConfig("^TNX",      "US 10Y Treasury",      "BOND",       0.05, 3.0),
    IndicatorConfig("^VIX",      "VIX (CBOE)",           "VOLATILITY", 0.05, 10.0, is_inverted=True),
    # ── Indian Indicators (via NSE/BSE direct) ───────────────────
    IndicatorConfig("^NSEI",     "Nifty 50",             "EQUITY",     0.15, 1.5, source="NSE"),
    IndicatorConfig("^BSESN",    "Sensex",               "EQUITY",     0.08, 1.5, source="NSE"),
    IndicatorConfig("INDIAVIX",  "India VIX",            "VOLATILITY", 0.10, 10.0, is_inverted=True, source="NSE"),
]
# Weights sum: 0.12+0.08+0.04+0.06+0.05+0.08+0.04+0.06+0.04+0.05+0.05 + 0.15+0.08+0.10 = 1.00

INDICATOR_MAP: Dict[str, IndicatorConfig] = {ic.symbol: ic for ic in INDICATORS}

# ─── Session Windows (IST hours, 24h) ──────────────────────────────

@dataclass
class SessionWindow:
    name: str
    start_hour: int
    start_minute: int
    end_hour: int
    end_minute: int
    multiplier: float        # confidence multiplier
    trade_allowed: bool

SESSION_WINDOWS: List[SessionWindow] = [
    SessionWindow("OFF_MARKET",       0,  0,   9,  0,  0.0, False),
    SessionWindow("PRE_OPEN",         9,  0,   9, 15,  0.0, False),
    SessionWindow("OPENING_BELL",     9, 15,   9, 30,  0.9, True),
    SessionWindow("MORNING",          9, 30,  11, 30,  1.0, True),
    SessionWindow("MIDDAY_LULL",     11, 30,  13,  0,  0.8, True),
    SessionWindow("AFTERNOON",       13,  0,  14, 30,  1.0, True),
    SessionWindow("CLOSE_POSITIONING",14, 30,  15, 15,  0.7, True),
    SessionWindow("POST_CLOSE",      15, 15,  15, 30,  0.0, False),
    SessionWindow("OFF_MARKET_EVE",  15, 30,  23, 59,  0.0, False),
]

# ─── Rule Thresholds ────────────────────────────────────────────────

# Gap logic
GAP_FLAT_THRESHOLD = 0.3         # |gap| < 0.3% → flat
GAP_MODERATE_THRESHOLD = 1.0     # 0.3% ≤ |gap| < 1.0% → moderate
GAP_CONFIDENCE_BONUS = 10        # bonus for moderate gap

# Volatility filter
INDIA_VIX_CAUTION = 22           # confidence penalty threshold
INDIA_VIX_EXTREME = 28           # trade not allowed
CBOE_VIX_EXTREME = 30            # combined with India VIX > 20
INDIA_VIX_PENALTY = 15           # points deducted

# FII flow
FII_THRESHOLD_CRORES = 1500      # |net| > 1500 Cr triggers bonus
FII_CONFIDENCE_BONUS = 5

# Bias thresholds
BIAS_BULLISH_THRESHOLD = 0.05
BIAS_BEARISH_THRESHOLD = -0.05

# VIX signal params (inverted)
VIX_NEUTRAL_LEVEL = 20.0
VIX_RANGE = 10.0

# Data staleness
STALE_THRESHOLD_SECONDS = 120    # 2 minutes
MAX_CONSECUTIVE_FAILURES = 3

# Polling
POLL_INTERVAL_MARKET_HOURS = 60      # seconds
POLL_INTERVAL_OFF_HOURS = 300        # seconds

# Database
DATABASE_URL = "sqlite:///./sentiment.db"
