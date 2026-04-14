"""
NSE / BSE Direct Data Fetcher.
Fetches live market data from NSE India and BSE India public JSON APIs.

Provides:
  - Nifty 50 live price, prev close, % change
  - Sensex (BSE) live price, prev close, % change
  - India VIX level
  - Nifty PCR from option chain

Uses proper session management with cookies to avoid blocks.
"""
import logging
import time
from typing import Optional, Dict, Any

import requests

logger = logging.getLogger("nse_data")

# ─── Constants ───────────────────────────────────────────────────────

NSE_BASE = "https://www.nseindia.com"
BSE_BASE = "https://api.bseindia.com/BseIndiaAPI/api"

# Browser-like headers to avoid being blocked by NSE
NSE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Referer": "https://www.nseindia.com/",
    "Connection": "keep-alive",
}

BSE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.bseindia.com/",
    "Origin": "https://www.bseindia.com",
}


class NSEDataFetcher:
    """
    Fetches live market data from NSE India and BSE India.

    NSE requires a valid session cookie obtained by visiting the
    main page first. This class manages that session lifecycle.
    """

    def __init__(self):
        self._nse_session: Optional[requests.Session] = None
        self._bse_session: Optional[requests.Session] = None
        self._nse_session_created_at: float = 0
        self._bse_session_created_at: float = 0
        self._session_ttl = 240  # refresh session every 4 minutes

    # ─── Session Management ──────────────────────────────────────

    def _get_nse_session(self) -> requests.Session:
        """Get or create an NSE session with valid cookies."""
        now = time.time()
        if (
            self._nse_session is None
            or (now - self._nse_session_created_at) > self._session_ttl
        ):
            self._nse_session = self._create_nse_session()
            self._nse_session_created_at = now
        return self._nse_session

    def _create_nse_session(self) -> requests.Session:
        """Create a new NSE session by first visiting the homepage for cookies."""
        session = requests.Session()
        session.headers.update(NSE_HEADERS)
        try:
            # Visit the main page to get session cookies
            resp = session.get(NSE_BASE, timeout=10)
            resp.raise_for_status()
            logger.info("NSE session established (cookies obtained)")
        except Exception as e:
            logger.warning(f"Failed to establish NSE session: {e}")
        return session

    def _get_bse_session(self) -> requests.Session:
        """Get or create a BSE session."""
        now = time.time()
        if (
            self._bse_session is None
            or (now - self._bse_session_created_at) > self._session_ttl
        ):
            self._bse_session = requests.Session()
            self._bse_session.headers.update(BSE_HEADERS)
            self._bse_session_created_at = now
        return self._bse_session

    def _nse_get(self, path: str) -> Optional[dict]:
        """Make a GET request to NSE API with session cookies."""
        session = self._get_nse_session()
        url = f"{NSE_BASE}{path}"
        try:
            resp = session.get(url, timeout=10)
            if resp.status_code == 401 or resp.status_code == 403:
                # Session expired, refresh and retry once
                logger.info("NSE session expired, refreshing...")
                self._nse_session = self._create_nse_session()
                session = self._nse_session
                self._nse_session_created_at = time.time()
                resp = session.get(url, timeout=10)
            resp.raise_for_status()
            return resp.json()
        except requests.exceptions.Timeout:
            logger.error(f"NSE API timeout: {path}")
            return None
        except requests.exceptions.HTTPError as e:
            logger.error(f"NSE API HTTP error for {path}: {e}")
            return None
        except Exception as e:
            logger.error(f"NSE API error for {path}: {e}")
            return None

    # ─── Nifty 50 ────────────────────────────────────────────────

    def fetch_nifty50_live(self) -> Optional[Dict[str, Any]]:
        """
        Fetch Nifty 50 live data from NSE.

        Returns:
            {
                "price": float,
                "prev_close": float,
                "open": float,
                "pct_change": float,
                "high": float,
                "low": float,
                "timestamp": str,
            }
        """
        data = self._nse_get("/api/equity-stockIndices?index=NIFTY%2050")
        if not data:
            return None

        try:
            # The response has a "metadata" key or the first entry in "data"
            # is the index itself
            index_data = None

            # Method 1: Check data list for the index entry
            if "data" in data and isinstance(data["data"], list):
                for item in data["data"]:
                    if item.get("symbol") == "NIFTY 50" or item.get("priority") == 0:
                        index_data = item
                        break

            # Method 2: Use metadata
            if index_data is None and "metadata" in data:
                meta = data["metadata"]
                index_data = {
                    "lastPrice": float(meta.get("last", 0)),
                    "previousClose": float(meta.get("previousClose", 0)),
                    "open": float(meta.get("open", 0)),
                    "pChange": float(meta.get("pChange", 0)),
                    "dayHigh": float(meta.get("high", 0)),
                    "dayLow": float(meta.get("low", 0)),
                }

            if index_data is None:
                logger.warning("Could not find Nifty 50 data in NSE response")
                return None

            return {
                "price": float(index_data.get("lastPrice", index_data.get("last", 0))),
                "prev_close": float(index_data.get("previousClose", 0)),
                "open": float(index_data.get("open", 0)),
                "pct_change": float(index_data.get("pChange", 0)),
                "high": float(index_data.get("dayHigh", index_data.get("high", 0))),
                "low": float(index_data.get("dayLow", index_data.get("low", 0))),
                "timestamp": index_data.get("lastUpdateTime", ""),
            }
        except (KeyError, ValueError, TypeError) as e:
            logger.error(f"Failed to parse Nifty 50 data: {e}")
            return None

    # ─── India VIX ───────────────────────────────────────────────

    def fetch_india_vix(self) -> Optional[Dict[str, Any]]:
        """
        Fetch India VIX from NSE all-indices API.

        Returns:
            {
                "price": float,       # current VIX level
                "prev_close": float,
                "pct_change": float,
            }
        """
        data = self._nse_get("/api/allIndices")
        if not data:
            return None

        try:
            indices = data.get("data", [])
            for idx in indices:
                name = idx.get("index", "").upper()
                if "VIX" in name or "INDIA VIX" in name:
                    return {
                        "price": float(idx.get("last", 0)),
                        "prev_close": float(idx.get("previousClose", 0)),
                        "pct_change": float(idx.get("percentChange", 0)),
                        "timestamp": idx.get("timeVal", ""),
                    }

            logger.warning("India VIX not found in all-indices response")
            return None
        except (KeyError, ValueError, TypeError) as e:
            logger.error(f"Failed to parse India VIX data: {e}")
            return None

    # ─── Sensex (BSE) ────────────────────────────────────────────

    def fetch_sensex_live(self) -> Optional[Dict[str, Any]]:
        """
        Fetch Sensex live data from BSE India API.

        Returns:
            {
                "price": float,
                "prev_close": float,
                "pct_change": float,
            }
        """
        session = self._get_bse_session()

        try:
            # BSE provides index data via this endpoint
            url = f"{BSE_BASE}/GetSensexData"
            resp = session.get(url, timeout=10)
            resp.raise_for_status()
            data = resp.json()

            if data and isinstance(data, list) and len(data) > 0:
                sensex = data[0]
                current = float(sensex.get("curValue", sensex.get("ltp", 0)))
                prev = float(sensex.get("prevClose", 0))

                if prev > 0:
                    pct = ((current - prev) / prev) * 100
                else:
                    pct = float(sensex.get("perChange", 0))

                return {
                    "price": current,
                    "prev_close": prev,
                    "pct_change": round(pct, 4),
                    "timestamp": sensex.get("dttm", ""),
                }
        except Exception as e:
            logger.warning(f"BSE Sensex API failed: {e}")

        # Fallback: try NSE allIndices for Sensex
        return self._fetch_sensex_from_nse()

    def _fetch_sensex_from_nse(self) -> Optional[Dict[str, Any]]:
        """Fallback: fetch Sensex from NSE all-indices data."""
        data = self._nse_get("/api/allIndices")
        if not data:
            return None

        try:
            indices = data.get("data", [])
            for idx in indices:
                name = idx.get("index", "").upper()
                if "SENSEX" in name or "BSE" in name:
                    return {
                        "price": float(idx.get("last", 0)),
                        "prev_close": float(idx.get("previousClose", 0)),
                        "pct_change": float(idx.get("percentChange", 0)),
                        "timestamp": idx.get("timeVal", ""),
                    }
            logger.warning("Sensex not found in NSE all-indices response")
            return None
        except (KeyError, ValueError, TypeError) as e:
            logger.error(f"Failed to parse Sensex data from NSE: {e}")
            return None

    # ─── Nifty PCR (Option Chain) ────────────────────────────────

    def fetch_nifty_pcr(self) -> Optional[Dict[str, Any]]:
        """
        Fetch Nifty Put-Call Ratio from NSE option chain.

        Returns:
            {
                "pcr": float,          # Put-Call Ratio by OI
                "total_put_oi": int,
                "total_call_oi": int,
            }
        """
        data = self._nse_get("/api/option-chain-indices?symbol=NIFTY")
        if not data:
            return None

        try:
            records = data.get("filtered", {}).get("data", [])
            if not records:
                records = data.get("records", {}).get("data", [])

            total_put_oi = 0
            total_call_oi = 0

            for record in records:
                ce = record.get("CE", {})
                pe = record.get("PE", {})
                total_call_oi += ce.get("openInterest", 0)
                total_put_oi += pe.get("openInterest", 0)

            if total_call_oi == 0:
                return None

            pcr = round(total_put_oi / total_call_oi, 4)

            return {
                "pcr": pcr,
                "total_put_oi": total_put_oi,
                "total_call_oi": total_call_oi,
            }
        except (KeyError, ValueError, TypeError, ZeroDivisionError) as e:
            logger.error(f"Failed to parse Nifty PCR: {e}")
            return None

    # ─── All NSE Indices (bulk fetch) ────────────────────────────

    def fetch_all_nse_data(self) -> Dict[str, Optional[Dict]]:
        """
        Fetch all NSE data in minimum API calls.
        Uses allIndices to get Nifty50, Sensex, India VIX in one call,
        then fetches PCR separately.

        Returns:
            {
                "NIFTY50": {...} or None,
                "SENSEX": {...} or None,
                "INDIAVIX": {...} or None,
                "PCR": {...} or None,
            }
        """
        result = {
            "NIFTY50": None,
            "SENSEX": None,
            "INDIAVIX": None,
            "PCR": None,
        }

        # Single allIndices call to get Nifty, Sensex, VIX
        all_data = self._nse_get("/api/allIndices")
        if all_data and "data" in all_data:
            for idx in all_data["data"]:
                name = (idx.get("index", "") or "").upper()
                try:
                    entry = {
                        "price": float(idx.get("last", 0)),
                        "prev_close": float(idx.get("previousClose", 0)),
                        "open": float(idx.get("open", 0)),
                        "pct_change": float(idx.get("percentChange", 0)),
                        "high": float(idx.get("high", 0)),
                        "low": float(idx.get("low", 0)),
                        "timestamp": idx.get("timeVal", ""),
                    }
                except (ValueError, TypeError):
                    continue

                if name == "NIFTY 50":
                    result["NIFTY50"] = entry
                elif name == "NIFTY 50 " or "NIFTY" in name and result["NIFTY50"] is None:
                    # Broader match as fallback
                    if name == "NIFTY 50":
                        result["NIFTY50"] = entry
                elif "INDIA VIX" in name:
                    result["INDIAVIX"] = entry
                elif "SENSEX" in name:
                    result["SENSEX"] = entry

        # If Sensex not found in NSE data, try BSE
        if result["SENSEX"] is None:
            result["SENSEX"] = self.fetch_sensex_live()

        # If Nifty not found in allIndices, try dedicated endpoint
        if result["NIFTY50"] is None:
            result["NIFTY50"] = self.fetch_nifty50_live()

        # If VIX not found, try dedicated fetch
        if result["INDIAVIX"] is None:
            result["INDIAVIX"] = self.fetch_india_vix()

        # PCR (separate call — heavier endpoint)
        try:
            result["PCR"] = self.fetch_nifty_pcr()
        except Exception as e:
            logger.warning(f"PCR fetch failed: {e}")

        # Log results
        for key, val in result.items():
            if val:
                price = val.get("price", val.get("pcr", "N/A"))
                logger.info(f"NSE {key}: {price}")
            else:
                logger.warning(f"NSE {key}: FAILED")

        return result


# ─── Module-level singleton ──────────────────────────────────────────

_fetcher: Optional[NSEDataFetcher] = None


def get_nse_fetcher() -> NSEDataFetcher:
    """Get or create the singleton NSE data fetcher."""
    global _fetcher
    if _fetcher is None:
        _fetcher = NSEDataFetcher()
    return _fetcher
