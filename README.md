---
title: AtlasSignals
emoji: ⚡
colorFrom: yellow
colorTo: gray
sdk: docker
pinned: true
license: mit
---

# ⚡ AtlasSignals — BTC/USD Trading Bot

**Dynamic Opportunity Scoring Engine (ITER_32)** running on a CPU Docker container.

## Architecture

| Layer | Description |
|---|---|
| **Data** | Bybit V5 REST API (BTCUSDT primary) → Twelve Data API (BTC/USD fallback) — 15M / 1H / 4H / 5M OHLCV |
| **Engine** | Dynamic Opportunity Scoring Engine (exact ITER_32 backtest logic) |
| **Signals** | One analysis per closed 15M candle, 24/7 including weekends |
| **Relay** | Every approved signal is sent to the AtlasSignals Relay backend (source of truth) via a signed webhook |
| **Delivery** | All notification delivery (Telegram, Discord, email, dashboard) happens in the Relay backend — never in the Space |
| **Execution** | Bybit demo account — Market / Limit / Stop orders via pybit |
| **UI** | Gradio dashboard — status, current signal, history |

## Vercel + cron-job.org

The Vercel FastAPI app exposes:

- `GET /api/analyze` — fetch closed BTC candles, run one analysis, and relay any signal.
- `GET /api/health` — check service status without running analysis.

Set cron-job.org to call `/api/analyze` every 15 minutes. Add the header
`x-cron-secret` with the value of the Vercel `CRON_SECRET` setting. Calls without
the header are rejected. Signal delivery uses the signed relay settings below.

Vercel also needs `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, and
`ATLAS_MEMORY_KEY=atlas-btcusd-crypto` for persistent bot memory. Optional
`TWELVE_DATA_API_KEYS` values provide fallback data if Bybit is unavailable.

## Space Secrets

Set the following in Space Settings → Secrets:

| Secret | Description |
|---|---|
| `BYBIT_API_KEY` | Bybit API key (demo or live) |
| `BYBIT_SECRET_KEY` | Bybit API secret |
| `BYBIT_DEMO_MODE` | `true` for demo account, `false` for live (default: `true`) |
| `BYBIT_SYMBOL` | Optional market override (default: `BTCUSDT`) |
| `ATLAS_WEBHOOK_URL` | AtlasSignals Relay webhook URL, e.g. `https://<deployed>/webhooks/signal` |
| `WEBHOOK_SECRET` | Shared HMAC secret — MUST match the backend's `WEBHOOK_SECRET` |
| `ANALYSIS_VERSION` | Engine version tag on relayed signals (default: `ITER_32`) |

## Signal Relay → Backend (source of truth)

This Space is the **analysis engine only**. It hydrates data, builds
multi-timeframe context, scores setups, and generates a signal. The
**AtlasSignals Relay backend** (a separate Node.js/Fastify service) is the
**source of truth** for every signal.

Every time the engine produces an approved signal, `live_bot.py` relays it
to the backend through `signal_relay.py`:

1. `build_canonical_event()` maps the engine dict into the canonical event.
2. The exact request body is signed with **HMAC-SHA256** (`WEBHOOK_SECRET`).
3. A `POST` is sent to `ATLAS_WEBHOOK_URL` with the `x-atlas-signature` header.
4. Transient failures retry (max 3 attempts, backoff); permanent rejections do not.
5. A content-derived `idempotency_key` guarantees the backend never stores the
   same signal twice — the backend rejects duplicates with `409`.
6. Delivery is 100% fail-safe: any error is logged and the engine continues.

The canonical payload (all fields required by the backend contract):

```json
{
  "signal_id": "<uuid>",
  "symbol": "BTC/USD",
  "direction": "BUY",
  "timeframe": "15M",
  "entry": 3365.42,
  "stop_loss": 3358.10,
  "take_profit": 3378.90,
  "confidence": 84,
  "setup_name": "TIER_A_HIGH_QUALITY",
  "market_state": "TRENDING_UP/TRENDING",
  "analysis_version": "ITER_32",
  "created_at": "2026-08-07T06:15:00+00:00",
  "idempotency_key": "<sha256-derived>"
}
```

Run a relay self-test locally (sends a synthetic signal through the real
webhook path):

```bash
python signal_relay.py --test
```

> **Security:** never commit `ATLAS_WEBHOOK_URL` / `WEBHOOK_SECRET` to the repo.
> On Hugging Face, add them as **Space Secrets** (Settings → Variables and secrets).
> For local development, copy `.env.example` → `.env` (already git-ignored).

## Notes

- Data falls back to Twelve Data automatically when Bybit is geo-blocked from HF servers
- BTC is fetched from Bybit BTCUSDT, with Twelve Data BTC/USD as fallback
- All trades execute on Bybit demo by default — set `BYBIT_DEMO_MODE=false` for live
