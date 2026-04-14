"""
Pydantic response schemas for API validation and documentation.
"""
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime


class IndicatorDetail(BaseModel):
    symbol: str
    name: str
    category: str
    price: float
    pct_change: float
    signal: float
    weight: float
    contribution: float
    is_stale: bool


class DominantFactor(BaseModel):
    indicator: str
    pctChange: float
    weight: float
    signal: float
    contribution: float


class RuleFired(BaseModel):
    rule: str
    result: str
    detail: str


class Explanation(BaseModel):
    summary: str
    dominantFactors: List[DominantFactor]
    rulesFired: List[RuleFired]
    indicatorBreakdown: List[IndicatorDetail]
    caveats: List[str]


class GapInfo(BaseModel):
    label: str
    pct: float
    direction: str


class VolatilityInfo(BaseModel):
    indiaVix: float
    cboeVix: float
    penalty: int


class SentimentResponse(BaseModel):
    timestamp: str
    sessionWindow: str
    permission: str
    bias: str
    confidence: int
    rawScore: float
    adjustedScore: float
    gap: GapInfo
    volatility: VolatilityInfo
    explanation: Explanation
    indicators: List[IndicatorDetail]


class IndicatorSnapshot(BaseModel):
    symbol: str
    name: str
    category: str
    price: float
    prev_close: float
    pct_change: float
    signal_score: float
    weight: float
    is_stale: bool
    captured_at: str


class IndicatorsResponse(BaseModel):
    capturedAt: str
    indicators: List[IndicatorSnapshot]


class DecisionHistoryItem(BaseModel):
    id: int
    permission: str
    bias: str
    confidence: int
    session_window: str
    raw_score: float
    adjusted_score: float
    gap_label: Optional[str]
    gap_pct: Optional[float]
    evaluated_at: str


class HistoryResponse(BaseModel):
    count: int
    decisions: List[DecisionHistoryItem]
