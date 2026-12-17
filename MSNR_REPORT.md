# MSNR Concepts Report (page-by-page)

Source: `994417437-Alchemist-Concepts-in-Forex-Trading-Msnr-Overview.pdf` (70 pages).
Implementation target: `_pull_repo` M1_V4 level engine.

## Page map

- P1: cover (DeepL notice).
- P2: index of concepts: OCL, SBR, RBS, Classic V, Classic A, QML, Engulfing, Trendline Key, ICT session, SMC, Liquidity, SMT, Quarterly QT, Fibo, Fibo Storyline.
- P3: author note (White Seraph).
- P4: alchemist concept; use order flow, liquidity, order blocks, SMC.
- P5: price story; bullish/bearish candle.
- P6: OHLC definitions (Open/High/Low/Close); direction of price movement.
- P7-P8: OCL (Open Close Level). P-P (HTF) / D-P (HTF); order block in LTF.
  - Code: `m1_v4/levels.py` `build_ocl_levels` (same-colour pair, price = first close, gap). Used by `strategies/path4_ocl.py` and `path2_rejection.py`.
- P9: Classic A = highest point of swing (resistance); OB in LTF; stronger with liquidity sweep.
  - Code: `m1_v4/levels.py` `build_body_levels` A (bullish->bearish, price=max(prev close, cur open)). Used by all paths as resistance.
- P10: Classic V = lowest point of swing (support); OB support; stronger with liquidity sweep.
  - Code: `build_body_levels` V (bearish->bullish, price=min(prev close, cur open)).
- P11: SBR (support becomes resistance) = breaker block after breakout.
  - Code: `strategies/path3_breakout.py` retest of broken V as resistance.
- P12: RBS (resistance becomes support) = breaker block.
  - Code: `strategies/path3_breakout.py` retest of broken A as support.
- P13-P14: Quasimodo (QML) reversal pattern.
  - Code: approximated by liquidity sweep + reclaim in `path2_rejection.py` (`_sweep_reclaim`).
- P15-P16: Engulfing OB; stronger with liquidity sweep; FVG note.
  - Code: transition detection in `m1_v4/structures.py` classify_transitions (engulfing); levels exact in levels.py.
- P17-P29: Trendline Key (TL). Trendline tested twice, enter on third test. Bearish and bullish variants on M15.
  - Code: not yet a dedicated detector; paths use level reactions. A dedicated trendline detector can be added later.
- P30-P38: Market Structure SMC. Valid pullback, inducement (IDM), BOS/CHOCH. Up/down trend.
  - Code: `htf_bias` in runner (H4 close vs 10 bars ago) + trend_allows in common.py.
- P39-P41: ICT Asia range liquidity. Asia high/low as liquidity; breakout then setup.
  - Code: not implemented as session range; level engine covers price levels only.
- P42-P49: Quarterly QT. 90-minute cycle, AMDX/XAMD, daily Q1-Q4. M15 examples.
  - Code: not implemented as time filter; can be added as confidence modifier.
- P50-P52: SMT divergence (two instruments). Not applicable to single BTC feed.
- P53-P60: Fibo Circle / Storyline. Trend cuts, neck/shoulder, adding to positions.
  - Code: not implemented; nearest level targeting used instead.
- P61-P70: Entry examples. H1 POI -> M1-M5 entry; market structure, liquidity, TS, TL, QT; M5 shift/IDM/OCL; trendline key; SBR. Confirms multi-timeframe confluence concept.
  - Code: runner evaluates M5/M15/H1/H4; higher-timeframe levels folded into all_levels.

## What was changed in code

1. Removed M5 confirmation gate and stale rejection.
2. Removed lookahead: entry on next bar after decision boundary.
3. Replaced paths with causal trader logic: sweep+reclaim, SBR/RBS, OCL pullback/impulse, fresh A/V with rejection.
4. Geometry gate no longer requires M5 confirmation.
5. Simulator and live bot now no-confirmation limit/market model.

## Cron answer

Run `/api/analyze` at `:02/:17/:32/:47` UTC. Do not run every 5 or 11 minutes; setups only form on 15-minute boundaries. Two-minute delay covers provider publish latency.
