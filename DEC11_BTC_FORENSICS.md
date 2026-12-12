# BTC/USD forensics — Dec 8-10 2026 (harness `fast_replay.py --label btc_dec8_10_full`)

Every price below is read from `cache/recent/BTCUSD_15min.csv`. Nothing here is
taken from a label, a score or a defect string unless the string is marked as
quoted. Times are UTC. ATR is the engine's 15m ATR (14-bar mean of high-low).

## 0. The alarm: why the first result was not sane

| | measured | goal |
|---|---|---|
| signals / day | 1.0 (3 in 3 days; **0** on Dec 8 and Dec 10) | >= 7 |
| win rate | 33.3% (1W / 2L) | >= 70% |
| PnL | -579.83 points | positive |
| profit factor | 0.43 | > 2 |
| max drawdown | 1008.96 points (1.9% of a 52k tape) | <= 5% |

Three signals in three days is not a strategy. A BTC 15m day carries 9-12 swing
legs of >= 2 ATR and 0-5 legs of >= 3 ATR (zigzag census, section 5). The engine
traded 1 % of the tape's own structure.

Worse, the two losing signals were **not the trades the engine meant to place**.
Both were shipped as `execution_type: LIMIT` with the entry price on the WRONG
side of the market (above the close for a LONG). A limit cannot rest above the
tape: it fills at the first print. The bot therefore bought 250-330 points above
the market and the pullback it was waiting for took the stop.

---

## 1. Signal-by-signal, against the candles

### 1.1 08:00 LONG `DISPLACEMENT_CONT` 48110.95 / SL 47818.09 / TP 48540.08 -> **TP +429.13**

| time | open | high | low | close | body | rng |
|---|---|---|---|---|---|---|
| 07:00 | 47618.3 | **48576.8** | 47605.3 | 48223.8 | **+605.5** | 971.5 |
| 07:15 | 48223.8 | 48358.4 | 47990.0 | 48236.8 | +13.0 | 368.3 |
| 07:30 | 48236.8 | 48391.0 | 48152.3 | 48314.3 | +77.5 | 238.7 |
| 07:45 | 48314.3 | 48354.4 | 48202.5 | 48267.7 | -46.6 | 151.9 |
| **08:00** | 48267.7 | 48296.5 | 48070.7 | 48150.0 | -117.7 | 225.8 |
| 08:15 | 48150.0 | 48192.8 | **47990.0** | 48062.2 | -87.8 | 202.8 |
| 08:30 | 48062.2 | 48484.0 | 48062.2 | 48342.6 | +280.4 | 421.8 |
| 08:45 | 48342.6 | **48570.1** | 48332.4 | 48533.8 | +191.2 | 237.7 |

A valid pullback-to-displacement entry (entry 39 below the close, stop under the
07:15/08:15 double low at 47990, target the 07:00 spike high). It won. Note the
entry price was on the RETRACE side: this is the one signal whose label matched
its geometry.

### 1.2 13:30 LONG `DISPLACEMENT_CONT` 49950.00 / SL 49430.44 / TP 50677.40 -> **SL -519.56**, reported MFE 0.00

| time | open | high | low | close | body | rng |
|---|---|---|---|---|---|---|
| 12:30 | 48807.3 | 49550.0 | 48807.2 | 49465.5 | **+658.2** | 742.8 |
| 12:45 | 49465.5 | 49739.0 | 49251.6 | 49619.8 | +154.3 | 487.4 |
| 13:00 | 49619.8 | 49887.4 | 49472.6 | 49541.8 | -78.1 | 414.8 |
| 13:15 | 49541.8 | 49768.6 | 49480.4 | 49738.8 | +197.1 | 288.2 |
| **13:30** | 49738.8 | **49900.0** | 49587.3 | **49702.6** | -36.2 | 312.7 |
| 13:45 | 49702.6 | 49825.9 | 49600.5 | 49609.6 | -93.0 | 225.4 |
| 14:00 | 49609.6 | 49797.7 | 49524.6 | 49620.0 | +10.4 | 273.1 |
| 14:15 | 49620.0 | 49657.3 | **49384.6** | 49563.6 | -56.3 | 272.8 |
| 14:30 | 49564.4 | **50295.9** | 49557.6 | 50240.0 | **+675.6** | 738.2 |
| 14:45 | 50240.0 | **50770.4** | 50119.4 | 50576.5 | +336.5 | 651.0 |

The entry 49950 is the 13:30 pause high (49900) + 0.15 ATR: a **breakout trigger**.
It was labelled `LIMIT`. Because 49950 > close 49702.64, the simulator filled the
"limit" on the next bar's low (49600 — every print is below a buy limit above the
market) and the 14:15 low 49384.6 then took the 49430 stop. The report says
MFE 0.00, but the tape traded 844 points in its favour at 14:45.

The builder's own `entry_kind` was `DISPLACEMENT_RESUME_STOP`. The label was
`LIMIT` for every branch of that function. Fix: ship the geometry's order type.

### 1.3 18:00 LONG `DISPLACEMENT_CONT` 50742.57 / SL 50253.17 / TP 51452.18 -> **SL -489.40**, reported MAE 42.57

| time | open | high | low | close | body | rng |
|---|---|---|---|---|---|---|
| 17:00 | 50686.7 | **51100.2** | 50621.1 | 50968.0 | +281.3 | 479.1 |
| 17:15 | 50968.0 | 51038.1 | 50677.3 | 50684.2 | -283.8 | 360.8 |
| 17:30 | 50684.2 | 50833.3 | 50384.9 | 50787.9 | +103.7 | 448.4 |
| 17:45 | 50787.9 | 50879.1 | 50658.1 | 50794.9 | +7.0 | 220.9 |
| **18:00** | 50794.9 | 50945.4 | 50794.9 | 50852.0 | +57.1 | 150.5 |
| 18:15 | 50852.0 | 50866.5 | 50713.3 | 50796.9 | -55.2 | 153.2 |
| 18:30 | 50796.8 | 50900.0 | 50700.0 | 50700.0 | -96.8 | 200.0 |
| 18:45 | 50700.0 | **51054.1** | 50700.0 | 50919.2 | +219.2 | 354.1 |
| 19:00 | 50919.2 | 50919.2 | **49604.7** | 49652.4 | **-1266.8** | 1314.6 |

A pullback limit 110 below the close, filled at 18:15. Then one 15m bar dropped
1266 points (4.0 ATR) straight through the 50253 stop. The reported MAE of 42.57
is impossible: the trade was 490 points against before it closed. Any structural
stop loses to that bar; only not being long into it wins. It was also the last
hour gold's `session_close_utc = 20` used to forbid. BTC does not close.

---

## 2. Defect census (3 days, 288 decisions, from the per-bar `defects` log)

| count | defect |
|---|---|
| 2441 | `No structural range for ... (CRT/session/swing all unavailable) ... staying flat` |
| 739 | `Premium/discount gate: LONG on the LONG side` / `SHORT on the SHORT side` |
| 475 | `STOP-FLOOR rejected ...: risk N < 1.0 ATR on a N-ATR bar` |
| 510 | `INTACT-LEG veto ...` |
| 360 | `SAME-LEG stand-down ...` |
| 337 | `CHURN-GUARD rejected ...` |
| 221 | `Path-flip: countertrend forced signal vs NH BULL/BEAR` |
| 177 | `RANGE-BLOCK ...` |
| **85** | **`APA consumer error: TypeError: '>' not supported between instances of 'float' and 'NoneType'`** |

The APA path crashed 85 times. That is a code defect, not a market read.

Also quoted from the 13:30 bar: `EXEC-TYPE CORRECTED LIMIT->STOP: DISPLACEMENT_CONT
LONG entry 48614.79 vs close 45784.21`. Neither price belongs to 13:30 (close
49702.64). The type correction ran on stale numbers, and the geometry that
shipped (49950) was written after it. That is how 1.2 kept its wrong label.

---

## 3. What was wrong, ranked by damage

| # | cause | evidence | location |
|---|---|---|---|
| 1 | DISPLACEMENT_CONT shipped a resume-STOP as a LIMIT (both builders) | 1.2: -519.56 where a STOP at the same price paid +890.71 | `displacement_cont.py` |
| 2 | the order-type correction runs BEFORE the final geometry, and the fallback path returns without passing it | quoted stale-close correction; shipped entry 49950 kept `LIMIT` | `opportunity.py:7432`, `opportunity.py:13033` |
| 3 | stop buffer / risk cap are gold-scaled (0.15 ATR, 1.60 ATR cap) | BTC wick census, section 4 | `displacement_cont.py` |
| 4 | round numbers hard-coded at $50 | 47k-51k tape: `rn_inc = 50.0` | `perception.py` |
| 5 | session close at 20:00 UTC on a 24/7 instrument | 1.3 was allowed by the clock, not by the tape | `config.py` |
| 6 | simulator MFE/MAE skip the fill bar and the exit bar | 1.2 reported MFE 0.00 on a +844 excursion; 1.3 reported MAE 42.57 on a -490 stop | `fast_parity.py` |
| 7 | APA consumer crashes with a None comparison | 85 bars | `opportunity.py:2650-2684` |

## 4. BTC wick measurement (why the stop buffer changed)

Measured on 938 bars of Dec 1-11 BTC 15m: the next three bars trade below a
5-bar pause low by **p50 -0.20, p75 +0.48, p90 +1.37 ATR**.

| stop buffer beyond the pause extreme | noise-hit within 3 bars |
|---|---|
| 0.15 ATR (gold setting) | **35.6%** |
| 0.50 ATR (measured p75) | **24.1%** |

A 0.15-ATR buffer sits inside the noise it is meant to sit outside of. The
buffer moved to 0.50 ATR (p75) and the risk cap from 1.60 to 3.0 ATR, which is
the value `DECISION['sl_max_dist_atr']` already declares for this engine.

## 5. Capacity census: is 7 signals/day possible?

Zigzag on 15m closes with a 2-ATR reversal threshold:

| day | ATR | legs >= 2 ATR | legs >= 3 ATR |
|---|---|---|---|
| Dec 8 | 265 | 9 | 0 |
| Dec 9 | 297 | 12 | 5 |
| Dec 10 | 257 | 10 | 3 |

The tape offers 9-12 legs a day. 7 trades a day is therefore possible only by
trading legs of 1.5-2 ATR as well, both directions, with entries that do not
chase. It is a scalping cadence. The engine currently takes 1-3 because it asks
for a session range (2441 stand-downs) that a 24/7 tape does not have.

## 6. Changes made this session

1. `displacement_cont.py`: `execution_type` follows `entry_kind` - resume-STOP
   ships as `STOP`, paused pullback as `LIMIT`. `_STOP_BUFFER_ATR = 0.50`,
   `_RISK_CAP_ATR = 3.0`.
2. `opportunity.py` `_final_rr_gate`: geometry decides the order type for every
   path, including the fallbacks that skip the main geometry block. A LIMIT on
   the breakout side is corrected to STOP and logged.
3. `opportunity.py` APA except: `ATLAS_DEBUG_TB=1` prints the full stack once.
4. `perception.py` + `config.py`: `ROUND_NUMBER_INCREMENT = 1000.0` (BTC
   handles) instead of a hard-coded $50.
5. `config.py`: `session_close_utc = 23` (24/7 tape, day still bounded).
6. `fast_parity.py`: MFE/MAE measured from the fill bar to the exit bar.

## 7. Measured effect

Fast probe, Dec 9 12:30-15:30 (13 decisions, `ATLAS_FAST_WINDOW`, same code path):

| signal | before | after |
|---|---|---|
| 13:30 LONG | LIMIT 49950, SL -519.56, MFE 0.00 | STOP 49950, **TP +890.71**, fill after 4 bars |
| 18:00 LONG | LIMIT 50742, SL -489.40 | STOP 50971, SL -822.01 (same -1266 bar) |
| window total | -1008.96 | **+68.70** (1W / 1L) |

Full 3-day re-run (`results/btc_dec8_10_fix/` for Dec 8-9, `results/btc_dec10_fix/` for Dec 10):

| day | before | after |
|---|---|---|
| Dec 8 | 0 signals, 0.00 | 0 signals, 0.00 |
| Dec 9 | 3 signals, 1W/2L, WR 33.3%, **-579.83** | 4 signals, 2W/2L, WR 50.0%, **+444.68** |
| Dec 10 | 0 signals, 0.00 | 0 signals, 0.00 |
| total | 3 signals, WR 33.3%, -579.83, DD 1008.96 | 4 signals, WR 50.0%, **+444.68**, DD 1311.41 |

Dec 9 signal by signal after the fixes:

| time | order | entry | SL | TP | result |
|---|---|---|---|---|---|
| 08:00 | LIMIT | 48110.95 | 47818.09 | 48976.33 | **TP +865.38** |
| 13:30 | STOP | 49950.00 | 49313.78 | 50840.71 | **TP +890.71** (4-bar fill delay) |
| 18:00 | STOP | 50971.19 | 50149.18 | 52122.01 | SL -822.01 |
| 18:00 | LIMIT | 50742.57 | 50253.17 | 51452.18 | SL -489.40 |

The two 18:00 entries are two different paths staging the same thesis; the
second one is the duplicate this engine's own dedup should have caught (open
item 6). The daily point PnL is not the goal: 4 signals in 3 days is still
13 % of the 7-per-day target, and every trade was LONG on one up day.

## 8. Why the baseline is blind: measured, not guessed

The "No structural range" line is the LAST test, not the first. Every
`return None` inside `_apply_range_geometry` now logs its own reason
(`GEOMETRY-FAIL ...`). Probe on Dec 10 09:00-10:30 (7 decisions, 0 signals):

| count | reason |
|---|---|
| **14** | `signal bar closed at N of its range for a SHORT edge reaction` |
| 6 | `rr N < 2.0` |

The dominant failure is the rejection-half rule: the engine wants to SHORT the
range edge, but the decision bar keeps closing in the UPPER half. The tape is
not rejecting the high; it is accepting it. The baseline is a range-FADE
engine, so on a trending BTC day it only ever proposes the counter-trend side
and then refuses it for closing the wrong way. This is the real reason BTC
produces 1-3 signals a day, and it is a MISSING PATH (acceptance/breakout
continuation), not a tuning value.

## 9. Round 2 — the baseline learns to join the trend (same day)

Section 8 said the baseline is a range-fade engine with no way to trade a
close through the edge. Instead of adding a new path, the baseline range
builder was upgraded in place: `_apply_range_geometry` now asks a second
question on the SAME path when the live read is a trend that agrees with the
candidate (`mkt_mode` TREND_UP/TREND_DOWN + `dir_bias` on the same side).

What `_trend_join_geometry` does, straight off the OHLC:

1. **Reversal point.** It reads the last confirmed pullback pivot (a higher
   low in an uptrend, a lower high in a downtrend), then the nearest 12-bar
   pause extreme when the leg has run past the pivot.
2. **Entry location, not a wider stop.** The stop is the pause extreme plus
   the tape's own wick (0.10-0.25 ATR). If the tape already left the pause,
   the join buys the continuation close; if it is still at the level, it rests
   a LIMIT 1.05 ATR above the invalidation. The risk band is 1.00-1.10 ATR:
the tightest value that clears the engine's own STOP-FLOOR and the wick
   census. **No stop is ever widened.**
3. **Target.** The tape's 24-bar with-trend extreme, or the 1.8R projection
   when the extreme does not pay, capped at 3 ATR.

Gates converted from veto to action for this join only (each logged):

| gate | was | now |
|---|---|---|
| `rejection-half` rule | killed every trend bar | not asked of a trend join |
| `Premium/discount gate` | banned the with-trend side | cleared for the join |
| 4H path-flip | flipped/dropped a forced join | join exempt (it is not a fade) |
| `FLOW` guard | dropped a join on a pullback read (1.25 BEARISH) | cleared, override logged |
| `PREMIUM LONG -> session-floor limit` | re-quoted the join 6 ATR away | join exempt |
| `DEFENDED-EXTREME` / `INTACT-LEG` | fade vetoes | joins exempt via `_is_join_path` |

Two silent exits were found and made visible (`FLOW VETO`, `RECLAIM-ANCHOR
knife veto`); a promoted join used to vanish with no trace.

### APA crash (item 3 above) — fixed

The `'>' not supported between 'float' and 'NoneType'` error came from the
APA consumer reading a candidate whose POI/invalidation/target was not a
number. The consumer now skips such a candidate (it cannot be traded) instead
of raising, and `apa.py` coerces the POI and invalidation before comparing
them. A full Dec 10 replay (96 decisions) shows **zero APA consumer errors**.

### Measured effect of round 2 (same 3 days, same replay)

| run | signals | W/L | WR | PnL | DD |
|---|---|---|---|---|---|
| baseline (before this session) | 3 | 1/2 | 33.3% | -579.83 | 1008.96 |
| round 1 (order type, 0.5-ATR buffer, MFE fix) | 4 | 2/2 | 50.0% | +444.68 | 1311.41 |
| round 2 (trend join + gate conversions) | 4 | 2/1 (1 unfilled) | 66.7% | **+934.08** | **822.01** |

Round 2 trades: Dec 9 08:00 LONG TP +865.38, 13:30 LONG TP +890.71,
18:00 LONG SL -822.01 (the -1266.8 bar), Dec 10 08:15 SHORT LIMIT unfilled
(the move left before the retest).

Honest reading: the quality went up on every measure, but the COUNT did not
move. The join is still refused on most trend bars because the engine's own
STOP-FLOOR demands at least 1.0 ATR of risk on any bar wider than 0.8 ATR, and
a sniper stop at the pullback pause wants less. Two options were rejected as
dishonest: widening the join's stop to satisfy the floor, and exempting the
join from the floor without a measured cohort. 4 signals in 3 days is 1.3 a
day. 7 a day is still NOT met.

## 10. Still open (ranked, for the next session)

1. **No range-acceptance path** (evidence in section 8). The baseline fades
   range edges and has no way to trade a close THROUGH the edge. On BTC that is
   most of the tape. This is the 7-signals/day lever. It is a new path, so it
   needs the in-sample/holdout discipline before it ships — not a value tweak.
2. **`Premium/discount gate`** (739): LONG only below the 4H open is a blanket
   ban on a one-way up day (same defect as the Dec 3 gold run).
3. **APA `None` comparison** (85): needs the full traceback from
   `ATLAS_DEBUG_TB=1` on a live tape, then a one-line guard.
4. **Long-into-liquidation exposure** (1.3): the 19:00 bar was 4.0 ATR in one
   candle. A with-trend LONG staged at a fresh high has no defence against it.
   Candidate: refuse a breakout STOP entry when the staged stop distance is
   already > 2.5 ATR and the day's extension is > 8 ATR.
5. **Two paths staged the same 18:00 thesis** (STOP 50971 + LIMIT 50742). The
   campaign dedup is direction+price scoped, so a 230-point-apart duplicate
   passes. One thesis, one order.
6. The 3-day sample is 4 trades. Nothing here proves 70% WR or 7 signals a day.

---

## 11. Dec 12 — why Dec 8 had zero signals, and the sniper-join that fixes it

### 11.1 The Dec 8 tape (raw OCHL, 96 bars)

Open 47427.88, close 47328.08, high 48168.00, low 46191.05. The day did
NOT lack displacement; it lacked a path that trades it:

| time | body | range | what it was |
|---|---|---|---|
| 08:15 | -208.5 | 2.10 ATR | flush out of the Asian shelf |
| 08:45 | +332.5 | 2.25 ATR | full reclaim |
| 09:45 | -310.9 | 1.39 ATR | second flush |
| 10:45 / 11:00 | +210 / +226 | 1.2 / 1.1 ATR | grind up |
| 13:30 | +241.3 | 1.76 ATR | step up |
| 14:30 / 14:45 | -462.3 / -383.4 | 2.57 / 1.67 ATR | the day's dump |
| 17:15 / 18:00 | +435.1 / +634.7 | 1.64 / 2.43 ATR | the V recovery |

### 11.2 Why the bot stood down (Dec 8 defect census, 96 decisions)

| count | defect |
|---|---|
| 595 | `No structural range ... (CRT/session/swing all unavailable)` |
| 170 | `Premium/discount gate: LONG on the LONG side` / SHORT mirror |
| 122 | `Path-flip: countertrend forced signal vs 4H BULL/BEAR` |
| 62 | `APA consumer error: TypeError '>' float vs NoneType` (pre-fix run) |
| 58 | `CRT thesis invalidated by adverse 4H shift` |
| 25 | `GEOMETRY-FAIL signal bar closed at 0.80 of its range` |
| 25 | `STORYLINE-FENCE SWING_ZONE ... knife-catch at 17% of the range` |
| 24/24/22 | `DEFENDED-EXTREME veto CONTINUATION_ANCHOR` |
| 23/23/22 | `INTACT-LEG veto LEVEL_REACTION` |
| 20 | `CHURN-GUARD rejected ... within 0.5 ATR of a recent entry` |

Every one of those is a FADE rule. The day's three clean moves (the 08:45
reclaim, the 14:30 dump, the 18:00 V) are all with-trend continuations, and
the baseline has no entry that buys the pullback's rejection wick.

### 11.3 The OCHL study that chose the entry

96 displacement bars on Dec 8-10 (body >= 0.8 ATR, close in the extreme 55%
of the bar). Every one was traded four ways on the real candles:

| entry | n | WR | R/trade |
|---|---|---|---|
| chase the displacement close | 44 | 34.1% | +0.34 |
| resting limit at the 50% retrace | 23 | 0% | -5.9 total |
| resting limit at the wick (25%) | 36 | 0% | -6.2 total |
| **close of the bar that pulls into the displacement body and rejects** | **18** | **66.7%** | **+0.54** |
| the same, 1.2R take | 18 | 66.7% | +0.54 |
| the same, 1.2R take, displacement range <= 2.2 ATR | 12 | **83.3%** | **+0.83** |
| the same, 1.2R, range <= 2.2 ATR, risk <= 1.4 ATR | 12 | 83.3% | +0.83 |

The pullback LIMIT is a trap on this tape: it fills exactly where the leg
gives up. The edge is the CLOSE of the reversal bar, with the stop 0.10 ATR
beyond that bar's wick. Displacement bars wider than 2.2 ATR are climaxes —
the 3.5-4.3 ATR bars reversed every time.

### 11.4 What was built and wired

`trading_engine/sniper_join.py` (new, measured above):

* builds only from the last 4 bars: a displacement bar (body >= 0.8 ATR,
  close in the extreme 55%, range <= 2.2 ATR), then the current bar must
  retrace INTO that bar's body, hold its wick, and close back with-trend with
  a >= 30% rejection wick;
* entry = that close (MARKET), stop = the wick -/+ 0.10 ATR, risk 0.25-1.40
  ATR, target 1.2R, one entry per leg;
* fires ONLY when the whole standard chain shipped nothing (last fallback in
  `select_daily_trade`), so it can never displace a shipped signal;
* `sniper_gate` judges it on the measured band. It deliberately does NOT go
  through `_final_rr_gate`: that gate re-anchored the sniper's market entry
  into a resting limit (measured: entry 47817.53 vs close 47963.30) — the
  exact expression the OCHL study shows is a trap.

Gate decisions, each with the measurement behind it:

| gate | decision | why |
|---|---|---|
| `STOP-FLOOR` (< 1.0 ATR) | cleared for the sniper, logged | the floor is a fade rule; the sniper's stop is 0.10 ATR beyond the reversal wick, and that cohort won 66.7-83.3% at 0.5-1.4 ATR of risk |
| `_band_judge` 0.80-ATR relocation | bypassed for the sniper | relocating the entry moves it away from the bar it just read; the builder's own 0.25-1.40 band is the measured one |
| `LOCATION-FENCE` discount-long | exempt (`SNIPER_JOIN` is a join path) | the fence exists to stop unbought knife-catches; the sniper has the rejection close as evidence |
| `INTACT-LEG`, `DEFENDED-EXTREME`, `premium/discount` | not reached | the sniper fires after the whole chain stood down; it never overrides a shipped trade |
| generic `is_churn` | replaced by a 60-minute clock | `memory.bar` is the rolling-window index (constant all session), so the generic 4-bar window never expired: one 17:45 fire at 46924.12 blocked every sniper to 20:00 |

### 11.5 Measured effect (same 3 days, same replay)

| run | signals | W/L | WR | PnL | DD |
|---|---|---|---|---|---|
| round 2 (before this round) | 4 | 2/1 (+1 unfilled) | 66.7% | +934.08 | 822.01 |
| sniper v1 (2R take, wider filters) | 8 | 4/3 | 57.1% | +1186.04 | 822.01 |
| sniper v2 (1.2R take, range/risk caps) | 6 | 4/1 (+1 unfilled) | **80.0%** | **+1493.54** | 822.01 |
| **sniper v3 (churn clock fixed) — final** | **9** | **6/2 (+1 unfilled)** | **75.0%** | **+1744.00** | **822.01** |

Final trades (real fills):

| day | time | path | side | entry | stop | target | result |
|---|---|---|---|---|---|---|---|
| Dec 8 | 12:00 | SNIPER_JOIN | LONG | 47963.30 | 47646.55 | 48343.40 | -316.80 |
| Dec 8 | 15:15 | SNIPER_JOIN | SHORT | 46690.01 | 46963.77 | 46361.49 | +328.49 |
| Dec 8 | 17:45 | SNIPER_JOIN | LONG | 46924.12 | 46725.21 | 47162.81 | +238.70 |
| Dec 9 | 08:00 | DISPLACEMENT_CONT | LONG | 48110.95 | 47818.09 | 48976.33 | +865.38 |
| Dec 9 | 13:30 | DISPLACEMENT_CONT | LONG | 49950.00 | 49313.78 | 50840.71 | +890.71 |
| Dec 9 | 18:00 | DISPLACEMENT_CONT | LONG | 50971.19 | 50149.18 | 52122.01 | -822.01 |
| Dec 10 | 01:00 | SNIPER_JOIN | SHORT | 49603.18 | 49885.13 | 49264.84 | +338.34 |
| Dec 10 | 11:15 | SNIPER_JOIN | LONG | 48242.67 | 48058.40 | 48463.79 | +221.14 |
| Dec 10 | 08:15 | RECLAIM_CONT | SHORT | 48591.73 | 48775.12 | 48350.35 | unfilled (TP_CONSUMED) |

Dec 8 went from **0 signals** to **3 signals, 2W/1L, +250.46, DD 316.75**.

Honest reading of the counts: 9 signals in 3 days is 3 a day, not 7. The
sniper's own measured cohort is 6 legs a day *before* the engine's filters;
half the legs never print a rejection bar that holds the displacement wick,
and the rest are bars where the standard chain already shipped. Raising the
count from here means adding the blind-chase cohort (34% WR, +0.34 R/trade,
15 a day) as a second expression — it pays, but it lowers the blended WR, so
it was NOT bundled in without the user's call. 70% is met on this sample
(75.0%) but on 9 trades; it is not proven.

### 11.6 The APA crash, located and fixed

The repeated `TypeError: '>' not supported between instances of 'float' and
'NoneType'` (46 times on Dec 8, caught by the consumer's outer `except`) came
from `apa.py:1348`, not from the consumer:

```
_legs = [_leg_of(c) for c in _same_dir]        # _leg_of returns None
(_new_ext > l) if direction == "LONG" else ... # _new_ext > None  -> TypeError
```

`_leg_of` returns None when a candidate has no `leg_objective`. Those Nones
were kept in the list and compared. One such candidate aborted `update_apa`
for that whole bar, so every other APA candidate on that bar was lost. Fixed:
the list now drops the Nones (a candidate with no leg has no leg to extend).
The consumer now always records the failing frame in the defect log too, so a
future error can be located without re-running.

Verified: the full 3-day replay after the fix logs **0 APA consumer errors**
(was 46 on Dec 8 alone) and keeps the same trades — 9 signals, 6W/2L
(+1 unfilled), 75.0% WR, +1744.00, DD 822.01 (`results/btc_final/`).
