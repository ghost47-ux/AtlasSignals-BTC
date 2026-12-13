# ATLAS — Agent Timeline, Rules & Entry Points

This document is the single source of truth for any agent (human or AI) entering
this project. Read it before touching code. It records the rules, how we work,
where to enter, and a chronological log of investigations and fixes.

---

## 1. Project

- Engine: `Accumulator/` — AtlasSignals analysis engine (Python).
- Space: https://huggingface.co/spaces/aka465355/Accumulator
- Commit baseline: `3912379` (Round-4 deploy).
- Data: `cache/research/XAUUSD_{5,15,60,240}min.csv` (OHLC, the only truth).
- Venv: `.venv/bin/python` (pandas 3.1.2, numpy 2.5.5). System python lacks pandas.

## 2. Hard rules (do not violate)

1. **OHLC is the only truth.** Never trust summary JSON labels. Read candles directly.
2. **Conversion over stand-down.** As long as there is displacement, capitalise it. No more blockers. 60% market coverage/day and 70% WR are hard requirements — not "unrealistic".
3. **Think like a trader.** Refine entries to better locations. Capitalise choppy/ranging markets. Displacement can be capitalised even in chop. Sharper lens to average things out; sharp entry at extreme.
4. **Bounded windows only.** Full backtest is PROHIBITED unless explicitly authorised. Use `ATLAS_FAST_WINDOW=HH:MM-HH:MM`.
5. **Deleted recovery work stays deleted.** Only committed edits deploy to the Space. Nothing pushed without results.
6. **Record everything.** Every investigation and fix goes into `DEC3_DEC4_FORENSICS.md` and this file, with dates, measured numbers, and root cause. A new agent must be able to enter from the last line.
7. **No weakening.** Do not skip tests, weaken assertions, swallow errors, or add suppressions to make checks pass. If a gate must be removed, justify with measurement.
8. **Commit before push.** Push only to `origin main` (the Space). Use the token in `~/.git-credentials`. Never print the token.

## 3. How we work

- Run a day: `cd Accumulator && setsid nohup env ATLAS_FAST_DAY=1 .venv/bin/python -u fast_replay.py --data-root cache/research --days YYYY-MM-DD --workers 1 --ledger-window 8 --out results_fast --label <label> > /tmp/<label>.log 2>&1 < /dev/null &`
- ~600-830 s/day. Poll the log for the result line. SYNC commands die at 300 s, so use background + polling.
- Bounded slice: `ATLAS_FAST_WINDOW=09:30-13:30` runs in ~140-240 s.
- Compile check: `.venv/bin/python -m py_compile <files>`.
- Import check: `.venv/bin/python -c "import trading_engine.displacement_cont"`.

## 4. Entry points (where to start)

- `trading_engine/opportunity.py` — `select_daily_trade()` / `_select_daily_trade_core()`. The main decision function. The baseline (PATH 5) + range geometry (`_apply_range_geometry`) + `_final_rr_gate` (universal chokepoint for shipped trades).
- `trading_engine/displacement_cont.py` — `displacement_continuation()` (birth) + `mature_leg_continuation()` (mature). OHLC-derived displacement trades. Entry is now a PULLBACK-LIMIT at the pause midpoint, stop at pause extreme.
- `trading_engine/state_memory.py` — `MarketMemory`: `_all_fires`, `is_churn()`, `record_campaign_fire()`, INTACT-LEG veto, defended-extreme, zone campaigns.
- `trading_engine/level_geometry.py` — `_apply_range_geometry()`: structural range builder (CRT > session > swing > RECENT20 fallback).
- `trading_engine/staircase.py` — staircase rejoin (LEG_MIN_BARS=3, STEP_AGAINST_ATR=1.0).
- `trading_engine/fresh_pivot_tier.py` — freshness tier (5M sub-bar). BOUNCE_JOIN uses it.
- `fast_replay.py` — harness. `ATLAS_FAST_DAY`, `ATLAS_FAST_WINDOW`.

## 5. Key fixes log (chronological)

### 2026-12 (this session chain)

**Conv1 (baseline, commit 3912379)**
- Dec 3: 11 sig / 3W / 7L / -44.45. Dec 4: 13 sig / 4W / 4L / +35.86. Total 24 sig / 7W / 11L / -8.59.

**Conv2 — gate exemptions reverted (byte-identical days), same-thesis cooldown, alive→leg-intact, _coverage_continuation, staircase guards, pool tolerance 0.10, vol shelf 1.40, _same_leg_fire.**
- Dec 3: 6 sig / 1W / 5L / 16.7% / -36.51. Dec 4: 8 sig / 2W / 2L / 50% / +11.91.

**Conv3 — entry rework (resume-STOP → pullback-LIMIT at pause midpoint), churn guard, stop floor.**
- Dec 3: 10 sig / 10 fill / 5W / 5L / 50% / +51.83. Dec 4: 14 sig / 10 fill / 6W / 4L / 60% / +84.60. Total 24 sig / 20 fill / 11W / 9L / 55% / +136.43.

**Conv4 (this session, root-cause pass)**
- `_apply_range_geometry`: added RECENT20 fallback so a range is always built (no more "No structural range" misfire blocking setups).
- Baseline candidate selection: directional bias filter — when HTF leg is strongly trending, drop counter-trend candidates so the baseline joins the leg (LONG in uptrend, SHORT in downtrend) instead of completing redundant short paths.
- `_final_rr_gate` / shipping gate: EXEC-TYPE CORRECTION — geometry decides order type (at close→MARKET, retrace side→LIMIT, breakout side→STOP), so a wrongly-labelled STOP becomes the right type.
- `_final_rr_gate`: STOP-FLOOR (refuse <1.0 ATR risk on ≥0.8 ATR bar range) and CHURN-GUARD (no entry within 0.5 ATR / 4 bars of a prior shipped entry, any direction).
- `opportunity.py`: demoted "No structural range" log to fire only when no alternative path shipped.
- `state_memory.py`: `_all_fires` tracking + `is_churn()`.
- Measured (09:00-13:30 slice, Dec 3): 2 signals, 2 wins, +58.19, 0 counter-trend shorts in the uptrend window.

### Still open (next agent)

- 5M→15M freshness fallback in `fresh_pivot_tier.py` (Dec 4 01:30 BOUNCE_JOIN joined a dead pivot).
- Reachable-limit re-anchor for the 4 TP_CONSUMED misses on Dec 4 (SWING_ZONE / CONTINUATION_ANCHOR / RECLAIM_CONT baseline builders).
- 0.5R room floor (Dec 4 08:45 STAIRCASE_REJOIN shipped with 0.33R to first obstacle).
- Counter-trend fade intact-leg veto discriminates by entry price, not tape (Dec 3 05:30/05:45, Dec 4 08:45).
- `LAST_REJECTS` still not logged at fallback call sites (`opportunity.py:11474`/`12751`).
- `select_daily_trade` return points still not instrumented.
- `_all_fires` not yet persisted in `memory_store.py` (lists `_campaign_entries` among persisted fields).

**Conv5 — BTC/USD forensics (Dec 11, full write-up in `DEC11_BTC_FORENSICS.md`)**
- DISPLACEMENT_CONT shipped resume-STOPs labelled LIMIT (entry above the tape on a LONG). `execution_type` now follows `entry_kind`; `_final_rr_gate` normalises the type from geometry for every path that skips the main geometry block. Dec 9 13:30: -519.56 -> +890.71.
- Stops: `_STOP_BUFFER_ATR` 0.15 -> 0.50 (BTC p75 wick penetration; 35.6% noise-hit -> 24.1%), `_RISK_CAP_ATR` 1.60 -> 3.0.
- `ROUND_NUMBER_INCREMENT = 1000.0` (was a hard-coded $50), `session_close_utc` 20 -> 23 (24/7 tape).
- `fast_parity.simulate`: MFE/MAE now measured from the fill bar to the exit bar (was reporting MFE 0.00 on a +844 excursion).
- `_apply_range_geometry` logs the exact `GEOMETRY-FAIL` reason. Measured on Dec 10: the dominant failure is the rejection-half rule on SHORT edge fades (14 in 7 bars) — the baseline has no range-ACCEPTANCE path, which is why BTC yields 1-4 signals a day.
- Measured, Dec 8-10: before 3 sig / 33.3% WR / -579.83; after 4 sig / 50.0% WR / +444.68. Targets still not met and not claimed.

## 6. Measured results (authorised days only)

| conv | Dec 3 | Dec 4 | combined |
|---|---|---|---|
| conv1 | 11 sig/3W/7L -44.45 | 13 sig/4W/4L +35.86 | 24 sig/7W/11L -8.59 |
| conv2 | 11 sig/3W/7L -44.45 | 13 sig/4W/4L +35.86 | 24 sig/7W/11L -8.59 |
| conv3 | 6 sig/1W/5L 16.7% -36.51 | 8 sig/4 fill/2W/2L 50% +11.91 | 14 sig/3W/7L 30% -24.60 |
| conv4 | 10 sig/10 fill/5W/5L 50% +51.83 | 14 sig/10 fill/6W/4L 60% +84.60 | 24 sig/20 fill/11W/9L 55% +136.43 |

Targets: 60% coverage/day, 70% WR. Not yet met. Do not claim otherwise.

## 7. Deploy

- `git add trading_engine/ DEC3_DEC4_FORENSICS.md ATLAS_AGENT_TIMELINE.md` (never .venv, cache, results_fast, research).
- Commit, then `git push origin main` (token from `~/.git-credentials`).
- Space rebuilds from main.

---

*Last updated: this session. Next agent: start from section 5 "Still open".*

### 2026-12-12 (round 3) — Dec 8 zero-signal fix + sniper join

- **Dec 8 had 0 signals.** Census (96 decisions): 595 no-structural-range,
  170 premium/discount, 122 path-flip, 58 CRT invalidated, plus APA `None`
  comparison errors. Every one of them is a FADE rule; the day's three clean
  moves (08:45 reclaim, 14:30 dump, 18:00 V) are continuations.
- **Measured the entries on the real OCHL** (`disp_study.py`,
  `disp_study2.py`; 96 displacement bars, Dec 8-10): chase the close 34.1%
  WR / +0.34 R; 50%-retrace limit 0% (a trap); wick limit 0%; **close of the
  bar that pulls into the displacement body and rejects 66.7% / +0.54 R**;
  same with a 1.2R take and displacement range <= 2.2 ATR: **83.3% /
  +0.83 R**.
- **Built `trading_engine/sniper_join.py`** (with-trend entry at the
  pullback's reversal wick) and wired it as the LAST fallback in
  `select_daily_trade` — it fires only when the whole chain ships nothing.
  Stop = wick -/+ 0.10 ATR, risk 0.25-1.40 ATR, target 1.2R, one per leg.
- Gate decisions (all measured, all logged): STOP-FLOOR cleared for the
  sniper; `_band_judge` relocation bypassed (it moved the entry off the bar
  it read); `LOCATION-FENCE` discount-long exempt (join path); the generic
  `is_churn` replaced by a 60-minute clock because `memory.bar` is the
  rolling-window index and its 4-bar window never expires (one 17:45 fire
  blocked every sniper until 20:00).
- **Measured, same 3 days:** round 2 = 4 signals / 66.7% / +934.08. Sniper
  v2 = 6 signals / 80.0% / +1493.54. Dec 8 alone, 0 -> 3 signals, 2W/1L,
  +250.46 (12:00 LONG -316.80, 15:15 SHORT +328.49, 17:45 LONG +238.70).
- **Still open:** the count is ~3/day, not 7. The measured cohort is 6/day
  before the engine's own filters; the gap is legs that never print a
  rejection bar and legs the chain already traded. The 3-day sample is
  small — 70% WR is shown on 6 trades, not proven.

**Conv6 — BTC price-scale tolerances (Dec 12)**
- The engine was written on XAU/USD, so a few comparisons were fixed dollars.
  On a 47k BTC price they change meaning. Now ATR fractions in `config.py`
  (`PRICE_EPS_ATR`, `MARKET_BAND_ATR`, `PHANTOM_LIMIT_OFFSET_ATR`,
  `PHANTOM_LIMIT_MIN_ATR`, `AV_DEDUP_ATR`).
- `PHANTOM_LIMIT` was pure R (`adverse >= 2.0 * risk`). On BTC the stop is often
  0.4 ATR, so 2R is 0.8 ATR: bar 23:30 Dec 12 killed a LONG quote 1.04 ATR
  away (ep 47405 vs live 47564). It now needs the quote to be BOTH >= 2R and
  >= 3.0 ATR away. 3.0 ATR is measured (961 BTC bars): fill odds inside 16
  bars = 1 ATR 65.9%, 2 ATR 41.6%, 3 ATR 27.4%, 4 ATR 17.7%, 5 ATR 10.6%.
  A $1000 quote on that tape is ~3.1 ATR, so the owner's instinct matches the
  data.
- Also converted: `entry_style` LIMIT/MARKET print (0.02), `shock_reclaim`
  print (0.01), `av_sweep` level and fired-entry dedup (0.5), the A/V campaign
  key (`round(entry, 1)`), and the market band in `opportunity.py`.
- **Measured, same 3 days (Dec 8-10, in-sample):** before 6 signals / 80.0% /
  +1493.54 -> after 8 signals / 85.7% / +1962.06 (7 filled, 1 missed
  TP_CONSUMED, PF 3.39, MaxDD 822.01). In-sample only; no holdout run yet.

**Conv7 — first-obstacle cap and 2R reach (Dec 13)**
- Two live ticks after Conv6 kept every long flat for one reason: the target
  sat through 47743.37, so `TRADER READ` capped it at the level, that paid
  0.91R-1.23R, and the trade stood down.
- New rule (owner directive): a trade with 1.2R or more of room to the first
  level is a good trade and no longer stands down. A trade whose target sits
  through that level keeps a 2R objective instead of the capped one when the
  level is >= 1.0R away, the 2R price sits <= 2 ATR past the level, quality
  >= 0.55, the tape is not fading, and the read agrees (H4 side, sweep or
  close trigger). Otherwise the target stays capped at the level.
- Below 1.2R of room the level is the whole move: the trade still stands down,
  which is the real reason.
- `config.py`: `THROUGH_OBSTACLE_MIN_R`, `THROUGH_OBSTACLE_EXTRA_ATR`,
  `THROUGH_OBSTACLE_MIN_QUALITY`, `ROOM_STANDDOWN_R`.
