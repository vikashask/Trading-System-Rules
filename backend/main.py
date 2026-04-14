"""
India Intraday Global Sentiment — FastAPI Application Entry Point.
Mounts REST API, Socket.IO for real-time push, and APScheduler for polling.
"""
import logging
import sys
from contextlib import asynccontextmanager

import socketio
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from apscheduler.schedulers.background import BackgroundScheduler

from database import create_tables
from routes import router
from ingestion import fetch_all_indicators
from scoring_engine import compute_decision
from cache import cache

# ─── Logging ─────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-12s | %(levelname)-5s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    stream=sys.stdout,
)
logger = logging.getLogger("main")

# ─── Socket.IO ───────────────────────────────────────────────────────

sio = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins="*")

# ─── Scheduler ───────────────────────────────────────────────────────

scheduler = BackgroundScheduler()


def poll_and_push():
    """Scheduled job: fetch indicators, compute decision, push via WS."""
    try:
        logger.info("⏰ Scheduled poll cycle starting...")
        indicators = fetch_all_indicators()
        decision = compute_decision(indicators=indicators)
        logger.info(
            f"Decision: {decision['permission']} | {decision['bias']} | "
            f"Confidence: {decision['confidence']}%"
        )
        # We can't easily push from sync context; cache is updated by scoring engine
    except Exception as e:
        logger.error(f"Poll cycle failed: {e}")


# ─── App Lifecycle ───────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    # Startup
    logger.info("🚀 Starting India Intraday Global Sentiment...")
    create_tables()
    logger.info("✅ Database tables created/verified")

    # Initial data fetch
    try:
        logger.info("📊 Performing initial data fetch...")
        indicators = fetch_all_indicators()
        if indicators:
            decision = compute_decision(indicators=indicators)
            logger.info(
                f"Initial decision: {decision['permission']} | {decision['bias']} | "
                f"Confidence: {decision['confidence']}%"
            )
        else:
            logger.warning("No indicators fetched on startup")
    except Exception as e:
        logger.warning(f"Initial fetch failed (will retry): {e}")

    # Start scheduler (every 60 seconds)
    scheduler.add_job(poll_and_push, "interval", seconds=60, id="poll_cycle")
    scheduler.start()
    logger.info("⏰ Scheduler started (60s interval)")

    yield

    # Shutdown
    scheduler.shutdown(wait=False)
    logger.info("👋 Shutdown complete")


# ─── FastAPI App ─────────────────────────────────────────────────────

app = FastAPI(
    title="India Intraday Global Sentiment",
    description="Rule-based global sentiment filter for Indian intraday traders",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS (allow frontend dev server)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount REST routes
app.include_router(router)

# Mount Socket.IO
sio_app = socketio.ASGIApp(sio, other_asgi_app=app)

# ─── Socket.IO Events ───────────────────────────────────────────────

@sio.event
async def connect(sid, environ):
    logger.info(f"Client connected: {sid}")
    # Send latest decision on connect
    cached = cache.get("latest_decision")
    if cached:
        await sio.emit("sentiment:update", cached, room=sid)


@sio.event
async def disconnect(sid):
    logger.info(f"Client disconnected: {sid}")


# ─── Health Check ────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {"status": "ok", "service": "india-intraday-sentiment"}


# ─── Run ─────────────────────────────────────────────────────────────

if __name__ == "__main__":
    uvicorn.run(
        "main:sio_app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )
