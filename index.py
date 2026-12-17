"""Vercel FastAPI entry point for the BTC Atlas analysis service."""

from __future__ import annotations

import hmac
import logging
import os
import time

# Set the serverless contract before importing the long-running bot module.
os.environ["ATLAS_SERVERLESS_TICK"] = "1"
os.environ.setdefault("ATLAS_CACHE_DIR", "/tmp/atlas-cache")

from fastapi import FastAPI, Header, HTTPException  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)

app = FastAPI(title="Atlas BTC Analysis", docs_url=None, redoc_url=None)
_ENGINE = None


def _engine():
    """Load the bot lazily so health and analysis share the warm instance."""
    global _ENGINE
    if _ENGINE is None:
        import live_bot as _lb
        _ENGINE = _lb
    return _ENGINE


@app.get("/api/analyze")
def analyze(x_cron_secret: str = Header(default="")):
    """Run one closed-15M analysis cycle and synchronously relay any signal."""
    expected_secret = os.environ.get("CRON_SECRET", "").strip()
    if not expected_secret:
        raise HTTPException(status_code=503, detail="Cron access is not configured")
    if not hmac.compare_digest(x_cron_secret, expected_secret):
        raise HTTPException(status_code=401, detail="Unauthorized")

    started = time.time()
    lb = _engine()
    result = {"ok": False, "elapsed_s": None}
    try:
        try:
            freshness = lb._hydration_cycle() or {}
            result["freshness"] = {key: str(value) for key, value in freshness.items()}
        except Exception as exc:
            logging.getLogger("atlas_tick").exception("Hydration failed")
            result["freshness_error"] = f"{type(exc).__name__}: {exc}"

        lb._run_analysis_cycle()
        snapshot = lb.bot_state.snapshot()
        result["status"] = snapshot.get("status")
        result["last_analysis_15m"] = (
            str(snapshot["last_analysis_15m"])
            if snapshot.get("last_analysis_15m") else None
        )
        result["current_signal_bar"] = (
            str(snapshot["last_signal_bar_time"])
            if snapshot.get("last_signal_bar_time") else None
        )
        result["errors_total"] = snapshot.get("error_count")

        signal = snapshot.get("current_signal")
        if signal:
            bar_time = signal.get("bar_time")
            result["signal"] = {
                "direction": signal.get("direction"),
                "order_type": signal.get("order_type", signal.get("execution_type")),
                "limit_price": signal.get("limit_price"),
                "order_expiry_minutes": signal.get("order_expiry_minutes"),
                "confirmation_ts": signal.get("confirmation_ts"),
                "entry_type": signal.get("entry_type"),
                "confidence": signal.get("confidence"),
                "setup": signal.get("setup_path", signal.get("setup_scenario")),
                "tf": signal.get("tf"),
                "entry": signal.get("entry_price"),
                "stop_loss": signal.get("stop_loss"),
                "take_profit": signal.get("take_profit"),
                "rr": signal.get("rr"),
                "bar_time": str(bar_time) if bar_time is not None else None,
                "reasoning": signal.get("reasoning"),
            }
            try:
                from signal_relay import relay_signal
                relay_result = relay_signal(dict(signal))
                result["relay"] = {
                    "ok": bool(relay_result.get("delivered")),
                    "detail": str(relay_result.get("reason", "delivery status unavailable"))[:200],
                }
            except Exception as exc:
                logging.getLogger("atlas_tick").exception("Relay failed")
                result["relay"] = {"ok": False, "detail": f"{type(exc).__name__}: {exc}"}
        else:
            result["signal"] = None
            result["relay"] = {"ok": True, "detail": "no signal this bar"}
        result["ok"] = True
    except Exception as exc:
        logging.getLogger("atlas_tick").exception("Analysis tick failed")
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        result["elapsed_s"] = round(time.time() - started, 1)
    return JSONResponse(result, status_code=200)


@app.get("/api/health")
def health():
    """Report bot status without fetching market data or running analysis."""
    try:
        lb = _engine()
        snapshot = lb.bot_state.snapshot()
        return {
            "ok": True,
            "mode": "serverless-tick",
            "market_open_24_7": lb.is_market_hours(),
            "status": snapshot.get("status"),
            "errors_total": snapshot.get("error_count"),
        }
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
