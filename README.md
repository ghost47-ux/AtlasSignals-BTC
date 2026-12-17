# AtlasSignals BTC

BTC/USD 15-minute analysis service (Vercel FastAPI + cron-job.org).

## Endpoints

- `GET /api/analyze` — refresh closed candles, run one 15-minute analysis cycle,
  and relay the chosen setup to the AtlasSignals Relay webhook.
  Requires header `x-cron-secret: <CRON_SECRET>`.
- `GET /api/health` — service status, no data fetch and no analysis.

Set cron-job.org to call `/api/analyze` at `:06/:21/:36/:51` UTC (every 15
minutes, after the M5 confirmation candle closes) with the `x-cron-secret`
header. The quota guard only fetches a timeframe after its bar has rolled, so
a 1-minute cron does not multiply Twelve Data credits. If the scheduler runs
every minute, add a retry at `:07/:22/:37/:52` or use `* * * * *`; the engine
still only emits on 15-minute boundaries, after M5 confirmation.

## Data hydration

`bybit_connector.update_all_caches()` refreshes the 5M / 15M / 1H / 4H cache
files in `ATLAS_CACHE_DIR` (`/tmp/atlas-cache` on Vercel). Bybit V5 is tried
first; Twelve Data is the fallback and rotates through the API keys in
`trading_engine/config.py` (`API["api_keys"]`).

## Signal rule

Every cycle emits at most one approved setup for the newest fully confirmable
15-minute boundary:

- `rr <= 3`
- `confidence >= 75`
- minimum `rr` 1.2 (strategy geometry gate)
- at most 4 emitted setups per path per UTC day
- at most 15 emitted setups per UTC day

Each emitted setup is fresh at the M5 confirmation close. If the confirmation
bar already touched SL or TP, the setup is stale and is not emitted. The entry
is emitted as a `LIMIT` order at the boundary price with a 5-minute
time-to-live (`order_expiry_minutes`). The output includes order type,
`limit_price`, confidence, entry, stop loss, take profit, RR, setup path,
timeframe and reasoning. The relay payload keeps the same canonical fields as
before (`signal_id`, `symbol`, `direction`, `timeframe`, `entry`, `stop_loss`,
`take_profit`, `confidence`, `setup_name`, `market_state`, `analysis_version`,
`created_at`, `idempotency_key`) plus the engine detail in `metadata`
(including `order_type`, `limit_price`, `order_expiry_minutes`,
`confirmation_ts`, `confirmation_close`). The execution backend must honor
`order_type: LIMIT` and use `entry` as the limit price.

The backtest simulator is post-confirmation: it rejects stale setups, places a
limit at the boundary price, and measures the trade only from the actual fill
(never from the M5 confirmation bar).

## Local check

```bash
python signal_relay.py --test
```

## Environment variables

See `.env.example`: `ATLAS_WEBHOOK_URL`, `WEBHOOK_SECRET`, `ANALYSIS_VERSION`,
`ATLAS_SYMBOL`, `ATLAS_TIMEFRAME`, `BYBIT_SYMBOL`, `CRON_SECRET`,
`SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `ATLAS_MEMORY_KEY`,
`ATLAS_MEMORY_TABLE`, `TWELVE_DATA_API_KEYS`.
