# India Intraday Global Sentiment — MVP Technical Blueprint

> **Version:** 1.0 · **Date:** 2026-02-28 · **Status:** Draft
> **Audience:** Intraday traders on NSE/BSE who need a rule-based global sentiment filter before placing trades.

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Functional Architecture](#2-functional-architecture)
3. [Global Indicators Catalog](#3-global-indicators-catalog)
4. [India Intraday Rules Framework](#4-india-intraday-rules-framework)
5. [Decision Engine](#5-decision-engine)
6. [Data Model](#6-data-model)
7. [API Specification](#7-api-specification)
8. [UI/UX — MVP Dashboard](#8-uiux--mvp-dashboard)
9. [Non-Functional Requirements](#9-non-functional-requirements)
10. [Tech Stack Recommendation](#10-tech-stack-recommendation)
11. [Flow Diagrams](#11-flow-diagrams)
12. [Appendix — Glossary](#12-appendix--glossary)

---

## 1. Executive Summary

**India Intraday Global Sentiment** is a lightweight, rule-based web application that aggregates global market indicators, applies India-specific intraday rules, and produces three outputs for the trader:

| Output | Type | Example |
|---|---|---|
| **Trade Permission** | `ALLOWED` / `NOT_ALLOWED` | `ALLOWED` |
| **Directional Bias** | `BULLISH` / `BEARISH` / `NEUTRAL` | `BULLISH` |
| **Confidence Score** | Integer 0–100 | `74` |

Each decision is accompanied by a **human-readable explanation** that traces exactly which rules fired, which indicators contributed, and why.

### What This MVP Does NOT Do

- Does **not** execute trades or connect to a broker.
- Does **not** provide stock-level recommendations.
- Does **not** include charting, alerts, or watchlists.
- Does **not** support multi-user auth (single-user MVP).

---

## 2. Functional Architecture

### 2.1 High-Level Component Map

```
┌──────────────────────────────────────────────────────────────────────┐
│                        FRONTEND (React SPA)                         │
│  Dashboard · Indicator Cards · Bias Gauge · Confidence Bar · Log    │
└────────────────────────────┬─────────────────────────────────────────┘
                             │  REST + WebSocket
┌────────────────────────────▼─────────────────────────────────────────┐
│                      BACKEND (Node.js / Express)                     │
│                                                                      │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────────┐   │
│  │ Data Ingestin│  │ Rules Engine │  │     Scoring Engine       │   │
│  │  Service     │  │              │  │                          │   │
│  │  (Poller +   │  │  Time-Window │  │  Weighted Aggregation    │   │
│  │   Cache)     │──▶  Gate Logic  │──▶  Confidence Formula      │   │
│  │              │  │  Gap Filter  │  │  Explanation Builder     │   │
│  │              │  │  Vol Filter  │  │                          │   │
│  └──────┬───────┘  └──────────────┘  └────────────┬─────────────┘   │
│         │                                          │                 │
│  ┌──────▼──────────────────────────────────────────▼─────────────┐   │
│  │                   DATA LAYER (PostgreSQL + Redis)              │   │
│  │  indicator_snapshots · decision_log · rule_definitions         │   │
│  └───────────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────────┘
         │
         ▼
  ┌──────────────────┐
  │ External APIs    │
  │ (Market Data)    │
  └──────────────────┘
```

### 2.2 Component Details

| Component | Responsibility | Technology |
|---|---|---|
| **Frontend** | Single-page dashboard; renders bias, confidence, explanation | React 18 + Vite |
| **API Server** | REST endpoints + WebSocket push for live updates | Node.js 20, Express, Socket.IO |
| **Data Ingestion Service** | Polls external APIs, normalizes data, stores snapshots | Node.js worker (same process) |
| **Rules Engine** | Evaluates time-window gates, gap logic, volatility filters | Pure TypeScript module, stateless |
| **Scoring Engine** | Applies weighted formula, produces confidence + bias + explanation | Pure TypeScript module, stateless |
| **Cache Layer** | Hot indicator values (TTL-based) | Redis 7 |
| **Persistence** | Indicator history, decision log, rule config | PostgreSQL 16 |

### 2.3 Data Ingestion Strategy

| Aspect | Detail |
|---|---|
| **Primary Sources** | Free-tier APIs: Yahoo Finance (via `yahoo-finance2`), Alpha Vantage, exchangerate-api, CBOE VIX RSS |
| **Polling Frequency** | Every **60 seconds** during Indian market hours (09:00–15:30 IST); every **5 minutes** outside market hours |
| **Cache TTL** | 30 seconds in Redis to absorb API jitter |
| **Fallback** | If an API call fails, the last cached value is used; after 3 consecutive failures the indicator is flagged `STALE` |
| **Normalization** | All prices converted to % change from previous close for cross-asset comparison |

---

## 3. Global Indicators Catalog

### 3.1 Indicator Table

| # | Indicator | Symbol / Proxy | Weight | Category | Relevance to India |
|---|---|---|---|---|---|
| 1 | S&P 500 (Futures) | `ES=F` | 15% | US Equities | FII flows, global risk appetite |
| 2 | NASDAQ 100 (Futures) | `NQ=F` | 10% | US Equities | Tech sentiment, IT sector proxy |
| 3 | Dow Jones (Futures) | `YM=F` | 5% | US Equities | Broad sentiment check |
| 4 | Nikkei 225 | `^N225` | 8% | Asian Equity | Asian session trend signal |
| 5 | Hang Seng | `^HSI` | 7% | Asian Equity | China/HK risk proxy |
| 6 | SGX Nifty (GIFT Nifty) | `NIFTY_GIFT` | 12% | India Proxy | Direct Nifty futures lead |
| 7 | Crude Oil (WTI) | `CL=F` | 10% | Commodities | Inflation, current account deficit |
| 8 | Brent Crude | `BZ=F` | 5% | Commodities | India imports Brent-linked |
| 9 | US Dollar Index (DXY) | `DX=F` | 8% | Currency | FII flow direction, INR pressure |
| 10 | USD/INR | `USDINR=X` | 5% | Currency | Direct INR impact |
| 11 | US 10Y Treasury Yield | `^TNX` | 7% | Bonds | Rate differential, FII debt flows |
| 12 | VIX (CBOE) | `^VIX` | 8% | Volatility | Fear gauge, hedging demand |

> **Total Weight = 100%**  
> Weights are configurable via `rule_definitions` table.

### 3.2 Signal Normalization

Each indicator's % change from previous close is converted to a **signal score** on a –1 to +1 scale:

```
signal(i) = clamp( %change(i) / threshold(i) , -1 , +1 )
```

| Indicator | Threshold (±) | Rationale |
|---|---|---|
| S&P 500 Futures | 1.5% | Typical daily range |
| NASDAQ 100 Futures | 2.0% | Higher beta |
| Nikkei 225 | 2.0% | Asian volatility |
| Hang Seng | 2.5% | China policy risk |
| GIFT Nifty | 1.5% | Direct India lead |
| Crude Oil (WTI) | 3.0% | Commodity volatility |
| Brent Crude | 3.0% | Commodity volatility |
| DXY | 0.8% | Low daily range |
| USD/INR | 0.5% | Tight range |
| US 10Y Yield | 3.0% (absolute bps) | Rate sensitivity |
| VIX | 15% (level) | **Inverted**: VIX > 25 → negative, < 15 → positive |

---

## 4. India Intraday Rules Framework

### 4.1 Session Time Windows (IST)

| Window | Start | End | Rule Behaviour |
|---|---|---|---|
| **Pre-Open** | 09:00 | 09:15 | Read-only; capture GIFT Nifty gap, no trade permission |
| **Opening Bell** | 09:15 | 09:30 | Gap analysis active; high-volatility filter ON |
| **Morning Session** | 09:30 | 11:30 | Full rules engine active |
| **Midday Lull** | 11:30 | 13:00 | Reduced confidence multiplier (×0.8) |
| **Afternoon Session** | 13:00 | 14:30 | Full rules engine active |
| **Close Positioning** | 14:30 | 15:15 | Caution flag; reduce confidence multiplier (×0.7) |
| **Post-Close** | 15:15 | 15:30 | Trade permission = `NOT_ALLOWED` |
| **Off-Market** | 15:30 | 09:00 | Dashboard shows prev-day summary; no live scoring |

### 4.2 Gap Logic

Executed once at 09:15 IST when market opens:

```
gap% = (GIFT_Nifty_open - Nifty_prev_close) / Nifty_prev_close × 100
```

| Gap Range | Label | Effect |
|---|---|---|
| `|gap| < 0.3%` | **Flat Open** | No special gate; normal rules apply |
| `0.3% ≤ |gap| < 1.0%` | **Moderate Gap** | Bias aligns with gap direction; +10 confidence bonus |
| `|gap| ≥ 1.0%` | **Extreme Gap** | Trade permission = `NOT_ALLOWED` for first 15 min; gap-fill probability note added |

### 4.3 Volatility Filter

| Condition | Action |
|---|---|
| India VIX (`^INDIAVIX`) > 22 | Reduce overall confidence by 15 points |
| India VIX > 28 | Trade permission = `NOT_ALLOWED` (extreme fear) |
| VIX (CBOE) > 30 AND India VIX > 20 | Trade permission = `NOT_ALLOWED` (global + local fear) |

### 4.4 FII Flow Overlay (Daily, not real-time)

| FII Net (prev day) | Effect |
|---|---|
| Net buy > ₹1,500 Cr | Bullish bias bonus (+5 confidence) |
| Net sell > ₹1,500 Cr | Bearish bias bonus (+5 confidence in bearish direction) |
| Between ±₹1,500 Cr | No overlay |

---

## 5. Decision Engine

### 5.1 Pipeline Overview

```
Input: Latest indicator snapshots + current IST time + rule config
  │
  ├─ Step 1: Time-Window Gate
  ├─ Step 2: Volatility Filter
  ├─ Step 3: Gap Logic (if 09:15–09:30)
  ├─ Step 4: Signal Computation (per indicator)
  ├─ Step 5: Weighted Aggregation → Raw Score
  ├─ Step 6: Session Multiplier
  ├─ Step 7: Confidence Score + Bias
  └─ Step 8: Explanation Builder
  │
Output: { permission, bias, confidence, explanation }
```

### 5.2 Step-by-Step Logic

#### Step 1 — Time-Window Gate

```typescript
function getTimeGate(istNow: Date): GateResult {
  if (istNow < 09:00 || istNow >= 15:30) return { permission: 'NOT_ALLOWED', reason: 'Off-market hours' };
  if (istNow >= 15:15) return { permission: 'NOT_ALLOWED', reason: 'Post-close window' };
  if (istNow < 09:15) return { permission: 'NOT_ALLOWED', reason: 'Pre-open session' };
  return { permission: 'ALLOWED', window: getCurrentWindow(istNow) };
}
```

#### Step 2 — Volatility Filter

```typescript
function checkVolatility(indiaVix: number, cboeVix: number): GateResult {
  if (indiaVix > 28) return { permission: 'NOT_ALLOWED', reason: `India VIX at ${indiaVix} (extreme fear)` };
  if (cboeVix > 30 && indiaVix > 20) return { permission: 'NOT_ALLOWED', reason: 'Global + local fear convergence' };
  const penalty = indiaVix > 22 ? 15 : 0;
  return { permission: 'ALLOWED', confidencePenalty: penalty };
}
```

#### Step 3 — Gap Logic

```typescript
function evaluateGap(giftNiftyOpen: number, niftyPrevClose: number, istNow: Date): GapResult {
  const gapPct = ((giftNiftyOpen - niftyPrevClose) / niftyPrevClose) * 100;
  if (Math.abs(gapPct) >= 1.0 && istNow < 09:30) {
    return { gate: 'NOT_ALLOWED', label: 'EXTREME_GAP', gapPct, note: 'Gap-fill probability high; wait 15 min' };
  }
  if (Math.abs(gapPct) >= 0.3) {
    return { gate: 'ALLOWED', label: 'MODERATE_GAP', bonus: 10, biasDirection: gapPct > 0 ? 'BULLISH' : 'BEARISH' };
  }
  return { gate: 'ALLOWED', label: 'FLAT_OPEN', bonus: 0 };
}
```

#### Step 4 — Signal Computation

For each indicator `i`:

```
signal(i) = clamp( percentChange(i) / threshold(i) , -1.0 , +1.0 )
```

Special case for VIX:
```
signal(VIX) = clamp( (20 - vixLevel) / 10 , -1.0 , +1.0 )
// VIX < 15 → +0.5 to +1.0 (bullish), VIX > 25 → -0.5 to -1.0 (bearish)
```

#### Step 5 — Weighted Aggregation

```
rawScore = Σ ( signal(i) × weight(i) )    // range: -1.0 to +1.0
```

#### Step 6 — Session Multiplier

```
adjustedScore = rawScore × sessionMultiplier(currentWindow)
```

| Window | Multiplier |
|---|---|
| Morning / Afternoon | 1.0 |
| Opening Bell | 0.9 |
| Midday Lull | 0.8 |
| Close Positioning | 0.7 |

#### Step 7 — Confidence Score + Bias

```
// Convert -1..+1 score to 0..100 confidence
confidence = Math.round(Math.abs(adjustedScore) × 100)

// Apply bonuses/penalties
confidence += gapBonus         // +10 if moderate gap
confidence += fiiBonus         // ±5 if FII flow significant
confidence -= vixPenalty       // -15 if India VIX > 22
confidence = clamp(confidence, 0, 100)

// Determine bias
if (adjustedScore > +0.05)       bias = 'BULLISH'
else if (adjustedScore < -0.05)  bias = 'BEARISH'
else                             bias = 'NEUTRAL'
```

#### Step 8 — Explanation Builder

The engine builds a structured explanation object:

```typescript
interface Explanation {
  summary: string;               // "Bullish bias with 74% confidence"
  dominantFactors: Factor[];     // Top 3 contributors sorted by |signal × weight|
  ruleFired: RuleTrace[];        // Which rules activated (gap, vix, time)
  indicatorBreakdown: IndicatorDetail[]; // All 12 indicators with signal & contribution
  caveats: string[];             // e.g. "Midday lull multiplier applied (×0.8)"
}
```

**Example output:**

> **Summary:** Bullish bias at 74% confidence.
>
> **Dominant Factors:**
> 1. GIFT Nifty +0.9% (weight 12%) → signal +0.60
> 2. S&P 500 Futures +0.7% (weight 15%) → signal +0.47
> 3. VIX at 14.2 (weight 8%) → signal +0.58
>
> **Rules Fired:**
> - ✅ Morning Session window (full confidence)
> - ✅ Moderate gap-up (+0.5%) → +10 confidence bonus
> - ✅ India VIX normal (17.3)
>
> **Caveats:**
> - FII net sell ₹800 Cr yesterday (below threshold, no adjustment)

---

## 6. Data Model

### 6.1 Database Schema (PostgreSQL)

```sql
-- ============================================================
-- Table: indicators
-- Master list of tracked indicators
-- ============================================================
CREATE TABLE indicators (
    id              SERIAL PRIMARY KEY,
    symbol          VARCHAR(30)  NOT NULL UNIQUE,   -- e.g. 'ES=F'
    name            VARCHAR(100) NOT NULL,           -- e.g. 'S&P 500 Futures'
    category        VARCHAR(30)  NOT NULL,           -- EQUITY | COMMODITY | CURRENCY | BOND | VOLATILITY
    weight          DECIMAL(5,4) NOT NULL DEFAULT 0, -- 0.0000 – 1.0000
    threshold       DECIMAL(8,4) NOT NULL,           -- normalization threshold
    is_inverted     BOOLEAN      NOT NULL DEFAULT FALSE, -- true for VIX
    is_active       BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- ============================================================
-- Table: indicator_snapshots
-- Time-series price data (append-only)
-- ============================================================
CREATE TABLE indicator_snapshots (
    id              BIGSERIAL PRIMARY KEY,
    indicator_id    INT          NOT NULL REFERENCES indicators(id),
    price           DECIMAL(18,6) NOT NULL,
    prev_close      DECIMAL(18,6) NOT NULL,
    pct_change      DECIMAL(8,4)  NOT NULL,
    signal_score    DECIMAL(5,4)  NOT NULL,         -- -1.0000 to +1.0000
    data_source     VARCHAR(30)   NOT NULL,          -- 'YAHOO' | 'ALPHA_VANTAGE'
    is_stale        BOOLEAN       NOT NULL DEFAULT FALSE,
    captured_at     TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_snapshots_indicator_time ON indicator_snapshots(indicator_id, captured_at DESC);

-- ============================================================
-- Table: decision_log
-- Every decision the engine produces (for backtesting & audit)
-- ============================================================
CREATE TABLE decision_log (
    id              BIGSERIAL PRIMARY KEY,
    permission      VARCHAR(15)   NOT NULL,          -- ALLOWED | NOT_ALLOWED
    bias            VARCHAR(10)   NOT NULL,           -- BULLISH | BEARISH | NEUTRAL
    confidence      SMALLINT      NOT NULL,           -- 0–100
    raw_score       DECIMAL(6,4)  NOT NULL,           -- -1.0 to +1.0
    adjusted_score  DECIMAL(6,4)  NOT NULL,
    session_window  VARCHAR(25)   NOT NULL,           -- MORNING | MIDDAY_LULL | etc.
    gap_label       VARCHAR(20),                      -- FLAT_OPEN | MODERATE_GAP | EXTREME_GAP
    gap_pct         DECIMAL(6,4),
    india_vix       DECIMAL(6,2),
    cboe_vix        DECIMAL(6,2),
    explanation     JSONB         NOT NULL,            -- full Explanation object
    snapshot_ids    BIGINT[]      NOT NULL,             -- references to indicator_snapshots
    evaluated_at    TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_decision_time ON decision_log(evaluated_at DESC);

-- ============================================================
-- Table: rule_definitions
-- Configurable rules (runtime editable)
-- ============================================================
CREATE TABLE rule_definitions (
    id              SERIAL PRIMARY KEY,
    rule_key        VARCHAR(50)   NOT NULL UNIQUE,    -- e.g. 'VIX_EXTREME_THRESHOLD'
    rule_value      JSONB         NOT NULL,            -- e.g. {"value": 28}
    description     TEXT,
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

-- ============================================================
-- Table: fii_daily_flow
-- Daily FII buy/sell net (manually or EOD import)
-- ============================================================
CREATE TABLE fii_daily_flow (
    id              SERIAL PRIMARY KEY,
    trade_date      DATE          NOT NULL UNIQUE,
    net_buy_crores  DECIMAL(12,2) NOT NULL,           -- positive = net buy
    source          VARCHAR(30)   NOT NULL DEFAULT 'MANUAL',
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);
```

### 6.2 Entity Relationship Diagram

```
indicators ──< indicator_snapshots
                    │
                    └──── decision_log.snapshot_ids (array reference)

rule_definitions (standalone config)
fii_daily_flow   (standalone daily data)
```

---

## 7. API Specification

### 7.1 Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/sentiment` | Latest decision (permission + bias + confidence + explanation) |
| `GET` | `/api/v1/indicators` | Current snapshot of all 12 indicators |
| `GET` | `/api/v1/indicators/:symbol` | Single indicator detail |
| `GET` | `/api/v1/history?from=&to=` | Decision log for backtesting |
| `GET` | `/api/v1/rules` | Current rule configuration |
| `PATCH` | `/api/v1/rules/:ruleKey` | Update a rule parameter |
| `WS` | `/ws/sentiment` | Real-time push of new decisions |

### 7.2 Response: `GET /api/v1/sentiment`

```json
{
  "timestamp": "2026-02-28T10:15:30+05:30",
  "sessionWindow": "MORNING",
  "permission": "ALLOWED",
  "bias": "BULLISH",
  "confidence": 74,
  "rawScore": 0.6823,
  "adjustedScore": 0.6823,
  "gap": {
    "label": "MODERATE_GAP",
    "pct": 0.52,
    "direction": "UP"
  },
  "volatility": {
    "indiaVix": 17.3,
    "cboeVix": 14.2,
    "penalty": 0
  },
  "explanation": {
    "summary": "Bullish bias at 74% confidence. Most global indicators are positive with low volatility.",
    "dominantFactors": [
      { "indicator": "GIFT Nifty", "pctChange": 0.9, "weight": 0.12, "signal": 0.60, "contribution": 0.072 },
      { "indicator": "S&P 500 Futures", "pctChange": 0.7, "weight": 0.15, "signal": 0.47, "contribution": 0.070 },
      { "indicator": "VIX (CBOE)", "level": 14.2, "weight": 0.08, "signal": 0.58, "contribution": 0.046 }
    ],
    "rulesFired": [
      { "rule": "TIME_WINDOW_GATE", "result": "PASS", "detail": "Morning session (09:30–11:30)" },
      { "rule": "GAP_LOGIC", "result": "MODERATE_GAP_UP", "detail": "+0.52% gap → +10 confidence bonus" },
      { "rule": "VOLATILITY_FILTER", "result": "PASS", "detail": "India VIX 17.3 (normal)" }
    ],
    "caveats": [
      "FII net sell ₹800 Cr yesterday — below ₹1,500 Cr threshold, no adjustment applied."
    ]
  },
  "indicators": [
    { "symbol": "ES=F", "name": "S&P 500 Futures", "price": 5281.50, "pctChange": 0.70, "signal": 0.47, "isStale": false },
    { "symbol": "NQ=F", "name": "NASDAQ 100 Futures", "price": 18432.25, "pctChange": 1.10, "signal": 0.55, "isStale": false }
  ]
}
```

### 7.3 Response: `GET /api/v1/indicators`

```json
{
  "capturedAt": "2026-02-28T10:15:25+05:30",
  "indicators": [
    {
      "symbol": "ES=F",
      "name": "S&P 500 Futures",
      "category": "EQUITY",
      "price": 5281.50,
      "prevClose": 5244.80,
      "pctChange": 0.70,
      "signal": 0.47,
      "weight": 0.15,
      "isStale": false,
      "lastUpdated": "2026-02-28T10:15:25+05:30"
    }
  ]
}
```

### 7.4 WebSocket Event: `sentiment:update`

```json
{
  "event": "sentiment:update",
  "data": {
    "permission": "ALLOWED",
    "bias": "BULLISH",
    "confidence": 74,
    "sessionWindow": "MORNING",
    "timestamp": "2026-02-28T10:15:30+05:30"
  }
}
```

---

## 8. UI/UX — MVP Dashboard

### 8.1 Layout

```
┌──────────────────────────────────────────────────────────────────┐
│  🔵 India Intraday Global Sentiment            10:15 AM IST     │
│  Session: MORNING · Market Open                                  │
├──────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌─── TRADE PERMISSION ───┐  ┌──── BIAS ────┐  ┌─CONFIDENCE──┐ │
│  │                        │  │              │  │             │ │
│  │    ✅ ALLOWED           │  │  ▲ BULLISH   │  │   ██████ 74 │ │
│  │                        │  │              │  │     /100    │ │
│  └────────────────────────┘  └──────────────┘  └─────────────┘ │
│                                                                  │
├──────────────────────────────────────────────────────────────────┤
│  📊 INDICATOR PANEL                                              │
│                                                                  │
│  ┌──────────┬──────────┬──────────┬──────────┬──────────┐       │
│  │ S&P 500  │ NASDAQ   │ Nikkei   │Hang Seng │GIFT Nifty│       │
│  │ +0.70%   │ +1.10%   │ +0.45%   │ -0.30%   │ +0.90%   │       │
│  │ 🟢       │ 🟢       │ 🟢       │ 🔴       │ 🟢       │       │
│  ├──────────┼──────────┼──────────┼──────────┼──────────┤       │
│  │ WTI Crude│  Brent   │   DXY    │ USD/INR  │ US 10Y   │       │
│  │ -1.20%   │ -0.90%   │ +0.15%   │ +0.08%   │ -2bps    │       │
│  │ 🔴       │ 🔴       │ 🟡       │ 🟡       │ 🟢       │       │
│  ├──────────┼──────────┴──────────┴──────────┴──────────┘       │
│  │VIX: 14.2 │  India VIX: 17.3                                  │
│  │ 🟢       │  🟢                                                │
│  └──────────┘                                                    │
│                                                                  │
├──────────────────────────────────────────────────────────────────┤
│  📝 EXPLANATION                                                  │
│                                                                  │
│  Bullish bias at 74% confidence.                                 │
│                                                                  │
│  Top contributors:                                               │
│   1. GIFT Nifty +0.9% → signal +0.60 (weight 12%)               │
│   2. S&P 500 Futures +0.7% → signal +0.47 (weight 15%)          │
│   3. VIX at 14.2 → signal +0.58 (weight 8%)                     │
│                                                                  │
│  Rules: ✅ Morning session · ✅ Moderate gap-up (+0.52%)          │
│         ✅ India VIX normal                                       │
│                                                                  │
│  ⚠️ FII net sell ₹800 Cr — below threshold, no adjustment.       │
│                                                                  │
├──────────────────────────────────────────────────────────────────┤
│  🕐 Gap at Open: +0.52% (Moderate Gap-Up)                        │
│  Last refreshed: 3 seconds ago                                   │
└──────────────────────────────────────────────────────────────────┘
```

### 8.2 Visual Design Principles (MVP)

| Element | Treatment |
|---|---|
| **Permission Badge** | Large pill: green (`ALLOWED`) / red (`NOT_ALLOWED`) |
| **Bias Indicator** | Arrow icon: ▲ green (Bullish), ▼ red (Bearish), ◆ yellow (Neutral) |
| **Confidence Bar** | Horizontal progress bar; gradient green→amber→red |
| **Indicator Cards** | Compact tiles with symbol, % change, colored dot |
| **Explanation Panel** | Collapsible card with full rule trace |
| **Staleness Warning** | Orange border on indicator card if data is > 2 min old |

### 8.3 Color Semantics

| Color | Meaning |
|---|---|
| 🟢 Green | Positive change / bullish signal |
| 🔴 Red | Negative change / bearish signal |
| 🟡 Yellow | Near-zero / neutral / within noise band |
| 🟠 Orange | Stale data / warning |

---

## 9. Non-Functional Requirements

### 9.1 Latency Targets

| Operation | Target | Measurement Point |
|---|---|---|
| API poll → cache update | < 2 seconds | Data ingestion loop |
| Decision engine evaluation | < 50 ms | Rules + scoring computation |
| API response (`/api/v1/sentiment`) | < 100 ms | Server response time |
| WebSocket push to frontend | < 200 ms | After new decision computed |
| Full page load (cold) | < 2 seconds | First contentful paint |

### 9.2 Error Handling

| Scenario | Behaviour |
|---|---|
| External API timeout (> 5s) | Use cached value; mark indicator `isStale: true` |
| 3 consecutive API failures | Log alert; indicator stays stale; UI shows orange warning |
| All indicators stale | Trade permission = `NOT_ALLOWED`; reason: "Insufficient data" |
| Database write failure | Retry 3× with exponential backoff; log error; continue serving from cache |
| Frontend WebSocket disconnect | Auto-reconnect with 1s / 2s / 4s backoff; show "Reconnecting…" badge |

### 9.3 Logging

| Layer | Logger | Level | Details |
|---|---|---|---|
| API Server | `pino` | `info` | Request/response (sanitized), timing |
| Data Ingestion | `pino` | `info` | API call results, stale flags |
| Rules Engine | `pino` | `debug` | Every rule evaluation with inputs/outputs |
| Decision Log | PostgreSQL | audit | Full decision persisted to `decision_log` table |
| Errors | `pino` | `error` | Stack trace, indicator state at time of error |

Log format: structured JSON, one line per event, includes `traceId` for correlation.

### 9.4 Backtesting Capability (Basic)

The `decision_log` table stores every decision with its snapshot references, enabling basic backtesting:

| Capability | Implementation |
|---|---|
| **Replay decisions** | Query `decision_log` for a date range; see what the engine said at each point |
| **Compare to Nifty direction** | Join decision_log timestamps with Nifty 5-min candle data (imported separately) |
| **Accuracy metric** | `% of ALLOWED + BULLISH decisions where Nifty closed higher than open in next 30 min` |
| **API endpoint** | `GET /api/v1/history?from=2026-02-01&to=2026-02-28` returns decision array |
| **CSV export** | Decision log can be exported for offline analysis in Python/Excel |

> **MVP scope:** No backtesting UI. Backtesting is done via API + external tools.

---

## 10. Tech Stack Recommendation

| Layer | Technology | Justification |
|---|---|---|
| **Frontend** | React 18 + Vite + TypeScript | Fast builds, SPA simplicity |
| **Styling** | Vanilla CSS + CSS Variables | No framework lock-in; full control |
| **State Management** | React Context + `useReducer` | Sufficient for MVP; no Redux overhead |
| **API Server** | Node.js 20 + Express + TypeScript | Single language across stack |
| **Real-time** | Socket.IO | Reliable WebSocket with fallback |
| **Data Fetching** | `yahoo-finance2` + `axios` | Yahoo Finance wrapper + raw HTTP for others |
| **Cache** | Redis 7 | Fast KV store for indicator cache |
| **Database** | PostgreSQL 16 | JSONB support for flexible explanation storage |
| **ORM** | Prisma | Type-safe queries, migration management |
| **Logging** | Pino | Fast structured JSON logging |
| **Scheduler** | `node-cron` | In-process polling scheduler |
| **Deployment** | Docker Compose (dev); single VPS (prod MVP) | Simple, cost-effective |

---

## 11. Flow Diagrams

### 11.1 Data Ingestion Flow

```
┌──────────┐     every 60s     ┌─────────────┐    normalize      ┌───────────┐
│ External │  ──────────────▶  │   Poller     │  ────────────▶   │   Redis   │
│   APIs   │                   │   Service    │                  │   Cache   │
└──────────┘                   └──────┬───────┘                  └─────┬─────┘
                                      │ write                         │ read
                                      ▼                               ▼
                               ┌──────────────┐              ┌───────────────┐
                               │  PostgreSQL  │              │ Rules Engine  │
                               │  (snapshots) │              │ (on demand)   │
                               └──────────────┘              └───────────────┘
```

### 11.2 Decision Pipeline Flow

```
                    ┌─────────────────────┐
                    │   Client Request    │
                    │   GET /sentiment    │
                    └──────────┬──────────┘
                               │
                    ┌──────────▼──────────┐
                    │  1. Time-Window     │───▶ NOT_ALLOWED? → Return early
                    │     Gate Check      │
                    └──────────┬──────────┘
                               │ PASS
                    ┌──────────▼──────────┐
                    │  2. Volatility      │───▶ NOT_ALLOWED? → Return early
                    │     Filter          │     or apply penalty
                    └──────────┬──────────┘
                               │ PASS
                    ┌──────────▼──────────┐
                    │  3. Gap Logic       │───▶ NOT_ALLOWED (extreme)?
                    │     (09:15–09:30)   │     or apply bonus
                    └──────────┬──────────┘
                               │
                    ┌──────────▼──────────┐
                    │  4. Compute Signals │
                    │     for all 12      │
                    │     indicators      │
                    └──────────┬──────────┘
                               │
                    ┌──────────▼──────────┐
                    │  5. Weighted Sum    │───▶ rawScore (-1..+1)
                    └──────────┬──────────┘
                               │
                    ┌──────────▼──────────┐
                    │  6. Session         │───▶ adjustedScore
                    │     Multiplier      │
                    └──────────┬──────────┘
                               │
                    ┌──────────▼──────────┐
                    │  7. Confidence +    │───▶ confidence (0–100)
                    │     Bias Calc       │     bias (B/B/N)
                    └──────────┬──────────┘
                               │
                    ┌──────────▼──────────┐
                    │  8. Explanation     │───▶ { summary, factors,
                    │     Builder         │       rules, caveats }
                    └──────────┬──────────┘
                               │
                    ┌──────────▼──────────┐
                    │  9. Persist to DB   │
                    │     + Push via WS   │
                    └──────────┬──────────┘
                               │
                    ┌──────────▼──────────┐
                    │  Return Response    │
                    └─────────────────────┘
```

### 11.3 Frontend Data Flow

```
  Socket.IO            REST API
     │                    │
     │ sentiment:update   │ /api/v1/sentiment (initial load)
     ▼                    ▼
  ┌────────────────────────────┐
  │   SentimentContext         │
  │   (React Context)         │
  └──────────┬─────────────────┘
             │
    ┌────────┼──────────┬──────────────┐
    ▼        ▼          ▼              ▼
 Permission  Bias   Confidence    Explanation
  Badge    Gauge      Bar          Panel
```

---

## 12. Appendix — Glossary

| Term | Definition |
|---|---|
| **GIFT Nifty** | NSE International Exchange Nifty 50 futures traded on GIFT City exchange (formerly SGX Nifty) |
| **India VIX** | India Volatility Index, derived from Nifty option prices |
| **DXY** | US Dollar Index, measuring USD against a basket of 6 major currencies |
| **FII** | Foreign Institutional Investors (also called FPIs in Indian context) |
| **Gap** | Difference between market open price and previous close (%); indicates overnight sentiment shift |
| **Signal Score** | Normalized indicator value on –1 to +1 scale; positive = bullish, negative = bearish |
| **Session Multiplier** | Confidence scaling factor based on time-of-day reliability |
| **Stale Data** | Indicator data not updated within expected interval; flagged for user awareness |

---

## Implementation Roadmap (Suggested Phases)

| Phase | Scope | Duration |
|---|---|---|
| **Phase 1** | Data ingestion + Redis cache + PostgreSQL schema + indicator API | 3–4 days |
| **Phase 2** | Rules engine + scoring engine + decision API + decision logging | 3–4 days |
| **Phase 3** | Frontend dashboard (static layout + API integration) | 3–4 days |
| **Phase 4** | WebSocket real-time push + staleness handling + polish | 2–3 days |
| **Phase 5** | Backtesting API endpoint + CSV export + edge-case testing | 2–3 days |

**Total estimated MVP build time: ~2–3 weeks** (single developer, part-time)

---

> *This document is a living specification. Update rule weights, thresholds, and indicator catalog as market conditions evolve.*
