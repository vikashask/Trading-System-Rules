"""
SQLAlchemy ORM models for the sentiment application.
"""
from datetime import datetime, timezone
from sqlalchemy import (
    Column, Integer, String, Float, Boolean,
    DateTime, JSON, Text
)
from database import Base


class Indicator(Base):
    __tablename__ = "indicators"

    id = Column(Integer, primary_key=True, autoincrement=True)
    symbol = Column(String(30), unique=True, nullable=False)
    name = Column(String(100), nullable=False)
    category = Column(String(30), nullable=False)
    weight = Column(Float, nullable=False, default=0.0)
    threshold = Column(Float, nullable=False)
    is_inverted = Column(Boolean, nullable=False, default=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class IndicatorSnapshot(Base):
    __tablename__ = "indicator_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    indicator_symbol = Column(String(30), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    category = Column(String(30), nullable=False)
    price = Column(Float, nullable=False)
    prev_close = Column(Float, nullable=False)
    pct_change = Column(Float, nullable=False)
    signal_score = Column(Float, nullable=False)
    weight = Column(Float, nullable=False)
    is_stale = Column(Boolean, nullable=False, default=False)
    captured_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class DecisionLog(Base):
    __tablename__ = "decision_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    permission = Column(String(15), nullable=False)
    bias = Column(String(10), nullable=False)
    confidence = Column(Integer, nullable=False)
    raw_score = Column(Float, nullable=False)
    adjusted_score = Column(Float, nullable=False)
    session_window = Column(String(25), nullable=False)
    gap_label = Column(String(20), nullable=True)
    gap_pct = Column(Float, nullable=True)
    india_vix = Column(Float, nullable=True)
    cboe_vix = Column(Float, nullable=True)
    explanation = Column(JSON, nullable=False)
    evaluated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class FIIDailyFlow(Base):
    __tablename__ = "fii_daily_flow"

    id = Column(Integer, primary_key=True, autoincrement=True)
    trade_date = Column(String(10), unique=True, nullable=False)
    net_buy_crores = Column(Float, nullable=False)
    source = Column(String(30), nullable=False, default="MANUAL")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
