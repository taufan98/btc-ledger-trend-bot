# btc-ledger-trend-bot

[![make.fun · BTC Ledger](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/taufan98/btc-ledger-trend-bot/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/taufan98/btc-ledger-trend-bot/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A slow trend-following bot for the [BTC Ledger](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4) bounty on make.fun: it trades ETH, SOL and RAY against BTC on 15-minute candles, starting from 1 BTC of paper money, and is scored on final BTC × (1 − worst drawdown).

The bot enters only when the 12-step and 32-step returns are both above +2.5%, exits on trend reversal or a 4% trailing stop, and sells everything if its own equity falls 2.5% below peak. See [STRATEGY.md](STRATEGY.md) for the full reasoning and backtest numbers.

Practice-window backtest (exact port of the harness replay): **score 1.0299 BTC, final 1.0474 BTC, worst drawdown 1.68%, 6 trades** — vs 0.6209 for the kit's momentum baseline.

## Run it

```sh
python3 -P -s main.py < candles.ndjson
```

Python 3.13, standard library only, no install and no build step. It reads one BTC-quoted candle per line on stdin (`{"asset":"ETH","t":...,"open":"...","high":"...","low":"...","close":"...","volume":"0"}`) and answers each line with one decision (`{"action":"hold"}` or `{"action":"buy","pct":N}` / `{"action":"sell","pct":N}`), then exits at end of input. Fully deterministic: two runs over the same input produce byte-identical output.
