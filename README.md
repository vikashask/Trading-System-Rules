# India Intraday Global Sentiment - MVP

## Overview

**India Intraday Global Sentiment** is a lightweight, rule-based web application designed for intraday traders on the NSE/BSE who need to gauge global sentiment before taking positions. It aggregates 12 major global market indicators (such as S&P 500 futures, GIFT Nifty, VIX, Crude Oil, etc.) and applies India-specific intraday rules to produce an actionable sentiment score.

Based on the algorithm, the engine provides three clear outputs:
- **Trade Permission**: `ALLOWED` or `NOT_ALLOWED`
- **Directional Bias**: `BULLISH`, `BEARISH`, or `NEUTRAL`
- **Confidence Score**: 0-100%

Each decision is backed by a structured, human-readable **Explanation** tracing exactly which rules fired (like gap logic or volatility filters), which indicators contributed, and why. 

## Project Structure

This is a full-stack application leveraging WebSockets for real-time telemetry updates.

*   **`backend/`**: A Node.js and REST/WebSocket API written in Python using FastAPI. It calculates sentiment signals, processes current data, handles the rules/scoring engine, and stores historical decision logs in a local SQLite database (`sentiment.db`).
*   **`frontend/`**: A React 18 single-page application built with Vite. It features a modern, real-time dashboard that displays the bias gauge, confidence bar, live indicator values, and the real-time rule explanation panel.

---

## 🚀 How to Run Locally

To test this project end-to-end, you will need to start both the Python backend API and the React frontend.

### Prerequisites
- **Python 3.10+**
- **Node.js (v18+)** and **npm**

### Step 1: Start the Backend (FastAPI Engine)

The backend handles the data ingestion, evaluations, and WebSocket broadcasting.

1. Open a terminal at the project root (`/Users/80219513/Documents/Prac/AI/tradingSystemRules`):
2. Activate your existing Python virtual environment:
   ```bash
   source .venv/bin/activate
   ```
3. Install the required Python dependencies from the backend folder:
   ```bash
   pip install -r backend/requirements.txt
   ```
4. Start the FastAPI development server:
   ```bash
   python backend/main.py
   # Or alternatively: python -m uvicorn backend.main:app --reload
   ```
   > The backend API will now run simultaneously at `http://localhost:8000`. 
   > Local logs will be saved to `sentiment.db` and you can access Swagger documentation at `http://localhost:8000/docs`.

### Step 2: Start the Frontend React Client

The frontend connects to the FastAPI backend via REST for initial hydration and WebSocket for real-time updates.

1. Open a matching terminal and navigate to the `frontend` directory:
   ```bash
   cd /Users/80219513/Documents/Prac/AI/tradingSystemRules/frontend
   ```
2. Install the necessary Node.js dependencies:
   ```bash
   npm install
   ```
3. Start the Vite development server:
   ```bash
   npm run dev
   ```
   > The frontend dashboard will compile and be available at **`http://localhost:5173`**.

---

## Features

- **Live Data Polling**: Automatically grabs price updates via APIs (like `yahoo-finance2`) over predefined intervals or falls back to recent cache memory.
- **Rule Windowing Logic**: Evaluates specialized logic per intraday phases (e.g., Pre-Open Gap analysis vs Midday Lull).
- **Volatility Filter**: Actively watches India VIX (`^INDIAVIX`) and CBOE VIX (`^VIX`); restricts trading (`NOT_ALLOWED`) during extreme fear.
- **WebSocket Streaming**: Eliminates repeated polling friction by streaming engine evaluations locally to the user's browser in real time.
