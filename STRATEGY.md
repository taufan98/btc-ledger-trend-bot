# STRATEGY.md — BTC Ledger trend bot

## What it does

A slow trend-follower for ETH, SOL and RAY quoted in BTC on 15-minute
candles. It starts with 1 BTC of paper money, pays a 0.3% fee per trade, and
is scored on `final BTC x (1 - worst drawdown)`. That product is the whole
game: a bot that gains 8% but suffers an 8% drawdown scores the same as one
that never trades. So the strategy is built to do two things — ride real
multi-hour trends, and sit in BTC the rest of the time.

## Rules

Per asset, per candle close:

- **Enter** — buy 30% of total holdings when the 12-step return AND the
  32-step return are both above **+2.5%**, the asset is not already held,
  and the step is before 276. One position per asset at a time, so at most
  90% of holdings is ever invested.
- **Exit** — sell 100% when the 12-step return falls below **-2.0%**, or the
  32-step return falls below **-1.0%**, or the close drops **4%** below the
  peak close since entry (trailing stop).
- **Drawdown guard** — the bot tracks its own equity (BTC balance plus
  positions at latest closes, exact integer pBTC math mirroring the replay
  engine). If equity falls more than **2.5%** below its running peak, it
  sells every position and pauses new entries for 8 steps.
- **Churn brake** — after any exit, re-entry pauses 4 steps.
- **Late window** — no new entries at/after step 276; an order decided on
  the last step never fills, and a late entry has no time to earn back its
  fee.

## Why these numbers

The practice window (2026-12-01 to 2026-12-04, 288 steps) is 216 steps of
range-bound chop (±2%) followed by a ~70-step rally of +7–10% in all three
assets. One-candle momentum does not persist (direction persists only
43–54% of the time), so the kit's momentum baseline loses badly. The
32-step return of a choppy asset has a standard deviation of roughly 2.6%,
so a +2.5% entry threshold sits at about one sigma of the noise: chop
rarely triggers it, a real rally clears it within ~10 steps. Exits are
deliberately wide (-2.0% / -1.0% / 4% stop) so the bot stays in through
pullbacks and only leaves on a genuine reversal.

## Backtest (exact port of the harness replay engine, integer pBTC math)

Practice window, 288 steps:

| Bot | Score (BTC) | Final (BTC) | Worst DD | Trades |
| --- | --- | --- | --- | --- |
| Hold (never trades) | 1.0000 | 1.0000 | 0.00% | 0 |
| Kit momentum baseline | 0.6209 | 0.7880 | 21.20% | 440 |
| Buy-and-hold 30% each | 1.0541 | 1.0782 | 2.24% | 3 |
| **This bot** | **1.0299** | **1.0474** | **1.68%** | **6** |

Buy-and-hold wins on this one window because the window happens to end in a
rally — but it has no defence at all if the final window trends down.
Robustness checks of this bot on transformed copies of the practice data:

| Scenario | Score (BTC) |
| --- | --- |
| Practice window | 1.0299 |
| First half only | 0.9912 |
| Second half only | 1.0318 |
| Time-reversed | 0.9860 |
| Returns mirrored (steady downtrend) | 1.0000 (never trades) |

In the mirrored downtrend the bot makes zero trades and keeps exactly 1 BTC:
the +2.5% entry bar is never cleared by a falling market. That is the
property that matters, because the final window (2026-12-11 to 2026-12-14)
is unseen data — the bot must not bleed in chop or chase a falling market.

## Implementation notes

- `main.py`, Python 3.13 standard library only. No dependencies, no network,
  no randomness, no clock. Two runs over the same input produce byte-identical
  output (verified).
- The bot simulates its own ledger (BTC balance, quantities, pending orders)
  because fills happen at the *next* candle's open: a pending buy's BTC still
  counts as BTC until it fills, and a pending sell's quantity still counts
  until it fills. Sizing uses that simulated equity, so buys are always
  affordable under the replay's `insufficient_btc` rule.
- Every input line is answered with exactly one decision; a line it cannot
  parse is answered `hold`, so the bot stays in lockstep whatever arrives.
- Runs in well under the 300 s wall budget (the whole 864-line practice
  window replays in under a second).
